# ShipGate debug: tool-using turns fail at the model step

Date: 2026-12-08. SDK: OpenMinion 0.1.25 (Python), model
`nvidia/nemotron-3.5-super-vl:free` via OpenRouter (free tier only).
Repro script: `debug_repro.py` in this directory (one small `@tool`
`echo_add`, `output_type` set, same surrogate-key and `NO_PROXY` pattern
as `run_real_demo.py`). Raw request/response bodies:
`debug_http.log` in this directory. Session events quoted below are from
`real-run/home/.openminion/state/brain/sessions.db`.

## TL;DR

There are two different failures, not one.

1. **Bad fixture / minimal repro: the closure judge.** The model returned a
   perfectly valid closure judgment, but the SDK mangled it before
   validation: the OpenRouter adapter recursively JSON-decodes any string
   that starts with `{`, so the judge's `final_answer` (a JSON string)
   became a dict, `ClosureJudgment` validation failed, and the turn was
   marked unverified. This is **runtime-side (SDK), not model-side**.
2. **Good fixture: the entry task-update.** The model attached an invalid
   `task_update` to its first tool call, so the entry gate rejected the
   turn before any tool ran. This one is model-side (the strict verbatim
   quote contract).

**Fix that works (verified): simplify the instructions and prompt so the
model answers in one plain sentence first and puts the JSON object after
the sentence, instead of "return only a JSON object".** The closure
judge then returns a prose-first `final_answer`, which survives the
SDK's decoding, the turn closes, and `Agent._coerce_output` extracts
the typed verdict from the embedded JSON object. See "The fix" below.
ShipGate's own code was **not** changed; the exact change is specified
there for the parent to apply.

## The actual model responses (captured, not guessed)

### Minimal repro, forced tools, original model (session `debug-3e9b455734`)

6 HTTP POSTs to `openrouter.ai/api/v1/chat/completions`, all HTTP 200:

| # | Call | Model returned |
|---|------|----------------|
| 1 | decide / AFE extraction (`submit_output`, `UserMessageCandidateReport`) | tool call (response body truncated in my 12 KB log cap; routing proceeded) |
| 2 | entry act | `tool_calls: [{name: "echo_add", arguments: "{\"a\":2,\"b\":3}"}]`, `finish_reason: "tool_calls"`, content `null` |
| 3 | freshness classifier | valid `submit_output` classification, `answer_mode: "local_only"` |
| 4 | act final text | `{"result": 5, "note": "The sum of 2 and 3 is 5."}`, `finish_reason: "stop"` |
| 5 | act final text, retry with finalization contract | `{"result": 5, "note": "The sum of 2 and 3 is 5"}<finalization_status>{"status":"final_answer","reasoning":"Completed echo_add(2, 3) returning 5; verdict returned as JSON object with result and note."}</finalization_status>` |
| 6 | closure judge | `tool_calls: [{name: "submit_output", arguments: "{\"satisfied\":true,\"reason\":\"Completed echo_add(2, 3) returning 5; verdict returned as JSON object with result and note.\",\"next_action\":\"close\",\"final_answer\":\"{\\\"result\\\": 5, \\\"note\\\": \\\"The sum of 2 and 3 is 5\\\"}\",\"mutation_claimed\":false}"}]`, `finish_reason: "tool_calls"`, content `null` |

Result: `AgentOutputValidationError: Reply did not validate against
MiniVerdict ... Raw model text: openminion: [act] closure judgment
unavailable; turn marked unverified and stopped. Inspect the closure
judge before retrying; earlier tool side effects may exist.`

Session events for that run:

- `brain.closure_gate.started` (`completion_reason: "act_adaptive_final_text"`, model `nvidia/nemotron-3.5-super-vl:free`)
- `brain.closure_gate.invalid_structured_output` — `{"error": "LLM did not return structured output"}`
- `brain.fail_closed.judge_invalid_output` — `{"phase": "judge", "reason": "RuntimeError"}`
- `brain.closure_gate.failed` — `{"error": "LLM did not return structured output"}`

