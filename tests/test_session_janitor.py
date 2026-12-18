"""Behavioral tests for scripts/session-janitor.py (issue 09).

Builds isolated fixture sessions.db files; never touches the real CLI
database. Deletion paths are exercised through a fake `devin` binary
shell script so no real sessions are involved.
"""
import json
import os
import sqlite3
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "session-janitor.py")

SCHEMA = {
    "sessions": "CREATE TABLE sessions (id TEXT, working_directory TEXT, backend_type TEXT, model TEXT, agent_mode TEXT, created_at INTEGER, last_activity_at INTEGER, title TEXT, main_chain_id TEXT, shell_last_seen_index INTEGER, cogs_json TEXT, workspace_dirs TEXT, hidden INTEGER, metadata TEXT)",
    "prompt_history": "CREATE TABLE prompt_history (session_id TEXT, text TEXT)",
    "message_nodes": "CREATE TABLE message_nodes (row_id INTEGER, session_id TEXT, node_id TEXT, parent_node_id TEXT, chat_message TEXT, created_at INTEGER, metadata TEXT)",
    "rendered_commits": "CREATE TABLE rendered_commits (session_id TEXT, data TEXT)",
    "tool_call_state": "CREATE TABLE tool_call_state (session_id TEXT, data TEXT)",
    "subagent_heads": "CREATE TABLE subagent_heads (session_id TEXT, data TEXT)",
    "session_window_tools": "CREATE TABLE session_window_tools (session_id TEXT, window_tools_json TEXT)",
}


def _fixture_db(tmp_path, rows):
    db_path = tmp_path / "sessions.db"
    db = sqlite3.connect(str(db_path))
    for table, ddl in SCHEMA.items():
        db.execute(ddl)
    now_ms = int(time.time() * 1000)
    for sid, title, idle_h in rows:
        db.execute(
            "INSERT INTO sessions (id, working_directory, created_at, last_activity_at, title, hidden)"
            " VALUES (?, ?, ?, ?, ?, 0)",
            (sid, str(tmp_path), now_ms - int(idle_h * 3600 * 1000),
             now_ms - int(idle_h * 3600 * 1000), title))
        db.execute("INSERT INTO message_nodes (row_id, session_id, node_id) VALUES (1, ?, 'n1')", (sid,))
    db.commit()
    db.close()
    return str(db_path)


def _run(args, env_extra=None, cwd=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, SCRIPT] + args, capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, timeout=30,
        cwd=cwd or str(tmp_path_cwd()))


def tmp_path_cwd():
    return ROOT


ROWS = [
    ("probe-1", "Run a Python command to print 123", 40),
    ("probe-2", "Reply with exactly: pong", 30),
    ("marked-1", "[devin-devin-bundle] eval fixture run", 20),
    ("user-1", "Pesquisa profunda dos reels para aprimorar o bundle", 48),
    ("user-2", "Apagar sessões inúteis", 90),
]


def test_inventory_classifies_ownership(tmp_path):
    db = _fixture_db(tmp_path, ROWS)
    proc = _run(["inventory", "--db", db])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"]
    assert payload["api_version"] == 2
    by = {s["id"]: s["ownership"] for s in payload["result"]["sessions"]}
    assert by["probe-1"] == "probe-shaped"
    assert by["probe-2"] == "probe-shaped"
    assert by["marked-1"] == "bundle-marked"
    assert by["user-1"] == "user-or-unknown"
    assert by["user-2"] == "user-or-unknown"


def test_clean_dry_run_never_deletes_and_excludes_users(tmp_path):
    db = _fixture_db(tmp_path, ROWS)
    proc = _run(["clean", "--db", db])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["result"]["dry_run"] is True
    ids = [p["id"] for p in payload["result"]["plan"]]
    assert "probe-1" in ids and "marked-1" in ids
    assert "user-1" not in ids and "user-2" not in ids
    # nothing deleted: rows intact
    check = sqlite3.connect(db)
    assert check.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == len(ROWS)
    check.close()


