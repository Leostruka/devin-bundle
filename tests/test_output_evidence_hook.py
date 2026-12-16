"""Regression tests for output-evidence PostToolUse overflow archiving."""
import json
import os
import re
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "output-evidence-hook.py"
CANARY_SK = "sk-" + "x" * 32


def run_hook(payload, root):
    env = dict(os.environ)
    env["OUTPUT_EVIDENCE_ROOT"] = str(root)
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, str(SCRIPT)], input=json.dumps(payload),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=20)


def payload_for(path):
    return {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "session_id": "s-test",
        "tool_input": {"command": "pytest -q"},
        "tool_response": {
            "success": True,
            "output": "truncated preview",
            "overflow_path": str(path),
        },
    }


def test_overflow_archived_redacted_and_hash_returned(tmp_path):
    overflow = tmp_path / "overflow.txt"
    overflow.write_text(
        "pytest output\nsecret line " + CANARY_SK + "\nfinal line\n",
        encoding="utf-8")
    root = tmp_path / "store"
    proc = run_hook(payload_for(overflow), root)
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "output-evidence" in ctx
    assert "sha256=" in ctx
    assert "redactions=1" in ctx
    assert "Recall bounded with" in ctx
    assert "--tail" in ctx
    assert "--out <path>" in ctx
    digest = ctx.split("sha256=", 1)[1].split()[0]
    blob = root / "blobs" / digest[:2] / digest
    content = blob.read_bytes().decode("utf-8")
    assert CANARY_SK not in content
    assert "[REDACTED:openai-key]" in content
    conn = sqlite3.connect(str(root / "index.sqlite3"))
    try:
        row = conn.execute(
            "SELECT tool, session, redactions FROM entries WHERE sha256=?",
            (digest,)).fetchone()
    finally:
        conn.close()
    assert row == ("exec", "s-test", 1)


def test_four_mib_overflow_is_archived(tmp_path):
    overflow = tmp_path / "overflow.txt"
    overflow.write_bytes(b"x" * (4 * 1024 * 1024))
    root = tmp_path / "store"
    proc = run_hook(payload_for(overflow), root)
    assert proc.returncode == 0, proc.stderr
    ctx = json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "archived complete overflow output" in ctx
    assert "bytes=4194304" in ctx


def test_no_overflow_is_silent_fast_path(tmp_path):
    payload = payload_for(tmp_path / "missing")
    payload["tool_response"].pop("overflow_path")
    proc = run_hook(payload, tmp_path / "store")
    assert proc.returncode == 0
    assert proc.stdout == ""
    assert not (tmp_path / "store").exists()


def test_missing_overflow_file_fails_open_silently(tmp_path):
    proc = run_hook(payload_for(tmp_path / "missing.txt"), tmp_path / "store")
    assert proc.returncode == 0
    assert proc.stdout == ""
    assert not (tmp_path / "store").exists()


def test_oversize_overflow_reports_bounded_skip(tmp_path):
    overflow = tmp_path / "overflow.bin"
    overflow.write_bytes(b"x" * (4 * 1024 * 1024 + 1))
    root = tmp_path / "store"
    proc = run_hook(payload_for(overflow), root)
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "overflow not archived" in ctx
    assert "bytes=4194305" in ctx
    assert "cap=4194304" in ctx
    assert "OUTPUT_EVIDENCE_MAX_BYTES" in ctx
    assert str(overflow) not in ctx
    assert len(ctx) < 240
    assert not root.exists()


def test_output_evidence_hook_is_in_post_exec_chain():
    chain = (ROOT / "scripts" / "post-exec.py").read_text(encoding="utf-8")
    assert "output-evidence-hook.py" in chain

def test_real_post_exec_runner_merges_archive_context(tmp_path):
    overflow = tmp_path / "overflow.txt"
    overflow.write_text("complete overflow evidence", encoding="utf-8")
    env = dict(os.environ)
    env["OUTPUT_EVIDENCE_ROOT"] = str(tmp_path / "store")
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "post-exec.py")],
        input=json.dumps(payload_for(overflow)),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=ROOT, timeout=20)
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "output-evidence: archived complete overflow output" in ctx

def test_real_post_exec_runner_merges_oversize_skip_context(tmp_path):
    overflow = tmp_path / "overflow.bin"
    overflow.write_bytes(b"x" * (4 * 1024 * 1024 + 1))
    env = dict(os.environ)
    env["OUTPUT_EVIDENCE_ROOT"] = str(tmp_path / "store")
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "post-exec.py")],
        input=json.dumps(payload_for(overflow)),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=ROOT, timeout=20)
    assert proc.returncode == 0, proc.stderr
    ctx = json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "overflow not archived" in ctx
    assert "OUTPUT_EVIDENCE_MAX_BYTES" in ctx
    assert not (tmp_path / "store").exists()


def test_recall_guidance_runs_outside_bundle_repo(tmp_path):
    project = tmp_path / "consumer-project"
    project.mkdir()
    overflow = tmp_path / "overflow.txt"
    overflow.write_text("cross-project recall evidence", encoding="utf-8")
    root = tmp_path / "custom-store"
    env = dict(os.environ)
    env["OUTPUT_EVIDENCE_ROOT"] = str(root)
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)], input=json.dumps(payload_for(overflow)),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=project, timeout=20)
    assert proc.returncode == 0, proc.stderr
    ctx = json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]
    match = re.search(r"Recall bounded with `([^`]+)`", ctx)
    assert match, ctx
    command = match.group(1)
    assert str(ROOT / "extensions" / "output-evidence" / "store.py") in command
    assert "--root" in command
    recall = subprocess.run(
        command, shell=True, capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=project, timeout=20)
    assert recall.returncode == 0, recall.stderr
    result = json.loads(recall.stdout)["result"]
    assert result["content"] == "cross-project recall evidence"

