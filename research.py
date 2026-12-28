"""Local project journal, evidence and policy shared by desktop and Android."""
from __future__ import annotations

import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import campaign
from behavioral import Strategy
from runtime_v2 import claim_id

MARKER = re.compile(r"(?im)^\s*\[ran code\]\s*$")
PRETEND = re.compile(r"(?i)\b(?:I (?:ran|executed)|I(?:'ve| have) (?:run|executed)) (?:the |this )?(?:python|code|script)\b")


def missing_execution(text, protocol):
    prose = re.sub(r"```.*?(?:```|$)", "", text, flags=re.S)
    return bool(MARKER.search(prose) or PRETEND.search(prose) or
                (protocol and re.search(r"(?im)^[# *0-9.:-]*verify\b", prose)
                 and re.search(r"(?im)^\s*```(?:python|py)\b", text)
                 and not re.search(r"(?im)^[# *0-9.:-]*conclude\b", prose)))


def instruction(state, recent):
    strategy = state.policy(tuple(recent), adaptive=True)
    if state.stagnation >= .3 and strategy == Strategy.EXPLORE:
        strategy = Strategy.RECONSTRUCT
    prompt = {
        Strategy.EXPLORE: "Compare competing explanations.",
        Strategy.COUNTEREXAMPLE: "Revisit assumptions. Search boundary cases and counterexamples first.",
        Strategy.RECONSTRUCT: "Change methods. Reconstruct independently from first principles.",
        Strategy.REDUCE: "Break the problem into smaller, bounded, individually testable subproblems.",
    }[strategy]
    if state.skepticism >= .85:
        prompt += " Cross-check with a second method and disclose any disagreement."
    return strategy, prompt


def ledger(task, text, runs, checks, blocked):
    rows = []

    def add(claim, status, detail, source):
        rows.append(dict(id=claim_id(task, claim), claim=claim, status=status, detail=detail, source=source))

    for i, run in enumerate(runs, 1):
        detail = "Exit 0. Output alone does not establish a claim." if run["ok"] else (
            "Timed out" if run["timed_out"] else "Execution failed")
        error = run.get("verification_error")
        add(f"Python run {i}", "executed" if run["ok"] and not error else "inconclusive",
            error or detail, "runner")
        for fact in run.get("findings", []):
            if fact["kind"] == "residue":
                scope = f"residues {fact['residues']} modulo {fact['modulus']}"
            elif fact["kind"] == "counterexample":
                scope = f"counterexample at n = {fact['witness']['n']}"
            else:
                scope = f"{fact['lower']} ≤ n ≤ {fact['upper']}"
            add(f"{fact['claim']} · {scope}", "refuted" if fact["kind"] == "counterexample"
                else "independently verified", "Both methods agree within the displayed scope.", "Python + SQLite")
    for check in checks:
        status = {"supported": "independently verified", "refuted": "refuted"}.get(check["verdict"], "inconclusive")
        add(check["claim"], status, check["detail"], check["kind"])
    for row in rows:
        if len({r["status"] for r in rows if r["id"] == row["id"]}) > 1:
            blocked = True
            for r in rows:
                if r["id"] == row["id"]:
                    r.update(status="inconclusive", detail="Conflicting evidence. " + r["detail"])
    prose = re.sub(r"```.*?(?:```|$)", "", text, flags=re.S)
    claims = re.findall(r"(?im)^[* \t]*(?:claim|hypothesis)\s*:\s*([^\n]+)", prose)
    if len(claims) > 16:
        blocked = True
    for claim in claims[:16]:
        if not any(r["claim"] == claim.strip() for r in rows):
            add(claim.strip()[:1200], "proposed", "No matching independent check.", "model")
    if blocked or not checks or any(r["status"] in ("proposed", "refuted", "inconclusive") for r in rows):
        add(task[:1000], "inconclusive", "No overall conclusion certified. Review the individual checks.", "controller")
    return rows


def totals(usage):
    totals = {}
    for entry in usage:
        for k, v in entry.items():
            if type(v) is int:
                totals[k] = totals.get(k, 0) + v
    return totals


