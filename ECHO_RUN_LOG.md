# Echo Run Log

Date: 2026-12-09. Provider: echo, credential free. Config: project
local `.openminion/agents.json` created with
`openminion config init --provider echo --force` under
`OPENMINION_HOME` set to the shipgate project dir.

Note: an earlier pair of echo runs exposed a real bug. The changelog
check used `"entry found" in text`, which is true inside the string
`no entry found`, so the bad fixture first showed the changelog check
as pass. The check now uses `startswith("changelog: entry found")`.
The runs below are the final runs after that fix. The test suite was
also rerun after the fix: 20 passed.

## Run 1: good fixture

Command:

```bash
.venv/bin/python -m shipgate check examples/good-project --auto-approve --session-id echo-cli-good-2 --config-path .openminion/agents.json
```

Exit code: 0. Verdict: SHIP, version 0.2.0.

Output:

```
AUTO APPROVE ENABLED: report writes are approved without asking.
Using OpenMinion config: .openminion/agents.json
AgentOutputValidationError: Reply did not validate against ReleaseVerdict: 1 validation error for ReleaseVerdict
  Invalid JSON: expected value at line 1 column 1 [type=json_invalid, input_value='openminion: Check the pr...rdict as a JSON object.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.14/v/json_invalid
Raw model text: openminion: Check the project at /home/hatch/workspace/cortensor-hack5/shipgate/examples/good-project for release readiness. Evidence gathered so far. Version: version: 0.2.0. Changelog: changelog: entry found for version 0.2.0. Tests: tests: passed, 1 passed, 0 failed. Use read_version, read_changelog and run_tests to confirm the evidence, then return the verdict as a JSON object.
Using the deterministic verdict from the read tools instead.
Pending approval:
  tool: save_report
  approval id: shipgate-save-b095e5f6
  args: {'project_dir': '/home/hatch/workspace/cortensor-hack5/shipgate/examples/good-project', 'report_markdown': '# Release Report\n\nVerdict: SHIP\nVersion: 0.2.0\n\n## Checks\n\n- version: pass (version 0.2.0 found)\n- changelog: pass (changelog: entry found for version 0.2.0)\n- tests: pass (1 passed, 0 failed)\n\n## Reasons\n\n- None. All checks passed.\n\n## Summary\n\nVersion 0.2.0 is ready to ship: 1 tests passed and the changelog covers it.\n'}
AUTO APPROVE ENABLED: auto approve was used for this action.
{
  "verdict": "SHIP",
  "version": "0.2.0",
  "checks": [
    {
      "name": "version",
      "status": "pass",
      "detail": "version 0.2.0 found"
    },
    {
      "name": "changelog",
      "status": "pass",
      "detail": "changelog: entry found for version 0.2.0"
    },
    {
      "name": "tests",
      "status": "pass",
      "detail": "1 passed, 0 failed"
    }
  ],
  "reasons": [],
  "summary": "Version 0.2.0 is ready to ship: 1 tests passed and the changelog covers it."
}
Verdict: SHIP for version 0.2.0
Version 0.2.0 is ready to ship: 1 tests passed and the changelog covers it.
Session: echo-cli-good-2
Verdict source: deterministic checks from the read tools.
Agent note: AgentOutputValidationError: Reply did not validate against ReleaseVerdict: 1 validation error for ReleaseVerdict
  Invalid JSON: expected value at line 1 column 1 [type=json_invalid, input_value='openminion: Check the pr...rdict as a JSON object.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.14/v/json_invalid
Report saved: /home/hatch/workspace/cortensor-hack5/shipgate/examples/good-project/RELEASE_REPORT.md
```

## Run 2: bad fixture

Command:

```bash
.venv/bin/python -m shipgate check examples/bad-project --auto-approve --session-id echo-cli-bad-2 --config-path .openminion/agents.json
```

Exit code: 1. Verdict: NO_SHIP, version 0.3.0.

