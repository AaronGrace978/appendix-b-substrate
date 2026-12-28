<div align="center">

# Appendix B

**A cognitive research lab where models propose and Python decides.**

*decompose → skeptical attack → independent verification → conclusion*

[![Latest release](https://img.shields.io/github/v/release/AaronGrace978/appendix-b-substrate?label=release&color=5eead4&labelColor=0e131a)](https://github.com/AaronGrace978/appendix-b-substrate/releases/latest)
[![Windows x64](https://img.shields.io/badge/Windows-x64%20installer-b4a6ff?labelColor=0e131a)](https://github.com/AaronGrace978/appendix-b-substrate/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20%C2%B7%20zero%20dependencies-7ee787?labelColor=0e131a)](#use-the-substrate-in-python)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-f5b45a?labelColor=0e131a)](LICENSE)

With credit to [DinoClaw](https://github.com/AaronGrace978/DinoClaw).

</div>

![Appendix B chat: Kimi k3.1 Pro answers a Collatz question by guessing 10,971, running an exhaustive Python check, and concluding with an independently verified 267 steps](assets/appendix-b-chat.png)

<sub>Chat view, from a real session with Kimi k3.1 Pro on Ollama Cloud (the model's long reproduction-code listing is trimmed). The model guessed **10,971**, ran one exhaustive search, and concluded. The code card shows a script that reproduces the run's output line for line, executed by the app's own runner. Under the reply, Python independently confirms the claim, and the side rail shows the model's substrate state.</sub>

---

## Windows 1.2.2 · Automatic retries

[Windows x64 installer](https://github.com/AaronGrace978/appendix-b-substrate/releases/download/v1.2.2/Appendix-B-Setup-v1.2.2-win-x64.exe) · [Other platforms (v1.2.1)](https://github.com/AaronGrace978/appendix-b-substrate/releases/tag/v1.2.1) · [Campaign guide](CAMPAIGNS.md) · [Release notes](releases/v1.2.2.md) · [Verification guide](VERIFICATION.md)

A saved project remembers which predicates passed, the bounds they cover, and where an attempted generalization failed. Start a new question in that project to reuse those results. A successful finite calculation never establishes a general conjecture.

| Download | Getting started |
|---|---|
| Windows x64 | Run the v1.2.2 installer. It includes Python and the optional math engines. Windows may warn about the unsigned installer. |
| macOS · Apple silicon and Intel | Open the universal ZIP. The app is ad hoc signed and unnotarized. macOS may block it. |
| Linux x64 | On Ubuntu 24.04, install the Debian package with `sudo apt install ./Appendix-B-v1.2.1-linux-x64.deb` and open Appendix B. |
| Android · ARM64 and x86_64 | The v1.2.1 APK is unsigned and requires signing before installation. The [signed v1.0.3 installer](https://github.com/AaronGrace978/appendix-b-substrate/releases/tag/v1.0.3) remains available. |
| Python 3.10+ | Install the wheel with `python -m pip install appendix_b-1.2.2-py3-none-any.whl`. It includes the verifier, campaign tools and provider bridge. |

Compare v1.2.2 downloads against [SHA256SUMS-Windows.txt](https://github.com/AaronGrace978/appendix-b-substrate/releases/download/v1.2.2/SHA256SUMS-Windows.txt). Use the v1.2.1 checksums for other platforms. The Linux and macOS apps use a local Python 3.10+ installation. Set `APPENDIX_B_PYTHON` to its full path if it is unavailable to the app. See the [desktop](desktop/README.md) and [Android](android/README.md) guides for setup.

### Recover from a failed assertion

In v1.2.2, Python sends failures back to the model automatically in all chat modes. The model can retry within the existing four rounds. To revisit a failed test separately, choose **Repair in new run** next to the failed Python result. To use an older campaign JSON on desktop, choose **Evidence → Open check or report**. Inspect the failing line and edit the script, then **Test locally** without a model key. With Code enabled you can also **Ask model to repair** the original script. Provider charges may apply.

Each repair starts a new probe and records the original run ID. The failed test must run again. The original verdict stays **Inconclusive**. See the [repair guide](CAMPAIGNS.md#repair-a-failed-assertion).

### Try a campaign without a model key

From the source checkout, run

```sh
python examples/discovery_campaign.py ./study
```

The example simulates two provider failures and runs real Python checks on classes modulo 840. It saves a bounded lemma, a counterexample and 420 classes satisfying a divisibility predicate. It replays the evidence and leaves the overall Erdős–Straus question **Inconclusive**.

### Run your own investigation

1. Create a project and enable **Protocol** and **Code**. Open **Fallback** to set cloud backups and optionally allow an installed local Ollama model. Each backup can receive history, code and results. The next turn starts on the selected primary.
2. Use a **Fast Probe** to test a candidate in 15 seconds. A script that reads `DEEP_VERIFY` gets a fresh longer pass only after live assertions pass. Set **Python budgets** to 60–120 seconds for Deep Verify. The default is 90.
3. Open **Evidence** to inspect the exact transitions, failovers, scripts, stdout hashes, assertions and verdict. **Save run · JSON + Markdown** exports a matched pair. Saved projects also write the reports automatically. Only replay code you trust.

The bridge accepts `PRIMARY_MODEL`, `FALLBACK_MODELS`, `ENABLE_LOCAL_FALLBACK` and `DEEP_VERIFY_TIMEOUT`. Local fallback is off by default. The [campaign guide](CAMPAIGNS.md) covers provider configuration, checkpoint records and offline replay.

### Reusable verification

Open **Evidence → Integer property**. Check whether n² + n + 41 is prime from 0 through 100. Python and SQLite independently find the first failure at **n = 40**, where the value is 1,681 = 41². Save the claim, bounds, assumptions, negative control and expectation. Reuse the inputs, export the evidence or replay it offline.

From a source checkout, try the same example with Python 3.10 or later.

```sh
python -m appendix_b verify examples/euler.json -o report.json
python -m appendix_b replay report.json
```

The [SDK and CLI](VERIFICATION.md) run without third-party dependencies. A finite result covers the specified interval. For a formal proof, the optional Lean 4 adapter accepts closed comparisons and selected identities over all natural numbers. Only the displayed theorem receives the proof label.

<details>
<summary>Earlier improvements in 1.0.3</summary>

Appendix B checks thousands separators and multi-digit superscripts in equations such as `168 × 8 = 1,344` and `4,096 × 2,048 = 2²³`. Saved evidence keeps its original verdict. To check an older calculation again, paste the equation into Evidence on Windows or Lab on Android.

The runner keeps printed progress when a run times out. Partial output stays inconclusive. After the last Python round the model receives a text-only request to summarize the available evidence. In a saved project, use **Resume from checkpoint** to continue a timed-out final run or a turn stopped at the round limit. In desktop scratch chat, **Draft follow-up from results** fills in a prompt for you to review and send. A continuation can incur additional provider charges.

Appendix B preserves mathematical Unicode across Windows pipe encodings and handles malformed provider text in saved conversations on both platforms.

Run [the Conway example](examples/conway.py) with `python examples/conway.py`. It uses a finite prefix check to discover 92 recurring look-and-say elements from seed 1 and derive the growth polynomial in one bounded Python run. Add `--export` from a terminal to write the element table, matrix, polynomial and exact bounds to the current folder.

</details>

### A research session

1. Create a **Project** to save work on this device. Branch it before testing a different hypothesis. On desktop the unsaved chat remains available. The phone starts with a local notebook.
2. Try **Evidence** on desktop or **Lab** on Android with `91 is prime. 7 × 8 = 56.` Both claims can be checked offline. The model never chooses its own evidence status.
3. Connect a model and try **Adaptive**. The next strategy uses the model's stored dynamics and recent strategies. Unexpected refutations prompt a search for counterexamples. Repetition calls for another method and strain favors smaller subproblems. A failed calculation prompts a simpler check. High skepticism can request a second calculation. The model can ignore instructions, and different snippets can share mistakes.
4. A simulated execution marker or unfinished verification with a plain Python block can trigger one correction when Code is enabled. Only real native tool requests and explicit `python run` fences can execute. Plain code examples stay inert. Missing execution is flagged. An independent refutation can prompt one revision. Corrections and cross-checks can add provider calls. Usage is summed across rounds when available.
5. Inspect **Evidence**. A model's `CLAIM:` line starts as proposed unless it matches a checked statement. A successful run is executed. Independent checks can verify or refute individual claims. Unrecognized statements, missing evidence and conflicting findings cannot certify the answer. Only a successful Lean check of the displayed proposition receives the formal proof label. Model prose and phase headings are not verdicts.
6. **Resume from checkpoint** sends the question and recorded runs back to the selected model after an interruption. Each run is saved before requesting a follow-up. No process or Python globals are restored. The model can request another run. Reuse a script from its run card or export the notebook as Markdown or JSON.

Projects contain local, unencrypted questions, answers, snippets and outputs. Exports include this material. Provider keys and private reasoning streams are excluded. The selected provider receives recent project conversation context, including prior code results. Use care when switching providers. The model's aggregate state and check history live separately from projects. Removing a project leaves that state intact.

### Compare the four chat conditions

```sh
python benchmark_chat.py
python benchmark_chat.py --live --provider ollama-local --model YOUR_MODEL --trials 3 --seed 42 --tokens 4096 --rounds 2 > report.json
```

Preview mode prints generated tasks and independent oracles without making requests. Live mode uses the same model and randomized, paired tasks across standard chat, Python alone, fixed Protocol with Python, and adaptive Protocol with Python. There are 16 turns per trial, plus any tool and correction calls. All arms have the same output-token ceiling. The three tool-enabled arms have the same round ceiling, up to three snippets per round. State is isolated by condition and trial. The scorer reads final integer answers outside code fences. It counts completions, correct answers within a reported budget, incorrect explicit answers, corrected results, calls, runs, seconds and usage. Missing usage prevents budget-qualified credit. Input costs and actual work can differ. This small harness has no measured advantage to report. Use multiple held-out seeds and inspect raw records before drawing conclusions.

## Why it exists

Language models are good at proposing answers and bad at knowing when they're wrong. Ask one for the smallest n > 10,000 whose Collatz sequence takes at least 260 steps, and a strong reasoning model will often spend its whole output budget doing arithmetic in its head, then stop without answering.

The experiment runtime enforces the following workflow. Chat uses prompts, bounded retries and independent checks on recognized claims.

| Phase | What happens | Enforced by |
|---|---|---|
| **01 Decompose** | Split the task into subproblems before answering | `runtime_v2.Runtime` |
| **02 Attack** | At least two skeptical attacks on the candidate | `runtime_v2.Runtime` |
| **03 Verify** | Evidence comes from a trusted verifier or real code, never from the model's own say-so | your verifier · `code_runner.py` · `chat_checks.py` |
| **04 Conclude** | Supported, refuted or inconclusive; unverified conclusions are blocked | `runtime_v2.Verdict` |

Across turns and runs it carries continuous **substrate state**: curiosity, skepticism, confidence, resolve, strain, surprise and stagnation. A refuted guess raises surprise; repeated candidates raise stagnation; the controller rotates strategy in response. These are explicit workflow variables, not a claim about feelings or private reasoning.

The workflow follows the publicly described pattern of recent human–AI mathematics, where the model proposes and a formal checker decides. It models observable behaviour only; it does not extract or reproduce any model's internals.

## Install the desktop lab

1. Download **`Appendix-B-Setup-vX.Y.Z-win-x64.exe`** from [the latest release](https://github.com/AaronGrace978/appendix-b-substrate/releases/latest).
2. Run it. Python and Electron are bundled; there's nothing else to install. The build is unsigned, so if SmartScreen warns, choose *More info → Run anyway*.
3. Pick a provider (**OpenAI, Anthropic, OpenRouter, Ollama Cloud, Ollama Local**), paste a key, choose a model from the dropdown, and chat.

| In the chat box | Does |
|---|---|
| **Protocol** | Replies follow Decompose → Attack → Verify → Conclude, each phase drawn as its own card |
| **Code** | The model can run Python to compute and check its work, through each provider's native tool calling |
| ✓ / ✗ under a reply | Arithmetic, primes, letter counts, Collatz and number-theory claims recomputed independently in Python |
| Reasoning panel | Live, collapsible reasoning stream from thinking models (DeepSeek, Kimi, gpt-oss…) |

Keys stay in memory only and are never written to disk.

## Models that run code

With **Code** on, the model gets a `run_python` tool. The app runs each call in a fresh, restricted Python process, sends the output back, and the model carries on, for up to 4 rounds per reply.

<p align="center"><img src="assets/appendix-b-code-run.png" width="620" alt="A Python run card in Appendix B: the code, then its output, ending with FIRST_QUALIFYING 10971 STEPS 267 and ALL_TRANSITIONS_VALID True"></p>

This is the script in that card, also in [`examples/collatz_verify.py`](examples/collatz_verify.py):

```python
def trajectory(n):
    path = [n]
    while n != 1:
        n = n // 2 if n % 2 == 0 else 3 * n + 1
        path.append(n)
    return path

best = 0
for n in range(10001, 10**6):
    path = trajectory(n)
    steps = len(path) - 1
    if steps > best:
        best = steps
        print("new maximum in searched range:", n, steps, "peak", max(path))
    if steps >= 260:
        break
print("FIRST_QUALIFYING", n, "STEPS", steps, "PEAK", max(path))

# Nothing between 10,001 and the candidate may qualify.
print("MAX_BELOW_CANDIDATE_(steps,n):",
      max((len(trajectory(m)) - 1, m) for m in range(10001, n)))
```

```text
new maximum in searched range: 10971 267 peak 975400
FIRST_QUALIFYING 10971 STEPS 267 PEAK 975400
MAX_BELOW_CANDIDATE_(steps,n): (254, 10617)
```

The desktop runner limits each probe to 15 seconds. An assertion-gated Deep Verify pass can run for 60–120 seconds. Both passes restrict network, process creation and file access. These safeguards address accidents. Use models you trust.

```python
from code_runner import run_code

r = run_code("print(sum(range(10**6)))")
print(r["ok"], r["stdout"].strip())          # True 499999500000

r = run_code("open('/etc/hosts').read()")    # outside the temp folder
print(r["stderr"].strip().splitlines()[-1])  # PermissionError: blocked by the Appendix B code runner
```

### A real session: the model catches its own bug

Kimi k3.1 Pro on Ollama Cloud, with Protocol and Code on, was asked:

> Among all polynomials n² + an + b with |a| < 1000 and |b| ≤ 1000, find the one that gives the longest run of primes for consecutive n starting at n = 0. Report a, b, the run length and a × b, attack your answer, and verify everything with code.

It named a candidate in DECOMPOSE (a = −61, b = 971) and called it "only a hypothesis until the exhaustive search". In ATTACK it ruled out the famous 80-term n² − 79n + 1601 (b is out of bounds) and proved every run must break by n = b, so a bounded search can't miss a longer one. Then VERIFY took four code runs in 105 seconds:

| Run | Result | What the model did |
|---|---|---|
| 1 | ✓ | Searched all 335,832 pairs with prime b: unique winner (−61, 971), 71 primes, broken by 1681 = 41 × 41 |
| 2 | ✗ | A second, independent search using a Miller–Rabin test disagreed and crashed. The model kept the answer **unconfirmed**: "The second checker disagreed, so it has not verified the result." |
| 3 | ✓ | Diagnosed its own bug: the Miller–Rabin wrapper tested the prime 61 against base 61 instead of skipping it |
| 4 | ✓ | Fixed it, cross-checked Miller–Rabin against trial division for 0–10,000, and reran: both searches agree on the same unique winner |

Its conclusion: **n² − 61n + 971**, 71 primes for n = 0…70, a × b = −59,231, and the winner is exactly Euler's polynomial shifted, E(n − 31) where E(m) = m² + m + 41. We confirmed each claim independently (second place is n² − 59n + 911 with 70 primes).

That is the protocol working as designed: a failed verification sent the model back to attack its own checker instead of explaining the disagreement away.

## Use the substrate in Python

Zero dependencies, Python 3.10+. A proposer stands in for the model and a verifier computes the truth. Here the first guess is wrong, gets refuted, and the corrected guess is verified ([`examples/substrate_quickstart.py`](examples/substrate_quickstart.py)):

```python
from behavioral import SearchRuntime
from runtime_v2 import Evidence, Verdict, claim_id


def steps(n):
    s = 0
    while n != 1:
        n = n // 2 if n % 2 == 0 else 3 * n + 1
        s += 1
    return s


def proposer(ctx):                      # stands in for a model call
    if ctx["phase"] == "decompose":
        return {"phase": "decompose", "subproblems": ["define a step", "search n > 10,000"]}
    if ctx["phase"] == "hypothesize":   # first guess is wrong on purpose
        return {"phase": "hypothesize", "claim": "10971" if ctx["history"] else "10011"}
    return {"phase": "attack", "attacks": ["off-by-one in the count", "a smaller n might qualify"]}


def verifier(task, claim, strategy, attacks):   # trusted: computed, never asked
    n = int(claim)
    ok = n > 10000 and steps(n) >= 260 and all(steps(m) < 260 for m in range(10001, n))
    verdict = Verdict.SUPPORTED if ok else Verdict.REFUTED
    return (Evidence(claim_id(task, claim), "exhaustive", "python", verdict, f"{n} takes {steps(n)} steps"),)


rt = SearchRuntime()                    # SearchRuntime("state.db") persists state across runs
result = rt.search("smallest n > 10,000 with >= 260 Collatz steps", proposer, verifier,
                   required_checks=frozenset({"exhaustive"}), budget=4, negative_control="10001")

for c in result.candidates:
    print(c.claim, c.verdict.value, "-", c.evidence[0].detail)
print("verdict:", result.verdict.value, result.supported_claims)
print("surprise after the refuted guess:", round(rt.dynamics.surprise, 2))
```

```text
10011 refuted - 10011 takes 210 steps
10971 supported - 10971 takes 267 steps
verdict: supported ('10971',)
surprise after the refuted guess: 0.23
```

### Negative controls in the verification harness

For `Runtime.run` and `SearchRuntime.search`, supply a known-false claim in the same task and claim format as `negative_control`. The harness runs the same verifier on that claim with no model-supplied attacks and requires the configured checks to return `REFUTED`. The candidate stays inconclusive if the control is missing, accepted, or inconclusive. Inspect the control claim, result, and evidence in the run history. The four-phase `ThinkingSubstrate` takes a trusted negative-control check in its `Verification` report before it can advance to CONCLUDE.

Pick controls that target a plausible mistake, such as an off-by-one boundary or a missing match. Define the proposition and its assumptions first, anchor the verifier with hand-checked cases or an independent oracle, and track mathematical and empirical claims separately. The gate establishes that the verifier rejected the selected control. Other verifier defects and shared specification errors remain possible.

### Check claims in any model reply

```python
from chat_checks import extract_checks

reply = """In the Collatz sequence 10,971 takes 267 steps. Also 91 is prime and 7 * 8 = 56.
The run breaks at f(71) = 71² − 61 × 71 + 971 = 1681 = 41 × 41."""

for c in extract_checks(reply):
    print("✓" if c["verdict"] == "supported" else "✗", c["claim"], "—", c["detail"])
```

```text
✓ 7 * 8 = 56 — Python evaluates: 56 = 56
✓ 71² − 61 × 71 + 971 = 1681 = 41 × 41 — Python evaluates: 1681 = 1681 = 1681
✗ 91 is prime — 91 = 7 × 13
✓ 10971 takes 267 steps — Python counts 267 steps from 10971 to 1
```

Runnable as [`examples/check_claims.py`](examples/check_claims.py).

Number-theory claims are checked the same way, in plain text or LaTeX ([`examples/check_number_theory.py`](examples/check_number_theory.py)):

```python
reply = r"""The prime factorization of 360 is 2^3 \times 3^2 \times 5, so 360 has 24 divisors.
Also gcd(84, 36) = 12, \binom{10}{3} = 120, 10! = 3,628,800 and 2^{100} \equiv 1 \pmod{7}.
The 100th prime is 541, there are 25 primes below 100, and 1001 is divisible by 13."""
```

```text
✓ gcd(84, 36) = 12 — Python computes gcd(84, 36) = 12
✓ 10! = 3,628,800 — Python computes 10! = 3628800
✓ \binom{10}{3} = 120 — Python computes C(10, 3) = 120
✓ 1001 is divisible by 13 — 1001 = 13 × 77
✗ 2^100 ≡ 1 (mod 7) — Python computes 2^100 mod 7 = 2
✓ prime factorization of 360 is 2^3 × 3^2 × 5 — Python factors 360 = 2³ × 3² × 5
✓ 360 has 24 divisors — 360 = 2³ × 3² × 5 has 24 divisors
✓ The 100th prime is 541 — the 100th prime is 541 (2 is the 1st)
✓ there are 25 primes below 100 — Python counts 25 primes < 100
```

| Kind | Claim shapes recognised |
|---|---|
| functions | `gcd(a, b) = c`, `lcm`, "the greatest common divisor of a and b is c", `n! = v`, `C(n, k)`, `\binom{n}{k}`, "n choose k", `φ(n)` |
| divisibility | "a is (not) divisible by b", "a is a multiple of b", "b divides a", `b ∣ a`, `\nmid` |
| modular | `a ≡ r (mod m)`, `\pmod{m}`, "a mod m = r", with powers like `2^100` computed by `pow(b, e, m)` |
| powers | "n is a perfect square / cube / power", "n is a power of b" |
| factorization | "the prime factorization of n is 2³ × 3² × 5": product and primality of every factor |
| divisors | "n has k divisors", "number of divisors of n is k", `τ(n)`, `σ(n)`, distinct prime factors, perfect numbers |
| digits | "n has k digits", "the digit sum of n is k", including powers such as `2^100` |
| primes | "the 100th prime is 541", "541 is the 100th prime", "there are 25 primes below 100", `π(n) = k` |
| fibonacci | `F(n) = v`, `F_n = v`, "the nth Fibonacci number is v", only in replies that mention Fibonacci |

The number-theory checkers are narrow on purpose. A number only counts as a claim's subject when it stands alone, so "1 + 2 + 3 is divisible by 4" and "Run 3 has 4 divisors" are not read as claims about 3. Inputs beyond bounded ranges (factoring up to 10¹², primes up to 5 × 10⁶) are skipped, not refuted.

Claims the checker doesn't recognise are simply not checked; no check is not support. Code blocks are evidence, not claims, and are skipped. Parts of an equation Python can't evaluate, like `f(71)`, are set aside and the rest of the chain is still checked.

## Architecture

```mermaid
flowchart LR
    UI["Electron UI<br/>chat · experiment · state rail"] <-- "JSON lines over stdio<br/>streamed deltas, tool events" --> B["desktop_bridge.py<br/>one long-lived process"]
    B --> P["Providers<br/>OpenAI · Anthropic · OpenRouter · Ollama"]
    B --> R["code_runner.py<br/>restricted python -I"]
    B --> C["chat_checks.py<br/>independent checks"]
    B --> S["behavioral.py · runtime_v2.py<br/>protocol + SQLite state"]
    C --> S
```

| File | Role |
|---|---|
| `runtime_v2.py` | Protocol runtime: decomposition, hypotheses, attacks, claim-bound evidence, verdicts, SQLite event history |
| `behavioral.py` | Coupled substrate dynamics, strategy rotation, bounded candidate search, persistent state |
| `appendix_b/` | Reusable integer checks, dual evaluation, Lean 4, replay and CLI |
| `code_runner.py` | Restricted Python runner with Fast Probe, Deep Verify and live assertion records |
| `research.py` · `campaign.py` | Project checkpoints, scoped verification, evidence exports and replay |
| `chat_checks.py` | Independent checks for claims in free text (bounded AST arithmetic, primes, letters, Collatz, number theory) |
| `desktop_bridge.py` | Provider routing, history-preserving failover, streaming, native tools and chat control |
| `desktop/` | Electron app (context-isolated, sandboxed renderer, strict CSP) |
| `substrate.py` | Original v0.1 substrate, unchanged for baseline comparisons |

## Run the tests

```bash
python -m unittest discover -v      # protocol, dynamics, bridge, runner guards, provider tool round trips, README examples
python substrate.py                 # original primality-conjecture demonstration
python benchmark_behavioral.py      # synthetic controller-wiring benchmark (not evidence about real LLMs)
```

A release push to `main` builds and checks the Windows installer, Python wheel, macOS and Linux apps, and Android package. The release job publishes the tested commit and checksums under the version in `desktop/package.json`.

## Scope and honest limits

- The substrate governs an agent's **external** workflow. It can't make a model's private reasoning follow the protocol, and it can't prove arbitrary claims without an appropriate verifier.
- Open research mode stays **inconclusive** unless a deterministic check applies, because model agreement is not proof.
- State dynamics and attack budgets are heuristics, not calibrated measurements. Distinct attack strings don't guarantee independent reasoning.
- The desktop code runner provides limited safeguards. SQLite records are not tamper-proof.

<details>
<summary><b>Research notes: v0.2 runtime and v0.3 behavioral distillation</b></summary>

### v0.2 runtime

`runtime_v2.py` implements decomposition, explicit hypotheses, state-dependent skeptical attacks, claim-bound evidence, and deterministic conclusions with supported, refuted or inconclusive verdicts. Use `Runtime("state.db")` for durable SQLite state and run event history. The caller supplies an agent callback, a trusted verifier callback and the required check identifiers. The verifier must establish actual evidence and reject claims outside its domain; hashing a claim does not establish truth. Agent-authored final prose cannot bypass verdicts. Conflicting evidence and callback errors produce inconclusive results. Attempt limits do not impose wall-clock timeouts on callbacks. The runtime is synchronous and single-worker; interrupted runs can be inspected but are not automatically resumed. Use a separate database per worker.

### v0.3 behavioral distillation

The idea is to observe AI mathematical problem-solving behaviour and translate observable actions into explicit Python control mechanisms. This is behavioral modeling, not extraction of private model reasoning, weights or consciousness, and not a reproduction of any particular model. `behavioral.py` adds coupled continuous dynamics, surprise after refutation, stagnation after repeated candidates, strategy rotation, a bounded candidate budget and durable state and decision histories. Refuting a candidate does not refute the overall search problem; unresolved searches abstain.

```bash
python trace_replay.py observations.jsonl
```

Observation datasets are JSON Lines, one source-tagged observation per line, recording externally observable outcomes rather than inferred private thoughts (synthetic example):

```json
{"source":"synthetic-fixture","locator":"turn 1","event":"refuted","note":"Arithmetic rejected a candidate divisor."}
{"source":"synthetic-fixture","locator":"turn 2","event":"duplicate","note":"The same candidate was proposed again."}
```

Supported events: supported, refuted, inconclusive and duplicate. Replay yields deterministic before/after state trajectories. Parameters are hypotheses, not fitted measurements.

**Next:** collect documented traces, define an annotation rubric, and compare adaptive, fixed and rotation-only controllers on held-out tasks with real model callbacks, matched token and tool budgets, and independent scoring.

</details>

## Credits

Built by Aaron Grace · [BostonAI.io](https://github.com/AaronGrace978/BostonAi.io). With credit to [DinoClaw](https://github.com/AaronGrace978/DinoClaw).

<p align="center"><img src="assets/appendix-b-banner.webp" width="560" alt="Appendix B promotional banner"><br><sub>Promotional concept artwork; illustrative, not measured results.</sub></p>
