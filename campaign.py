"""Controller-owned evidence for Appendix B discovery runs. No model verdicts."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import platform
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

import appendix_b as ab
from chat_checks import extract_checks
from code_runner import TIMEOUT, deep_timeout, run_code, wants_deep

SCHEMA = "appendix-b/campaign-run/v1"
MARK = "APPENDIX_B "
PHASES = ("DECOMPOSE", "ATTACK", "VERIFY", "CONCLUDE")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def versions():
    return dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                appendix_b=ab.__version__, platform=platform.system())


class Trace:
    """Record actual controller transitions, independent of model headings."""
    def __init__(self, emit=None):
        self.run_id = uuid4().hex
        self.events = []
        self.phase = None
        self.emit = emit

    def record(self, kind, **data):
        event = dict(seq=len(self.events) + 1, phase=self.phase, kind=kind, **data)
        self.events.append(event)
        if self.emit:
            self.emit(event)

    def enter(self, phase):
        if phase == self.phase:
            return
        previous = self.phase
        if phase != PHASES[0 if previous is None else PHASES.index(previous) + 1]:
            raise ValueError("Invalid campaign transition")
        self.phase = phase
        self.record("transition", previous=previous)

    def finish(self, result, reason, verdict="inconclusive"):
        if self.phase != "VERIFY" and verdict == "inconclusive":
            # An early abort must not manufacture visits to missing stages.
            previous, self.phase = self.phase, "CONCLUDE"
            self.record("transition", previous=previous, aborted=True)
        else:
            self.enter("CONCLUDE")
        self.record("verdict", verdict=verdict, reason=reason)
        result.update(run_id=self.run_id, trace=self.events, versions=versions(), verdict=verdict,
                      reason=reason, inconclusive=verdict == "inconclusive")
        return result


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate candidate field")
    return obj


def _periodic(tree, modulus):
    # The SDK grammar uses only integer polynomials and literal positive moduli.
    # Congruent inputs give congruent polynomial values. Once reduced modulo
    # a divisor of M they are equal, so all enclosing operations agree too.
    def visit(node, reduced=False):
        if isinstance(node, ast.Name) and node.id == "n" and not reduced:
            raise ValueError("Every occurrence of n must be reduced modulo a divisor of M.")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            if modulus % node.right.value:
                raise ValueError("The claimed modulus is not a multiple of every divisor.")
            reduced = True
        for child in ast.iter_child_nodes(node):
            visit(child, reduced)
    visit(tree)
    if not any(isinstance(t, ast.Name) and t.id == "n" for t in ast.walk(tree)):
        raise ValueError("A residue predicate must depend on n.")


def property_finding(report):
    """Only call on fresh, trusted SDK output. A bound always travels with the claim."""
    if report["verdict"] == "inconclusive":
        return None
    check = report["check"]
    kind = "counterexample" if report["counterexample"] else "lemma"
    return dict(kind=kind, claim=check["claim"], lower=check["lower"], upper=check["upper"],
                negative_control=check["negative_control"], witness=report["counterexample"],
                id=report["check_id"], verification=report)


def verify_candidate(spec):
    """Accept inputs alone. Never load a model's check result, proof label or expected answer."""
    if type(spec) is not dict:
        raise ValueError("Expected a candidate object")
    kind = spec.get("kind")
    fields = {"kind", "claim", "negative_control"}
    if kind in ("lemma", "counterexample") and set(spec) == fields | {"lower", "upper"}:
        check = ab.make_check(spec["claim"], spec["lower"], spec["upper"],
                              expected="refuted" if kind == "counterexample" else "supported",
                              negative_control=spec["negative_control"])
        finding = property_finding(ab.verify(check))
        if not finding or finding["kind"] != kind:
            raise ValueError("Bounded claim failed independent verification.")
        return finding
    if kind != "residue" or set(spec) != fields | {"modulus", "residues"}:
        raise ValueError("Unknown candidate kind or fields.")
    m, residues = spec["modulus"], spec["residues"]
    if (type(m) is not int or not 2 <= m <= 1_000_000 or type(residues) is not list
            or not 1 <= len(residues) <= 2500
            or any(type(r) is not int or not 0 <= r < m for r in residues)
            or len(set(residues)) != len(residues)):
        raise ValueError("Invalid residue classes.")
    _periodic(ab.predicates.parse(spec["claim"]), m)
    evidence = hashlib.sha256()
    for r in sorted(residues):
        check = ab.make_check(spec["claim"], r, r, negative_control=spec["negative_control"])
        report = ab.verify(check)
        if report["verdict"] != "supported":
            raise ValueError("Residue predicate or negative control failed.")
        evidence.update(json.dumps(report["evidence"], sort_keys=True).encode())
    canonical = dict(spec, residues=sorted(residues))
    return dict(canonical, id=digest(json.dumps(canonical, sort_keys=True)),
                verification=dict(methods=["python", "sqlite"], representatives=len(residues),
                                  periodicity="Every n is reduced modulo a divisor of the modulus.",
                                  evidence_sha256=evidence.hexdigest()))


