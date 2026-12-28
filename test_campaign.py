"""End-to-end offline campaign fixtures. Model replies are fixtures, Python executions are real."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

import campaign
from chat_checks import extract_checks
from code_runner import deep_timeout, run_code
from desktop_bridge import Provider, ProviderError, handle
from research import Projects

LEMMA = dict(kind="lemma", claim="n*(n+1)%2 = 0", lower=0, upper=25, negative_control="n != n")
RESIDUE = dict(kind="residue", claim="(n+1)%4 = 0", modulus=840, residues=[3, 7, 11], negative_control="n != n")
COUNTER = dict(kind="counterexample", claim="prime(n*n+n+41)", lower=0, upper=50, negative_control="n != n")
SCRIPT = """assert sum(range(4)) == 6
if DEEP_VERIFY:
    assert all((n*(n+1))%%2 == 0 for n in range(26))
    print("APPENDIX_B " + %r)
    print("APPENDIX_B " + %r)
    print("APPENDIX_B " + %r)
""" % tuple(json.dumps(x) for x in [LEMMA, RESIDUE, COUNTER])


def ollama(text="", code=None):
    message = dict(content=text, thinking="private thought")
    if code:
        message["tool_calls"] = [dict(function=dict(name="run_python", arguments=dict(code=code)))]
    return iter([json.dumps(dict(message=message, done=True, eval_count=10))])


def equation(text="840 * 330 = 277,200"):
    return {"choices": [{"message": {"content": text}}]}


class CampaignTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.db = Projects(self.folder)
        self.pid = self.db.action(dict(op="create", name="Study"))["id"]
        self.req = dict(action="chat", project=self.pid, protocol=True, code=True,
                        provider=dict(name="ollama-cloud", model="test", key="primary-secret"),
                        messages=[dict(role="user", content="Investigate residue classes")])
        env = patch.dict(os.environ, PRIMARY_MODEL="", FALLBACK_MODELS="", ENABLE_LOCAL_FALLBACK="0",
                         DEEP_VERIFY_TIMEOUT="90", LOCAL_MODEL="")
        env.start()
        self.addCleanup(env.stop)

    def ask(self, *answers, **options):
        with patch.object(Provider, "_stream_lines", side_effect=answers) as stream:
            result = handle({**self.req, **options}, self.folder, on_delta=lambda _: None)
        return result, [c.args[1] for c in stream.call_args_list]

    def reports(self, result):
        folder = self.folder / "reports" / self.pid
        return tuple((folder / (result["run_id"] + ext)).read_text(encoding="utf8") for ext in (".json", ".md"))

    def test_real_passes_project_resume_fork_and_replay(self):
        answer, calls = self.ask(ollama("DECOMPOSE\nATTACK", SCRIPT), ollama("CLAIM: open problem solved"))
        self.assertEqual(answer["verdict"], "inconclusive")
        self.assertEqual([e["phase"] for e in answer["trace"] if e["kind"] == "transition"], list(campaign.PHASES))
        self.assertEqual(len([m for m in calls[1]["messages"] if m["role"] == "tool"]), 1)
        raw, md = self.reports(answer)
        doc = json.loads(raw)
        self.assertEqual(doc["verdict"], "inconclusive")
        self.assertEqual([s["tier"] for s in doc["scripts"]], ["fast_probe", "deep_verify"])
        self.assertEqual([s["timeout"] for s in doc["scripts"]], [15, 90])
        self.assertEqual([s["code"] for s in doc["scripts"]], [SCRIPT, SCRIPT])
        for script in doc["scripts"]:
            self.assertIn(script["stdout_sha256"], md)
            self.assertTrue(script["assertions"])
        self.assertIn("DECOMPOSE → ATTACK → VERIFY → CONCLUDE", md)
        self.assertIn(SCRIPT, md)
        for secret in ("private thought", "primary-secret"):
            self.assertNotIn(secret, raw + md)
        campaign.replay(doc)
        tampered = copy.deepcopy(doc)
        tampered["scripts"][1]["stdout_sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "stdout_sha256"):
            campaign.replay(tampered)
        doc["scripts"].pop(0)
        with self.assertRaisesRegex(ValueError, "probe"):
            campaign.replay(doc)
        project = Projects(self.folder).action(dict(op="open", project=self.pid))
        facts = project["campaign"]
        self.assertEqual([x["kind"] for x in facts], ["lemma", "residue", "counterexample"])
        self.assertEqual(facts[-1]["witness"]["n"], 40)
        fork = self.db.action(dict(op="fork", project=self.pid, name="Study II"))
        self.assertEqual(fork["campaign"], facts)
        with patch("desktop_bridge.run_code") as run, patch("campaign.ab.verify") as verify:
            _, calls = self.ask(ollama("Insufficient evidence"), project=fork["id"])
            run.assert_not_called()
            verify.assert_not_called()
        system = calls[0]["messages"][0]["content"]
        self.assertIn('"residues":[3,7,11]', system)
        self.assertIn('"n":40', system)
        self.assertNotIn("open problem solved", system)
        self.db.action(dict(op="delete", project=self.pid))
        self.assertFalse((self.folder / "reports" / self.pid).exists())
        self.assertEqual(Projects(self.folder).action(dict(op="open", project=fork["id"]))["campaign"], facts)

    def test_failures_return_to_model_across_all_rounds_and_modes(self):
        for protocol, adaptive in [(False, False), (True, False), (True, True)]:
            with self.subTest(protocol=protocol, adaptive=adaptive):
                r, calls = self.ask(ollama(code="assert False"),
                                    ollama(code="if DEEP_VERIFY: assert True"),
                                    ollama(code="assert True\nif DEEP_VERIFY: assert False"),
                                    ollama(code=SCRIPT), ollama("Only the bounded checks passed."),
                                    protocol=protocol, adaptive=adaptive, project="")
                self.assertEqual(len(calls), 5)
                self.assertIn("AssertionError", calls[1]["messages"][-1]["content"])
                self.assertIn("No live assertion", calls[2]["messages"][-1]["content"])
                self.assertIn("deep_verify", calls[3]["messages"][-1]["content"])
                self.assertNotIn("tools", calls[4])
                self.assertIn("No Python rounds remain", calls[4]["messages"][0]["content"])
                doc = json.loads(r["reports"]["json"])
                self.assertEqual([s["tier"] for s in doc["scripts"]],
                                 ["fast_probe", "fast_probe", "fast_probe", "deep_verify",
                                  "fast_probe", "deep_verify"])
                self.assertEqual([i for i, s in enumerate(doc["scripts"]) if s.get("findings")], [5])
                self.assertEqual(doc["verdict"], "inconclusive")
                campaign.replay(doc)

    def test_missing_probe_after_good_run_keeps_findings_and_allows_new_method(self):
        result, calls = self.ask(ollama(code=SCRIPT), ollama(code="if DEEP_VERIFY: assert True"),
                                 ollama(code="print(sum(range(4)))"), ollama("Scope open."), adaptive=True)
        self.assertEqual((len(calls), result["runs"]), (4, 4))
        row = next(r for r in result["ledger"] if r["claim"] == "Python run 3")
        self.assertEqual(row["status"], "inconclusive")
        self.assertIn("No live assertion", row["detail"])
        self.assertIn("6", calls[3]["messages"][-1]["content"])
        self.assertEqual(len(self.db.action(dict(op="open", project=self.pid))["campaign"]), 3)

    def test_cancellation_after_failure_never_requests_a_retry(self):
        seen = []
        with patch.object(Provider, "_stream_lines", side_effect=[ollama(code="assert False")]) as model:
            r = handle(dict(self.req, adaptive=True), self.folder, on_delta=lambda _: None,
                       on_tool=seen.append, cancelled=lambda: bool(seen))
        self.assertEqual(model.call_count, 1)
        self.assertTrue(r["cancelled"])

    def test_real_failure_returns_feedback_and_never_banks_candidate(self):
        for code, expected in [
            ("assert False\nif DEEP_VERIFY: print('should not run')", 1),
            ("if False: assert 1\nif DEEP_VERIFY: print('missing probe')", 1),
            ("try: assert False\nexcept AssertionError: pass\nif DEEP_VERIFY: pass", 1),
            ("assert 1 + 1 == 2\nif DEEP_VERIFY: assert False", 2),
            ("print('APPENDIX_B ' + " + repr(json.dumps(dict(LEMMA, upper=1, claim="n = 1"))) + ")", 1),
            ("print('APPENDIX_B {bad json}')", 1),
        ]:
            with self.subTest(code=code):
                r, calls = self.ask(ollama(code=code), ollama("Check failed."))
                self.assertEqual((len(calls), r["runs"], r["verdict"]), (2, expected, "inconclusive"))
                self.assertIn("verification_error", json.loads(self.reports(r)[0])["scripts"][-1])
        self.assertEqual(self.db.action(dict(op="open", project=self.pid))["campaign"], [])

    def test_repair_diagnoses_first_input_and_preserves_original(self):
        broken = """def divisible(q, vals):
    row = vals[:]
    for j in range(len(row)):
        if row[0] % q: return False
        if j+1 < len(row):
            row = [b-a for a,b in zip(row,row[1:])]
    return True
