"""Unit tests for the deterministic verdict rules."""

from shipgate.agent import decide_verdict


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
