"""Process-contract tests for the computer-use terminal CLI."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TERMINAL = ROOT / "extensions" / "computer-use" / "terminal.py"


def _isolated_env(tmp_path):
    env = os.environ.copy()
    for key in ("TEMP", "TMP", "TMPDIR"):
        env[key] = str(tmp_path)
    return env


def test_info_no_binding_is_ok_false_and_nonzero(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(TERMINAL), "info"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=_isolated_env(tmp_path), timeout=15)
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert payload["error"] == "no_binding"
    assert proc.returncode != 0


def test_read_no_binding_is_ok_false_and_nonzero(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(TERMINAL), "read"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=_isolated_env(tmp_path), timeout=15)
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert payload["error"] == "no_binding"
    assert proc.returncode != 0


def test_payload_branches_use_exit_sensitive_emitter():
    src = TERMINAL.read_text(encoding="utf-8")
    # One raw print belongs to fail(); one to _emit(). All normal payload
    # branches must use _emit so top-level ok:false controls the exit code.
    assert src.count("print(_dumps(") == 2
    assert "def _emit(payload):" in src