def test_clean_apply_uses_supported_rm_and_verifies(tmp_path):
    db = _fixture_db(tmp_path, ROWS)
    fake_bin = tmp_path / "devin-fake"
    fake_bin.mkdir()
    # fake devin: deletes the target session rows like the real rm --force
    script = fake_bin / "devin"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import sqlite3, sys, os\n"
        "target = sys.argv[-1]\n"
        "db = sqlite3.connect(os.environ['FIXTURE_DB'])\n"
        "for t, k in [('sessions','id'),('message_nodes','session_id'),"
        "             ('prompt_history','session_id'),('rendered_commits','session_id'),"
        "             ('tool_call_state','session_id'),('subagent_heads','session_id'),"
        "             ('session_window_tools','session_id')]:\n"
        "    db.execute(f'DELETE FROM {t} WHERE {k} = ?', (target,))\n"
        "db.commit()\n"
        "print('Session ' + target + ' deleted.')\n",
        encoding="utf-8")
    if sys.platform == "win32":
        # windows: emulate binary resolution with a .cmd shim is fragile;
        # point DEVIN_BIN at python+script composition instead
        launcher = fake_bin / "devin.cmd"
        launcher.write_text(f"@python \"{script}\" %*\n", encoding="utf-8")
        devin_bin = str(launcher)
    else:
        script.chmod(0o755)
        devin_bin = str(script)
    env = {"DEVIN_BIN": devin_bin, "FIXTURE_DB": db,
           "DEVIN_PROJECT_DIR": str(tmp_path)}
    proc = _run(["clean", "--db", db, "--apply"], env_extra=env)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["result"]["failures"] == 0
    check = sqlite3.connect(db)
    remaining = {r[0] for r in check.execute("SELECT id FROM sessions").fetchall()}
    check.close()
    assert remaining == {"user-1", "user-2"}
    # audit ledger written with ownership and verification outcome
    ledger = tmp_path / ".devin" / "ledgers" / "session-janitor.jsonl"
    assert ledger.is_file()
    records = [json.loads(x) for x in ledger.read_text(encoding="utf-8").splitlines()]
    assert any(r["session_id"] == "probe-1" and r["fully_removed"] for r in records)


def test_verify_reports_leftovers(tmp_path):
    db = _fixture_db(tmp_path, ROWS)
    proc = _run(["verify", "user-1", "--db", db])
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["result"]["fully_removed"] is False
    assert payload["result"]["leftovers"]


def test_missing_db_is_error_envelope_nonzero(tmp_path):
    proc = _run(["inventory", "--db", str(tmp_path / "nope.db")])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert not payload["ok"]

def test_cleanup_workspace_sessions_removes_matches_only(tmp_path):
    """behavioral-eval creation-site cleanup: fixture sessions in the sample
    workspace are removed through the rm surface; unrelated rows survive,
    and failure to match or clean never raises into the eval path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "behavioral_eval", os.path.join(ROOT, "scripts", "behavioral-eval.py"))
    beval = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(beval)

    workspace = tmp_path / "beval-case-0-xyz"
    workspace.mkdir()
    rows = [("eval-1", "Run a Python command to print 123", 0.1),
            ("user-9", "Real interactive work session", 0.1)]
    db_path = _fixture_db(tmp_path, rows)
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE sessions SET working_directory = ? WHERE id = 'eval-1'",
                 (str(workspace),))
    conn.execute("UPDATE sessions SET working_directory = ? WHERE id = 'user-9'",
                 (str(tmp_path / "other"),))
    conn.commit()
    conn.close()

    fake = tmp_path / "fake-devin.py"
    fake.write_text(
        "import sqlite3, sys, os\n"
        "target = sys.argv[-1]\n"
        "db = sqlite3.connect(os.environ['FIXTURE_DB'])\n"
        "db.execute('DELETE FROM sessions WHERE id = ?', (target,))\n"
        "db.execute('DELETE FROM message_nodes WHERE session_id = ?', (target,))\n"
        "db.commit()\n",
        encoding="utf-8")
    os.environ["FIXTURE_DB"] = db_path
    try:
        meta = beval.cleanup_workspace_sessions(
            str(workspace), db_path=db_path, devin_cmd=str(fake))
    finally:
        os.environ.pop("FIXTURE_DB", None)
    assert meta["session_cleanup"] == "complete", meta
    assert meta["sessions_removed"] == 1
    check = sqlite3.connect(db_path)
    remaining = {r[0] for r in check.execute("SELECT id FROM sessions").fetchall()}
    orphans = check.execute(
        "SELECT COUNT(*) FROM message_nodes WHERE session_id = 'eval-1'").fetchone()[0]
    check.close()
    assert remaining == {"user-9"}
    assert orphans == 0

    # unmatched workspace: clean no-op, never raises
    meta = beval.cleanup_workspace_sessions(
        str(tmp_path / "never-used"), db_path=db_path, devin_cmd=str(fake))
    assert meta["session_cleanup"] == "no-match"
    assert meta["sessions_removed"] == 0