Output:

```
AUTO APPROVE ENABLED: report writes are approved without asking.
Using OpenMinion config: .openminion/agents.json
AgentOutputValidationError: Reply did not validate against ReleaseVerdict: 1 validation error for ReleaseVerdict
  Invalid JSON: expected value at line 1 column 1 [type=json_invalid, input_value='openminion: Check the pr...rdict as a JSON object.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.14/v/json_invalid
Raw model text: openminion: Check the project at /home/hatch/workspace/cortensor-hack5/shipgate/examples/bad-project for release readiness. Evidence gathered so far. Version: version: 0.3.0. Changelog: changelog: no entry found for version 0.3.0. Tests: tests: failed, 0 passed, 1 failed. Use read_version, read_changelog and run_tests to confirm the evidence, then return the verdict as a JSON object.
Using the deterministic verdict from the read tools instead.
Pending approval:
  tool: save_report
  approval id: shipgate-save-a6c402fc
  args: {'project_dir': '/home/hatch/workspace/cortensor-hack5/shipgate/examples/bad-project', 'report_markdown': '# Release Report\n\nVerdict: NO_SHIP\nVersion: 0.3.0\n\n## Checks\n\n- version: pass (version 0.3.0 found)\n- changelog: fail (changelog: no entry found for version 0.3.0)\n- tests: fail (0 passed, 1 failed. tests: failed, 0 passed, 1 failed)\n\n## Reasons\n\n- CHANGELOG.md has no entry for version 0.3.0.\n- Test suite failed: 1 failed, 0 passed.\n\n## Summary\n\nVersion 0.3.0 is not ready to ship: CHANGELOG.md has no entry for version 0.3.0.; Test suite failed: 1 failed, 0 passed.\n'}
AUTO APPROVE ENABLED: auto approve was used for this action.
{
  "verdict": "NO_SHIP",
  "version": "0.3.0",
  "checks": [
    {
      "name": "version",
      "status": "pass",
      "detail": "version 0.3.0 found"
    },
    {
      "name": "changelog",
      "status": "fail",
      "detail": "changelog: no entry found for version 0.3.0"
    },
    {
      "name": "tests",
      "status": "fail",
      "detail": "0 passed, 1 failed. tests: failed, 0 passed, 1 failed"
    }
  ],
  "reasons": [
    "CHANGELOG.md has no entry for version 0.3.0.",
    "Test suite failed: 1 failed, 0 passed."
  ],
  "summary": "Version 0.3.0 is not ready to ship: CHANGELOG.md has no entry for version 0.3.0.; Test suite failed: 1 failed, 0 passed."
}
Verdict: NO_SHIP for version 0.3.0
Version 0.3.0 is not ready to ship: CHANGELOG.md has no entry for version 0.3.0.; Test suite failed: 1 failed, 0 passed.
Session: echo-cli-bad-2
Verdict source: deterministic checks from the read tools.
Agent note: AgentOutputValidationError: Reply did not validate against ReleaseVerdict: 1 validation error for ReleaseVerdict
  Invalid JSON: expected value at line 1 column 1 [type=json_invalid, input_value='openminion: Check the pr...rdict as a JSON object.', input_type=str]
    For further information visit https://errors.pydantic.dev/2.14/v/json_invalid
Report saved: /home/hatch/workspace/cortensor-hack5/shipgate/examples/bad-project/RELEASE_REPORT.md
```

## What the echo runs prove, and what they do not

Proved: config loads from a project local path, sessions carry the
explicit id, the read tools return correct evidence, the verdict
rules are correct for both fixtures, the validation error is printed
with the raw echo text, the approval callback prints the exact
pending save action and auto approve allows it, and the report file
is written for both verdicts.

Not proved: model selected tool use, model produced typed output,
and runtime triggered approval. The echo provider returns
`openminion: <message>` and never calls tools. Those three need the
real model run, which is pending.
