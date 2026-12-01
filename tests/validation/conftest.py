"""Shared fixtures for the devin-memory validation suite."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


WRAPPER = Path(__file__).resolve().parents[2] / "extensions/devin-memory/wrapper.py"


def _profile_cli(profile):
    def run(cwd, *args, ok=True):
        assert WRAPPER.is_file(), "Manual memory CLI has not been implemented"
        env = dict(os.environ, LOCALAPPDATA=str(profile), XDG_STATE_HOME=str(profile))
        proc = subprocess.run(
            [sys.executable, str(WRAPPER), "--json", *args],
            cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30,  # 10s proved insufficient under full-suite xdist load: Windows subprocess spawn contention (measured 2026-11-30, two intermittent TimeoutExpired at 10s, baseline invocation 0.14s)
        )
        data = json.loads(proc.stdout)
        assert (proc.returncode == 0) is ok, data
        assert data["ok"] is ok
        return data["result"] if ok else data["code"]

    return run


@pytest.fixture
def cli(tmp_path):
    profile = tmp_path / "local state"
    return _profile_cli(profile), profile


def _remember(run, root, key, filename, body, scope="global"):
    (root / filename).write_text(body, encoding="utf-8")
    return run(root, "remember", "--scope", scope, "--key", key, "--file", filename)
