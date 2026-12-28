"""Offline demonstration. Provider messages and failures are fixtures. All computation is real."""
import argparse
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import campaign
from desktop_bridge import Provider, ProviderError, handle
from research import Projects

SCRIPT = """import json

def divisible(n, d):
    return n * (n + 1) % d == 0

assert all(divisible(n, 2) for n in range(2, 20))
if DEEP_VERIFY:
    mod = 840
    residues = [r for r in range(mod) if divisible(r, 4)]
    assert set(residues) == {r for r in range(mod) if r % 4 in (0, 3)}
    assert all(divisible(n, 2) for n in range(2, 10002))
    print("Classes passing the mod-4 filter", len(residues))
    for kind, divisor in [("lemma", 2), ("counterexample", 4), ("residue", 4)]:
        proposal = dict(kind=kind, claim=f"n*(n+1)%{divisor} = 0", negative_control="n != n")
        if kind == "residue":
            proposal.update(modulus=mod, residues=residues)
        else:
            proposal.update(lower=2, upper=10001)
        print("APPENDIX_B " + json.dumps(proposal, separators=(",", ":")))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    folder.mkdir(parents=True, exist_ok=True)
    store = Projects(folder)
    pid = store.action({"op": "create", "name": "Offline divisibility demo"})["id"]
    question = ("Investigate the divisibility of n(n+1) by 2 and 4 on classes modulo 840. "
                "Do these filters settle the Erdos-Straus conjecture?")
    request = dict(action="chat", project=pid, protocol=True, code=True, deep_verify_timeout=90,
                   messages=[dict(role="user", content=question)],
                   provider=dict(name="ollama-cloud", model="offline-fixture-1"),
                   fallback_models="openrouter:offline-fixture-2,ollama-local:offline-fixture-3",
                   enable_local_fallback=True)
    probe = dict(content="DECOMPOSE\nSeparate finite tests from class coverage.\n"
                         "ATTACK\nCheck a small input and compare with a classification modulo 4.",
                 tool_calls=[dict(function=dict(name="run_python", arguments=dict(code=SCRIPT)))])
    final = dict(content="VERIFY\n840 × 330 = 277,200. The filter checks divisibility only.\n"
                         "CONCLUDE\nThe general conjecture remains open.")
    responses = [iter([json.dumps(dict(done=True, message=probe))]), ProviderError("ollama-cloud", 429),
                 TimeoutError(), iter([json.dumps(dict(done=True, message=final))])]
    with patch.object(Provider, "_stream_lines", side_effect=responses), \
            patch.object(Provider, "request", return_value={"model_info": {"family": "fixture"}}):
        result = handle(request, folder, on_delta=lambda _: None)
    base = folder / "reports" / pid / result["run_id"]
    records = Projects(folder).action(dict(op="open", project=pid))["campaign"]
    assert len(records) == 3 and result["verdict"] == "inconclusive"
    campaign.replay(json.loads(base.with_suffix(".json").read_text(encoding="utf8")))
    print("Offline fixtures. Three checked records. Verdict", result["verdict"])
    print("Reproduced", base.with_suffix(".json"))
    print("Readable report", base.with_suffix(".md"))


if __name__ == "__main__":
    main()
