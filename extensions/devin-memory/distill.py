#!/usr/bin/env python3
"""Batch transcript distiller - mechanical half of memory distillation (issue 07).

Read-only extraction of session transcript windows from the CLI sessions.db
and ingestion of LLM extraction output into pending memory proposals.
Propose-only always (ADR-02); no automation wiring; dry-run default.

The LLM extraction step itself is agent-driven (run_subagent): this tool
prepares windows and validates/ingests results. JSON responses use Envelope v2.
"""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

WRAPPER = "devin-memory-distill"
REQUIRED_FIELDS = ("lesson", "type", "evidence_quote", "confidence")

_BUNDLE_VERSION = None


def _bundle_version():
    global _BUNDLE_VERSION
    if _BUNDLE_VERSION is None:
        _BUNDLE_VERSION = ""
        for parent in Path(__file__).absolute().parents:
            manifest = parent / "manifest.json"
            if not manifest.is_file():
                continue
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            if isinstance(data, dict) and data.get("name"):
                _BUNDLE_VERSION = str(data.get("version") or "")
            break
    return _BUNDLE_VERSION


def _stamp(payload):
    return dict(payload, api_version=2,
                meta={"answered_by": {"bundle": _bundle_version(), "wrapper": WRAPPER}})


def _dumps(payload):
    return json.dumps(_stamp(payload))


def _fail(code, message):
    print(_dumps({"ok": False, "error": {"code": code, "message": message}}))
    return 1


def _open_ro(db_path):
    """Open sessions.db strictly read-only via immutable URI. Never mutates."""
    p = Path(db_path)
    if not p.is_file():
        raise FileNotFoundError(f"sessions db not found: {db_path}")
    uri = "file:" + str(p.absolute()).replace("\\", "/") + "?immutable=1"
    return sqlite3.connect(uri, uri=True)


def _default_db():
    if sys.platform == "win32":
        base = Path.home() / "AppData" / "Roaming"
    else:
        base = Path.home() / ".config"
    return str(base / "devin" / "cli" / "sessions.db")


def cmd_sessions(args):
    try:
        con = _open_ro(args.db)
    except (FileNotFoundError, sqlite3.Error) as exc:
        return _fail("E_IO", str(exc))
    try:
        rows = con.execute(
            "SELECT id, title, working_directory, created_at, last_activity_at,"
            " (SELECT COUNT(*) FROM message_nodes m WHERE m.session_id = s.id)"
            " FROM sessions s ORDER BY last_activity_at DESC LIMIT ?",
            (args.limit,)).fetchall()
    except sqlite3.Error as exc:
        con.close()
        return _fail("E_SCHEMA", f"sessions query failed: {exc}")
    con.close()
    sessions = [
        {"id": r[0], "title": r[1], "working_directory": r[2],
         "created_at": r[3], "last_activity_at": r[4], "node_count": r[5]}
        for r in rows
    ]
    print(_dumps({"ok": True, "status": "ok", "result": {"sessions": sessions}}))
    return 0


def _load_window(con, session_id, since=None, until=None):
    sql = ("SELECT created_at, chat_message FROM message_nodes"
           " WHERE session_id = ?")
    params = [session_id]
    if since is not None:
        sql += " AND created_at >= ?"
        params.append(since)
    if until is not None:
        sql += " AND created_at <= ?"
        params.append(until)
    sql += " ORDER BY created_at, row_id"
    return con.execute(sql, params).fetchall()


def _condense(rows):
    """Extract user/assistant text, dedupe consecutive identical content."""
    out = []
    prev_content = None
    for ts, raw in rows:
        try:
            msg = json.loads(raw)
        except (TypeError, ValueError):
            continue
        role = msg.get("role")
        if role not in ("user", "assistant"):
            continue
        content = msg.get("content")
        if isinstance(content, list):
            parts = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    parts.append(str(block.get("text") or ""))
            content = "\n".join(p for p in parts if p)
        if not isinstance(content, str) or not content.strip():
            continue
        if content == prev_content:
            continue
        prev_content = content
        out.append((ts, role, content))
    return out