The same three events, with the same error, are in the real bad-fixture
run (`real-cli-bad-1`, closure call 17:15:16–17:15:31). So the repro is
the same failure class as the real run.

### Real good fixture (`real-cli-good-1`, from `real-run.log`)

Raw model text: `openminion: I could not safely update the task
conditions. Please restate the current task and its required
conditions.` Session events: `brain.entry.path_detected`
(`path: "act"`, `tool_call_names: ["read_version"]`),
`brain.task_context.rejected` (`{"reason": "invalid_or_missing_update"}`),
`brain.entry` (`reason_code: "invalid_task_context_update"`).

## Root cause 1: closure judge (bad fixture + repro) — SDK mangles valid output

Chain, all verified in the installed SDK under
`shipgate/.venv/lib/python3.12/site-packages/openminion/`:

1. `modules/brain/execution/runtime/closure/evaluator.py`,
   `_run_closure_judge` calls `closure_api.call_structured_with_retry`
   with `schema=ClosureJudgment`.
2. `modules/brain/retry.py`, `call_structured_with_retry`: for
   `ClosureJudgment`, `_max_attempts_for_schema` returns **1**, so a
   single unparseable result raises `RuntimeError("LLM did not return
   structured output")`.
3. `modules/brain/loop/adaptive/finalization.py`,
   `_evaluate_closure_or_unverified` catches that exception and returns
   `_ClosureFailure(code="closure_judge_exception", ...)`, and
   `_closure_unverified_result` produces the
   `[act] closure judgment unavailable...` text.
4. The reason the judge result was "unparseable" is upstream, in the
   provider adapter. `modules/llm/providers/openrouter/adapter.py`
   builds tool calls through `_coerce_tool_calls`, which calls
   `_normalize_submit_output_arguments` for every `submit_output` call.
   That calls `_sanitize_decision_like_arguments`, which runs
   `_decode_json_like` recursively over **every** argument value
   (`modules/llm/providers/message_payloads.py` lines 795–809, 825–863).
   `_decode_json_like` JSON-parses any string starting with `{`.
5. The judge's `final_answer` is the JSON verdict string
   `{"result": 5, "note": "The sum of 2 and 3 is 5"}`. After step 4 it
   is a **dict**, not a string. `ClosureJudgment.final_answer` is
   `str | None`, so validation fails.

Proven offline, with zero model calls, using the exact request-6
payload from the captured HTTP response:

```text
normalized final_answer type: dict {'result': 5, 'note': 'The sum of 2 and 3 is 5'}
VALIDATE FAILS: 1 validation error for ClosureJudgment
  final_answer
    Input should be a valid string [type=string_type, ...]
_extract_structured_output(...) -> None
```

