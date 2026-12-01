#!/usr/bin/env python3
"""Batch transcript distiller - mechanical half of memory distillation (issue 07).

Read-only extraction of session transcript windows from the CLI sessions.db
and ingestion of LLM extraction output into pending memory proposals.
Propose-only always (ADR-02); no automation wiring. Ingest writes real proposals unless --dry-run is passed (opt-in, not default - corrected 2026-11-30 after review found this docstring contradicted the CLI).

The LLM extraction step itself is agent-driven (run_subagent): this tool
prepares windows and validates/ingests results. JSON responses use Envelope v2.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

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


def _sanitize(text, cap=1000):
    """Neutralize invisible-smuggling characters in distilled content.

    ADR-02 gap (adversarial review 2026-11-30): lessons carry raw transcript
    text - including content originating from untrusted web pages and tool
    output - into the memory store. Human reviewers cannot see control or
    zero-width characters, so those are stripped before anything is written.
    Newlines and tabs are legitimate formatting and survive. Length is
    capped: memory notes inject into future prompts and bloat is a cost.
    Injection-pattern detection is deliberately out of scope - the
    pending-only human review gate is the control for semantic payloads.
    """
    out = []
    for ch in text[:cap * 2]:
        cp = ord(ch)
        if ch in ("\n", "\t"):
            out.append(ch)
        elif cp < 32 or 0x7F <= cp <= 0x9F:
            continue  # C0/C1 control characters
        elif cp in (0x200B, 0x200C, 0x200D, 0xFEFF):
            continue  # zero-width space/non-joiner/joiner/BOM
        else:
            out.append(ch)
    return "".join(out)[:cap]


def _fail(code, message):
    print(_dumps({"ok": False, "status": "error",
                  "error": {"code": code, "message": message}}))
    return 1


def _ts(value):
    """Argparse type accepting epoch seconds or ISO 8601 datetimes.

    Epoch-only input caused a real operator error in validation (year-off
    epoch typed from memory, silently empty window). ISO input removes the
    mental-conversion step. Naive datetimes are read as UTC; document the
    offset explicitly to avoid timezone confusion.
    """
    try:
        return int(value)
    except ValueError:
        pass
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"invalid timestamp {value!r}: use epoch seconds or ISO 8601")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def _open_ro(db_path):
    """Open sessions.db strictly read-only via immutable URI. Never mutates."""
    p = Path(db_path)
    if not p.is_file():
        raise FileNotFoundError(f"sessions db not found: {db_path}")
    uri = p.absolute().as_uri() + "?immutable=1"  # as_uri percent-encodes:
    # raw concatenation misparse paths containing ? % or # (review 2026-11-30)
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


def _main_chain_nodes(con, session_id):
    """Node ids of the session's main lineage across compactions.

    Real sessions.db is a forest (verified 2026-11-30: 8755 flat rows vs
    455 current-chain nodes in the live db). Two noise classes must be
    excluded: subagent subtrees and abandoned exploration branches. But the
    CURRENT main chain alone is wrong too: compaction rewrites lineage, so
    pre-compaction main-conversation nodes live on detached branches - in
    the live db a gap of 4431 nodes sat between the current chain segments.

    The schema carries the linkage: metadata.summarized_from points from
    post-compaction nodes to their pre-compaction ancestor. Traversing
    parent links plus summarized_from links from the main tip yields the
    full operator-experienced lineage across compactions while excluding
    subagent subtrees (they never join the main lineage). Returns None
    when nothing can be reconstructed (caller degrades to flat scan).
    """
    row = con.execute("SELECT main_chain_id FROM sessions WHERE id = ?",
                      (session_id,)).fetchone()
    if not row or row[0] is None:
        return None
    parent = {}
    summarized = {}
    for nid, pid, md in con.execute(
            "SELECT node_id, parent_node_id, metadata FROM message_nodes"
            " WHERE session_id = ?", (session_id,)).fetchall():
        parent[nid] = pid
        if md:
            try:
                data = json.loads(md)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("summarized_from"):
                summarized[nid] = data["summarized_from"]
    tip = row[0]
    if tip not in parent:
        return None  # tip not in forest: schema variant or corruption - flat fallback
    lineage = set()
    frontier = [tip]
    while frontier:
        cur = frontier.pop()
        if cur in lineage or cur is None:
            continue
        lineage.add(cur)
        frontier.append(parent.get(cur))
        if cur in summarized:
            frontier.append(summarized[cur])
    return lineage or None


def _load_window(con, session_id, since=None, until=None):
    chain = _main_chain_nodes(con, session_id)
    sql = ("SELECT created_at, chat_message, node_id FROM message_nodes"
           " WHERE session_id = ?")
    params = [session_id]
    if since is not None:
        sql += " AND created_at >= ?"
        params.append(since)
    if until is not None:
        sql += " AND created_at <= ?"
        params.append(until)
    sql += " ORDER BY created_at, row_id"
    rows = con.execute(sql, params).fetchall()
    if chain is None:
        return [(ts, cm) for ts, cm, _ in rows]
    return [(ts, cm) for ts, cm, nid in rows if nid in chain]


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


def _chunk(condensed, max_chars):
    """Split at message boundaries; an oversized message forms its own chunk."""
    chunks, cur, size = [], [], 0
    for entry in condensed:
        entry_len = len(entry[2]) + 30
        if cur and size + entry_len > max_chars:
            chunks.append(cur)
            cur, size = [], 0
        cur.append(entry)
        size += entry_len
    if cur:
        chunks.append(cur)
    return chunks


def cmd_extract(args):
    try:
        con = _open_ro(args.db)
    except (FileNotFoundError, sqlite3.Error) as exc:
        return _fail("E_IO", str(exc))
    try:
        rows = _load_window(con, args.session, args.since, args.until)
        session_exists = bool(con.execute(
            "SELECT 1 FROM message_nodes WHERE session_id = ? LIMIT 1",
            (args.session,)).fetchone())
    except sqlite3.Error as exc:
        con.close()
        return _fail("E_SCHEMA", f"message query failed: {exc}")
    con.close()

    condensed = _condense(rows)
    if not condensed:
        if not session_exists:
            return _fail("E_EMPTY",
                         f"session {args.session!r} not found in db - "
                         "check the id with the sessions verb")
        return _fail("E_EMPTY", "no user/assistant messages in window")

    chunks = _chunk(condensed, args.max_chars)
    multi = len(chunks) > 1
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    planned = []
    existing = []
    for i, chunk in enumerate(chunks):
        name = f"{args.session}-{chunk[0][0]}-{chunk[-1][0]}"
        if multi:
            name += f"-part{i + 1}of{len(chunks)}"
        out_file = out_dir / f"{name}.md"
        if out_file.exists():
            existing.append(str(out_file))
        planned.append((out_file, chunk))
    if existing:
        return _fail("E_EXISTS", "refusing to overwrite: " + ", ".join(existing))

    total_chars = 0
    prev_text = ""
    overlap = getattr(args, "overlap_chars", 0) or 0
    for path, chunk in planned:
        lines = [f"# Session {args.session} window {chunk[0][0]}-{chunk[-1][0]}",
                 f"# messages: {len(chunk)}", ""]
        if overlap and prev_text:
            tail = prev_text[-overlap:]
            nl = tail.find("\n")
            if nl != -1 and nl + 1 < len(tail):
                tail = tail[nl + 1:]
            lines.append("# --- overlap context from previous chunk (do not re-extract alone) ---")
            lines.append(tail)
            lines.append("# --- end overlap ---")
            lines.append("")
        for ts, role, content in chunk:
            lines.append(f"## [{ts}] {role.upper()}")
            lines.append("")
            lines.append(content)
            lines.append("")
        prev_text = "\n".join(lines)
        path.write_text(prev_text, encoding="utf-8")
        total_chars += sum(len(c) for _, _, c in chunk)

    result = {"files": [str(p) for p, _ in planned], "chunks": len(chunks),
              "messages": len(condensed), "chars": total_chars}
    print(_dumps({"ok": True, "status": "ok", "result": result}))
    return 0


def cmd_context(args):
    """Emit already-encoded lessons as exclusion lines for extraction prompts.

    The extractor cannot know which lessons already became deterministic
    checks, rules, or ADRs - feeding this list into the prompt closes the
    dedupe gap found in live-fire validation (2/7 proposals restated
    already-encoded decisions).
    """
    src = Path(args.refinements)
    if not src.is_file():
        return _fail("E_IO", f"refinements log not found: {args.refinements}")
    encoded = []
    malformed = 0
    for line in src.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            malformed += 1
            continue
        if not isinstance(entry, dict) or not entry.get("id") or not entry.get("change"):
            malformed += 1
            continue
        encoded.append(f"{entry['id']} [{entry.get('type', '?')}] {entry['change']}")
    result = {"encoded": encoded, "count": len(encoded), "malformed_skipped": malformed}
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
        # strict types - LLM-produced input: truthy non-strings passed the
        # presence check then crashed on .encode with a raw traceback
        # (adversarial review 2026-11-30)
        bad_type = next((tf for tf in ("lesson", "evidence_quote")
                         if not isinstance(item[tf], str) or not item[tf].strip()), None)
        if bad_type:
            errors.append(f"item {i}: {bad_type} must be a non-empty string")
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
                  "lessons": [_sanitize(v["lesson"], cap=500)[:80] for v in valid]}
        print(_dumps({"ok": True, "status": "ok", "result": result}))
        return 0

    wrapper = Path(__file__).with_name("wrapper.py")
    proposed = []
    failed = []
    duplicates = []
    for item in valid:
        lesson = _sanitize(item["lesson"], cap=500)
        evidence = _sanitize(item["evidence_quote"])
        content = (f"{lesson}\n\ntype: {item['type']}\n"
                   f"confidence: {item['confidence']}\n"
                   f"evidence: {evidence}\n"
                   f"provenance: distilled from session transcript via distill.py")
        key = "distilled-" + hashlib.sha256(
            lesson.encode("utf-8")).hexdigest()[:8]
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(suffix=".md", prefix="distill-")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(content)
            proc = subprocess.run(
                [sys.executable, str(wrapper), "propose", "--key", key,
                 "--file", tmp, "--scope", "project"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=30)
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        if proc.returncode == 0:
            proposed.append(item["lesson"][:80])
        elif "E_EXISTS" in proc.stdout + proc.stderr:
            duplicates.append(item["lesson"][:80])
        else:
            failed.append(item["lesson"][:80])
    result = {"proposed": len(proposed), "failed": len(failed),
              "duplicates": len(duplicates),
              "proposed_lessons": proposed, "failed_lessons": failed,
              "duplicate_lessons": duplicates}
    print(_dumps({"ok": not failed, "status": "ok" if not failed else "error",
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
    p_extract.add_argument("--since", type=_ts, default=None)
    p_extract.add_argument("--until", type=_ts, default=None)
    p_extract.add_argument("--overlap-chars", type=int, default=2000,
                           help="tail chars of each chunk prepended to the next (evidence: boundary-spanning events are missed at 0)")
    p_extract.add_argument("--max-chars", type=int, default=80000,
                           help="chunk size ceiling; spike-validated windows "
                                "were 59-82k chars per extraction pass")

    p_context = sub.add_parser("context")
    p_context.add_argument("--refinements",
                           default=str(Path(".devin") / "refinements.log.jsonl"))

    p_ingest = sub.add_parser("ingest")
    p_ingest.add_argument("--json", required=True)
    p_ingest.add_argument("--dry-run", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "sessions":
        return cmd_sessions(args)
    if args.command == "extract":
        return cmd_extract(args)
    if args.command == "context":
        return cmd_context(args)
    return cmd_ingest(args)


if __name__ == "__main__":
    sys.exit(main())
