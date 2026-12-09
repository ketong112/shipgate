# ShipGate

ShipGate is a release readiness agent. Give it a local project directory
and it decides SHIP or NO SHIP, then writes a report into that project.
It is built with the OpenMinion 0.1.25 Python SDK for Cortensor
Hackathon 5.

The check has three parts: the project version is found, the changelog
has an entry for that exact version, and the test suite passes. SHIP
needs all three. Anything else is NO SHIP with a reason for each
failing check.

## Setup

Python 3.12 is required. Create the environment with uv and install
the one pinned dependency:

```bash
cd shipgate
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
uv pip install --python .venv/bin/python pytest
```

`pydantic` is already a transitive dependency of `openminion`, so
`requirements.txt` lists only `openminion==0.1.25`. `pytest` is a dev
only tool for running the tests.

For a credential free run, create a project local echo config:

```bash
export OPENMINION_HOME="$PWD"
.venv/bin/openminion config init --provider echo --force
```

This writes config under `.openminion` inside the project. It never
touches the global user config. No API key is needed for echo runs.

For a real model run, set the key in the environment only, never in
the repo, then run setup with the OpenRouter preset:

```bash
export OPENROUTER_API_KEY="your key here"
.venv/bin/openminion setup --provider openrouter --model nvidia/nemotron-3.5-super-vl:free --no-chat
```

The default model is `nvidia/nemotron-3.5-super-vl:free` because it
supports structured outputs, which the typed verdict needs. The
primary free model `nvidia/nemotron-3-ultra-550b-a55b:free` does not
enforce JSON output, so the agent falls back to its deterministic
verdict if that model returns prose. Free tier allows 50 requests per
day, so keep demo runs lean.

## Run

```bash
.venv/bin/python -m shipgate check examples/good-project --auto-approve
.venv/bin/python -m shipgate check examples/bad-project --auto-approve
```

The good fixture reports SHIP and exits 0. The bad fixture reports
NO SHIP and exits 1. Errors exit 2. Every run prints the verdict as
JSON plus a short human readable summary.

Useful flags:

```bash
.venv/bin/python -m shipgate check <project_dir> --session-id my-run-1 --config-path .openminion/agents.json --model nvidia/nemotron-3.5-super-vl:free
```

`--auto-approve` approves the report write without asking and prints
a clear notice that auto approve was used. Without it, the agent
prints the exact pending action and asks on stdin before writing
anything.

## How the SDK workflow works

1. The agent gathers evidence with three read tools: `read_version`
   reads the version from `pyproject.toml` or a `VERSION` file,
   `read_changelog` looks for an entry for that version, and
   `run_tests` runs the project suite with pytest.
2. The same evidence feeds a deterministic verdict, so the outcome
   never depends on a model reply alone.
3. The OpenMinion `Agent` is asked to confirm the verdict from the
   same evidence, with `forced_tools` set to the three read tools so
   the demo exercises them, and with `output_type=ReleaseVerdict`
   so the reply is validated as a typed Pydantic model.
4. The report is written only through `save_report`, a WRITE_SAFE
   tool that the default policy requires confirmation for. The
   approval callback prints the exact pending action and asks the
   operator. A denial means no file is written.
5. The whole run lives in a `with Agent(...)` block with an explicit
   `session_id`, so the runtime closes cleanly and each run has its
   own isolated session.

## Building Blocks Tested

- Tools: `@tool` with explicit `min_scope`. Read tools are
  READ_ONLY and idempotent. The write tool is WRITE_SAFE with
  idempotent False, so the default policy requires confirmation.
- Sessions: explicit `session_id` per run, visible in the output
  and in the echo tests.
- Typed output: `ReleaseVerdict` as a Pydantic model passed through
  `output_type`, with `AgentOutputValidationError` handled visibly.
- Approval: `approval_callback` passed to `agent.run`, plus an
  explicit approval gate around the report write. Denial writes
  nothing.
- Timeouts: `timeout_seconds` on the run and a 120 second cap on
  the test tool, with `TurnTimeoutError` handled visibly.
- Provider errors: `ProviderError` is caught and printed with its
  code and message instead of crashing.
- Echo provider: credential free runs prove config, sessions, the
  tool functions, the verdict logic, and the approval callback
  without calling any real model.

## What We Learned

- The echo provider never calls tools, even with `forced_tools`
  set. It returns the text `openminion: <message>` and finishes.
  That means an echo run cannot prove model selected tool use, and
  the approval callback is never triggered by the runtime in an
  echo run. ShipGate answers that by gathering evidence with the
  tool functions directly and by routing the report write through
  the same approval callback explicitly, so the gate is still
  exercised in every run. The real model runs in `REAL_RUN_LOG.md`
  confirm the model calls the tools and returns the typed verdict
  on its own.
- A real SDK bug in OpenMinion 0.1.25: when the agent answer is a
  bare JSON object, the closure judge copies it into `final_answer`
  as a string, and the OpenRouter adapter JSON-decodes any string
  starting with `{` into a dict, so `ClosureJudgment` validation
  fails and the turn is marked unverified. The prompt side fix is
  to answer in one plain sentence first and put the JSON object
  after the sentence. The full root cause is in `DEBUG.md`.
- The SDK's httpx client breaks on the inherited `NO_PROXY` list
  when it holds bracketed IPv6 entries such as `[::1]`, failing
  with `InvalidURL: Invalid port: ':1]'` before any request is
  sent. Setting `NO_PROXY` to `localhost,127.0.0.1` for the run
  fixes it.
- The `@tool` decorator signature is not obvious from the docs
  alone. Scope must be declared explicitly on every tool: a bare
  `@tool` is not a reliable way to ask for confirmation, and the
  installed SDK source is the authority for the `min_scope` values
  and the approval callback signature.
- Typed output needs a model that enforces JSON. The primary free
  model does not support `response_format`, so the agent must treat
  a validation failure as a normal outcome: print the raw text and
  fall back to the deterministic verdict.
- The quickstart flow works as documented for setup, sessions, and
  typed output. The gap is approval: the callback signature
  `(tool_name, args, approval_id) -> bool` appears nowhere in the
  official docs, only in the installed source and in OpenMinion
  issue 852. Documenting it in the quickstart would save every
  new builder the same source dive.
- Keep the free tier budget in mind. The echo provider makes the
  full test suite free to run, and the real model demo needs only
  one or two turns per fixture.

## What is still pending

- Judging. ShipGate was submitted to DoraHacks for Cortensor
  Hackathon 5 on 9 December 2026 as Build 53750, status Under
  Review: https://dorahacks.io/build/53750

The demo video is done: `demo/shipgate-demo.mp4`, 180 seconds,
1280x720, rendered from the verbatim real run transcript.
