"""ShipGate tools: read only evidence gathering plus one gated write."""

import re
import subprocess
import sys
import tomllib
from pathlib import Path

from openminion import tool

TEST_TIMEOUT_SECONDS = 120
TAIL_LINES = 30


def _read_version_value(project_dir: str) -> str | None:
    root = Path(project_dir)
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, OSError):
            data = {}
        version = data.get("project", {}).get("version")
        if isinstance(version, str) and version.strip():
            return version.strip()
    version_file = root / "VERSION"
    if version_file.is_file():
        text = version_file.read_text(encoding="utf-8").strip()
        if text:
            return text.splitlines()[0].strip()
    return None


@tool(min_scope="READ_ONLY", idempotent=True)
def read_version(project_dir: str) -> str:
    """Read the project version from pyproject.toml or a VERSION file."""
    version = _read_version_value(project_dir)
    if version is None:
        return "version: not found"
    return f"version: {version}"


@tool(min_scope="READ_ONLY", idempotent=True)
def read_changelog(project_dir: str, version: str) -> str:
    """Read CHANGELOG.md and report whether it has an entry for version."""
    changelog = Path(project_dir) / "CHANGELOG.md"
    if not changelog.is_file():
        return "changelog: missing CHANGELOG.md file"
    text = changelog.read_text(encoding="utf-8")
    lines = text.splitlines()
    entry_lines: list[str] = []
    in_entry = False
    for line in lines:
        if line.startswith("## "):
            if version in line:
                in_entry = True
                entry_lines.append(line)
                continue
            if in_entry:
                break
        elif in_entry:
            entry_lines.append(line)
    if in_entry and entry_lines:
        entry = "\n".join(entry_lines).strip()
        return f"changelog: entry found for version {version}\n{entry}"
    return f"changelog: no entry found for version {version}"


@tool(min_scope="READ_ONLY", idempotent=True)
def run_tests(project_dir: str) -> str:
    """Run the project test suite and report pass and fail counts."""
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", str(project_dir)],
            capture_output=True,
            text=True,
            timeout=TEST_TIMEOUT_SECONDS,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return "tests: timed out after 120 seconds"
    except OSError as exc:
        return f"tests: could not start pytest: {exc}"
    tail = "\n".join(output.strip().splitlines()[-TAIL_LINES:])
    passed = 0
    failed = 0
    passed_match = re.search(r"(\d+) passed", output)
    if passed_match:
        passed = int(passed_match.group(1))
    failed_match = re.search(r"(\d+) failed", output)
    if failed_match:
        failed = int(failed_match.group(1))
    status = "passed" if proc.returncode == 0 else "failed"
    return f"tests: {status}, {passed} passed, {failed} failed\n{tail}"


@tool(min_scope="WRITE_SAFE", idempotent=False)
def save_report(project_dir: str, report_markdown: str) -> str:
    """Write the verdict report to RELEASE_REPORT.md in the project dir.

    Declared WRITE_SAFE with idempotent False, so the default policy
    requires operator confirmation before this tool runs. Never call
    it without going through the approval callback first.
    """
    path = Path(project_dir) / "RELEASE_REPORT.md"
    path.write_text(report_markdown, encoding="utf-8")
    return f"report written to {path}"