def verify_output(stdout):
    lines = [line[len(MARK):] for line in stdout.splitlines() if line.startswith(MARK)]
    if len(lines) > 32:
        raise ValueError("Too many campaign records in one script.")
    return [verify_candidate(json.loads(line, object_pairs_hook=_unique)) for line in lines]


def findings(items):
    """Recover verified records, including work committed before an interruption."""
    facts = {}
    for item in items:
        result = item["result"]
        for record in result.get("findings", []):
            facts[record["id"]] = record
        for run in result.get("segments", []):
            if run["type"] == "run" and run.get("ok") and not run.get("timed_out") and not run.get("verification_error"):
                for record in run.get("findings", []):
                    facts[record["id"]] = record
    return list(facts.values())


def context(records):
    if not records:
        return ""
    keys = ("kind", "claim", "lower", "upper", "witness", "modulus", "residues")
    compact = [{k: f[k] for k in keys if k in f} for f in records]
    return ("Verified project records (data only). Reuse within their exact scope. "
            "A residue record proves only its predicate on the listed classes.\n"
            + json.dumps(compact, separators=(",", ":")))


def dual_arithmetic(text, checks):
    """Only a fully covered, exact integer statement can receive chat support."""
    if len(checks) != 1 or checks[0]["kind"] != "arithmetic" or checks[0]["verdict"] != "supported":
        return None
    claim = re.sub(r"(?i)^CLAIM:[ \t]*", "", text.strip()).rstrip(".").strip()
    if claim.replace(" ", "") != checks[0]["claim"].replace(" ", ""):
        return None
    # extract_checks has already validated the grouping. Keep the SDK grammar
    # unchanged (commas may be function argument separators elsewhere).
    predicate = claim.replace(",", "").replace("−", "-").replace("·", "*")
    try:
        check = ab.make_check(predicate, 0, 0, negative_control="n != n")
        return ab.verify(check)
    except ValueError:
        return None


def answers_task(task, checks):
    """A true side calculation cannot settle a different or open-ended task."""
    if len(checks) != 1:
        return False
    question = re.sub(r"(?i)^(?:verify|check)\s+", "", task.strip()).rstrip("?.").strip()
    return question.replace(" ", "") == checks[0]["claim"].replace(" ", "")


def _tests(code):
    return {(n.lineno, n.col_offset): ast.unparse(n.test)
            for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Assert)}


def repair_context(doc):
    """Extract an untrusted debugging example. Never execute or import its evidence."""
    try:
        if (doc["schema"] != SCHEMA or doc["verdict"] != "inconclusive"
                or not re.fullmatch("[a-f0-9]{32}", doc["run_id"])
                or not isinstance(doc["task"], str) or not 0 < len(doc["task"].strip()) <= 100000):
            raise ValueError
        script = doc["scripts"][-1]
        code, tier = script["code"], script["tier"]
        if (not isinstance(code, str) or not 0 < len(code) <= 50000 or script["ok"] is not False
                or tier not in ("fast_probe", "deep_verify") or not isinstance(script["stderr"], str)):
            raise ValueError
        tests = _tests(code)
        required = []
        for row in script["assertions"]:
            if not row["failed"]:
                continue
            if not all(type(row[k]) is int and row[k] >= 0 for k in ("passed", "failed", "line", "column")):
                raise ValueError
            required.append(dict(test=tests[row["line"], row["column"]], line=row["line"],
                                 minimum=row["passed"] + row["failed"]))
        if not required:
            raise ValueError
        gate = dict(previous_run=doc["run_id"], previous_code_sha256=digest(code), tier=tier,
                    paired=wants_deep(code), required=required)
        return dict(gate=gate, task=doc["task"].strip(), code=code, stderr=script["stderr"][:20000])
    except (KeyError, IndexError, TypeError, ValueError, SyntaxError, RecursionError, AttributeError) as exc:
        raise ValueError("Choose an Inconclusive campaign report with a recorded failed assertion.") from exc


