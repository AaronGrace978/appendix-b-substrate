import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from behavioral import Dynamics, Strategy
from benchmark_chat import evaluate, tasks
from desktop_bridge import Provider, ProviderError, chat, handle
from engines import check
from research import Projects, instruction, ledger

FAKE = "VERIFY\n[ran code]\n```python\nprint(42)\n```"


def reply(text="", run=None, tokens=25):
    msg = dict(content=text, thinking="internal-only")
    if run:
        msg["tool_calls"] = [dict(function=dict(name="run_python", arguments={"code": run}))]
    return iter([json.dumps(dict(message=msg, done=True, eval_count=tokens))])


class ResearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Projects(self.root)
        self.req = dict(action="chat", provider=dict(name="ollama-cloud", key="never-save-this-key", model="fixture"),
                        messages=[dict(role="user", content="What is 6 * 7?")], protocol=True, code=True)
        self.pid = self.store.action(dict(op="create", name="Test"))["id"]

    def ask(self, *responses, **changes):
        with patch.object(Provider, "_stream_lines", side_effect=responses) as stream:
            r = handle({**self.req, **changes}, self.root, on_delta=lambda _: None)
            return r, [call.args[1] for call in stream.call_args_list]

    def test_repair_one_attempt_and_genuine_python(self):
        r, calls = self.ask(reply(FAKE), reply(run="print(42)"), reply("6 * 7 = 42."))
        self.assertTrue(r["recovered"])
        self.assertEqual((r["runs"], r["usage"]["eval_count"], len(calls)), (1, 75, 3))
        self.assertNotIn("[ran code]", json.dumps(r))
        self.assertIn("independently verified", [row["status"] for row in r["ledger"]])
        self.assertEqual(r["segments"][1]["stdout"].strip(), "42")
        _, calls = self.ask(reply("Done."), messages=self.req["messages"]+r["turns"]+self.req["messages"])
        self.assertIn("tool", [m["role"] for m in calls[0]["messages"]])
        self.assertNotIn("[ran code]", json.dumps(calls))

    def test_repeated_imitation_fails_closed(self):
        r, calls = self.ask(reply(FAKE), reply(FAKE))
        self.assertEqual(len(calls), 2)
        self.assertIn("UNEXECUTED", str(r["segments"]))
        self.assertTrue(r["inconclusive"])
        self.assertEqual(r["runs"], 0)

    def test_code_off_and_ordinary_example_never_execute(self):
        with patch("desktop_bridge.run_code") as execute:
            self.ask(reply("example", run="print(123)"), code=False)
            self.ask(reply("Here is an example\n```python\nprint(42)\n```"))
            execute.assert_not_called()

    def test_check_failed_and_revised_in_adaptive_only(self):
        r, calls = self.ask(reply("91 is prime."), reply("91 is not prime."), adaptive=True)
        self.assertEqual(len(calls), 2)
        self.assertTrue(r["revised"])
        self.assertTrue(r["inconclusive"])
        r2, next_calls = self.ask(reply("6 * 7 = 42"), adaptive=True)
        self.assertNotEqual(r["strategy"], r2["strategy"])
        self.assertIn("Research strategy", next_calls[0]["messages"][0]["content"])
        _, fixed_calls = self.ask(reply("91 is prime."), adaptive=False)
        self.assertEqual(len(fixed_calls), 1)
        self.assertNotIn("Research strategy", fixed_calls[0]["messages"][0]["content"])

    def test_adaptive_checkpoint_reuse(self):
        first = reply(run='import json; print("CHECKPOINT",json.dumps(dict(best=42)))')
        next_run = "# load checkpoint\nprint(state['best'] + 1)"
        r, calls = self.ask(first, *[reply(run=next_run) for _ in range(4)],
                            reply("Finished."), adaptive=True)
        self.assertEqual(r["runs"], 5)
        self.assertEqual(r["segments"][-2]["stdout"].strip(), "43")
        self.assertIn("Python rounds remaining: 7", calls[1]["messages"][0]["content"])
        _, calls = self.ask(reply(run="print('CHECKPOINT {}')"), reply("Done."), adaptive=True, rounds=1)
        self.assertNotIn("tools", calls[-1])

    def test_grouped_result_after_last_python_round(self):
        runs = [reply(run="print(168 * 8)") for _ in range(4)]
        answer = "Thus 168×8 = 1,344, including eight automorphisms with trivial underlying permutation."
        r, calls = self.ask(*runs, reply(answer), adaptive=True)
        self.assertEqual((r["runs"], len(calls)), (4, 5))
        self.assertFalse(r["revised"])
        self.assertNotIn("UNEXECUTED", str(r["segments"]))
        self.assertEqual([c["verdict"] for c in r["checks"]], ["supported"])
        self.assertNotIn("tools", calls[-1])
        self.assertIn("No Python rounds remain", calls[-1]["messages"][0]["content"])

    def test_timeout_keeps_partial_progress_and_allows_explicit_resume(self):
        partial = dict(code="print(88)", stdout="88\n", stderr="", ok=False, exit=None,
                       timed_out=True, seconds=15)
        with patch("desktop_bridge.run_code", return_value=partial) as run:
            r, calls = self.ask(reply(run="print(88)"), reply(run="print(88)"),
                                reply("The table is incomplete."), project=self.pid, rounds=2, adaptive=True)
        self.assertEqual(run.call_count, 2)
        self.assertIn("Python rounds remaining: 1", calls[1]["messages"][0]["content"])
        self.assertIn("cheaper method", calls[1]["messages"][0]["content"])
        self.assertNotIn("tools", calls[2])
        self.assertIn("partial output only", str(calls[2]))
        self.assertTrue(r["inconclusive"] and r["incomplete"])
        self.assertEqual(self.store.action(dict(op="open", project=self.pid))["items"][0]["status"], "paused")
        with patch("desktop_bridge.run_code") as rerun:
            _, calls = self.ask(reply("Insufficient evidence."), project=self.pid, resume=True)
            rerun.assert_not_called()
        self.assertIn("88", str(calls[0]))
        self.assertIn("tools", calls[0])

    def test_fenced_final_turn_and_legacy_resume(self):
        block = "```python run\nprint(42)\n```"
        r, calls = self.ask(reply(block), reply(block), native_tools=False, rounds=1)
        self.assertEqual(r["runs"], 1)
        self.assertIn("No Python rounds remain", calls[-1]["messages"][0]["content"])
        self.assertNotIn("To run code", calls[-1]["messages"][0]["content"])
        self.assertTrue(r["incomplete"] and r["inconclusive"])
        self.store.save(self.pid, self.req["messages"][0]["content"], r, "complete")
        record = self.store.action(dict(op="open", project=self.pid))["items"][0]
        self.assertEqual(record["status"], "paused")
        with patch("desktop_bridge.run_code") as run:
            _, calls = self.ask(reply("6 * 7 = 42"), project=self.pid, resume=True)
            run.assert_not_called()
        self.assertIn("42", str(calls[0]))

    def test_tool_only_reply_preserves_history_at_cap(self):
        r, calls = self.ask(reply(run="print(42)"), reply(run="print(99)"), rounds=1)
        self.assertTrue(r["incomplete"] and r["inconclusive"])
        self.assertNotIn("tools", calls[-1])
        self.assertEqual(r["runs"], 1)
        self.assertEqual(r["turns"][0]["executions"][0]["stdout"].strip(), "42")
        self.assertIn("No final answer", r["text"])

    def test_policy(self):
        self.assertEqual(instruction(Dynamics(strain=.6), [])[0], Strategy.REDUCE)
        self.assertEqual(instruction(Dynamics(surprise=.6), [])[0], Strategy.COUNTEREXAMPLE)
        self.assertEqual(instruction(Dynamics(stagnation=.6), [])[0], Strategy.RECONSTRUCT)
        self.assertIn("second method", instruction(Dynamics(skepticism=1), [])[1])

    def test_checkpoint_recovers_after_429_without_rerun(self):
        with self.assertRaises(ProviderError):
            self.ask(reply(run="print(42)"), ProviderError("ollama-cloud", 429), project=self.pid)
        items = self.store.action(dict(op="open", project=self.pid))["items"]
        self.assertEqual(items[0]["status"], "paused")
        with patch("desktop_bridge.run_code") as execute:
            r, calls = self.ask(reply("6 * 7 = 42."), project=self.pid, resume=True)
            execute.assert_not_called()
        self.assertEqual(r["runs"], 1)
        self.assertIn("42", calls[0]["messages"][-1]["content"])
        fork = self.store.action(dict(op="fork", project=self.pid, name="Copy"))
        self.store.action(dict(op="delete", project=self.pid))
        self.assertEqual(fork["items"][0]["status"], "complete")
        for fmt in ("md","json"):
            report = self.store.action(dict(op="export", format=fmt, project=fork["id"]))
            self.assertNotIn("never-save-this-key", report)
            self.assertNotIn("internal-only", report)
            self.assertIn("print(42)", report)
            self.assertIn("independently verified", report)

    def test_unknown_and_conflicting_claims(self):
        rows = ledger("task", "CLAIM: untested.", [], [], False)
        self.assertEqual([r["status"] for r in rows], ["proposed", "inconclusive"])
        rows = ledger("task", "A", [], [dict(claim="A", verdict=v, detail="x", kind="test")
                                         for v in ("supported","refuted")], False)
        self.assertTrue(all(r["status"]=="inconclusive" for r in rows))

    def test_formal_label_requires_lean_and_restricted_input(self):
        with self.assertRaises(ValueError):
            check("lean", "example : False := by sorry")
        from subprocess import CompletedProcess
        with patch("appendix_b.lean.shutil.which", return_value="lean"), patch(
                "appendix_b.lean.subprocess.run", side_effect=[
                    CompletedProcess([], 0, "Lean (version 4.19.0)"), CompletedProcess([], 0, "sorryAx")]):
            with self.assertRaises(ValueError):
                check("lean", "1+1=2")
        self.assertIn("refuted", str(check("python","91 is prime.")))

    def test_budget_and_matched_scorer(self):
        _, calls = self.ask(reply(run="print(42)", tokens=32), reply("42"), output_budget=128)
        self.assertEqual([call["options"]["num_predict"] for call in calls], [128,96])
        answers = dict(tasks(42))
        def fake(req, folder, on_delta):
            q = req["messages"][0]["content"].split("\n")[0]
            return dict(text="ANSWER: "+str(answers[q]), calls=1, usage={"eval_count":15},
                        round_usage=[{"eval_count":15}], seconds=.5, runs=0)
        report = evaluate(self.req["provider"], callback=fake)
        self.assertEqual(len(report["records"]),16)
        self.assertEqual([a["verified"] for a in report["summary"].values()], [4]*4)
        self.assertNotIn("never-save-this-key", json.dumps(report))

    def test_windows_pipe_preserves_math_and_repairs_invalid_json(self):
        import os
        import subprocess
        import sys
        name = "₁ → 𝔽₃ 🧪"
        for mode in ([], ["--serve"]):
            req = dict(id=3, action="project", op="create", name=name + "X")
            payload = json.dumps(req, ensure_ascii=False).replace("X", r"\udc81")
            with subprocess.Popen([sys.executable, str(Path(__file__).with_name("desktop_bridge.py")),
                                   str(self.root), *mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  env={**os.environ, "PYTHONIOENCODING":"cp1252:surrogateescape"}) as proc:
                proc.stdin.write((payload+"\n").encode())
                proc.stdin.flush()
                if mode:
                    self.assertTrue(json.loads(proc.stdout.readline())["ready"])
                result = json.loads(proc.stdout.readline())
            self.assertEqual(result["value"]["name"], name+"\ufffd")

    def test_bad_provider_character_does_not_lose_completed_runs(self):
        r, _ = self.ask(reply(run="print(42)"), reply("₁\udc81 6 * 7 = 42."), project=self.pid)
        self.assertEqual(r["runs"], 1)
        self.assertIn("₁\ufffd", r["text"])
        report = self.store.action(dict(op="export", project=self.pid, format="md"))
        self.assertIn("print(42)", report)
        report.encode("utf-8")
