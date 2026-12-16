"""Performance regression for silent-error-review's large-output scan."""

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_review_module():
    spec = importlib.util.spec_from_file_location(
        "silent_error_review", ROOT / "scripts" / "silent-error-review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_error_indicator_hint_table_is_aligned():
    module = _load_review_module()
    assert len(module.ERROR_INDICATORS) == len(module._ERROR_INDICATOR_HINTS)


def test_benign_error_keyword_large_output_scan_is_bounded():
    """A benign keyword must not cause regex fanout over every clean line."""
    line = (
        "2026-12-16T14:00:00 INFO worker completed step "
        "abcdefghijklmnopqrstuvwxyz 0123456789\n"
    )
    output = "error handling policy documented here\n" + (line * 15000)[:1048576]
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "probe"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "perf",
    }
    start = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "silent-error-review.py")],
        input=json.dumps(payload),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    elapsed = time.perf_counter() - start
    assert proc.returncode == 0
    assert proc.stdout.strip() == ""
    assert elapsed < 1.0, f"benign-keyword scan took {elapsed:.3f}s"