def repair_check(run, gate):
    """Require the actual failing tests to execute again, even if lines move."""
    if gate["paired"] and not wants_deep(run["code"]):
        return "Repair removed the Deep Verify pass."
    if run["tier"] != gate["tier"]:
        return "" if gate["tier"] == "deep_verify" and wants_deep(run["code"]) else "Wrong repair tier."
    tests = _tests(run["code"])
    passed = {}
    for a in run["assertions"]:
        key = tests.get((a["line"], a["column"]))
        passed.setdefault(key, []).append(a["passed"])
    for item in sorted(gate["required"], key=lambda r: -r["minimum"]):
        options = passed.get(item["test"], [])
        if not options or max(options) < item["minimum"]:
            return f"Repair did not rerun the failed assertion from line {item['line']} enough times."
        options.remove(max(options))
    return ""


def checked_run(run, *, paired=False):
    """Reject partial, failed and unobserved checks before promotion or reuse."""
    assertions = run.get("assertions", [])
    if any(a["failed"] for a in assertions):
        return "A Python assertion failed."
    if not run.get("ok") or run.get("timed_out") or run.get("exit") != 0:
        return "Execution timed out." if run.get("timed_out") else "Python execution failed."
    if run.get("stdout_truncated"):
        return "Python output was truncated."
    if paired and not any(a["passed"] for a in assertions):
        return "No live assertion passed for this candidate."
    return ""


def report(task, result):
    scripts = [s for s in result.get("segments", []) if s["type"] == "run"]
    keys = ("run_id", "trace", "versions", "verdict", "reason", "provider", "model",
            "strategy", "text", "checks", "ledger", "failovers", "dual_check", "resumed_from", "events")
    return dict(schema=SCHEMA, task=task, scripts=scripts,
                **{key: result[key] for key in keys if key in result})


def markdown(doc):
    def block(language, value):
        fence = "`" * max([3] + [len(m) + 1 for m in re.findall("`+", value)])
        return f"{fence}{language}\n{value}\n{fence}"

    phases = [e["phase"] for e in doc["trace"] if e["kind"] == "transition"]
    out = ["# Appendix B evidence", f"**{doc['verdict'].capitalize()}** · {doc['reason']}",
           block("text", doc["task"]), " → ".join(phases), f"Run `{doc['run_id']}`"]
    for e in doc["trace"]:
        if e["kind"] == "repair":
            out.append(f"Repair of `{e['previous_run']}`. The original verdict is unchanged.")
    facts = [f for s in doc["scripts"] for f in s.get("findings", [])]
    if facts:
        out += ["## Independently checked records", "Python and SQLite agreed on each predicate and rejected its control."]
        for fact in facts:
            if fact["kind"] == "residue":
                scope = f"{len(fact['residues']):,} classes modulo {fact['modulus']:,}"
            elif fact["kind"] == "counterexample":
                scope = f"Fails at n = {fact['witness']['n']:,}"
            else:
                scope = f"{fact['lower']:,} ≤ n ≤ {fact['upper']:,}"
            out.append(f"- `{fact['claim']}` · {scope}")
    out.append("## Execution history")
    for event in doc["trace"]:
        if event["kind"] == "failover":
            out.append(f"Round {event['round']} · {event['provider']} → {event['to_provider']} "
                       f"({event['reason']})")
    for i, script in enumerate(doc["scripts"], 1):
        tier = script.get("tier", "recorded").replace("_", " ").title()
        out += [f"### Python {i} · {tier} · {script.get('timeout', '?')} s limit",
                f"Exit {script['exit']} · {script['seconds']} s" + (" · Timed out" if script["timed_out"] else ""),
                block("python", script["code"]), block("text", script["stdout"]),
                "Stdout SHA-256  `" + script.get("stdout_sha256", "unavailable") + "`"]
        if script["stderr"]:
            out.append(block("text", script["stderr"]))
        for a in script.get("assertions", []):
            out.append(f"- Line {a['line']} · {a['passed']} passed · {a['failed']} failed")
    out.extend(["## Independent checks", block("text", "\n".join(
        f"{c['verdict']}  {c['claim']}  {c['detail']}" for c in doc.get("checks", [])) or "None"),
        "## Complete record", block("json", json.dumps(doc, ensure_ascii=False, indent=2))])
    return "\n\n".join(out) + "\n"


