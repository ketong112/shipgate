"""Shared test fixtures: a credential free echo provider config."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def echo_config_path(tmp_path_factory):
    """Create one echo provider config under a temp OPENMINION_HOME."""
    home = tmp_path_factory.mktemp("openminion-home")
    env = dict(os.environ)
    env["OPENMINION_HOME"] = str(home)
    openminion_bin = shutil.which("openminion")
    if openminion_bin:
        cmd = [openminion_bin, "config", "init", "--provider", "echo", "--force"]
    else:
        cmd = [sys.executable, "-m", "openminion", "config", "init", "--provider", "echo", "--force"]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    config = home / ".openminion" / "agents.json"
    assert config.is_file()
    return str(config)


@pytest.fixture()
def good_project(tmp_path):
    """Copy the good fixture project into a temp dir."""
    dest = tmp_path / "good-project"
    shutil.copytree(REPO_ROOT / "examples" / "good-project", dest)
    report = dest / "RELEASE_REPORT.md"
    if report.exists():
        report.unlink()
    return str(dest)


@pytest.fixture()
def bad_project(tmp_path):
    """Copy the bad fixture project into a temp dir."""
    dest = tmp_path / "bad-project"
    shutil.copytree(REPO_ROOT / "examples" / "bad-project", dest)
    report = dest / "RELEASE_REPORT.md"
    if report.exists():
        report.unlink()
    return str(dest)
