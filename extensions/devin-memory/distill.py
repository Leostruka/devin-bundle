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
import re
import sqlite3
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))

import distill_envelope as _envelope
from devin_memory.hindsight import (
    _chunk, _condense, _default_db, _load_window, _open_ro,
    _render_tool_calls, cmd_sessions)
from devin_memory.hindsight_mining import cmd_mine

WRAPPER = _envelope.WRAPPER
_dumps = _envelope._dumps
_fail = _envelope._fail
_sanitize = _envelope._sanitize

REQUIRED_FIELDS = ("lesson", "type", "evidence_quote", "confidence")
SKILL_REQUIRED_FIELDS = ("skill_candidate", "trigger_description",
                         "evidence_quote", "confidence", "suggested_target")
# slugs become filenames, so the charset is a path-safety boundary, not taste
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,62}")
SESSION_ROOT_MARKER = "# session_project_root:"


def _verified_project_root(value):
    """Resolve the ingest target; writes and memory scope must not drift with cwd."""
    try:
        root = Path(value).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"invalid project root {value!r}: {exc}") from None
    if not root.is_dir():
        raise ValueError(f"project root is not an existing directory: {root}")
    return root


def _path_identity(path):
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        resolved = path.absolute()
    return os.path.normcase(os.path.normpath(str(resolved)))


def _recorded_path_identity(value):
    """Normalize recorded roots fail-closed: non-absolute metadata cannot verify."""
    text = str(value).strip()
    path = Path(text).expanduser()
    if not path.is_absolute():
        return "unresolved:" + os.path.normcase(os.path.normpath(text))
    return _path_identity(path)


def _stamped_project_roots(extraction_path):
    """Read extract-time project stamps from transcript windows beside the JSON.

    Legacy unstamped extraction directories return empty metadata and keep the
    pre-existing ingest behavior. Any present stamp is verified by the caller.
    """
    roots = []
    try:
        transcripts = sorted(extraction_path.parent.glob("*.md"))
    except OSError:
        return roots
    for transcript in transcripts:
        try:
            with open(transcript, "r", encoding="utf-8", errors="replace") as fh:
                head = [line.rstrip("\n") for _, line in zip(range(12), fh)]
        except OSError:
            continue
        for line in head:
            if not line.startswith(SESSION_ROOT_MARKER):
                continue
            raw = line[len(SESSION_ROOT_MARKER):].strip()
            if not raw:
                continue
            try:
                decoded = json.loads(raw)
                recorded = decoded if isinstance(decoded, str) else raw
            except ValueError:
                recorded = raw  # hand-written unquoted stamp: compare as text
            if recorded.strip():
                roots.append((recorded.strip(), str(transcript)))
            break
    return roots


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
        session_row = con.execute(
            "SELECT working_directory FROM sessions WHERE id = ?",
            (args.session,)).fetchone()
    except sqlite3.Error as exc:
        con.close()
        return _fail("E_SCHEMA", f"message query failed: {exc}")
    con.close()
    working_directory = session_row[0] if session_row and session_row[0] else None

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
        if working_directory:
            stamped = json.dumps(str(working_directory), ensure_ascii=False)
            lines.insert(2, f"{SESSION_ROOT_MARKER} {stamped}")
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


def _validate_memory_item(i, item, errors):
    missing = [f for f in REQUIRED_FIELDS if not item.get(f)]
    if missing:
        errors.append(f"item {i}: missing {','.join(missing)}")
        return False
    # strict types - LLM-produced input: truthy non-strings passed the
    # presence check then crashed on .encode with a raw traceback
    # (adversarial review 2026-11-30)
    bad_type = next((tf for tf in ("lesson", "evidence_quote")
                     if not isinstance(item[tf], str) or not item[tf].strip()), None)
    if bad_type:
        errors.append(f"item {i}: {bad_type} must be a non-empty string")
        return False
    if item["type"] not in ("correction", "decision", "incident-learning",
                            "convention", "pattern", "anti-pattern"):
        errors.append(f"item {i}: unknown type {item['type']!r}")
        return False
    if item["confidence"] not in ("high", "medium", "low"):
        errors.append(f"item {i}: unknown confidence {item['confidence']!r}")
        return False
    return True


