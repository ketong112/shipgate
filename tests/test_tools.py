"""Unit tests for the ShipGate tools. No model and no API key needed."""

from pathlib import Path

from shipgate.tools import read_changelog, read_version, run_tests, save_report


def test_read_version_from_pyproject(tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.4.2"\n', encoding="utf-8"
    )
    assert read_version(str(tmp_path)) == "version: 1.4.2"


def test_read_version_from_version_file(tmp_path):
    (tmp_path / "VERSION").write_text("2.0.0\n", encoding="utf-8")
    assert read_version(str(tmp_path)) == "version: 2.0.0"


def test_read_version_missing(tmp_path):
    assert read_version(str(tmp_path)) == "version: not found"


def test_read_changelog_entry_found(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## 0.2.0\n\n- Shipped the thing.\n\n## 0.1.0\n\n- First release.\n",
        encoding="utf-8",
    )
    result = read_changelog(str(tmp_path), "0.2.0")
    assert "entry found for version 0.2.0" in result
    assert "Shipped the thing." in result


def test_read_changelog_entry_missing(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## 0.1.0\n\n- First release.\n", encoding="utf-8"
    )
    result = read_changelog(str(tmp_path), "0.3.0")
    assert "no entry found for version 0.3.0" in result


def test_read_changelog_file_missing(tmp_path):
    assert "missing" in read_changelog(str(tmp_path), "0.1.0")


def test_run_tests_passing(good_project):
    result = run_tests(good_project)
    assert "tests: passed" in result
    assert "1 passed" in result


def test_run_tests_failing(bad_project):
    result = run_tests(bad_project)
    assert "tests: failed" in result
    assert "1 failed" in result


def test_save_report_writes_file(tmp_path):
    message = save_report(str(tmp_path), "# Report\n\nVerdict: SHIP\n")
    path = Path(tmp_path) / "RELEASE_REPORT.md"
    assert path.is_file()
    assert "Verdict: SHIP" in path.read_text(encoding="utf-8")
    assert "RELEASE_REPORT.md" in message