for q in range(1,25):
    for coeff in range(-3,4):
        vals = [coeff*(t*t-t) for t in range(3)]
        assert divisible(q, vals) == all(coeff*(t*t-t)%q==0 for t in range(80))
if DEEP_VERIFY:
    assert not divisible(3, [0,0,-4])
    print("full check")
"""
        original, calls = self.ask(ollama(code=broken), ollama("Investigate the failing input."))
        self.assertEqual((len(calls), original["runs"], original["verdict"]), (2, 1, "inconclusive"))
        raw, md = self.reports(original)
        report = json.loads(raw)
        run = report["scripts"][0]
        self.assertEqual(run["assertions"][0]["passed"], 15)
        for arg in ("q=3", "coeff=-2", "vals=[0, 0, -4]"):
            self.assertIn(arg, run["stderr"])
        # An older report has just the traceback. Import must never run its code.
        run["stderr"] = "AssertionError"
        with patch("desktop_bridge.run_code") as execute:
            doc = handle(dict(action="load_check",input=json.dumps(report)), self.folder)
            execute.assert_not_called()
        fixed = broken.replace("j+1 < len(row)", "len(row) > 1")
        with patch.object(Provider, "_stream_lines") as model:
            local = handle(dict(action="recheck", python=fixed, repair=doc, project=self.pid), self.folder)
            model.assert_not_called()
        self.assertNotEqual(local["run_id"], original["run_id"])
        self.assertEqual((local["verdict"], local["runs"]), ("inconclusive", 2))
        self.assertEqual(local["segments"][0]["assertions"][0]["passed"], 168)
        self.assertEqual(local["segments"][1]["stdout"], "full check\n")
        self.assertNotIn("verification_error", local["segments"][1])
        self.assertIn("Local checks passed", local["reason"])
        saved, human = self.reports(local)
        self.assertIn(original["run_id"], human)
        campaign.replay(json.loads(saved))
        self.assertEqual(self.reports(original), (raw, md))
        self.assertEqual(len(self.db.action(dict(op="open", project=self.pid))["items"]), 2)
        retry, calls = self.ask(ollama(code=fixed), ollama("Scope remains open."), repair=doc, project="")
        self.assertIn("Failed attempt", calls[0]["messages"][-1]["content"])
        self.assertEqual(retry["runs"], 2)
        self.assertEqual(retry["verdict"], "inconclusive")
        self.assertEqual(len(calls), 2)
        self.assertTrue(all("verification_error" not in s for s in retry["segments"]))
        self.assertTrue(any(e["kind"] == "repair_check" for e in retry["trace"]))
        campaign.replay(json.loads(retry["reports"]["json"]))
        for bad in ("assert True\nif DEEP_VERIFY: pass",
                    fixed.replace("range(1,25)", "range(1,2)"), fixed.split("if DEEP_VERIFY")[0]):
            result, calls = self.ask(ollama(code=bad), repair=doc, project="")
            self.assertEqual((len(calls), result["runs"], result["verdict"]), (1, 1, "inconclusive"))
            self.assertIn("Repair", result["reason"])
            campaign.replay(json.loads(result["reports"]["json"]))

    def test_deep_repair_cannot_skip_failed_test_or_inherit_a_pass(self):
        previous, _ = self.ask(ollama(code="assert True\nif DEEP_VERIFY:\n    x=1\n    assert x == 2"), ollama("Check failed."))
        doc = json.loads(self.reports(previous)[0])
        with self.assertRaises(ValueError):
            self.ask(repair=doc, resume=True)
        with self.assertRaises(ValueError):
            self.ask(repair=doc, code=False)
        with self.assertRaises(ValueError):
            self.ask(repair={**doc, "verdict":"supported"})
        new, calls = self.ask(ollama(code="assert True\nif DEEP_VERIFY: assert True"), repair=doc)
        self.assertEqual((len(calls), new["runs"], new["verdict"]), (1, 2, "inconclusive"))
        self.assertIn("Repair", new["reason"])
        self.assertFalse(self.db.action(dict(op="open",project=self.pid))["campaign"])
        new, calls = self.ask(ollama("No tests."), repair=doc)
        self.assertIn("not been retested", new["reason"])

    def test_diagnostics_do_not_reexecute_tests_or_dump_arbitrary_locals(self):
        script = """secret_key=42
