"""Held-out contract for deterministic hindsight candidate mining."""
import json
import os
import sqlite3
import subprocess
import sys

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                      "extensions", "devin-memory", "distill.py")


def _run(args):
    return subprocess.run(
        [sys.executable, SCRIPT] + args, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30)


def _make_db(tmp_path):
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
    messages = [
        (1100, "user", "implemente a fila"),
        (1110, "assistant", "vou usar npm"),
        (1120, "user", "não era isso; use pytest em vez de npm"),
        (1130, "user", "tente novamente"),
    ]
    for i, (ts, role, content) in enumerate(messages):
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,NULL)",
                    (i + 1, "s1", i, i - 1 if i else None,
                     json.dumps({"role": role, "content": content}), ts))
    con.commit()
    con.close()
    return str(db)


def test_mine_portuguese_correction_candidate_eval(tmp_path):
    proc = _run(["mine", "--db", _make_db(tmp_path), "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    first = result["candidates"][0]
    assert first["kind"] == "user_correction"
    assert "correction" in first["signals"]
    assert "não era isso" in first["evidence_quote"]
    assert first["extract_window"]["since"] <= 1120
    assert first["extract_window"]["until"] >= 1120


def test_mine_strips_invisible_smuggling_chars_eval(tmp_path):
    db = _make_db(tmp_path)
    con = sqlite3.connect(db)
    con.execute(
        "UPDATE message_nodes SET chat_message = ?"
        " WHERE session_id = 's1' AND node_id = 2",
        (json.dumps({"role": "user",
                     "content": "não era isso;\x00 use py\u200btest em vez de npm"}),))
    con.commit()
    con.close()
    proc = _run(["mine", "--db", db, "--session", "s1"])
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)["result"]
    first = result["candidates"][0]
    assert first["evidence_quote"] == "não era isso; use pytest em vez de npm"
    assert "untrusted transcript data" in result["evidence_trust"]
