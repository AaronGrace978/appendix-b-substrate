# Appendix B 1.2.2 · Desktop lab

## Research tools

Use **New** for a persistent local project. **Branch** copies its journal. **Leave** returns to your unsaved chat. **Evidence** contains local operations and a project delete control. Save Markdown or JSON to export your work. Reports contain questions, scripts and outputs. The selected provider gets your recent conversation, including prior tool results. Keep sensitive content out of the lab. Model state is shared across projects for each provider and model.

**Adaptive** uses Protocol plus strategy selection and bounded follow-ups. Additional requests can incur charges. **Resume** restores saved execution results after a provider interruption. Script reuse places the source in the composer for review. Only enable Code for trusted models. The restricted Windows runner offers limited safeguards against accidents.

With Code enabled, Python failures return to the model automatically. It can retry within the existing four rounds in any chat mode. Provider charges may apply.

**Repair in new run** opens a failed assertion and its Python source. **Evidence → Open check or report** also accepts an earlier failed run JSON. **Test locally** checks your edits without a provider. **Ask model to repair** sends the original code, traceback and task to your selected provider and any enabled backups. It requires Code and an empty draft. See [repair checks](../CAMPAIGNS.md#repair-a-failed-assertion).

## Math environments

The Windows installer includes SymPy, NumPy, SciPy, NetworkX and Z3 for the fixed operations listed in Evidence. Source builds can install the pinned math dependencies into a separate Python 3.12 or 3.13 virtual environment with `python -m pip install -r requirements-math.txt`. Set `APPENDIX_B_MATH_PYTHON` to that environment's Python executable before launching. Operations accept bounded integer JSON lists and run in fresh processes with a time limit. They do not make third-party imports available to model scripts.

**Integer property** checks every input in an inclusive interval with Python and SQLite. Start with the default example, save its check, then export and replay its report. The [verification guide](../VERIFICATION.md) explains the grammar, exit codes, bounds and proof limits.

For the optional formal check, install Lean 4 and set `APPENDIX_B_LEAN` to the full path of a trusted `lean` executable. Restart the app. Try `6 * 7 = 42` or `n * (n + 1) = n^2 + n` in Evidence. A proof containing n ranges over all natural numbers.

## Campaign settings

Open **Fallback** to list cloud backups in order, for example `openrouter:org/model,anthropic:model-id`. Each cloud provider needs its own credentials. Set **Allow local fallback** to add a trusted installed model on `127.0.0.1:11434`. The direct connection disables proxies and redirects and checks for remote aliases. The setting is off by default. The backups you enable receive earlier messages, scripts and results. A local primary stays local. Comparisons stay on their configured model.

**Python budgets** sets Deep Verify to 60–120 seconds. A 15-second probe must pass live assertions on the same source before the longer run. **Evidence** shows the controller trace and exports both JSON and Markdown. The [campaign guide](../CAMPAIGNS.md) describes the checkpoint format, privacy, environment settings and replay.

Windows bundles Python. Linux and macOS require Python 3.10+ on the machine. Use `APPENDIX_B_PYTHON` for a non-default interpreter. macOS downloads are ad hoc signed without Apple notarization.

## Running from source

Requires Python 3.10+ and Node.js 22+ (npm). From the repository root:

```sh
cd desktop
npm install
npm start
```

Electron is pinned to 45.5.0, the stable release listed on Nov 24, 2026.
On Windows, set APPENDIX_B_PYTHON to a Python executable path if python is not on PATH.
The app launches the Python substrate in a child process, not a web server.

Providers: OpenAI Responses API, Anthropic Messages API, OpenRouter Chat Completions,
Ollama Cloud and Ollama Local. Enter API keys per session or use environment variables
OPENAI_API_KEY, ANTHROPIC_API_KEY, OPENROUTER_API_KEY, OLLAMA_API_KEY.
Refresh model catalog to see API-returned IDs; not every listed model supports text generation.
Local Ollama must be running on port 11434. Cloud requests send task data to the selected
provider and incur charges. Local fallback starts disabled. Keys are sent to
the Python child via stdin, not command-line arguments. SQLite stores research traces and
state under Electron userData/research; do not enter sensitive tasks.

Letter-position mode requires exact ASCII letter positions and is independently checked by Python.
Open research mode records candidate claims, counterexamples and optional model critique;
its verdict stays inconclusive because model agreement is not proof.

Compare mode runs fixed then adaptive with fresh isolated state and equal candidate limits.
Actual calls, token usage and latency are displayed; equal candidate limits are not equal
token or cost budgets. Repeated randomized trials are needed for a scientific conclusion.
Persistent modes maintain separate state by provider/model/condition. Cancel terminates the
local child but cannot guarantee that remote computation or billing stops.

```sh
cd ..
python -m unittest discover -v
cd desktop
npm run check
```

## Chat

The Chat tab sends multi-turn conversations to the selected provider and model. Choose a
provider, enter a key (or use the environment variable), and the model dropdown fills from
the provider's catalog; pick **Custom model ID…** to type one. **Protocol** prepends a system
prompt that asks the model to answer as DECOMPOSE / ATTACK / VERIFY / CONCLUDE; the headings
are badged in the reply. This is a prompting aid, not verification.

## Platform release

Pushing to `main` builds a Windows x64 installer (Electron + private Python runtime), installs it
silently on the CI runner, launch-checks it, and publishes it as release `v<version>` using the
version in `desktop/package.json`. Bump that version to cut a new release. The build is
unsigned; Windows SmartScreen may warn (More info → Run anyway).

## Credits

With credit to [DinoClaw](https://github.com/AaronGrace978/DinoClaw), a fellow AI desktop project by the creator of Appendix B.

