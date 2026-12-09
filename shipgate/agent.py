"""ShipGate agent: inspect a project, decide SHIP or NO SHIP, save a report.

The agent runs in two layers. First it gathers evidence with the read
tools directly, so the verdict never depends on a model reply alone.
Then it asks the model, through the OpenMinion Agent, to confirm the
verdict from the same evidence and return a typed ReleaseVerdict. If
the model reply cannot be validated, the deterministic verdict stands
and the failure is printed instead of hidden.

The echo provider never calls tools and never triggers approval, so in
echo runs the model step returns a plain echo and the deterministic
verdict is used. The write step still goes through the approval
callback explicitly, so the approval gate is exercised in every run.
"""

import uuid
from typing import Any, Callable

from openminion import (
    Agent,
    AgentOutputValidationError,
    ProviderError,
    TurnTimeoutError,
)

from shipgate.models import CheckResult, ReleaseVerdict
from shipgate.tools import (
    _read_version_value,
    read_changelog,
    read_version,
    run_tests,
    save_report,
)

DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"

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


def decide_verdict(
    version: str | None,
    changelog_ok: bool,
    changelog_detail: str,
    tests_passed: bool,
    tests_passed_count: int,
    tests_failed_count: int,
    tests_detail: str,
) -> ReleaseVerdict:
    """Build the verdict from evidence. SHIP needs all three checks to pass."""
    checks: list[CheckResult] = []
    reasons: list[str] = []

    if version:
        checks.append(
            CheckResult(name="version", status="pass", detail=f"version {version} found")
        )
    else:
        checks.append(
            CheckResult(name="version", status="fail", detail="no version found")
        )
        reasons.append("No version found in pyproject.toml or VERSION file.")

    if version and changelog_ok:
        checks.append(
            CheckResult(name="changelog", status="pass", detail=changelog_detail)
        )
    else:
        checks.append(
            CheckResult(name="changelog", status="fail", detail=changelog_detail)
        )
        if version:
            reasons.append(f"CHANGELOG.md has no entry for version {version}.")
        else:
            reasons.append("CHANGELOG.md could not be checked without a version.")

    if tests_passed:
        checks.append(
            CheckResult(
                name="tests",
                status="pass",
                detail=f"{tests_passed_count} passed, {tests_failed_count} failed",
            )
        )
    else:
        checks.append(
            CheckResult(
                name="tests",
                status="fail",
                detail=f"{tests_passed_count} passed, {tests_failed_count} failed. {tests_detail}",
            )
        )
        reasons.append(
            f"Test suite failed: {tests_failed_count} failed, {tests_passed_count} passed."
        )

    verdict = "SHIP" if not reasons else "NO_SHIP"
    version_text = version or "unknown"
    if verdict == "SHIP":
        summary = (
            f"Version {version_text} is ready to ship: "
            f"{tests_passed_count} tests passed and the changelog covers it."
        )
    else:
        summary = f"Version {version_text} is not ready to ship: " + "; ".join(reasons)
    return ReleaseVerdict(
        verdict=verdict,
        version=version_text,
        checks=checks,
        reasons=reasons,
        summary=summary,
    )


def clean_model_check_details(verdict: ReleaseVerdict) -> ReleaseVerdict:
    """Strip tool output prefixes the model copies into check details.

    The model sees tool output lines such as "version: 0.2.0" and
    copies them verbatim into a check detail, so the report reads
    "version: pass (version: 0.2.0)". The report already prints the
    check name, so a leading "<name>:" prefix is redundant. Strip it,
    repeatedly since the model sometimes doubles it, and keep the rest.
    Details without the prefix are left untouched.
    """
    cleaned: list[CheckResult] = []
    for check in verdict.checks:
        detail = check.detail.strip()
        prefix = f"{check.name.strip().lower()}:"
        while detail.lower().startswith(prefix):
            detail = detail[len(prefix):].strip()
        cleaned.append(
            CheckResult(name=check.name, status=check.status, detail=detail)
        )
    return ReleaseVerdict(
        verdict=verdict.verdict,
        version=verdict.version,
        checks=cleaned,
        reasons=verdict.reasons,
        summary=verdict.summary,
    )


def render_report(verdict: ReleaseVerdict) -> str:
    """Render the verdict as a markdown release report."""
    lines = [
        "# Release Report",
        "",
        f"Verdict: {verdict.verdict}",
        f"Version: {verdict.version}",
        "",
        "## Checks",
        "",
    ]
    for check in verdict.checks:
        lines.append(f"- {check.name}: {check.status} ({check.detail})")
    lines.append("")
    lines.append("## Reasons")
    lines.append("")
    if verdict.reasons:
        for reason in verdict.reasons:
            lines.append(f"- {reason}")
    else:
        lines.append("- None. All checks passed.")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(verdict.summary)
    lines.append("")
    return "\n".join(lines)


def make_approval_callback(
    auto_approve: bool = False,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[..., Any] = print,
) -> Callable[[str, dict, str], bool]:
    """Build an approval callback that prints the exact pending action.

    With auto approve on, it prints that auto approve was used and allows
    the action. Otherwise it asks the operator on stdin and allows only
    an explicit yes.
    """

    def callback(tool_name: str, args: dict, approval_id: str) -> bool:
        output_fn("Pending approval:")
        output_fn(f"  tool: {tool_name}")
        output_fn(f"  approval id: {approval_id}")
        output_fn(f"  args: {args}")
        if auto_approve:
            output_fn("AUTO APPROVE ENABLED: auto approve was used for this action.")
            return True
        answer = input_fn("Allow this exact action? [yes/no] ")
        return answer.strip().lower() in {"yes", "y"}

    return callback