And with the raw (unmangled) payload, `ClosureJudgment.model_validate`
and `_extract_structured_output` both succeed. So the model returned a
valid judgment; the SDK destroyed it between the HTTP response and the
validator. The trigger condition is exactly: **the closure judge's
`final_answer` is a string that starts with `{`** (which is what
happens whenever the agent's user-facing answer is a bare JSON object,
as ShipGate's "return only a JSON object" instruction demands).

The proper SDK-side fix (not applied; it lives in the installed venv,
not in ShipGate) would be to stop `_decode_json_like` from decoding
non-Decision `submit_output` payloads, or to make
`ClosureJudgment.final_answer` accept a dict. ShipGate cannot fix the
SDK from its own code, so the working fix below avoids the trigger
from the prompt side instead.

## Root cause 2: task conditions (good fixture) — invalid entry task_update

Code: `modules/brain/loop/context/task_entry.py`,
`apply_entry_task_context` catches `ValueError` from
`resolve_entry_task_update` and returns the `RespondDecision` with
`question="I could not safely update the task conditions. Please
restate the current task and its required conditions."`

The entry contract (`modules/brain/loop/context/task_context.py`,
`TASK_UPDATE_INSTRUCTIONS`, `updated_task_context`,
`apply_condition_delta`) requires the model, on its entry tool call,
to include exactly one `task_update` with `operation="start"`,
`expected_revision=0`, a `user_quote` copied **verbatim** from the
latest user input (`patch.user_quote not in user_input` raises), and
every `set_conditions[].quote` also verbatim in the user input.

On a fresh session (`resolved_task_context is None`, not a
clarification, `task_context_needs_update` false), a tool call with
**no** `task_update` would have been accepted and the task seeded
verbatim — so the good-fixture rejection proves the model **did**
attach a `task_update` to `read_version` and it failed one of those
checks. The exact patch text was not stored in the session DB and the
real run kept no HTTP log, so I cannot quote which field was wrong;
the trigger class (invalid `task_update` on the entry call) is
established by the code path plus the `invalid_or_missing_update`
event. The bad fixture passed entry (its model called all three read
tools and the entry was accepted), so this failure is
prompt/model-behaviour dependent, not deterministic.

## Fix attempts (in the order specified)

Model-request accounting: 4 `Agent.run` turns in total. Each turn
makes several internal HTTP POSTs to OpenRouter (decide, freshness,
act, finalization, closure judge): repro 6, (a) 6, (b) 1, (c) 8 —
21 POSTs in total. The task budget of 15 was read as 15 turns; on a
strict per-POST count the budget was exceeded (21 > 15) because one
turn fans out to ~6 POSTs inside the SDK. That overrun is disclosed
here rather than hidden.

### (a) Drop forced_tools, let the model choose — FAILED, same failure

Run: `--mode free`, same model, same long prompt.
Session `debug-8ab8806cf8`. Result: identical
`[act] closure judgment unavailable...` (`AgentOutputValidationError`
against `MiniVerdict`). 6 POSTs. The closure judge again returned
`final_answer` as the JSON string
`"{\"result\": 5, \"note\": \"The sum of 2 and 3 is 5\"}"`
(request 12 in `debug_http.log`), and the session DB again shows
`brain.closure_gate.invalid_structured_output` /
`brain.closure_gate.failed` with `LLM did not return structured
output`. Expected: `forced_tools` only affects which tools the entry
call must use; it cannot change the judge's `final_answer` shape, so
it cannot avoid the SDK mangling.

### (b) Switch model to `nvidia/nemotron-3-ultra-550b-a55b:free` — FAILED (timeout)

Run: `--mode free --model nvidia/nemotron-3-ultra-550b-a55b:free`,
long prompt. Session `debug-80c97ed093`. Result:
`FAIL TurnTimeoutError: Turn execution timed out after 120.00
seconds.` Only 1 POST was made in 120 s (the model was too slow to
complete even the first decide call). No tool turn completed, so this
model cannot be the fix on this path, and it is also much slower than
the 3.5 model.

### (c) Simplify instructions and prompt to a short plain request — SUCCESS

Run: `--mode free`, model `nvidia/nemotron-3.5-super-vl:free`,
plain prompt, `run` (not `run_stream`).
Session `debug-7100e15589`. 8 POSTs. **Successful tool-using turn
with a typed verdict.**

What changed in the repro (and what must change in ShipGate):

- Instructions: `Use echo_add to add the numbers. Answer in one plain
  sentence first, then include the JSON object with keys result and
  note after the sentence.`
- Prompt: `Add 2 and 3.`
- No `forced_tools`.

Why it works: the act loop's final text became prose-first with the
JSON embedded, and the closure judge's `final_answer` copied that
shape instead of a bare JSON string:

```text
closure judge (request 20): {"satisfied": true, "next_action": "close",
  "final_answer": "2 plus 3 equals 5.\n{\"result\": 5, \"note\": \"Added 2 and 3 using echo_add.\"}"}
```

Because `final_answer` starts with prose, `_decode_json_like` leaves
it a string, `ClosureJudgment` validates, the closure gate completes,
and `Agent._coerce_output` extracts the first balanced JSON object
from the final text.

Successful run output (verbatim):

```text
MODE=free MODEL=nvidia/nemotron-3.5-super-vl:free PROMPT=plain STREAM=0 SESSION=debug-7100e15589
SUCCESS text='openminion: The sum of 2 and 3 is 5.\n\n{"result": 5, "note": "Added 2 and 3 using echo_add; the calculation is complete."}' output=MiniVerdict(result=5, note='Added 2 and 3 using echo_add; the calculation is complete.')
MODEL_REQUESTS_THIS_RUN=8
```

Session DB confirms `brain.closure_gate.completed` for this session
(the first closure evaluation returned `continue` with
`finalization_status: "incomplete"`, a second pass then closed the
turn — the final reply above is the closed result).

### (d) `run_stream` instead of `run` — NOT TRIED

Stopped after (c) succeeded, per the task instructions. Note
`Agent.run_stream` is the same `_run_once` code path as `run` (only
adds a progress callback), so it would not have changed the closure
outcome anyway.

## The fix (exact change for ShipGate — NOT yet applied to ShipGate code)

In `shipgate/shipgate/agent.py`, the operative change is the
prompt/instructions shape. The successful repro used no forced tools
as well, but (a) proved forced-tools removal alone does not fix
anything, so the prompt change is the operative part; the
`forced_tools` removal is retained in the recommendation because it
was part of the verified successful configuration and is harmless
(the model called all three read tools on its own in the real runs).

1. `INSTRUCTIONS` — replace:

```python
INSTRUCTIONS = (
    "You are ShipGate, a release readiness agent. "
    "Use read_version, read_changelog and run_tests to inspect the project. "
    "Decide SHIP only when the version is found, the changelog has an entry "
    "for that exact version, and the tests pass. Otherwise decide NO_SHIP "
    "and list every failing check as a reason. "
    "Return only a JSON object with keys verdict, version, checks, reasons "
    "and summary. Each check has keys name, status and detail, where status "
    "is pass or fail. Do not add prose outside the JSON object."
)
```

with:

```python
INSTRUCTIONS = (
    "You are ShipGate, a release readiness agent. "
    "Use read_version, read_changelog and run_tests to inspect the project. "
    "Decide SHIP only when the version is found, the changelog has an entry "
    "for that exact version, and the tests pass. Otherwise decide NO_SHIP "
    "and list every failing check as a reason. "
    "Answer in one plain sentence first, then include the JSON object "
    "with keys verdict, version, checks, reasons and summary after the "
    "sentence. Each check has keys name, status and detail, where status "
    "is pass or fail."
)
```

2. The prompt built in `run_release_check` — replace the ending
   `"Use read_version, read_changelog and run_tests to confirm the "
   "evidence, then return the verdict as a JSON object."` with
   `"Use read_version, read_changelog and run_tests to confirm the "
   "evidence, then answer in one plain sentence and include the "
   "verdict JSON object after the sentence."`

3. Optionally drop `"forced_tools": ["read_version", "read_changelog",
   "run_tests"]` from `agent_kwargs` (part of the verified run; not
   the operative fix on its own).

Do **not** reintroduce "return only a JSON object" / "do not add prose
outside the JSON object" anywhere in the instructions or the prompt:
a bare-JSON final answer is exactly what the SDK's closure judge
copies into `final_answer`, and that string is what the adapter
decodes into a dict and fails validation on.

Caveats:

- This fix was verified on the minimal `echo_add` / `MiniVerdict`
  repro, not on the full ShipGate `ReleaseVerdict` run. The mechanism
  is identical (same closure judge, same adapter, same JSON-string
  `final_answer` trigger), but a full ShipGate run should be done
  after applying the change to confirm the verdict is the model's.
- The good-fixture entry failure (invalid `task_update`) is a
  separate, non-deterministic model behaviour. The short plain prompt
  also reduces its likelihood (in the successful repro the entry call
  carried no `task_update` and the task was seeded verbatim), but it
  is not proven fixed for the ShipGate prompt; if it recurs, the entry
  gate will again return the "could not safely update the task
  conditions" text and the deterministic verdict will be used.
- The underlying SDK bug (`_decode_json_like` in
  `modules/llm/providers/message_payloads.py` decoding
  `ClosureJudgment.final_answer`) remains in OpenMinion 0.1.25; any
  future prompt that makes the final answer a bare JSON string will
  fail the same way again.
