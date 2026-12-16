"""Tool-argument hit-log instrumentation boundaries."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate-tool-args.py"


def run_hook(payload, hit_log, state_dir):
    env = dict(os.environ)
    env["DEVIN_TOOL_ARGS_HIT_LOG"] = str(hit_log)
    env["DEVIN_STATE_DIR"] = str(state_dir)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload), capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, timeout=10)


def payload(session_id=None):
    row = {
        "hook_event_name": "PreToolUse",
        "tool_name": "read",
        "tool_input": {"file_path": str(SCRIPT)},
    }
    if session_id is not None:
        row["session_id"] = session_id
    return row


def test_sessionless_probe_does_not_write_hit_log(tmp_path):
    hit_log = tmp_path / "hits.jsonl"
    result = run_hook(payload(), hit_log, tmp_path / "state")
    assert result.returncode == 0, result.stderr
    assert not hit_log.exists()


def test_attributed_allow_writes_hit_log(tmp_path):
    hit_log = tmp_path / "hits.jsonl"
    result = run_hook(payload("instrumentation-test"), hit_log,
                      tmp_path / "state")
    assert result.returncode == 0, result.stderr
    rows = [json.loads(line) for line in
            hit_log.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1
    assert rows[0]["tool"] == "read"
    assert rows[0]["r"] == "allow"


def test_hit_log_rotates_at_one_mib_and_keeps_one_backup(tmp_path):
    hit_log = tmp_path / "hits.jsonl"
    original_size = 1024 * 1024 + 1
    hit_log.write_bytes(b"x" * original_size)

    result = run_hook(payload("instrumentation-test"), hit_log,
                      tmp_path / "state")
    assert result.returncode == 0, result.stderr
    backup = tmp_path / "hits.jsonl.1"
    assert backup.exists()
    assert backup.stat().st_size == original_size
    assert 0 < hit_log.stat().st_size < 1024
    rows = hit_log.read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1