def output_tokens(item):
    return next((item[k] for k in ("eval_count", "output_tokens", "completion_tokens") if k in item), 0)


class Projects:
    """One row per turn. Commit the prompt and each execution before the next network request."""
    def __init__(self, directory):
        self.path = Path(directory) / "projects.sqlite"
        with closing(self.connect()) as db:
            db.executescript("""
              CREATE TABLE IF NOT EXISTS projects(
                id TEXT PRIMARY KEY, name TEXT NOT NULL, parent TEXT, updated REAL);
              CREATE TABLE IF NOT EXISTS journal(
                seq INTEGER PRIMARY KEY, project TEXT REFERENCES projects(id) ON DELETE CASCADE,
                question TEXT, status TEXT, payload TEXT);
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def action(self, req):
        op, pid = req["op"], req.get("project")
        with closing(self.connect()) as db, db:
            if op == "list":
                return [dict(r) for r in db.execute("SELECT * FROM projects ORDER BY updated DESC")]
            if op in ("create", "fork"):
                name = req["name"].strip()
                if not 1 <= len(name) <= 80:
                    raise ValueError("Enter a project name (1–80 characters)")
                parent = pid if op == "fork" else None
                pid = uuid4().hex
                db.execute("INSERT INTO projects VALUES(?,?,?,?)", (pid, name, parent, time.time()))
                if parent:
                    self.lookup(db, parent)
                    db.execute("""INSERT INTO journal(project,question,status,payload)
                                  SELECT ?,question,status,payload FROM journal WHERE project=? ORDER BY seq""",
                               (pid, parent))
            info = self.lookup(db, pid)
            if op == "delete":
                db.execute("DELETE FROM projects WHERE id=?", (pid,))
                folder = self.path.parent / "reports" / pid
                if folder.is_dir() and re.fullmatch("[0-9a-f]{32}", pid):
                    for path in folder.iterdir():
                        if re.fullmatch(r"[0-9a-f]{32}\.(?:json|md)(?:\.tmp)?", path.name):
                            path.unlink()
                    if not any(folder.iterdir()):
                        folder.rmdir()
                return True
            if op not in ("create", "fork", "open", "export"):
                raise ValueError("Unknown project operation")
            rows = db.execute("SELECT * FROM journal WHERE project=? ORDER BY seq", (pid,))
            info["items"] = [dict(seq=r["seq"], question=r["question"], status=r["status"],
                                  result=json.loads(r["payload"])) for r in rows]
            info["campaign"] = campaign.findings(info["items"])
            if op == "export":
                return markdown(info) if req.get("format") == "md" else json.dumps(info, indent=2, ensure_ascii=False)
            # Earlier builds saved an exhausted tool request as complete. Offer
            # the existing resume action without changing stored evidence on open.
            for item in info["items"]:
                segments = item["result"].get("segments", [])
                if (segments and segments[-1].get("type") == "notice" and
                        segments[-1].get("text", "").startswith("UNEXECUTED · Stopped after ") and
                        any(s.get("type") == "run" for s in segments)):
                    item["status"] = "paused"
            return info

    @staticmethod
    def lookup(db, pid):
        info = db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        if not info:
            raise ValueError("Project not found")
        return dict(info)

    def save(self, pid, question, data, status="complete", seq=None):
        # Allow-list persisted fields. Never serialize provider config, keys or reasoning streams.
        fields = ("text", "model", "provider", "seconds", "usage", "runs", "ledger", "segments",
                  "checks", "strategy", "truncated", "notice", "recovered", "turns", "state", "condition",
                  "engine", "report", "comparison", "fallback", "failovers", "trace", "run_id",
                  "versions", "inconclusive", "verdict", "reason", "findings", "dual_check", "resumed_from", "events")
        payload = json.dumps({k: data[k] for k in fields if k in data}, ensure_ascii=False)
        with closing(self.connect()) as db, db:
            db.execute("UPDATE projects SET updated=? WHERE id=?", (time.time(), pid))
            if seq is None:
                return db.execute("INSERT INTO journal(project,question,status,payload) VALUES(?,?,?,?)",
                                  (pid, question, status, payload)).lastrowid
            db.execute("UPDATE journal SET status=?,payload=? WHERE project=? AND seq=?", (status, payload, pid, seq))
            return seq


def markdown(project):
    out = ["# " + project["name"]]
    for item in project["items"]:
        r = item["result"]
        out += ["## " + item["question"], " · ".join(filter(None, [item["status"], r.get("model"), r.get("strategy")]))]
        if r.get("trace") and r.get("verdict"):
            out.append(campaign.markdown(campaign.report(item["question"], r)))
            continue
        for s in r.get("segments", []):
            if s["type"] == "run":
                for label, value in (("python", s["code"]), ("text", s["stdout"] + "\n" + s["stderr"])):
                    fence = "`" * max([3] + [len(x)+1 for x in re.findall("`+", value)])
                    out.append(f"{fence}{label}\n{value}\n{fence}")
            else:
                out.append(s["text"])
        if not r.get("segments"):
            out.append(r.get("text", ""))
        for row in r.get("ledger", []):
            out.append(f"- **{row['status']}** · {row['claim']} — {row['detail']} ({row['source']})")
        if r.get("report"):
            data = json.dumps(r["report"], indent=2, sort_keys=True)
            fence = "`" * max([3] + [len(x)+1 for x in re.findall("`+", data)])
            out.append(f"### Reproducible evidence\n\n{fence}json\n{data}\n{fence}")
            if r.get("comparison"):
                out.append("Replay " + json.dumps(r["comparison"]))
    return "\n\n".join(out) + "\n"


def project_chat(req, directory, call, on_tool):
    store = Projects(directory)
    pid = req["project"]
    project = store.action(dict(op="open", project=pid))
    items = project["items"]
    prompt = req["messages"][-1]["content"].strip()
    if not prompt or len(prompt) > 100000:
        raise ValueError("Enter a question up to 100,000 characters")
    resume = next((i for i in reversed(items) if i["status"] == "paused" and i["question"] == prompt), None)
    if not req.get("resume"):
        resume = None
    if req.get("resume") and not resume:
        raise ValueError("This checkpoint is no longer available")
    messages = []
    for i in items:
        if i["status"] == "complete" and i["result"].get("turns"):
            messages += [dict(role="user", content=i["question"]), *i["result"]["turns"]]
    previous = resume["result"] if resume else {}
    prior = [s for s in previous.get("segments", []) if s["type"] == "run"]
    prior_text = "\n\n".join(s["text"] for s in previous.get("segments", []) if s["type"] == "text")
    trace = campaign.Trace()
    pending = dict(model=req["provider"]["model"], provider=req["provider"]["name"], segments=list(prior),
                   run_id=trace.run_id, trace=trace.events, versions=campaign.versions())
    if prior_text:
        pending["segments"].insert(0, dict(type="text", text=prior_text))
    seq = store.save(pid, prompt, pending, "paused", resume["seq"] if resume else None)

    def persist(event):
        if event["kind"] == "failover":
            store.save(pid, prompt, pending, "paused", seq)
    trace.emit = persist

    def checkpoint(run):
        store.save(pid, prompt, pending, "paused", seq)
        on_tool(run)

    # Limit historical context without splitting a tool request and its result.
    while len(messages) > 380 or sum(len(t["content"]) for t in messages) > 160000:
        messages.pop(0)
        while messages and (messages[0]["role"] != "user" or messages[0].get("feedback")):
            messages.pop(0)
    messages.append(dict(role="user", content=prompt))
    r = call({**req, "messages": messages, "_prior": prior, "_prior_text": prior_text,
              "_resumed_from": previous.get("run_id"), "_facts": project["campaign"],
              "_trace": trace, "_segments": pending["segments"]}, checkpoint)
    status = "paused" if r["cancelled"] or r.get("incomplete") or r.get("truncated") or not r["text"] else "complete"
    store.save(pid, prompt, r, status, seq)
    campaign.export(store.path.parent / "reports" / pid, prompt, r)
    return r
