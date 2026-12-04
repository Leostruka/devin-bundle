"""destructive-gate state-write false-positive regressions."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE = os.path.join(ROOT, "scripts", "destructive-gate.py")


def run_gate(command):
    payload = json.dumps({
        "hook_event_name": "PreToolUse",
        "tool_name": "exec",
        "tool_input": {"command": command},
        "session_id": "test",
    })
    return subprocess.run(
        [sys.executable, GATE], input=payload, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=15)


def test_heredoc_prose_state_after_innocent_redirect_not_blocked():
    cmd = (
        "cat >> .devin/ledgers/self-improvement.md <<'EOF'\n"
        "## pre-flash freeze state\n"
        "ordinary ledger prose\n"
        "EOF\n"
    )
    proc = run_gate(cmd)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_redirect_to_state_file_still_blocked():
    proc = run_gate("echo x > state/wtp-abc.txt")
    assert proc.returncode == 2
    assert "enforcement state" in proc.stdout
