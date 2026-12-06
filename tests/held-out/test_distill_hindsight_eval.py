"""Held-out contract for deterministic hindsight triage in distill sessions."""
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
        (1100, "user", "não era isso; use pytest em vez de npm"),
        (1110, "assistant", "entendido"),
        (1120, "tool", "Traceback (most recent call last): boom"),
        (1130, "user", "tente novamente"),
    ]
    for i, (ts, role, content) in enumerate(messages):
        con.execute("INSERT INTO message_nodes VALUES (?,?,?,?,?,?,NULL)",
                    (i + 1, "s1", i, i - 1 if i else None,
                     json.dumps({"role": role, "content": content}), ts))
    con.commit()
    con.close()
    return str(db)


def test_portuguese_hindsight_signals_eval(tmp_path):
    proc = _run(["sessions", "--db", _make_db(tmp_path)])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 1
    assert session["retry_messages"] == 1
    assert session["tool_error_messages"] == 1
    assert session["hindsight_signal_messages"] == 3


def test_meta_transcript_payload_is_not_a_fresh_correction_eval(tmp_path):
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
    content = ("Conversation to summarize:\n"
               "USER: that is wrong, use npm instead\n"
               "USER: try again")
    con.execute("INSERT INTO message_nodes VALUES (1,'s1',0,NULL,?,1100,NULL)",
                (json.dumps({"role": "user", "content": content}),))
    con.commit()
    con.close()
    proc = _run(["sessions", "--db", str(db)])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 0
    assert session["retry_messages"] == 0
    assert session["hindsight_signal_messages"] == 0


def test_harness_injected_user_payload_is_not_a_correction_eval(tmp_path):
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
    content = ("<available_skills>\n"
               "use candidates as extraction seeds, not as approved lessons\n"
               "</available_skills>")
    con.execute("INSERT INTO message_nodes VALUES (1,'s1',0,NULL,?,1100,NULL)",
                (json.dumps({"role": "user", "content": content}),))
    con.commit()
    con.close()
    proc = _run(["sessions", "--db", str(db)])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 0
    assert session["retry_messages"] == 0
    assert session["hindsight_signal_messages"] == 0


def test_rather_than_preference_is_correction_eval(tmp_path):
    db = _make_db(tmp_path)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO message_nodes VALUES (99,'s1',99,4,?,1200,NULL)",
                (json.dumps({"role": "user",
                             "content": "use local validation rather than guessing"}),))
    con.commit()
    con.close()
    proc = _run(["sessions", "--db", db])
    assert proc.returncode == 0, proc.stderr
    session = json.loads(proc.stdout)["result"]["sessions"][0]
    assert session["correction_messages"] == 2
    assert session["hindsight_signal_messages"] == 4