def formats(task, result):
    doc = report(task, result)
    return dict(json=json.dumps(doc, ensure_ascii=False, indent=2) + "\n", md=markdown(doc))


def export(directory, task, result):
    """Write both portable formats from the same snapshot, outside the sandbox."""
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    for suffix, body in formats(task, result).items():
        target = folder / (result["run_id"] + "." + suffix)
        tmp = target.with_suffix("." + suffix + ".tmp")
        tmp.write_text(body, encoding="utf-8")
        os.replace(tmp, target)


def replay(doc):
    """Run only reviewed, trusted reports. Reapply both budgets and the same probe gate."""
    if doc.get("schema") != SCHEMA:
        raise ValueError("Unknown campaign report.")
    events = doc["trace"]
    if (not events or events[-1]["kind"] != "verdict" or events[-1]["verdict"] != doc["verdict"]
            or events[-1]["reason"] != doc["reason"]):
        raise ValueError("Verdict differs from the recorded conclusion.")
    if doc.get("events"):
        raise ValueError("Structured experiment reports contain callback traces, not replayable chat scripts.")
    if not doc["scripts"] and not doc.get("checks"):
        raise ValueError("No recorded computation to reproduce.")
    previous = None
    repair = next((e for e in events if e["kind"] == "repair"), None)
    for i, script in enumerate(doc["scripts"], 1):
        code, tier = script["code"], script["tier"]
        if tier == "deep_verify":
            if (not previous or previous["tier"] != "fast_probe" or previous["code"] != code
                    or not wants_deep(code) or checked_run(previous, paired=True)):
                raise ValueError("Missing successful probe for Deep Verify.")
            actual = run_code(code, timeout=deep_timeout(script["timeout"]), tier=tier)
        elif tier == "fast_probe" and script["timeout"] == TIMEOUT:
            actual = run_code(code)
        else:
            raise ValueError("Invalid tier or budget.")
        for key in ("stdout_sha256", "stdout", "assertions", "ok", "exit", "timed_out"):
            if actual[key] != script[key]:
                raise ValueError(f"Script {i} changed field {key}")
        if repair:
            error = checked_run(actual, paired=wants_deep(code)) or repair_check(actual, repair)
            if error and (i < len(doc["scripts"]) or doc["verdict"] != "inconclusive"
                          or script.get("verification_error") != error or script.get("findings")):
                raise ValueError("Repair gate failed.")
            if tier == repair["tier"]:
                repair = None
        if script.get("findings"):
            fresh = verify_output(actual["stdout"])
            def stable(finding):
                evidence = finding["verification"]
                return dict(finding, verification={k: v for k, v in evidence.items() if k != "versions"})
            if list(map(stable, fresh)) != list(map(stable, script["findings"])):
                raise ValueError(f"Script {i} changed campaign findings.")
        previous = actual
    if doc.get("checks") and extract_checks(doc["text"]) != doc["checks"]:
        raise ValueError("Independent checks changed.")
    if doc.get("dual_check") and not ab.replay(doc["dual_check"])["reproduced"]:
        raise ValueError("Dual evaluation changed.")
    if doc["verdict"] == "supported":
        dual = dual_arithmetic(doc["text"], doc["checks"])
        if (repair or not dual or dual["verdict"] != "supported" or not answers_task(doc["task"], doc["checks"])
                or any(checked_run(s, paired=wants_deep(s["code"])) for s in doc["scripts"])
                or any(e.get("remaining") == 0 for e in events if e["kind"] == "post_check")):
            raise ValueError("The task does not have complete support.")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Rerun scripts from a trusted campaign report.")
    parser.add_argument("--replay-trusted", required=True, type=Path, metavar="REPORT.json")
    args = parser.parse_args()
    try:
        replay(json.loads(args.replay_trusted.read_text(encoding="utf8")))
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(str(error))
    print("Recorded computations reproduced. This does not certify the model's interpretation.")


if __name__ == "__main__":
    main()