other=12345
name='private'
count=0
def once():
    global count
    count+=1
    return False
try: assert once() or secret_key == 0 or not name
except AssertionError: print(count)
"""
        result = run_code(script)
        self.assertFalse(result["ok"])
        self.assertEqual(result["stdout"], "1\n")
        for value in ("42", "private", "12345"):
            self.assertNotIn(value, result["stderr"])

    def test_periodicity_scope_controls_and_disagreement(self):
        for bad in [dict(RESIDUE, claim="n < 840"), dict(RESIDUE, claim="n%13=3"),
                    dict(RESIDUE, residues=[3, 8]), dict(RESIDUE, modulus=True),
                    dict(RESIDUE, negative_control="n = n"), dict(LEMMA, verdict="supported"),
                    dict(COUNTER, upper=6), dict(LEMMA, kind="counterexample")]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                campaign.verify_candidate(bad)
        with patch("campaign.ab.predicates.sqlite_cases", return_value=[]), self.assertRaises(ValueError):
            campaign.verify_candidate(RESIDUE)

    def test_sdk_project_counterexample_enters_campaign(self):
        import appendix_b as ab
        spec = ab.make_check(COUNTER["claim"], 0, 50, negative_control="n != n")
        handle(dict(action="check", engine="property", input=json.dumps(spec), project=self.pid), self.folder)
        _, calls = self.ask(ollama("No conclusion."))
        self.assertIn('"witness":{"n":40,"value":1681}', calls[0]["messages"][0]["content"])

    def test_router_retains_history_and_budget_across_two_switches(self):
        for exc in (TimeoutError(), urllib.error.URLError(TimeoutError()), ProviderError("openrouter", 503)):
            with self.subTest(exc=exc), patch.dict(os.environ, FALLBACK_MODELS="openrouter:a,ollama-local:qwen:8b",
                                                 ENABLE_LOCAL_FALLBACK="true"), \
                    patch.object(Provider, "request", return_value=dict(model_info={"family":"qwen"})):
                r, bodies = self.ask(ollama("DECOMPOSE\nATTACK\nVERIFY", "print(168 * 8)"),
                                     ProviderError("ollama-cloud", 429, "sensitive"), exc,
                                     ollama("168 * 8 = 1,344"), output_budget=100)
                self.assertEqual(r["provider"], "ollama-local")
                self.assertEqual(r["calls"], 4)
                self.assertEqual(r["runs"], 1)
                self.assertEqual([f["to_provider"] for f in r["failovers"]], ["openrouter", "ollama-local"])
                self.assertEqual(bodies[-1]["options"]["num_predict"], 90)
                self.assertEqual(bodies[-1]["messages"], bodies[-2]["messages"])
                history = json.dumps(bodies[-1]["messages"])
                for piece in ("DECOMPOSE", "ATTACK", "VERIFY", "print(168 * 8)", "1344"):
                    self.assertIn(piece, history)
                raw, md = self.reports(r)
                self.assertEqual(sum(e["kind"] == "failover" for e in json.loads(raw)["trace"]), 2)
                for secret in ("private thought", "primary-secret", "sensitive"):
                    self.assertNotIn(secret, history + raw + md)

    def test_timeout_via_http_open_and_cloud_key_isolation(self):
        req = dict(self.req, provider=None, code=False,
                   messages=[dict(role="user", content="Verify 840 * 330 = 277,200")])
        keys = []
        def fake(request, timeout):
            keys.append(request.get_header("Authorization"))
            if len(keys) == 1:
                raise urllib.error.URLError(TimeoutError())
            return io.BytesIO(b'data: {"choices":[{"delta":{"content":"840 * 330 = 277,200"}}]}\n')
        with patch.dict(os.environ, PRIMARY_MODEL="openai:a", FALLBACK_MODELS="openrouter:b",
                        OPENAI_API_KEY="keyA", OPENROUTER_API_KEY="keyB"), patch("urllib.request.urlopen", fake):
            r = handle(req, self.folder, on_delta=lambda _: None)
        self.assertEqual(keys, ["Bearer keyA","Bearer keyB"])
        self.assertEqual((r["verdict"], r["fallback"]["reason"]), ("supported", "timeout"))
        self.assertEqual(r["dual_check"]["verdict"], "supported")
        self.assertNotIn("keyA", self.reports(r)[0])

    def test_non_streaming_opt_in_and_exhaustion(self):
        req = dict(self.req, code=False, fallback_models="ollama-local:qwen:8b,openrouter:a")
        with patch("desktop_bridge.local_fallback") as local, patch.object(Provider, "request",
                side_effect=[ProviderError("ollama-cloud", 503), equation()]):
            r = handle(req, self.folder)
            local.assert_not_called()
            self.assertEqual(r["model"], "a")
        with patch("desktop_bridge.local_fallback") as local, patch.object(Provider, "request",
                side_effect=[TimeoutError(), TimeoutError()]):
            r = handle(req, self.folder)
            local.assert_not_called()
            self.assertTrue(r["inconclusive"] and r["incomplete"])
            self.assertEqual(json.loads(self.reports(r)[0])["verdict"], "inconclusive")

    def test_research_proposer_retries_same_context_and_comparisons_stay_pinned(self):
        req = dict(action="run", provider=self.req["provider"], project=self.pid, mode="research",
                   task="Investigate divisibility", budget=1, fallback_models="openrouter:second")
        calls = []

        def propose(p, ctx):
            calls.append((p.model, ctx))
            phase = ctx["phase"]
            if phase == "attack" and p.model == "test":
                raise TimeoutError()
            return dict(phase=phase, **{"decompose": dict(subproblems=["finite", "general"]),
                                       "hypothesize": dict(claim="Divisibility"),
                                       "attack": dict(attacks=["zero", "negative"])}[phase])

        with patch.object(Provider, "propose", propose):
            value = handle(req, self.folder)
            self.assertEqual(calls[-2][1], calls[-1][1])
            self.assertEqual((value["model"], value["verdict"]), ("second", "inconclusive"))
            self.assertEqual(json.loads(self.reports(value)[0])["failovers"][0]["reason"], "timeout")
            fixed = handle(dict(req, fresh=True), self.folder)
            self.assertEqual((fixed["model"], fixed["failovers"]), ("test", []))

    def test_unsaved_run_both_formats_no_disk_and_no_private_fields(self):
        r, _ = self.ask(ollama("840 * 330 = 277,200"), project=None, code=False,
                        messages=[dict(role="user", content="Check 840 * 330 = 277,200")])
        doc = json.loads(r["reports"]["json"])
        self.assertEqual(doc["verdict"], "supported")
        campaign.replay(doc)
        self.assertNotIn("private thought", r["reports"]["md"])
        self.assertFalse((self.folder / "reports").exists())
        doc["verdict"] = "inconclusive"
        with self.assertRaisesRegex(ValueError, "Verdict"):
            campaign.replay(doc)

    def test_paired_fence_preserves_the_gate_on_timeout(self):
        response = "ATTACK\n```python run\n" + SCRIPT + "```"
        partial = dict(code=SCRIPT, stdout="partial", stderr="", ok=False, exit=None, timed_out=True, seconds=15)
        with patch("desktop_bridge.run_code", return_value=partial) as execute:
            result, calls = self.ask(ollama(response), ollama("Incomplete."), native_tools=False)
        self.assertEqual(execute.call_count, 1)
        self.assertEqual(len(calls), 2)
        self.assertIn("partial", calls[1]["messages"][-1]["content"])
        self.assertEqual(result["verdict"], "inconclusive")
        self.assertTrue(result["incomplete"])

    def test_independent_fenced_scripts_return_both_results_after_failure(self):
        text = "```python run\nassert False\n```\n```python run\nprint(42)\n```"
        result, calls = self.ask(ollama(text), ollama("Partial results."), native_tools=False)
        self.assertEqual((result["verdict"], result["runs"], len(calls)), ("inconclusive", 2, 2))
        feedback = calls[1]["messages"][-1]["content"]
        self.assertIn("AssertionError", feedback)
        self.assertIn("42", feedback)

    def test_interrupted_project_keeps_records_and_history(self):
        with self.assertRaises(ProviderError):
            self.ask(ollama("DECOMPOSE\nATTACK", SCRIPT), ProviderError("ollama-cloud", 429))
        with patch("desktop_bridge.run_code") as execute:
            r, bodies = self.ask(ollama("Unresolved."), resume=True)
        execute.assert_not_called()
        self.assertIn("DECOMPOSE", str(bodies[0]["messages"][1:]))
        self.assertIn("counterexample", bodies[0]["messages"][0]["content"])
        self.assertIn("resumed_from", r)
        self.assertEqual(len(json.loads(self.reports(r)[0])["scripts"]), 2)

    def test_abstain_even_if_arithmetic_or_exit_status_is_good(self):
        for answer in ("CLAIM: universal solution\n168 * 8 = 1,344", "Unknown.", "168*8 = 1,345", "168*8 = 1,344"):
            r, _ = self.ask(ollama(answer))
            self.assertTrue(r["inconclusive"])
        r, _ = self.ask(ollama(code="print(840 * 330)"), ollama("840 * 330 = 277,200"), rounds=1)
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertIn("exhausted", r["reason"])

    def test_limits_and_full_hash(self):
        for n in (59, 121, 15, "60.0", True, 89.2):
            with self.assertRaises(ValueError):
                deep_timeout(n)
        for n in (60, "90", 120):
            self.assertEqual(deep_timeout(n), int(n))
        output = b"x" * 250000
        r = run_code("print('x' * 250000, end='')")
        self.assertTrue(r["stdout_truncated"])
        self.assertEqual(r["stdout_sha256"], hashlib.sha256(output).hexdigest())
        self.assertNotIn("x" * 21000, r["stdout"])

    def test_grouping(self):
        for eq in ("168 × 8 = 1,344", "840 × 330 = 277,200", "277,200 ÷ 840 = 330"):
            checks = extract_checks(eq)
            self.assertEqual([c["verdict"] for c in checks], ["supported"])
            self.assertEqual(checks[0]["claim"], eq)
        self.assertEqual(extract_checks("840 × 330 = 277,20"), [])
