import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import appendix_b as ab
from appendix_b import lean, predicates
from desktop_bridge import handle
from engines import check
from research import Projects

HERE = Path(__file__).parent
EULER = ab.loads((HERE / "examples/euler.json").read_text(encoding="utf8"))


def parity():
    return ab.make_check("(n * (n + 1)) % 2 = 0", -50, 50,
                         negative_control="(n * (n + 1)) % 2 = 1")


class VerificationTests(unittest.TestCase):
    def test_example_and_boundaries(self):
        report = ab.verify(EULER)
        self.assertEqual(report["verdict"], "refuted")
        self.assertTrue(report["matches_expected"])
        self.assertEqual(report["counterexample"], {"n": 40, "value": 1681})
        self.assertEqual(report["evidence"]["python"], report["evidence"]["sqlite"])
        for evidence in report["evidence"].values():
            self.assertEqual(evidence["claim"]["cases"], 101)
            self.assertEqual(evidence["claim"]["failures"], 14)
            self.assertEqual(evidence["negative_control"]["counterexample"], {"n": 0, "value": 40})
        short = ab.verify(dict(EULER, upper=39))
        self.assertEqual(short["verdict"], "supported")
        self.assertFalse(short["matches_expected"])
        self.assertNotEqual(short["check_id"], report["check_id"])
        single = ab.verify(dict(EULER, lower=40, upper=40))
        self.assertEqual(single["counterexample"], report["counterexample"])

    def test_signed_math_powers_and_prime_limits(self):
        self.assertTrue(ab.verify(parity())["matches_expected"])
        for claim in ["n % 3 >= 0", "n^2 == n*n", "n**0 = 1", "-n ≤ 1 - n", "n + 1 ≠ n",
                      "n - -3 > n", "n < n+1", "n^3 = n × n × n"]:
            with self.subTest(claim=claim):
                r = ab.verify(dict(parity(), claim=claim))
                self.assertEqual(r["verdict"], "supported", r)
        result = ab.verify(dict(parity(), claim="n != -50"))
        self.assertEqual(result["counterexample"], dict(n=-50, left=-50, right=-50))
        r = ab.verify(dict(parity(), claim="999999999999999999 = n"))
        self.assertEqual(r["counterexample"]["left"], "999999999999999999")
        primes = ab.verify(dict(EULER, claim="prime(n)", lower=-5, upper=997, negative_control="prime(1)"))
        self.assertEqual(primes["evidence"]["sqlite"]["claim"]["failures"], 1003-168)
        self.assertEqual(ab.verify(dict(EULER, claim="prime(2)", negative_control="prime(0)"))["verdict"], "supported")
        self.assertEqual(ab.verify(dict(parity(), lower=1, upper=10000))["verdict"], "supported")

    def test_fail_closed(self):
        for spec in [dict(parity(), negative_control="n==n"), dict(EULER, claim="prime(1000001)"),
                     dict(parity(), claim="n ** 32 > 0"), dict(parity(), claim="999999999999999999 + 1 > 0")]:
            with self.subTest(spec=spec):
                r = ab.verify(spec)
                self.assertEqual(r["verdict"], "inconclusive")
                self.assertFalse(r["matches_expected"])
                self.assertIsNone(r["counterexample"])
                self.assertFalse(ab.replay(r)["reproduced"])
        with patch.object(predicates, "sqlite_cases", return_value=[]):
            self.assertEqual(ab.verify(EULER)["verdict"], "inconclusive")
        real = predicates.sqlite_cases
        def different_numbers(tree, domain):
            for x, y, outcome in real(tree, domain):
                yield x+1, y, outcome
        with patch.object(predicates, "sqlite_cases", different_numbers):
            r = ab.verify(EULER)
            self.assertIn("disagree", r["reason"])
            self.assertEqual(r["verdict"], "inconclusive")

    def test_data_only(self):
        for source in ("n = n; drop table t", "n**n == 0", "prime(n, n)", "prime(x)", "n % n = 0",
                       "n\n= n", "n==0==n", "n%0==0", "n + 1", "n<1.2", "n**33>0", "n**2**3==0",
                       "n // 2 > 0", "1e6=n", "n==__import__('os')", "n"*300, "n < n or n==n",
                       "n"*240, "n()" , "n" + "+1"*36 + "=0"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                ab.verify(dict(EULER, claim=source))
        for edits in [dict(lower=True), dict(lower=40,upper=39), dict(lower=-1000001), dict(upper=10000),
                      dict(assumptions="b"*1001), dict(negative_control=" prime(n*n+n+41) "),
                      dict(schema="future"), dict(engine="eval"), dict(expected="pass"), dict(require_lean=1)]:
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                ab.verify(dict(EULER, **edits))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            ab.loads('{"claim":"one","claim":"two"}')
        with self.assertRaises(ValueError):
            ab.loads(" "*65537)

    def test_replay_does_not_trust_saved_values(self):
        report = ab.verify(EULER)
        self.assertEqual(report, ab.verify(EULER))
        self.assertTrue(ab.replay(ab.loads(json.dumps(report)))["reproduced"])
        for key, value in [("verdict", "supported"), ("counterexample", None), ("evidence", {}),
                           ("check", dict(EULER, lower=1)), ("check_id", "bad"), ("matches_expected", 1)]:
            with self.subTest(key=key):
                changed = dict(report, **{key:value})
                result = ab.replay(changed)
                self.assertFalse(result["reproduced"])
                self.assertEqual(result["report"]["verdict"], "refuted")
        other_version = copy.deepcopy(report)
        other_version["versions"]["python"] = "other"
        self.assertEqual(ab.replay(other_version)["changed"], ["versions"])

    def test_project_save_replay_export(self):
        with tempfile.TemporaryDirectory() as d:
            store = Projects(d)
            pid = store.action(dict(op="create", name="Euler"))["id"]
            doc = handle(dict(action="load_check",input=json.dumps(EULER)),d)
            req = dict(action="check", project=pid, engine="property")
            run = handle(dict(req,input=json.dumps(doc)), d)
            self.assertEqual(run["ledger"][0]["status"], "refuted")
            self.assertIn("1681", run["text"])
            again = handle(dict(req,input=json.dumps(run["report"])), d)
            self.assertTrue(again["comparison"]["reproduced"])
            self.assertEqual(len(store.action(dict(op="open", project=pid))["items"]), 2)
            for fmt in ("json", "md"):
                exported = store.action(dict(op="export",project=pid,format=fmt))
                self.assertIn(run["report"]["check_id"], exported)
                self.assertIn("negative_control", exported)

    def test_unavailable_or_untrusted_lean(self):
        spec = dict(parity(), claim="n+1 > n", lower=0, require_lean=True)
        with patch.dict(os.environ, APPENDIX_B_LEAN=""), patch("appendix_b.lean.shutil.which",return_value=None):
            self.assertEqual(ab.verify(spec)["verdict"], "inconclusive")
            self.assertEqual(ab.verify(dict(spec, claim="n+1 < n"))["verdict"], "refuted")
        with patch.dict(os.environ, APPENDIX_B_LEAN="lean"), patch("appendix_b.lean.subprocess.run",
              side_effect=[subprocess.CompletedProcess([],0,"Lean (version 4.19.0)"),
                           subprocess.CompletedProcess([],0,"'other' does not depend on any axioms")]):
            self.assertEqual(ab.verify(spec)["verdict"], "inconclusive")
        for raw in ["n-1>=0", "prime(5)", "1=1\n#eval 42", "n=n := by sorry"]:
            with self.assertRaises(ValueError):
                lean.source_for(raw)
        with self.assertRaises(ValueError):
            ab.verify(dict(spec,lower=-1))

    @unittest.skipUnless(os.getenv("APPENDIX_B_LEAN") or shutil.which("lean"), "Lean 4 is optional")
    def test_real_lean(self):
        for claim in ("6*7=42", "2^10 > 1000", "11%4!=1", "n+1 > n", "n+n=2*n", "n*(n+1)=n^2+n"):
            with self.subTest(claim=claim):
                self.assertEqual(check("lean",claim)["ledger"][0]["status"], "formally proven")
        r = ab.verify(dict(parity(), lower=0, claim="n+n=2*n",require_lean=True))
        self.assertEqual(r["verdict"], "supported")
        self.assertIn("∀ n : Nat", r["proof"]["source"])
        # True on the specified interval, false for all naturals.
        self.assertEqual(ab.verify(dict(parity(), lower=0, claim="n < 51",require_lean=True))["verdict"],
                         "inconclusive")
        with self.assertRaises(ValueError):
            check("lean","1=2")

    def test_cli_files_and_status(self):
        def cli(*args):
            return subprocess.run([sys.executable, "-m", "appendix_b", *args], cwd=HERE,
                                  capture_output=True, text=True, timeout=20)
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "spec.json"
            dst = Path(d) / "out.json"
            src.write_text(cli("example").stdout)
            self.assertEqual(json.loads(src.read_text()), EULER)
            self.assertEqual(cli("verify", src, "-o", dst).returncode, 0)
            self.assertTrue(json.loads(cli("replay", dst).stdout)["reproduced"])
            self.assertEqual(cli("verify", src, "-o", src).returncode, 2)
            dst.write_text(json.dumps(dict(json.loads(dst.read_text()),verdict="supported")))
            self.assertEqual(cli("replay", dst).returncode, 1)
            src.write_text(json.dumps(dict(EULER, expected="supported")))
            self.assertEqual(cli("verify", src).returncode, 1)
            src.write_text(json.dumps(dict(EULER, negative_control="n==n")))
            self.assertEqual(cli("verify", src).returncode, 2)
            src.write_text("bad")
            self.assertEqual(cli("replay", src).returncode, 2)

    def test_desktop_and_sdk_versions_match(self):
        pkg = json.loads((HERE / "desktop/package.json").read_text(encoding="utf8"))
        self.assertEqual(pkg["version"], ab.__version__)
        self.assertIn("v" + pkg["version"], (HERE / "desktop/index.html").read_text(encoding="utf8"))
