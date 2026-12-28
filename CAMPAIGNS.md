# Discovery campaigns in Appendix B

A campaign is a saved project. The controller keeps **DECOMPOSE → ATTACK → VERIFY → CONCLUDE**. A change of provider stays in the current stage. A model heading, an execution that exits successfully and an agreement between models cannot certify a mathematical claim.

## Try it offline

From the source checkout, with Python 3.10 or later, run

```sh
python examples/discovery_campaign.py ./study
```

The example uses simulated model replies, a rate limit and a timeout. The restricted Python subprocesses, SQLite, independent checks and replay all run locally. It investigates divisibility of `n(n+1)` modulo 840. It saves a bounded lemma, a counterexample and a predicate that holds in 420 residue classes. The broader Erdős–Straus question stays **Inconclusive**. The script prints both report paths and makes no provider requests.

## Start a project

1. In desktop Chat, choose **New**, select a model, and enable **Protocol** and **Code**. Only enable code for models you trust.
2. Open **Fallback** for backup providers. Open **Python budgets** to choose 60–120 seconds for Deep Verify. The default is 90 seconds.
3. Ask for a small assertion first, a larger independent check under `if DEEP_VERIFY:`, and structured records for reusable results. The harness also describes these options to the model.
4. Return to the same project to supply verified records automatically, including those outside the recent conversation. After an interrupted turn, **Resume from checkpoint** reuses recorded scripts and outputs. A new turn gets a new budget. **Branch** copies the journal and records into an independent project.

## Routing

The bridge accepts these environment variables. A model ID takes the form `provider:model`. Choose `openai`, `anthropic`, `openrouter`, `ollama-cloud` or `ollama-local`. The first colon separates the provider, preserving tags such as `qwen3:8b`.

| Variable | Meaning |
|---|---|
| `PRIMARY_MODEL` | Startup selection or default when the bridge caller omits a model. A bare ID defaults to OpenAI unless a provider was specified. |
| `FALLBACK_MODELS` | Comma-separated cloud models in priority order. Optionally include one local model, always tried last. Empty by default. |
| `ENABLE_LOCAL_FALLBACK` | Off by default. Set to `true`, `1`, `yes` or `on` to allow a local backup. A local entry in the list alone leaves it disabled. |
| `LOCAL_MODEL` | Installed model ID when the chain has no `ollama-local:` entry. |
| `DEEP_VERIFY_TIMEOUT` | Integer seconds from 60 through 120. Fast Probe stays at 15 seconds. |

For example, replace the model IDs with ones you have access to before starting the bridge.

```sh
export PRIMARY_MODEL='openai:your-primary-model'
export FALLBACK_MODELS='openrouter:your-org/your-backup-model,ollama-local:qwen3:8b'
export ENABLE_LOCAL_FALLBACK=true
export DEEP_VERIFY_TIMEOUT=90
```

Set provider credentials separately using `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY` or `OLLAMA_API_KEY`. A desktop session key is used only at its own endpoint. A different cloud provider needs its own environment key if required. The local check contacts `http://127.0.0.1:11434/api/show` directly, with proxies and redirects disabled. It checks for an installed model and rejects cloud tags and remote aliases before sending conversation data. A local primary stays local.

The JSON bridge supports `provider`, `fallback_models` (list or comma-separated string), `enable_local_fallback` (boolean), `fallback_model` (local ID) and `deep_verify_timeout` (integer). Explicit choices override the environment. For compatibility, passing the original `fallback_model` alone explicitly opts in. Setting `enable_local_fallback` to false overrides it.

Chat and open-research proposals use the router. Each provider is tried in order after its normal transient retries for HTTP 429, 500, 502, 503, 504 or 529, or on timeout. A switch keeps the current question, prior visible turns, code, results and remaining budget. Chat switches to explicit Python run blocks so native tool IDs, hidden reasoning and credentials stay with their original provider. Each switch records the round, stage, source, destination and reason. The next user turn starts on the primary. Cancellation, authentication failures and partially delivered streams do not trigger another provider request. Use the saved checkpoint after an interrupted stream. Reviewer calls, letter experiments, fresh comparisons and the chat benchmark stay pinned to their configured models.

**Privacy and cost.** Each configured backup can receive conversation history, including previously checked records and tool output. Provider calls may incur charges. Trust the service running on loopback. The project journal and reports are unencrypted. Avoid credentials in questions, model text, scripts and outputs.

## One script, two budgets

A plain Python request gets one 15-second pass. Reading the host flag `DEEP_VERIFY` opts that exact source into a gated second pass. This works with native `run_python` calls and explicit `python run` fences. Ordinary example blocks remain inert.

```python
import json

assert all(n * (n + 1) % 2 == 0 for n in range(12))
if DEEP_VERIFY:
    assert all((n * n + n) % 2 == 0 for n in range(10000))
    print("APPENDIX_B " + json.dumps({
        "kind": "lemma", "claim": "n*(n+1)%2 = 0",
        "lower": 0, "upper": 9999, "negative_control": "n != n"
    }))
```

The first pass sets the flag to false. An executed assertion must pass. A failed assertion, an empty assertion record, a timeout, a nonzero exit or truncated stdout blocks promotion. Passing a different script cannot qualify this one. The second pass starts fresh with the flag true, with the same guards and no prior globals. Both results are recorded separately and returned to the same tool request. The controller records assertion line, column and pass/fail counts. A caught assertion failure also blocks promotion. Python assertions gate execution. The independent verifier decides which facts survive.