def _validate_skill_item(i, item, errors):
    """Skill-candidate schema (issue 08): recurring multi-step tool workflows
    are compressed toward skills, not memory notes. The slug becomes a
    filename, so the charset check is a path-safety boundary."""
    missing = [f for f in SKILL_REQUIRED_FIELDS if not item.get(f)]
    if missing:
        errors.append(f"item {i}: missing {','.join(missing)}")
        return False
    bad_type = next((tf for tf in SKILL_REQUIRED_FIELDS
                     if not isinstance(item[tf], str) or not item[tf].strip()), None)
    if bad_type:
        errors.append(f"item {i}: {bad_type} must be a non-empty string")
        return False
    if not SLUG_RE.fullmatch(item["skill_candidate"]):
        errors.append(f"item {i}: skill_candidate must be a lowercase slug "
                      "(a-z0-9 and hyphens) - it becomes a filename")
        return False
    if item["confidence"] not in ("high", "medium", "low"):
        errors.append(f"item {i}: unknown confidence {item['confidence']!r}")
        return False
    return True


def _existing_skill_names(project_root):
    """Names of already-published skills in the target project plus user skills.

    The project-local `.devin/skills` and bare `skills/` roots must follow the
    verified ingest target, not the caller's cwd. The bare `skills/` root is
    the bundle-repo layout (195 skills); absent in other projects it is
    skipped harmlessly (first real-run finding 3)."""
    names = set()
    roots = [project_root / ".devin" / "skills", project_root / "skills"]
    if sys.platform == "win32":
        roots.append(Path.home() / "AppData" / "Roaming" / "devin" / "skills")
    else:
        roots.append(Path.home() / ".config" / "devin" / "skills")
    for root in roots:
        try:
            children = list(root.iterdir()) if root.is_dir() else []
        except OSError:
            continue
        for child in children:
            if not child.is_dir():
                continue
            names.add(child.name)
            skill_md = child / "SKILL.md"
            if skill_md.is_file():
                try:
                    head = skill_md.read_text(
                        encoding="utf-8", errors="replace").splitlines()[:30]
                except OSError:
                    continue
                for line in head:
                    if line.startswith("name:"):
                        names.add(line.split(":", 1)[1].strip())
                        break
    return names


def _skill_proposal_text(item):
    """Draft SKILL.md skeleton + evidence + provenance. Proposal files only
    (ADR-02): a human publishes the skill - nothing here writes to a skills
    directory, and no hook automates any step of the lane."""
    slug = item["skill_candidate"]
    trigger = _sanitize(item["trigger_description"], cap=500)
    evidence = _sanitize(item["evidence_quote"])
    target = _sanitize(item["suggested_target"], cap=200)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (f"# Skill proposal: {slug}\n"
            f"\n"
            f"status: pending-human-approval\n"
            f"suggested_target: {target}\n"
            f"confidence: {item['confidence']}\n"
            f"provenance: distilled from session transcripts via distill.py"
            f" (agent-driven batch, issue 08)\n"
            f"generated: {now}\n"
            f"\n"
            f"## Trigger\n"
            f"\n"
            f"{trigger}\n"
            f"\n"
            f"## Evidence\n"
            f"\n"
            f"> {evidence}\n"
            f"\n"
            f"## Draft SKILL.md skeleton\n"
            f"\n"
            f"```markdown\n"
            f"---\n"
            f"name: {slug}\n"
            f"description: TODO - one-line discovery description\n"
            f"---\n"
            f"\n"
            f"# {slug}\n"
            f"\n"
            f"Use when: {trigger}\n"
            f"\n"
            f"## Steps\n"
            f"\n"
            f"1. TODO - human author derives the procedure from the evidence\n"
            f"```\n")


def _memory_parts(item):
    """Build the exact lesson body and deterministic key used by real ingest."""
    lesson = _sanitize(item["lesson"], cap=500)
    evidence = _sanitize(item["evidence_quote"])
    content = (f"{lesson}\n\ntype: {item['type']}\n"
               f"confidence: {item['confidence']}\n"
               f"evidence: {evidence}\n"
               f"provenance: distilled from session transcript via distill.py")
    key = "distilled-" + hashlib.sha256(lesson.encode("utf-8")).hexdigest()[:8]
    return lesson, content, key


