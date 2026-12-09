"""Unit tests for the deterministic verdict rules."""

from shipgate.agent import clean_model_check_details, decide_verdict
from shipgate.models import CheckResult, ReleaseVerdict


def test_ship_when_all_checks_pass():
    verdict = decide_verdict(
        "0.2.0", True, "changelog: entry found for version 0.2.0",
        True, 3, 0, "tests: passed, 3 passed, 0 failed",
    )
    assert verdict.verdict == "SHIP"
    assert verdict.version == "0.2.0"
    assert verdict.reasons == []
    assert all(check.status == "pass" for check in verdict.checks)


def test_no_ship_when_changelog_entry_missing():
    verdict = decide_verdict(
        "0.3.0", False, "changelog: no entry found for version 0.3.0",
        True, 1, 0, "tests: passed, 1 passed, 0 failed",
    )
    assert verdict.verdict == "NO_SHIP"
    assert any("0.3.0" in reason for reason in verdict.reasons)
    assert verdict.checks[1].status == "fail"


def test_no_ship_when_tests_fail():
    verdict = decide_verdict(
        "0.3.0", True, "changelog: entry found for version 0.3.0",
        False, 0, 1, "tests: failed, 0 passed, 1 failed",
    )
    assert verdict.verdict == "NO_SHIP"
    assert verdict.checks[2].status == "fail"


def test_no_ship_when_version_missing():
    verdict = decide_verdict(
        None, False, "changelog: no entry found for version ",
        False, 0, 0, "tests: failed, 0 passed, 0 failed",
    )
    assert verdict.verdict == "NO_SHIP"
    assert verdict.version == "unknown"
    assert len(verdict.reasons) == 3


def test_model_check_detail_prefix_stripped():
    verdict = ReleaseVerdict(
        verdict="SHIP",
        version="0.2.0",
        checks=[
            CheckResult(name="version", status="pass", detail="Version: version: 0.2.0"),
            CheckResult(name="tests", status="pass", detail="tests: 3 passed, 0 failed"),
        ],
        reasons=[],
        summary="Ready.",
    )
    cleaned = clean_model_check_details(verdict)
    assert cleaned.checks[0].detail == "0.2.0"
    assert cleaned.checks[1].detail == "3 passed, 0 failed"


def test_model_check_detail_without_prefix_untouched():
    verdict = ReleaseVerdict(
        verdict="SHIP",
        version="0.2.0",
        checks=[
            CheckResult(name="version", status="pass", detail="version 0.2.0 found"),
        ],
        reasons=[],
        summary="Ready.",
    )
    cleaned = clean_model_check_details(verdict)
    assert cleaned.checks[0].detail == "version 0.2.0 found"
