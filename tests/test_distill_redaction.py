"""Regression tests for secret redaction in distilled extraction artifacts."""
import importlib.util
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "extensions" / "devin-memory" / "distill.py"
HEX_TOKEN = "0123456789abcdef0123456789abcdef01234567"  # 40 hex chars


def _load_distill():
    spec = importlib.util.spec_from_file_location("distill", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_render_tool_calls_redacts_secret_shapes():
    module = _load_distill()
    arguments = {
        "authorization": "Bearer abc123secret",
        "cookie": "session=cookie-secret; csrf=csrf-secret",
        "password": "hunter2",
        "api_key": "api-key-secret",
        "nested": {"client_secret": "nested-secret"},
        "reference": HEX_TOKEN,
        "raw_json": '{"token": "json-secret", "authorization": "basic-secret"}',
        "command": ("curl -H 'Authorization: Bearer raw-secret' "
                    "--cookie 'session=raw-cookie' https://example.com"),
    }
    rendered = "\n".join(module._render_tool_calls(
        [{"name": "exec", "arguments": arguments}], arg_chars=1000))
    for secret in ("abc123secret", "cookie-secret", "csrf-secret", "hunter2",
                   "api-key-secret", "nested-secret", HEX_TOKEN,
                   "json-secret", "basic-secret", "raw-secret", "raw-cookie"):
        assert secret not in rendered
    assert rendered.count("[redacted]") >= 7
    assert "https://example.com" in rendered


def _write_secret_db(tmp_path):
    db = tmp_path / "sessions.db"
    con = sqlite3.connect(str(db))
    con.execute("CREATE TABLE sessions (id TEXT, working_directory TEXT, "
                "backend_type TEXT, model TEXT, agent_mode TEXT, created_at INTEGER, "
                "last_activity_at INTEGER, title TEXT, main_chain_id TEXT, "
                "shell_last_seen_index INTEGER)")
    con.execute("CREATE TABLE message_nodes (row_id INTEGER PRIMARY KEY, session_id TEXT, "
                "node_id INTEGER, parent_node_id INTEGER, chat_message TEXT, "
                "created_at INTEGER, metadata TEXT)")
    con.execute("INSERT INTO sessions VALUES ('s1','/x','b','m','a',1000,2000,'t','c',0)")
    msg = {"role": "assistant", "content": "",
           "tool_calls": [{"id": "t", "name": "exec",
                           "arguments": {"authorization": "Bearer abc123secret",
                                         "reference": HEX_TOKEN},
                           "index": 0, "kind": "function"}]}
    con.execute("INSERT INTO message_nodes VALUES (1,'s1',0,NULL,?,1100,NULL)",
                (json.dumps(msg),))
    con.commit()
    con.close()
    return db


def test_extract_artifacts_never_carry_tool_argument_secrets(tmp_path):
    db = _write_secret_db(tmp_path)
    out = tmp_path / "out"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "extract", "--db", str(db),
         "--session", "s1", "--out", str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    text = list(out.glob("*.md"))[0].read_text(encoding="utf-8")
    assert "abc123secret" not in text
    assert HEX_TOKEN not in text
    assert "[redacted]" in text
