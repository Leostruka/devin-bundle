#!/usr/bin/env python3
"""session-janitor - inventory and clean ephemeral automation sessions.

Issue 09 (.devin/issues/ISSUE_09_session_lifecycle_hygiene.md): bundle
automation leaves probe/test sessions behind in the CLI sessions.db;
97 trash sessions accumulated by 2026-12-17. This tool inventories
sessions with ownership classification and removes ephemeral ones
through the supported CLI surface (`devin rm --force`), verifying
completeness across dependent tables afterwards.

Ownership classes (requirement 7):
  bundle-marked   title carries the explicit [devin-...] prefix or the
                  metadata marks it - automation declared itself.
  probe-shaped    title matches automation probe vocabulary measured on
                  the real 2026-12 corpus ("Run a Python command...",
                  "reply with exactly", HOOKPROBE, permission probe...).
  user-or-unknown everything else - never touched by clean.

Safety contract:
  - read-only SQLite access (mode=ro URI); the CLI stays fully usable.
  - clean is dry-run by default; deletion requires --apply.
  - clean only targets bundle-marked/probe-shaped sessions; user and
    unknown sessions are never deletion candidates, regardless of age.
  - deletion goes through `devin rm --force` (supported interface);
    direct SQLite is never written by this tool.
  - every action appends to .devin/ledgers/session-janitor.jsonl with
    session id, workspace, reason and verification outcome (req 6).

Stdlib only. Envelope v2.

Usage:
  session-janitor.py inventory [--db PATH]
  session-janitor.py clean [--db PATH] [--older-than HOURS] [--apply]
  session-janitor.py verify <session-id> [--db PATH]
"""
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True


def _bundle_version():
    for parent in Path(__file__).absolute().parents:
        manifest = parent / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            if isinstance(data, dict) and data.get("name"):
                return str(data.get("version") or "")
            return ""
    return ""


def _stamp(payload):
    payload["api_version"] = 2
    if not isinstance(payload.get("meta"), dict):
        payload["meta"] = {}
    payload["meta"].setdefault(
        "answered_by", {"bundle": _bundle_version(), "wrapper": "session-janitor"})
    return payload


def _dumps(payload, exit_code=0):
    text = json.dumps(_stamp(payload), ensure_ascii=False)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    sys.stdout.write(text + "\n")
    return exit_code


def _default_db():
    if sys.platform == "win32":
        return str(Path.home() / "AppData" / "Roaming" / "devin" / "cli" / "sessions.db")
    return str(Path.home() / ".config" / "devin" / "cli" / "sessions.db")


# Probe vocabulary measured on the real local corpus 2026-12-18: hook
# probes, permission probes, print-mode fixtures and eval pings. Kept
# narrow on purpose: a false positive here means deleting user work.
_PROBE_PATTERNS = [
    re.compile(p, re.I) for p in (
        r"^run a python command",
        r"^run python command",
        r"^run a python hook probe",
        r"^run hookprobe",
        r"^run a permission probe",
        r"^request a permission probe",
        r"^check python version and confirm",
        r"^run python version check",
        r"^reply with exactly",
        r"^respond with the exact text",
        r"^request to reply with pong",
        r"^ping$",
        r"exactly: pong",
        r"^test session",
        r"hookprobe",
    )
]

_MARKED_RE = re.compile(r"^\[devin-", re.I)

# Tables verified 2026-12-18 to key rows by session id; completeness
# verification after a delete scans all of them.
_DEPENDENT_TABLES = (
    ("sessions", "id"),
    ("prompt_history", "session_id"),
    ("message_nodes", "session_id"),
    ("rendered_commits", "session_id"),
    ("tool_call_state", "session_id"),
    ("subagent_heads", "session_id"),
    ("session_window_tools", "session_id"),
)


def _open_ro(db_path):
    if not os.path.isfile(db_path):
        return None
    uri = "file:" + db_path.replace("\\", "/") + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _classify(title):
    text = (title or "").strip()
    if _MARKED_RE.match(text):
        return "bundle-marked"
    for pat in _PROBE_PATTERNS:
        if pat.search(text):
            return "probe-shaped"
    return "user-or-unknown"


def _ms(value):
    """Timestamps are milliseconds in the current schema; tolerate seconds."""
    if not value:
        return 0
    return value / 1000 if value > 1e12 else value


def inventory(db_path):
    db = _open_ro(db_path)
    if db is None:
        return None, "sessions db not found: " + db_path
    rows = db.execute(
        "SELECT id, title, working_directory, created_at, last_activity_at, hidden"
        " FROM sessions ORDER BY last_activity_at DESC").fetchall()
    db.close()
    now = time.time()
    out = []
    for sid, title, wd, created, activity, hidden in rows:
        out.append({
            "id": sid,
            "title": (title or "")[:120],
            "working_directory": wd,
            "age_hours": round((now - _ms(created)) / 3600, 1) if created else None,
            "idle_hours": round((now - _ms(activity)) / 3600, 1) if activity else None,
            "hidden": bool(hidden),
            "ownership": _classify(title),
        })
    return out, None


