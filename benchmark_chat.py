"""Randomized, paired chat benchmark. Calls providers only with --live. No transcript or secrets in reports."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import random
import re
import tempfile

from desktop_bridge import chat, PROVIDERS
from research import output_tokens

ARMS = {"A": "standard", "B": "Python", "C": "fixed protocol + Python", "D": "adaptive protocol + Python"}


def tasks(seed):
    rng = random.Random(seed)
    a, b = rng.randrange(24, 70), rng.randrange(4, 13)
    n = rng.randrange(40, 150)
    word = "".join(rng.choices("caterpillar", k=35))
    yield f"How many ways can you select {b} objects from {a} distinct objects without order?", math.comb(a, b)
    yield f"Count all positive divisors of {a*b*n}.", sum((a*b*n) % i == 0 for i in range(1, a*b*n + 1))
    yield f"Count the letter r in '{word}'.", word.count("r")
    yield f"How many primes are strictly below {n}?", sum(
        all(x % i for i in range(2, math.isqrt(x)+1)) for x in range(2, n))


def evaluate(provider, seed=42, trials=1, tokens=4096, rounds=2, callback=chat):
    records = []
    rng = random.Random(seed)
    for trial in range(trials):
        with tempfile.TemporaryDirectory() as root:
            for idx, (prompt, oracle) in enumerate(tasks(seed+trial)):
                order = list(ARMS)
                rng.shuffle(order)
                for arm in order:
                    folder = Path(root) / arm
                    folder.mkdir(exist_ok=True)
                    req = dict(provider=provider, fallback_models=[], enable_local_fallback=False,
                               code=arm!="A", protocol=arm in "CD", adaptive=arm=="D",
                               output_budget=tokens, rounds=rounds, messages=[dict(role="user", content=prompt+
                               "\nFinish with one line ANSWER: <integer> or ANSWER: unknown.")])
                    row = dict(trial=trial, task=idx, arm=arm, oracle=oracle, completed=False,
                               verified=False, unsupported=False, recovered=False)
                    try:
                        r = callback(req, folder, on_delta=lambda _: None)
                        prose = re.sub(r"```.*?(?:```|$)", "", r["text"], flags=re.S)
                        answers = re.findall(r"(?im)^ANSWER:\s*([+-]?\d[\d,]*|unknown)[ \t]*$", prose)
                        values = [int(a.replace(",", "")) if a.lower() != "unknown" else None for a in answers]
                        final = values[-1] if values else None
                        complete = final is not None and not r.get("truncated") and not r.get("cancelled")
                        used = output_tokens(r["usage"])
                        valid = bool(used and used <= tokens and all(output_tokens(u) for u in r["round_usage"]))
                        row.update(completed=complete, verified=complete and final==oracle and valid,
                                   unsupported=complete and final!=oracle, answer=final, budget_observed=valid,
                                   recovered=bool(complete and final==oracle and (r.get("recovered") or r.get("revised")
                                                  or (len(values)>1 and values[0]!=oracle))),
                                   tokens=used, calls=r["calls"], usage=r["usage"], runs=r["runs"], seconds=r["seconds"])
                    except Exception as exc:
                        row["failure"] = type(exc).__name__
                    records.append(row)
    summary = {}
    for arm in ARMS:
        rows = [r for r in records if r["arm"]==arm]
        summary[arm] = {"n":len(rows), **{k:sum(r.get(k,0) for r in rows) for k in
            ("completed","verified","unsupported","recovered","tokens","calls","runs","seconds")}}
    return dict(provider=provider["name"], model=provider["model"], seed=seed, trials=trials, arms=ARMS,
                output_cap=tokens, tool_round_cap=rounds, summary=summary, records=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=PROVIDERS, default="ollama-local")
    parser.add_argument("--model")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--tokens", type=int, default=4096)
    parser.add_argument("--rounds", type=int, choices=range(1, 5), default=2)
    parser.add_argument("--live", action="store_true", help="Use the provider. Cloud usage may incur charges.")
    args = parser.parse_args()
    if args.live:
        if not args.model or args.trials<1 or not 128 <= args.tokens <= 16000:
            parser.error("Specify a model, positive trial count and 128–16000 output tokens.")
        print(json.dumps(evaluate(dict(name=args.provider, model=args.model), args.seed,
                                  args.trials, args.tokens, args.rounds), indent=2))
    else:
        print(json.dumps(dict(mode="preview", conditions=ARMS, sample_tasks=list(tasks(args.seed))), indent=2))