The desktop runner isolates a child process with restricted file, network and process operations. These safeguards address accidents. Run untrusted code only in a suitable external security sandbox. Android runs the same assertion monitor in its offline Pyodide worker. Startup counts toward the worker budget.

In ordinary chat, Python sends errors, failed assertions and timeouts back to the model automatically. The model can change methods in any remaining round. Each script qualifies for Deep Verify separately. Failed attempts stay in the journal and cannot supply verified findings. After the last round the model can summarize the results without executing more code.

## Repair a failed assertion

The original run stops immediately and remains **Inconclusive**. Open **Repair in new run** on the failed result. On desktop, **Evidence → Open check or report** also reads failed campaign JSON up to 2 MB, including v1.2.0 exports. Opening the file only parses it. It confers no verification status on its contents.

1. Inspect the highlighted assertion and traceback. New runs report the first failure with a bounded sample of small integer inputs referenced in the test. Samples can appear in saved reports and model history. Keep sensitive inputs out of code.
2. **Test locally** runs your edited script in the restricted runner. It requires no model key. Only run trusted code. To use a model instead, leave the source unchanged and select **Ask model to repair**. This sends the original task, failed script, error and relevant conversation to the configured provider and any enabled backups. Charges may apply.
3. Inspect the separate result and its link to the original run in the trace. Both paths use a new 15-second probe. A paired script must keep its Deep Verify pass. The failed assertion expression must execute successfully on its original tier at least as many times as it executed before the stop. Moving lines or changing whitespace is fine. A missing or skipped check stops the new run.

This comparison checks syntax and execution counts. It cannot guarantee identical inputs or prove the intended statement. Keep the input ranges and independently check the method. If the assertion itself was mathematically wrong, investigate it as a new question. Local tests can verify scoped records, but the overall research question stays Inconclusive.

## What can survive a session

The trusted verifier reads lines beginning with `APPENDIX_B ` followed by one JSON object. A paired script should print proposals in the deep pass. Examples follow.

```text
APPENDIX_B {"kind":"lemma","claim":"n*(n+1)%2 = 0","lower":2,"upper":10001,"negative_control":"n != n"}
APPENDIX_B {"kind":"counterexample","claim":"n*(n+1)%4 = 0","lower":2,"upper":10001,"negative_control":"n != n"}
APPENDIX_B {"kind":"residue","claim":"(n+1)%4 = 0","modulus":840,"residues":[3,7,11],"negative_control":"n != n"}
```

- **Lemma** covers only its inclusive interval. The [integer verifier](VERIFICATION.md) checks up to 10,000 consecutive integers within ±1,000,000.
- **Counterexample** carries the predicate, bounds and first witness independently obtained by both engines. This falsifies that predicate on that interval. An unresolved residue is never labeled a counterexample.
- **Residue** proves the exact predicate for all integers in each listed class. In the restricted integer grammar, every occurrence of `n` must be inside a remainder with a positive literal divisor of the class modulus. Congruent inputs give congruent integer polynomial values, so each reduction gives equal results. All enclosing operations then agree. Both engines test every listed representative. This sufficient rule deliberately rejects unsupported formulas. The example establishes divisibility of `n+1` by four. It says nothing on its own about the existence of unit fractions.

Use up to 32 proposals per script, at most 2,500 distinct representatives per residue proposal and a modulus from 2 through 1,000,000. The 20,000-character output cap still applies. Split larger records across scripts. A malformed proposal invalidates the batch. No model-provided answer, verdict or proof label is accepted. Python and SQLite recompute the predicate and a distinct negative control, which both must refute. They share the grammar. Keep the interpretation and scope under review.

Fresh **Evidence → Integer property** results also supply reusable bounded claims and witnesses. The project stores records with their verification evidence in the SQLite journal before requesting the next response. Only checked records enter the campaign context. Failed runs and unverified proposals remain visible in the journal. Exhausted rounds, unmet verification requirements, truncated replies and unsupported conclusions leave the verdict **Inconclusive**, even if individual checks succeed. After the last allowed execution round a text-only summary may still be collected. An overall supported chat verdict is restricted to a requested exact integer equality covered in full by both methods. No open question or claim of novelty is certified from prose.

## Evidence and replay

Saved chat and experiment runs write `reports/<project-id>/<run-id>.json` and `.md` beside `projects.sqlite`. A manual resume produces a new run ID linked to the prior run. Deleting a project removes its managed reports. Use **Evidence → Save run · JSON + Markdown** for a separate copy. Unsaved chat and experiments keep the pair in memory as `reports.json` and `reports.md` until exported.

Both formats include controller transitions, provider changes, exact Python sources, budgets, stdout, SHA-256 hashes, assertion outcomes, verification evidence and final verdict. Markdown embeds the complete JSON. The desktop hashes raw stdout bytes before display truncation. The Android worker hashes captured text and flags truncated output. A timeout can lose in-flight assertion records. Partial output never qualifies as verification.

After inspecting a trusted chat report, replay its computations from this checkout.

```sh
python campaign.py --replay-trusted path/to/run.json
```

Replay executes the embedded sources in fresh restricted processes without contacting a model. It rechecks the promotion gate, results, stdout hashes, live assertions, recorded findings and independent arithmetic. Timing, randomness, platform and interpreter differences can cause drift. A matching replay does not prove the model's interpretation or authenticate the local database. Structured experiment callback traces are for inspection. For a standalone integer-property report, continue to use `python -m appendix_b replay report.json`.
