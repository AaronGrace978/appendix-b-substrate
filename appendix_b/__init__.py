"""Portable checks and reproducible reports for bounded integer claims."""
from __future__ import annotations

import ast
import hashlib
import json
import platform
import sqlite3
import subprocess

from . import lean, predicates


__version__ = "1.2.1"
CHECK = "appendix-b/check/v1"
REPORT = "appendix-b/report/v1"
_FIELDS = {"schema", "claim", "lower", "upper", "negative_control", "expected", "assumptions", "require_lean"}


def make_check(claim: str, lower: int, upper: int, *, negative_control: str,
               expected="supported", assumptions="", require_lean=False) -> dict:
    """Create a JSON-ready check. Both bounds are inclusive."""
    spec = dict(schema=CHECK, claim=claim, lower=lower, upper=upper, negative_control=negative_control,
                expected=expected, assumptions=assumptions, require_lean=require_lean)
    _validate(spec)
    return spec


def _validate(spec):
    if type(spec) is not dict or set(spec) != _FIELDS or spec["schema"] != CHECK:
        raise ValueError("Expected an Appendix B v1 check with the documented fields.")
    lo, hi = spec["lower"], spec["upper"]
    if (type(lo) is not int or type(hi) is not int or not -10**6 <= lo <= hi <= 10**6
            or hi - lo >= 10000):
        raise ValueError("Choose 1–10,000 consecutive integers within ±1,000,000.")
    if spec["expected"] not in ("supported", "refuted") or type(spec["require_lean"]) is not bool:
        raise ValueError("Choose supported or refuted and a boolean Lean requirement.")
    notes = spec["assumptions"]
    if type(notes) is not str or len(notes) > 1000:
        raise ValueError("Assumptions must be text up to 1,000 characters.")
    claim, control = (predicates.parse(spec[k]) for k in ("claim", "negative_control"))
    if ast.dump(claim) == ast.dump(control):
        raise ValueError("Use a distinct, known-false negative control.")
    if spec["require_lean"]:
        if lo < 0:
            raise ValueError("Lean checks require a nonnegative domain.")
        lean.source_for(spec["claim"])
    return claim, control, range(lo, hi + 1)


def _json(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(data):
    return hashlib.sha256(_json(data).encode()).hexdigest()


def _measure(engine, tree, domain):
    values = list(engine(tree, domain))
    if len(values) != len(domain):
        raise ValueError("Engine returned incomplete coverage.")
    bad = [i for i, (_, _, result) in enumerate(values) if not result]
    witness = None
    if bad:
        i = bad[0]
        left, right, _ = values[i]
        # Preserve exact witnesses through Electron's JSON number conversion.
        if abs(left) >= 2**53:
            left = str(left)
        if right is not None and abs(right) >= 2**53:
            right = str(right)
        witness = dict(n=domain[i], value=left) if right is None else dict(n=domain[i], left=left, right=right)
    return dict(cases=len(values), failures=len(bad), counterexample=witness,
                values_sha256=_digest(values), verdict="refuted" if bad else "supported")


def verify(check: dict) -> dict:
    """Recompute both predicates from scratch. Never trust an input verdict."""
    tree, control, domain = _validate(check)
    report = dict(schema=REPORT, check=dict(check), check_id=_digest(check),
                  versions=dict(appendix_b=__version__, python=platform.python_version(),
                                sqlite=sqlite3.sqlite_version),
                  evidence={}, verdict="inconclusive", counterexample=None,
                  matches_expected=False, proof=None)
    evidence = report["evidence"]
    try:
        for name, engine in (("python", predicates.python_cases), ("sqlite", predicates.sqlite_cases)):
            evidence[name] = dict(claim=_measure(engine, tree, domain),
                                  negative_control=_measure(engine, control, domain))
    except (ArithmeticError, ValueError, sqlite3.Error) as exc:
        return dict(report, reason=f"{name} could not complete the check. {exc}")
    if evidence["python"] != evidence["sqlite"]:
        return dict(report, reason="The engines disagree on the claim or negative control.")
    if evidence["python"]["negative_control"]["verdict"] != "refuted":
        return dict(report, reason="The negative control was not refuted in this interval.")
    row = evidence["python"]["claim"]
    if row["verdict"] == "refuted":
        reason = f"Both engines found failures at {row['failures']} of {len(domain)} inputs."
    elif check["require_lean"]:
        try:
            report["proof"] = lean.certify(check["claim"])
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            detail = str(exc) if isinstance(exc, ValueError) else "Check the Lean installation and time limit."
            return dict(report, reason="Required Lean proof unavailable. " + detail)
        reason = "Lean certified the displayed theorem without axioms."
    else:
        reason = f"Both engines agree on all {len(domain)} inputs in the stated interval."
    return dict(report, verdict=row["verdict"], counterexample=row["counterexample"],
                matches_expected=row["verdict"] == check["expected"], reason=reason)


def replay(report: dict) -> dict:
    """Compare a fresh run with a saved report. Version changes are shown separately."""
    if type(report) is not dict or report.get("schema") != REPORT:
        raise ValueError("Expected an Appendix B v1 evidence report.")
    fresh = verify(report.get("check"))
    if set(fresh) != set(report):
        raise ValueError("Malformed report fields.")
    changed = [k for k in fresh if _json(fresh[k]) != _json(report[k])]
    drift = [k for k in changed if k != "versions"]
    return dict(reproduced=not drift and fresh["verdict"] != "inconclusive",
                changed=changed, report=fresh)


def loads(text: str) -> dict:
    """Read a bounded JSON document without silently overwriting duplicate keys."""
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("Duplicate JSON field.")
        return obj
    if not isinstance(text, str) or len(text.encode("utf8")) > 65536:
        raise ValueError("Checks and reports must fit in 64 KiB.")
    try:
        doc = json.loads(text, object_pairs_hook=unique)
    except RecursionError:
        raise ValueError("Invalid JSON nesting.") from None
    if not isinstance(doc, dict):
        raise ValueError("Expected a JSON object.")
    spec = doc.get("check") if doc.get("schema") == REPORT else doc
    _validate(spec)
    return doc
