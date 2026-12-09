# Real Model Run Log

Date: 2026-12-09. Model: `nvidia/nemotron-3.5-super-vl:free`
through OpenRouter, free tier only. Config: project local
`agents.json` under a scratch `OPENMINION_HOME`, never the global
user config. The key lived in the environment only and is not in
this repo.

Two earlier real runs on 2026-12-09 failed at the model step: the
closure judge marked both turns unverified. The root cause is in
`DEBUG.md`. The fix was a prompt change: answer in one plain
sentence first, then include the JSON object after the sentence,
instead of demanding a bare JSON object. The runs below are the
runs after that fix.

## Run 1: good fixture

Command:

```bash
.venv/bin/python -m shipgate check examples/good-project \
  --session-id real-fixed-good-1 \
  --config-path <scratch>/.openminion/agents.json \
  --model nvidia/nemotron-3.5-super-vl:free --timeout 300
```

Exit code: 0. Verdict: SHIP, version 0.2.0.

Key output lines:

```text
Verdict: SHIP for version 0.2.0
Session: real-fixed-good-1
Verdict source: model reply, validated as ReleaseVerdict.
Report saved: examples/good-project/RELEASE_REPORT.md
```

The report write went through the interactive approval prompt
("Allow this exact action? [yes/no]") and was approved. The model
called the read tools on its own and returned the typed verdict;
no deterministic fallback was used. One cosmetic wart in that run:
the model copied tool output text into the check detail fields, so
a detail read "Version: version: 0.2.0". Fixed after this run:
ShipGate now strips a leading "<check name>:" prefix from model
verdict details before the report is saved. The verdict itself was
correct.

## Run 2: bad fixture

Command:

```bash
.venv/bin/python -m shipgate check examples/bad-project \
  --session-id real-fixed-bad-1 \
  --config-path <scratch>/.openminion/agents.json \
  --model nvidia/nemotron-3.5-super-vl:free --timeout 300
```

Exit code: 1. Verdict: NO_SHIP, version 0.3.0.

Key output lines:

```text
Verdict: NO_SHIP for version 0.3.0
Session: real-fixed-bad-1
Verdict source: model reply, validated as ReleaseVerdict.
Report saved: examples/bad-project/RELEASE_REPORT.md
```

The model found both failing checks on its own: no changelog
entry for 0.3.0 and a failing test suite (0 passed, 1 failed).
The report write went through the same approval prompt.

## Run 3: ShipGate checks its own repo (self check)

Command:

```bash
.venv/bin/python -m shipgate check . \
  --session-id self-check-1 \
  --config-path <scratch>/.openminion/agents.json \
  --model nvidia/nemotron-3.5-super-vl:free --timeout 300 --auto-approve
```

Exit code: 1. Verdict: NO_SHIP, version unknown.

Key output lines:

```text
Verdict: NO_SHIP for version unknown
Session: self-check-1
Verdict source: deterministic checks from the read tools.
Report saved: RELEASE_REPORT.md (removed from the repo after the run)
```

What the run showed:

- The repo has no pyproject.toml, VERSION file or CHANGELOG.md,
  so the version and changelog checks fail by design. The test
  check also fails: pytest pointed at the whole repo collects the
  intentionally failing bad fixture
  (`examples/bad-project/test_bad.py` asserts `1 + 1 == 3`), so
  the suite reports 23 passed, 1 failed. ShipGate checking its own
  repo can never report tests passing while that fixture exists.
  The verdict itself is correct.
- The model step failed the same way as the unfixed runs: the
  closure judge marked the turn unverified
  (`brain.closure_gate.invalid_structured_output`,
  `brain.closure_gate.failed` in the session DB), so the
  deterministic verdict was used. The prose first prompt did not
  prevent a recurrence. This is the bug filed upstream as
  openminion/openminion#1050, with the fix proposed in PR #1053.
- The new check detail cleaning was not exercised by a model
  verdict in this run, because the model verdict failed
  validation; it is covered by the unit tests added with the fix.

## Budget

Free tier allows 50 model requests per day. After both runs the
key showed 46 used and 4 remaining, so no further model runs were
done that day. All runs were free; nothing was spent.

On 9 Dec the allowance had reset to 50. The self check run used 7
free requests, leaving 43 remaining.