def cmd_extract(args):
    try:
        con = _open_ro(args.db)
    except (FileNotFoundError, sqlite3.Error) as exc:
        return _fail("E_IO", str(exc))
    try:
        rows = _load_window(con, args.session, args.since, args.until)
    except sqlite3.Error as exc:
        con.close()
        return _fail("E_SCHEMA", f"message query failed: {exc}")
    con.close()

    condensed = _condense(rows)
    if not condensed:
        return _fail("E_EMPTY", "no user/assistant messages in window")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{args.session}-{condensed[0][0]}-{condensed[-1][0]}.md"
    if out_file.exists():
        return _fail("E_EXISTS", f"refusing to overwrite: {out_file}")

    lines = [f"# Session {args.session} window {condensed[0][0]}-{condensed[-1][0]}",
             f"# messages: {len(condensed)}", ""]
    for ts, role, content in condensed:
        lines.append(f"## [{ts}] {role.upper()}")
        lines.append("")
        lines.append(content)
        lines.append("")
    out_file.write_text("\n".join(lines), encoding="utf-8")
    result = {"file": str(out_file), "messages": len(condensed),
              "chars": sum(len(c) for _, _, c in condensed)}
    print(_dumps({"ok": True, "status": "ok", "result": result}))
    return 0


def cmd_ingest(args):
    src = Path(args.json)
    if not src.is_file():
        return _fail("E_IO", f"extraction json not found: {args.json}")
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
    except ValueError as exc:
        return _fail("E_FORMAT", f"invalid json: {exc}")
    if not isinstance(data, list):
        return _fail("E_FORMAT", "extraction must be a JSON array of lesson objects")

    errors = []
    valid = []
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            errors.append(f"item {i}: not an object")
            continue
        missing = [f for f in REQUIRED_FIELDS if not item.get(f)]
        if missing:
            errors.append(f"item {i}: missing {','.join(missing)}")
            continue
        if item["type"] not in ("correction", "decision", "incident-learning",
                                "convention", "pattern", "anti-pattern"):
            errors.append(f"item {i}: unknown type {item['type']!r}")
            continue
        if item["confidence"] not in ("high", "medium", "low"):
            errors.append(f"item {i}: unknown confidence {item['confidence']!r}")
            continue
        valid.append(item)

    if errors:
        return _fail("E_FORMAT", "validation failed: " + "; ".join(errors))

    if args.dry_run:
        result = {"would_propose": len(valid), "dry_run": True,
                  "lessons": [v["lesson"][:80] for v in valid]}
        print(_dumps({"ok": True, "status": "ok", "result": result}))
        return 0

    wrapper = Path(__file__).with_name("wrapper.py")
    proposed = []
    failed = []
    import subprocess
    for item in valid:
        content = (f"{item['lesson']}\n\ntype: {item['type']}\n"
                   f"confidence: {item['confidence']}\n"
                   f"evidence: {item['evidence_quote']}\n"
                   f"provenance: distilled from session transcript via distill.py")
        proc = subprocess.run(
            [sys.executable, str(wrapper), "propose", "--content", content,
             "--scope", "project"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=30)
        if proc.returncode == 0:
            proposed.append(item["lesson"][:80])
        else:
            failed.append(item["lesson"][:80])
    result = {"proposed": len(proposed), "failed": len(failed),
              "proposed_lessons": proposed, "failed_lessons": failed}
    print(_dumps({"ok": not failed, "status": "ok" if not failed else "partial",
                  "result": result}))
    return 0 if not failed else 1


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(_dumps({"ok": False, "error": {"code": "E_FORMAT",
                      "message": f"invalid arguments: {message}"}}))
        raise SystemExit(2)


def main(argv=None):
    parser = Parser(prog="distill.py")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sessions = sub.add_parser("sessions")
    p_sessions.add_argument("--db", default=_default_db())
    p_sessions.add_argument("--limit", type=int, default=50)

    p_extract = sub.add_parser("extract")
    p_extract.add_argument("--db", default=_default_db())
    p_extract.add_argument("--session", required=True)
    p_extract.add_argument("--out", required=True)
    p_extract.add_argument("--since", type=int, default=None)
    p_extract.add_argument("--until", type=int, default=None)

    p_ingest = sub.add_parser("ingest")
    p_ingest.add_argument("--json", required=True)
    p_ingest.add_argument("--dry-run", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "sessions":
        return cmd_sessions(args)
    if args.command == "extract":
        return cmd_extract(args)
    return cmd_ingest(args)


if __name__ == "__main__":
    sys.exit(main())
