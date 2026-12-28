# Reusable verification

An integer property asks whether a predicate holds for **every** integer in a closed interval. The same JSON check works in desktop Evidence, the Python SDK and the CLI. A model, API key and internet connection are unnecessary.

## Run your first check

In the desktop app choose **Evidence → Integer property → Check locally**. The example tests `prime(n*n + n + 41)` from 0 through 100. It fails for the first time at n = 40 because 40² + 40 + 41 = 1,681 = 41². The example deliberately expects a refutation.

1. Choose **Save check** to keep the inputs, or **Export report** to keep inputs and evidence. In a project, each run also creates a separate journal entry. Scratch entries last until cleared or the app closes.
2. Choose **Reuse**. Change the upper bound to 39, set the expectation to Supported and run again. This verifies the first 40 inputs. The original entry remains unchanged.
3. Use **Open check or report** to load either document. Opening a file runs nothing. **Replay report** recomputes and compares the saved evidence. Editing an input starts a new check. A complete project export contains multiple journal entries. Use a single report for CLI replay.

## Install the SDK and CLI

Use Python 3.10 or newer. Download the wheel and compare its SHA-256 with the checksum in the [release](https://github.com/AaronGrace978/appendix-b-substrate/releases/tag/v1.2.1). From the download directory run the first command below. For a source checkout, use `python -m pip install .` instead.

```sh
python -m pip install appendix_b-1.2.1-py3-none-any.whl
appendix-b example > check.json
appendix-b verify check.json -o report.json
appendix-b replay report.json
```

From a checkout you can also use `python -m appendix_b verify examples/euler.json`. The CLI reads UTF-8 JSON up to 64 KiB. Use `-` for stdin and `-o` for file output. `verify` returns a report. `replay` returns a fresh report, the changed fields and a `reproduced` flag. Version-only changes in the runtime metadata are shown separately. Changes to a Lean certificate count as evidence changes.

| Exit | Meaning |
| --- | --- |
| 0 | A conclusive verdict matched the expectation and any requested replay matched |
| 1 | A conclusive verdict differed from the expectation or the replay detected evidence drift |
| 2 | Inconclusive, invalid input or a file error |

The expectation affects exit status only. A known counterexample test can succeed in CI with a refuted verdict. Keep the expectation at `supported` when a refutation should fail CI.

## Use the library

```python
from appendix_b import make_check, verify, replay

spec = make_check(
    "(n * (n + 1)) % 2 = 0", -100, 100,
    negative_control="(n * (n + 1)) % 2 = 1",
    assumptions="Both endpoints included",
)
report = verify(spec)
assert report["verdict"] == "supported"
assert replay(report)["reproduced"]
```

Use `appendix_b.loads(text)` to load a saved JSON document. The [example](examples/euler.json) shows all required fields of `appendix-b/check/v1`. A negative control must be distinct from the claim and fail somewhere in the chosen interval. Pick a plausible error, such as the wrong constant or an off-by-one boundary. Assumptions are notes for readers. Only the predicate and bounds are executable.

## Supported inputs

- Choose 1 to 10,000 consecutive integers from −1,000,000 through 1,000,000. Use up to 240 characters and a small expression tree per predicate.
- Enter one comparison (`=`, `==`, `!=`, `<`, `<=`, `>`, `>=`) or `prime(expression)`. Use decimal integers, `n`, parentheses, `+`, `-`, `*` and remainder `%` with a positive literal modulus. Powers use `**` or `^` on a literal or `n`, with a literal exponent from 0 to 32.
- Numeric intermediates must fit in 18 decimal digits. Primality inputs can be at most 1,000,000. Values less than 2 are nonprime. Large witness values outside JavaScript's safe integer range are decimal strings in reports.
- The parser accepts data only. It rejects arbitrary Python, SQL, tactics and Lean source.

## How to read a verdict

Python evaluates the restricted expression with integer arithmetic and trial division. SQLite generates the interval recursively and evaluates separately compiled integer arithmetic. For primality the second path uses an Eratosthenes sieve. Both paths check the candidate and control. They compare the SHA-256 digests of the ordered operands and outcomes, counts and first failures. They share the parser and specification, so a mistake in either can survive agreement.

A supported finite result covers the stated interval. One agreed failing input refutes an all-input claim. The report gives the **smallest** such input. Engine disagreement, failed coverage, range overflow, a control that passes everywhere or an unavailable required proof leaves the result inconclusive. An invalid check is rejected before verification. Replay detects differences relative to the supplied report. Hashes here do not authenticate the report or its author.

## Optional Lean 4

Install a trusted Lean 4 executable and put it on PATH or set `APPENDIX_B_LEAN` to its full path before starting Appendix B. Tested with Lean 4.19.0. Choose **Lean 4** for a direct check, or select **Require Lean 4 for support** on a nonnegative integer property. Set `require_lean=True` in Python.

Try `2^10 >= 1000` or `n * (n + 1) = n^2 + n`. A closed comparison uses decision. If `n` occurs, the generated theorem quantifies over **all natural numbers**, regardless of the finite numeric interval. The fixed tactics cover elementary rewrites, commutativity and some order facts. Lean input excludes primality and subtraction. A verified finite counterexample can refute the claim before Lean runs. Only a successful Lean check with the exact axiom-free diagnostic for the generated theorem earns formal status. A failed tactic establishes no refutation.