def verify_gone(db, session_id):
    leftovers = {}
    for table, key in _DEPENDENT_TABLES:
        try:
            n = db.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {key} = ?",
                (session_id,)).fetchone()[0]
        except sqlite3.Error:
            continue
        if n:
            leftovers[table] = n
    return leftovers


def _ledger_path():
    root = os.environ.get("DEVIN_PROJECT_DIR") or os.getcwd()
    return os.path.join(root, ".devin", "ledgers", "session-janitor.jsonl")


def _audit(record):
    path = _ledger_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def cmd_inventory(args):
    rows, err = inventory(args.db)
    if err:
        return _dumps({"ok": False, "error": {"kind": "io", "message": err}}, 1)
    counts = {}
    for r in rows:
        counts[r["ownership"]] = counts.get(r["ownership"], 0) + 1
    return _dumps({"ok": True, "result": {
        "total": len(rows), "by_ownership": counts, "sessions": rows}})


def cmd_verify(args):
    db = _open_ro(args.db)
    if db is None:
        return _dumps({"ok": False, "error": {
            "kind": "io", "message": "sessions db not found: " + args.db}}, 1)
    leftovers = verify_gone(db, args.session_id)
    db.close()
    return _dumps({"ok": True, "result": {
        "session_id": args.session_id,
        "fully_removed": not leftovers,
        "leftovers": leftovers}})


def cmd_clean(args):
    rows, err = inventory(args.db)
    if err:
        return _dumps({"ok": False, "error": {"kind": "io", "message": err}}, 1)
    candidates = []
    for r in rows:
        if r["ownership"] not in ("bundle-marked", "probe-shaped"):
            continue
        if r["idle_hours"] is not None and r["idle_hours"] < args.older_than:
            continue
        candidates.append(r)
    plan = [{
        "id": c["id"], "title": c["title"], "ownership": c["ownership"],
        "working_directory": c["working_directory"], "idle_hours": c["idle_hours"],
    } for c in candidates]
    if not args.apply:
        return _dumps({"ok": True, "result": {
            "dry_run": True, "candidates": len(plan), "plan": plan,
            "hint": "re-run with --apply to delete through devin rm --force"}})
    devin = shutil_which_devin()
    if devin is None:
        return _dumps({"ok": False, "error": {
            "kind": "missing_tool",
            "message": "devin CLI not found on PATH; set DEVIN_BIN"}}, 1)
    results = []
    db = _open_ro(args.db)
    failures = 0
    for c in plan:
        cmd = [devin, "rm", "--force", c["id"]]
        if devin.endswith(".py"):
            # documented test seam: a python-script shim in DEVIN_BIN still
            # exercises the exact supported rm invocation shape
            cmd = [sys.executable] + cmd
        proc = subprocess.run(
            cmd,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=60, cwd=c["working_directory"]
            if c["working_directory"] and os.path.isdir(c["working_directory"]) else None)
        removed = proc.returncode == 0
        leftovers = verify_gone(db, c["id"]) if removed else {"skipped": "rm failed"}
        fully = removed and not leftovers
        if not fully:
            failures += 1
        entry = {
            "id": c["id"], "ownership": c["ownership"], "removed": removed,
            "fully_removed": fully, "leftovers": leftovers or None,
            "rm_stderr": (proc.stderr or "")[:200] if not removed else None,
        }
        results.append(entry)
        _audit({
            "ts": int(time.time()), "action": "clean", "session_id": c["id"],
            "workspace": c["working_directory"], "ownership": c["ownership"],
            "reason": "ephemeral automation session (issue 09)",
            "fully_removed": fully, "leftovers": leftovers or None,
        })
    if db is not None:
        db.close()
    return _dumps({"ok": failures == 0, "result": {
        "dry_run": False, "deleted": len(plan) - failures,
        "failures": failures, "results": results}}, 1 if failures else 0)


def shutil_which_devin():
    import shutil
    return (os.environ.get("DEVIN_BIN") or shutil.which("devin")
            or shutil.which("devin.exe"))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="session-janitor")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("inventory", "clean", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--db", default=os.environ.get("DEVIN_SESSIONS_DB") or _default_db())
        if name == "verify":
            p.add_argument("session_id")
        if name == "clean":
            p.add_argument("--older-than", type=float, default=1.0,
                           help="minimum idle hours before a candidate is eligible (default 1)")
            p.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if args.cmd == "inventory":
        return cmd_inventory(args)
    if args.cmd == "verify":
        return cmd_verify(args)
    return cmd_clean(args)


if __name__ == "__main__":
    sys.exit(main())
