"""End to end tests with the credential free echo provider.

The echo provider returns a plain echo and never calls tools, so the
model step cannot produce a typed verdict here. These tests assert the
parts the echo provider does prove: a run returns with a session id,
the deterministic verdict is correct, and the approval callback is
invoked for save_report before any file is written.
"""

from pathlib import Path

from openminion import Agent

from shipgate.agent import make_approval_callback, run_release_check
from shipgate.tools import read_version, run_tests


def test_echo_run_returns_session_id(echo_config_path):
    with Agent(
        instructions="Answer in one sentence.",
        tools=[read_version],
        forced_tools=["read_version"],
        session_id="echo-direct-test",
        config_path=echo_config_path,
    ) as agent:
        result = agent.run("Check the version.", timeout_seconds=120)
    assert result.session_id == "echo-direct-test"
    assert result.run_state == "completed"
    assert "Check the version." in result.text


def test_full_check_good_fixture_echo(echo_config_path, good_project):
    calls: list[dict] = []

    def recording_callback(tool_name, args, approval_id):
        calls.append({"tool_name": tool_name, "args": args, "approval_id": approval_id})
        return True

    outcome = run_release_check(
        good_project,
        session_id="echo-good-1",
        config_path=echo_config_path,
        approval_callback=recording_callback,
    )
    assert outcome["session_id"] == "echo-good-1"
    assert outcome["verdict"].verdict == "SHIP"
    assert outcome["verdict"].version == "0.2.0"
    save_calls = [c for c in calls if c["tool_name"] == "save_report"]
    assert save_calls, "approval callback was never invoked for save_report"
    assert outcome["report_saved"] is True
    report = Path(good_project) / "RELEASE_REPORT.md"
    assert report.is_file()
    assert "Verdict: SHIP" in report.read_text(encoding="utf-8")


def test_full_check_bad_fixture_echo(echo_config_path, bad_project):
    calls: list[dict] = []

    def recording_callback(tool_name, args, approval_id):
        calls.append({"tool_name": tool_name, "args": args, "approval_id": approval_id})
        return True

    outcome = run_release_check(
        bad_project,
        session_id="echo-bad-1",
        config_path=echo_config_path,
        approval_callback=recording_callback,
    )
    assert outcome["session_id"] == "echo-bad-1"
    assert outcome["verdict"].verdict == "NO_SHIP"
    assert outcome["verdict"].version == "0.3.0"
    assert any(c["tool_name"] == "save_report" for c in calls)
    assert outcome["report_saved"] is True
    report = Path(bad_project) / "RELEASE_REPORT.md"
    assert "Verdict: NO_SHIP" in report.read_text(encoding="utf-8")


def test_approval_callback_denied_when_operator_says_no(capsys):
    callback = make_approval_callback(input_fn=lambda prompt: "no")
    assert callback("save_report", {"project_dir": "/tmp/x"}, "id-1") is False
    out = capsys.readouterr().out
    assert "save_report" in out
    assert "id-1" in out


def test_approval_callback_allows_on_yes(capsys):
    callback = make_approval_callback(input_fn=lambda prompt: "yes")
    assert callback("save_report", {"project_dir": "/tmp/x"}, "id-2") is True
    assert "save_report" in capsys.readouterr().out


def test_approval_callback_auto_approve_prints_notice(capsys):
    callback = make_approval_callback(auto_approve=True)
    assert callback("save_report", {"project_dir": "/tmp/x"}, "id-3") is True
    out = capsys.readouterr().out
    assert "AUTO APPROVE" in out
    assert "save_report" in out


def test_denied_save_writes_no_report(echo_config_path, good_project):
    outcome = run_release_check(
        good_project,
        session_id="echo-deny-1",
        config_path=echo_config_path,
        approval_callback=lambda name, args, approval_id: False,
    )
    assert outcome["verdict"].verdict == "SHIP"
    assert outcome["report_saved"] is False
    assert not (Path(good_project) / "RELEASE_REPORT.md").exists()