def _parse_test_counts(tests_text: str) -> tuple[bool, int, int]:
    """Parse pass and fail counts out of the run_tests summary line."""
    import re

    passed = 0
    failed = 0
    first_line = tests_text.splitlines()[0] if tests_text else ""
    passed_match = re.search(r"(\d+) passed", first_line)
    if passed_match:
        passed = int(passed_match.group(1))
    failed_match = re.search(r"(\d+) failed", first_line)
    if failed_match:
        failed = int(failed_match.group(1))
    return ("tests: passed" in first_line, passed, failed)


def run_release_check(
    project_dir: str,
    *,
    session_id: str | None = None,
    config_path: str | None = None,
    model: str | None = None,
    auto_approve: bool = False,
    timeout_seconds: float = 120,
    approval_callback: Callable[[str, dict, str], bool] | None = None,
    input_fn: Callable[[str], str] = input,
) -> dict:
    """Run one release check and return the verdict plus run facts.

    Returns a dict with keys: verdict, session_id, report_path,
    report_saved, approval_calls, model_verdict_used, agent_text,
    agent_error.
    """
    session_id = session_id or f"shipgate-{uuid.uuid4().hex[:12]}"
    approval_calls: list[dict] = []
    runtime_saved_report = False

    if approval_callback is None:
        approval_callback = make_approval_callback(
            auto_approve=auto_approve, input_fn=input_fn
        )

    def recording_callback(tool_name: str, args: dict, approval_id: str) -> bool:
        nonlocal runtime_saved_report
        approval_calls.append(
            {"tool_name": tool_name, "args": args, "approval_id": approval_id}
        )
        if tool_name == "save_report":
            runtime_saved_report = True
        return approval_callback(tool_name, args, approval_id)

    # Layer 1: gather evidence directly with the read tools.
    version_text = read_version(project_dir)
    version = _read_version_value(project_dir)
    changelog_text = read_changelog(project_dir, version or "")
    changelog_ok = changelog_text.startswith("changelog: entry found")
    tests_text = run_tests(project_dir)
    tests_passed, tests_passed_count, tests_failed_count = _parse_test_counts(
        tests_text
    )
    deterministic = decide_verdict(
        version,
        changelog_ok,
        changelog_text.splitlines()[0] if changelog_text else "",
        tests_passed,
        tests_passed_count,
        tests_failed_count,
        tests_text.splitlines()[0] if tests_text else "",
    )

    # Layer 2: ask the model to decide from the same evidence.
    prompt = (
        f"Check the project at {project_dir} for release readiness. "
        f"Evidence gathered so far. Version: {version_text}. "
        f"Changelog: {changelog_text.splitlines()[0] if changelog_text else 'unknown'}. "
        f"Tests: {tests_text.splitlines()[0] if tests_text else 'unknown'}. "
        "Use read_version, read_changelog and run_tests to confirm the "
        "evidence, then answer in one plain sentence and include the "
        "verdict JSON object after the sentence."
    )
    verdict = deterministic
    model_verdict_used = False
    agent_text = ""
    agent_error: str | None = None
    agent_kwargs: dict = {
        "instructions": INSTRUCTIONS,
        "output_type": ReleaseVerdict,
        "tools": [read_version, read_changelog, run_tests, save_report],
        "session_id": session_id,
        "config_path": config_path,
    }
    if model is not None:
        # The echo provider rejects runtime model overrides, so only
        # pass a model when the caller asked for one explicitly.
        agent_kwargs["model"] = model
    try:
        with Agent(**agent_kwargs) as agent:
            result = agent.run(
                prompt,
                timeout_seconds=timeout_seconds,
                approval_callback=recording_callback,
            )
            agent_text = result.text
            if result.thread_id:
                print(f"Run paused on thread {result.thread_id}; no resume attempted.")
            if isinstance(result.output, ReleaseVerdict):
                verdict = clean_model_check_details(result.output)
                model_verdict_used = True
    except AgentOutputValidationError as exc:
        agent_error = f"AgentOutputValidationError: {exc}"
        print(agent_error)
        print(f"Raw model text: {exc.raw_text}")
        print("Using the deterministic verdict from the read tools instead.")
    except ProviderError as exc:
        agent_error = f"ProviderError: {exc.code}: {exc.message}"
        print(agent_error)
        print("Using the deterministic verdict from the read tools instead.")
    except TurnTimeoutError as exc:
        agent_error = f"TurnTimeoutError: {exc}"
        print(agent_error)
        print("Using the deterministic verdict from the read tools instead.")

    # Layer 3: save the report, gated by approval.
    report_markdown = render_report(verdict)
    report_path = f"{project_dir}/RELEASE_REPORT.md"
    report_saved = False
    if runtime_saved_report:
        # The model already called save_report through the runtime, and
        # the approval callback already approved it above.
        report_saved = True
    else:
        approval_id = f"shipgate-save-{uuid.uuid4().hex[:8]}"
        approval_calls.append(
            {
                "tool_name": "save_report",
                "args": {"project_dir": project_dir, "report_markdown": report_markdown},
                "approval_id": approval_id,
            }
        )
        allowed = approval_callback(
            "save_report",
            {"project_dir": project_dir, "report_markdown": report_markdown},
            approval_id,
        )
        if allowed:
            save_report(project_dir, report_markdown)
            report_saved = True
        else:
            print("Report save denied by the operator; no file was written.")

    return {
        "verdict": verdict,
        "session_id": session_id,
        "report_path": report_path,
        "report_saved": report_saved,
        "approval_calls": approval_calls,
        "model_verdict_used": model_verdict_used,
        "agent_text": agent_text,
        "agent_error": agent_error,
    }