def _memory_key_exists(project_root, key):
    """Read-only duplicate probe through the same wrapper/scope path as ingest.

    Returns (exists, error). E_NOT_FOUND means either no store, no registered
    project scope, or no such key - all are genuinely fresh for a proposal.
    Other wrapper failures make prediction unreliable and are reported.
    """
    wrapper = Path(__file__).with_name("wrapper.py")
    try:
        proc = subprocess.run(
            [sys.executable, str(wrapper), "--json", "review", key,
             "--scope", "project"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=30, cwd=str(project_root))
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"memory duplicate probe failed for {key}: {exc}"
    if proc.returncode == 0:
        return True, None
    code = None
    message = proc.stderr.strip() or proc.stdout.strip() or f"exit {proc.returncode}"
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        code = payload.get("code")
        error = payload.get("error")
        if isinstance(error, dict):
            code = code or error.get("code")
            message = error.get("message") or message
        elif isinstance(error, str):
            message = error
    if code == "E_NOT_FOUND":
        return False, None
    return None, f"memory duplicate probe failed for {key}: {message}"


def cmd_ingest(args):
    try:
        project_root = _verified_project_root(args.project_root)
    except ValueError as exc:
        return _fail("E_IO", str(exc))
    src = Path(args.json).expanduser()
    if not src.is_file():
        return _fail("E_IO", f"extraction json not found: {args.json}")
    src = src.resolve()
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
    except ValueError as exc:
        return _fail("E_FORMAT", f"invalid json: {exc}")
    if not isinstance(data, list):
        return _fail("E_FORMAT", "extraction must be a JSON array of lesson objects")

    errors = []
    valid = []
    valid_skills = []
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            errors.append(f"item {i}: not an object")
            continue
        if item.get("skill_candidate"):
            if _validate_skill_item(i, item, errors):
                valid_skills.append(item)
        elif _validate_memory_item(i, item, errors):
            valid.append(item)

    if errors:
        return _fail("E_FORMAT", "validation failed: " + "; ".join(errors))

    stamped_roots = _stamped_project_roots(src)
    target_identity = _path_identity(project_root)
    foreign = []
    seen_stamped_identities = set()
    for recorded, transcript in stamped_roots:
        identity = _recorded_path_identity(recorded)
        if identity in seen_stamped_identities:
            continue
        seen_stamped_identities.add(identity)
        if identity != target_identity:
            foreign.append((recorded, transcript))
    if foreign and not args.allow_cross_project:
        details = "; ".join(f"{root} (stamped in {Path(path).name})"
                            for root, path in foreign[:3])
        return _fail(
            "E_CROSS_PROJECT",
            f"stamped transcript project root differs from target {project_root}: "
            f"{details}; pass --allow-cross-project to ingest foreign-project "
            "material intentionally")

    if args.proposals_dir:
        configured = Path(args.proposals_dir).expanduser()
        proposals_dir = (configured if configured.is_absolute()
                         else project_root / configured)
    else:
        proposals_dir = project_root / ".devin" / "scratch" / "skill-proposals"
    try:
        proposals_dir = proposals_dir.resolve()
    except (OSError, RuntimeError) as exc:
        return _fail("E_IO", f"invalid proposals directory: {exc}")

    existing_skills = _existing_skill_names(project_root)
    external_dupe_slugs = {
        c["skill_candidate"] for c in valid_skills
        if c["skill_candidate"] in existing_skills
        or (proposals_dir / f"{c['skill_candidate']}.md").is_file()}
    skill_dupes = []
    fresh_skills = []
    seen_fresh_slugs = set()
    for cand in valid_skills:
        slug = cand["skill_candidate"]
        if slug in external_dupe_slugs or slug in seen_fresh_slugs:
            skill_dupes.append(slug)
            continue
        seen_fresh_slugs.add(slug)
        fresh_skills.append(cand)

    if args.dry_run:
        fresh_memory = []
        memory_dupes = []
        seen_memory_keys = set()
        for item in valid:
            lesson, _content, key = _memory_parts(item)
            preview = lesson[:80]
            if key in seen_memory_keys:
                memory_dupes.append(preview)  # the real first write would own the key
                continue
            seen_memory_keys.add(key)
            exists, error = _memory_key_exists(project_root, key)
            if error:
                return _fail("E_STORE", error)
            if exists:
                memory_dupes.append(preview)
            else:
                fresh_memory.append(preview)
        result = {"would_propose": len(fresh_memory), "dry_run": True,
                  "lessons": fresh_memory,
                  "duplicates": len(memory_dupes),
                  "duplicate_lessons": memory_dupes,
                  "would_propose_skill_candidates": len(fresh_skills),
                  "skill_candidates": [c["skill_candidate"] for c in fresh_skills],
                  "skill_duplicates": sorted(set(skill_dupes)),
                  "skill_proposals_dir": str(proposals_dir)}
        print(_dumps({"ok": True, "status": "ok", "result": result}))
        return 0

    wrapper = Path(__file__).with_name("wrapper.py")
    proposed = []
    failed = []
    duplicates = []
    for item in valid:
        lesson, content, key = _memory_parts(item)
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(suffix=".md", prefix="distill-")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(content)
            proc = subprocess.run(
                [sys.executable, str(wrapper), "propose", "--key", key,
                 "--file", tmp, "--scope", "project"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=30, cwd=str(project_root))
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        if proc.returncode == 0:
            proposed.append(lesson[:80])
        elif "E_EXISTS" in proc.stdout + proc.stderr:
            duplicates.append(lesson[:80])
        else:
            failed.append(lesson[:80])
    # skill-candidate lane (issue 08): candidates route to proposal files
    # under .devin/scratch/skill-proposals/, NEVER to the memory store and
    # NEVER to a skills directory - pending-only, a human publishes (ADR-02)
    skill_written = []
    skill_failed = []
    skill_dupes_final = sorted(set(skill_dupes))
    if fresh_skills:
        proposals_dir.mkdir(parents=True, exist_ok=True)
    written_slugs = set()
    for cand in fresh_skills:
        slug = cand["skill_candidate"]
        if slug in written_slugs:
            skill_dupes_final.append(slug)  # same batch, same slug
            continue
        path = proposals_dir / f"{slug}.md"
        try:
            # exclusive create: the CLI contract refuses to overwrite -
            # a re-ingested candidate is a duplicate, not a rewrite
            with open(path, "x", encoding="utf-8") as fh:
                fh.write(_skill_proposal_text(cand))
            written_slugs.add(slug)
            skill_written.append(slug)
        except FileExistsError:
            skill_dupes_final.append(slug)
        except OSError:
            skill_failed.append(slug)
    result = {"proposed": len(proposed), "failed": len(failed),
              "duplicates": len(duplicates),
              "proposed_lessons": proposed, "failed_lessons": failed,
              "duplicate_lessons": duplicates,
              "skill_proposals": skill_written,
              "skill_proposals_failed": skill_failed,
              "skill_duplicates": sorted(set(skill_dupes_final)),
              "skill_proposals_dir": str(proposals_dir)}
    bad = failed or skill_failed
    print(_dumps({"ok": not bad, "status": "ok" if not bad else "error",
                  "result": result}))
    return 0 if not bad else 1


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

    p_mine = sub.add_parser("mine")
    p_mine.add_argument("--db", default=_default_db())
    p_mine.add_argument("--session", required=True)
    p_mine.add_argument("--since", type=_ts, default=None)
    p_mine.add_argument("--until", type=_ts, default=None)
    p_mine.add_argument("--out", default=None,
                        help="optional JSONL candidate artifact; refuses overwrite")
    p_mine.add_argument("--stdout-summary", action="store_true",
                        help="omit context windows from stdout candidates")
    p_mine.add_argument("--max-candidates", type=int, default=20)
    p_mine.add_argument("--context-before", type=int, default=2)
    p_mine.add_argument("--context-after", type=int, default=4)
    p_mine.add_argument("--quote-chars", type=int, default=500)
    p_mine.add_argument("--context-chars", type=int, default=240)

    p_context = sub.add_parser("context")
    p_context.add_argument("--refinements",
                           default=str(Path(".devin") / "refinements.log.jsonl"))

    p_ingest = sub.add_parser(
        "ingest",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "extraction JSON schema (bare array of lesson objects):\n"
            "  required per item: lesson, type, evidence_quote, confidence\n"
            "  valid types: correction, decision, incident-learning,\n"
            "    convention, pattern, anti-pattern\n"
            "  skill-candidate items use: skill_candidate, trigger_description,\n"
            "    evidence_quote, confidence, suggested_target\n"
            "project-scope safety:\n"
            "  extract stamps transcript windows with '# session_project_root:'. "
            "When the extraction JSON is beside those windows, ingest verifies "
            "every recorded root against --project-root. A mismatch is refused "
            "with E_CROSS_PROJECT unless --allow-cross-project is passed.\n"
            "  Relative --proposals-dir values resolve under --project-root."
        ))
    p_ingest.add_argument("--json", required=True)
    p_ingest.add_argument("--dry-run", action="store_true")
    p_ingest.add_argument(
        "--project-root", default=".",
        help="target project root for memory scope, project skill dedupe, and "
             "the default proposal directory (default: caller cwd); must exist")
    p_ingest.add_argument(
        "--allow-cross-project", action="store_true",
        help="explicitly permit ingestion of transcripts stamped with a "
             "different project root (otherwise refused with E_CROSS_PROJECT)")
    p_ingest.add_argument(
        "--proposals-dir", default=None,
        help="where skill-candidate proposal files land (never the memory "
             "store, never a skills dir); default: PROJECT_ROOT/.devin/scratch/"
             "skill-proposals; relative paths resolve under PROJECT_ROOT")

    args = parser.parse_args(argv)
    if args.command == "sessions":
        return cmd_sessions(args)
    if args.command == "extract":
        return cmd_extract(args)
    if args.command == "mine":
        return cmd_mine(args)
    if args.command == "context":
        return cmd_context(args)
    return cmd_ingest(args)


if __name__ == "__main__":
    sys.exit(main())
