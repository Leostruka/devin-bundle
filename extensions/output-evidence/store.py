#!/usr/bin/env python3
"""output-evidence store - per-project raw tool output evidence store (issue #749).

Context-pressure lesson from the context-mode teardown: raw tool output
should stay out of the context window while remaining precisely
retrievable. This spike proves the viability slice with a clean-room,
stdlib-only implementation (no code or text copied from context-mode,
whose Elastic License 2.0 forbids copying):

- content-addressed blobs on disk (sha256 fanout), immutable and deduped
- per-project SQLite FTS5 metadata index for ranked retrieval
- canary-secret redaction BEFORE persistence: blobs, FTS content,
  snippets and recall output never carry cleartext secrets
- envelope v2 JSON, deterministic exit codes, overwrite refusal on
  user-named outputs, explicit sqlite timeouts, UTF-8 pinned

Commands:
  put     read content from stdin or --file, redact, store, return hash
  query   FTS5 ranked search with redacted snippets
  recall  fetch a bounded inline view by default, ranged bytes with --start/--tail,
          or complete bytes with --full/--out
  stats   store size/entry/redaction counters
  gc      orphan and max-age cleanup, dry-run unless --yes

Exit codes: 0 ok, 2 usage/validation/storage error. Errors always emit
an {"ok": false} envelope. No hook integration in this spike.

Honest boundaries (found in adversarial review, documented not hidden):
- BINARY blobs skip redaction entirely. Mitigating factors: binaries
  are never FTS-indexed nor snippeted, so recall-by-exact-hash is the
  only retrieval path. A secret embedded in a binary artifact still
  persists in cleartext inside the blob; treat the store root as
  sensitive at rest, or redact upstream for binary captures.
- the generic-secret assignment shape covers 16+ char values after
  key/token/password/secret assignments, including compound names such
  as client_secret or aws_secret_access_key plus quoted JSON/YAML forms.
  Bearer authorization values, Basic Authorization/Proxy-Authorization
  headers, URI embedded passwords, and leading Cookie/Set-Cookie values
  are redacted structurally. Unquoted values stop at whitespace; the
  broad charset intentionally over-redacts punctuation-bearing strings
  in secret assignment positions. Specific shapes (aws, github, openai, slack,
  jwt, private-key) remain exact.
"""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from itertools import islice

_BUNDLE_VERSION = None
WRAPPER = "output-evidence-store"
SQLITE_TIMEOUT_S = 10.0
SQLITE_LOCK_ATTEMPTS = 4
SQLITE_LOCK_RETRY_BASE_S = 0.02
BINARY_SNIFF_BYTES = 8192
SNIPPET_TOKENS = 32
DEFAULT_RECALL_MAX_BYTES = 8192
TRUST_LABEL = "untrusted-tool-output"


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
    out = dict(payload)
    out["api_version"] = 2
    meta = dict(out.get("meta")) if isinstance(out.get("meta"), dict) else {}
    meta.setdefault(
        "answered_by", {"bundle": _bundle_version(), "wrapper": WRAPPER})
    out["meta"] = meta
    return out


def _dumps(payload):
    return json.dumps(_stamp(payload), ensure_ascii=False)


def _emit(payload):
    # UTF-8 pinned at the byte layer: cp1252 consoles (Windows default)
    # would corrupt or crash on non-ASCII content otherwise.
    data = (_dumps(payload) + "\n").encode("utf-8")
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def _fail(message, rc=2, **extra):
    result = {"error": message}
    result.update(extra)
    _emit({"ok": False, "status": "error", "result": result})
    return rc


class JsonArgumentParser(argparse.ArgumentParser):
    """Argparse errors follow the same stamped JSON contract as domain errors."""

    def error(self, message):
        _emit({"ok": False, "status": "error", "result": {
            "error": message,
        }})
        raise SystemExit(2)


# -- redaction ---------------------------------------------------------------
# Canary-secret shapes redacted before anything touches disk or index.
# Over-redaction is the safe direction for an evidence store: a redacted
# secret-shaped string costs readability, a persisted cleartext secret is
# an incident. Shapes are specific first, generic assignment last with a
# 16-char high-entropy floor to limit false positives.

_GENERIC_SECRET_PATTERN = re.compile(
    r"(?i)((?:api[_-]?key|access[_-]?key|secret|token|password|passwd)"
    r"[\"']?\s*[:=]\s*)"
    r"(?:\"((?!\[REDACTED:)[^\"]{16,})\""
    r"|'((?!\[REDACTED:)[^']{16,})'"
    r"|((?!\[REDACTED:)[^\s\"']{16,}))")

_SECRET_SHAPES = [
    ("private-key", re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
        r".*?"
        r"-----END [A-Z0-9 ]*PRIVATE KEY-----",
        re.DOTALL)),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(
        r"\b(?:ghp|gho|ghs|ghr|ghu)_[A-Za-z0-9]{16,}\b")),
    ("github-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}\b")),
    ("openai-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("bearer-token", re.compile(
        r"(?i)(\bBearer[ \t]+)[A-Za-z0-9._~+/=-]{16,}")),
    ("basic-authorization", re.compile(
        r"(?i)(\b(?:Proxy-Authorization|Authorization)[\"']?\s*:"
        r"\s*Basic[ \t]+)[A-Za-z0-9+/=]{4,}")),
    ("uri-userinfo-password", re.compile(
        r"\b([a-z][a-z0-9+.-]{1,20}://[^/\s:@?#]+:)"
        r"[^@/\s?#]+(@)")),
    ("cookie", re.compile(
        r"(?i)(\b(?:Cookie|Set-Cookie)\s*:\s*[^\s=;]{1,64}=)"
        r"[^\s;]{8,}")),
    ("jwt", re.compile(
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}\b")),
    ("generic-secret", _GENERIC_SECRET_PATTERN),
]

_GENERIC_SECRET_KEYWORDS = (
    "api_key", "api-key", "apikey",
    "access_key", "access-key", "accesskey",
    "secret", "token", "password", "passwd")
_GENERIC_SECRET_PREFILTER = ("key", "secret", "token", "pass")
_GENERIC_KEY_CANDIDATE = re.compile(r"(?i)[ytnd][\"']?\s*[:=]")
_ASCII_FAST_PATH_MIN_CHARS = 256
_DENSE_GENERIC_CANDIDATE_DIVISOR = 64
_DENSE_GENERIC_CANDIDATE_MIN = 1024


def _shape_marker_present(kind, text, lower):
    if kind == "private-key":
        return "PRIVATE KEY" in text
    if kind == "aws-access-key":
        return "AKIA" in text
    if kind == "github-token":
        return any(marker in text for marker in (
            "ghp_", "gho_", "ghs_", "ghr_", "ghu_"))
    if kind == "github-pat":
        return "github_pat_" in text
    if kind == "openai-key":
        return "sk-" in text
    if kind == "slack-token":
        return "xox" in text
    if kind == "bearer-token":
        return "bearer" in lower
    if kind == "basic-authorization":
        return "authorization" in lower and "basic" in lower
    if kind == "uri-userinfo-password":
        return "://" in text
    if kind == "cookie":
        return "cookie" in lower
    if kind == "jwt":
        return "eyJ" in text
    return True


def _generic_key_start(lower, end):
    for keyword in _GENERIC_SECRET_KEYWORDS:
        start = end - len(keyword)
        if start >= 0 and lower.startswith(keyword, start):
            return start
    return None


def _generic_replacement(match):
    redacted = "[REDACTED:generic-secret]"
    if match.group(2) is not None:
        return match.group(1) + '"' + redacted + '"'
    if match.group(3) is not None:
        return match.group(1) + "'" + redacted + "'"
    return match.group(1) + redacted


def _redact_generic_ascii(text):
    lower = text.lower()
    if not any(keyword in lower for keyword in _GENERIC_SECRET_PREFILTER):
        return text, 0
    threshold = max(_DENSE_GENERIC_CANDIDATE_MIN,
                    len(text) // _DENSE_GENERIC_CANDIDATE_DIVISOR)
    candidates = list(islice(
        _GENERIC_KEY_CANDIDATE.finditer(text), threshold + 1))
    if len(candidates) > threshold:
        # Dense secret tables invert the cost model: the scanner would do
        # Python-level work for almost every byte, while the original regex
        # substitution stays in C. subn is exactly the legacy replacement.
        return _GENERIC_SECRET_PATTERN.subn(_generic_replacement, text)
    out = []
    cursor = 0
    search_from = 0
    count = 0
    for candidate in candidates:
        key_end = candidate.start() + 1
        start = _generic_key_start(lower, key_end)
        if start is None or start < search_from:
            continue
        match = _GENERIC_SECRET_PATTERN.match(text, start)
        if match is None:
            continue
        out.append(text[cursor:start])
        out.append(_generic_replacement(match))
        cursor = match.end()
        search_from = match.end()
        count += 1
    if not count:
        return text, 0
    out.append(text[cursor:])
    return "".join(out), count


def redact(text):
    """Return (redacted_text, redaction_count). Pure function."""
    count = 0
    ascii_fast_path = len(text) >= _ASCII_FAST_PATH_MIN_CHARS and text.isascii()
    lower = text.lower() if ascii_fast_path else ""

    for kind, pattern in _SECRET_SHAPES:
        if ascii_fast_path and not _shape_marker_present(kind, text, lower):
            continue
        if kind == "generic-secret" and ascii_fast_path:
            text, hits = _redact_generic_ascii(text)
            count += hits
            continue

        def _sub(match, kind=kind):
            nonlocal count
            count += 1
            if kind == "bearer-token":
                return match.group(1) + "[REDACTED:bearer-token]"
            if kind == "basic-authorization":
                return match.group(1) + "[REDACTED:basic-authorization]"
            if kind == "uri-userinfo-password":
                return (match.group(1) +
                        "[REDACTED:uri-userinfo-password]" + match.group(2))
            if kind == "cookie":
                return match.group(1) + "[REDACTED:cookie]"
            if kind == "generic-secret":
                # preserve assignment syntax and quote style, redact only
                # the value. Groups 2/3/4 are double-quoted, single-quoted,
                # and unquoted secret-shaped values.
                return _generic_replacement(match)
            return "[REDACTED:%s]" % kind
        text = pattern.sub(_sub, text)
    return text, count


# -- storage layout ----------------------------------------------------------

def _connect(root):
    db_path = root / "index.sqlite3"
    conn = sqlite3.connect(str(db_path), timeout=SQLITE_TIMEOUT_S)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS entries ("
        " sha256 TEXT PRIMARY KEY, ts REAL, tool TEXT, session TEXT,"
        " bytes INTEGER, redactions INTEGER, encoding TEXT, preview TEXT)")
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts"
        " USING fts5(sha256 UNINDEXED, content)")
    return conn


def _blob_path(root, digest):
    return root / "blobs" / digest[:2] / digest


# Windows CRT opens fds in text mode by default, silently expanding \n
# to \r\n on write and corrupting both binary blobs and utf-8 text.
_O_BIN = getattr(os, "O_BINARY", 0)


def _write_all(fd, data):
    """Write every byte despite os.write short-write semantics."""
    view = memoryview(data)
    written = 0
    while written < len(view):
        count = os.write(fd, view[written:])
        if count <= 0:
            raise OSError("short write made no progress")
        written += count


def _unlink_file(path):
    try:
        os.unlink(path)
    except PermissionError:
        # Blob tmp files are created read-only (0o444). Windows refuses to
        # delete read-only files until the attribute is cleared.
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        os.unlink(path)


def _is_binary(raw):
    if b"\x00" in raw[:BINARY_SNIFF_BYTES]:
        return True
    try:
        raw[:BINARY_SNIFF_BYTES].decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def put_bytes(raw, root, tool="", session=""):
    """Store bytes after redaction and return (result, error)."""
    if not raw:
        return None, "empty input - nothing to store"

    binary = _is_binary(raw)
    if binary:
        text, redactions = "", 0
    else:
        decoded = raw.decode("utf-8", errors="replace")
        text, redactions = redact(decoded)
        raw = text.encode("utf-8")

    digest = hashlib.sha256(raw).hexdigest()
    blob = _blob_path(root, digest)
    deduped = blob.is_file()
    if not deduped:
        blob.parent.mkdir(parents=True, exist_ok=True)
        tmp = blob.with_name(
            blob.name + ".tmp-%d-%d" % (os.getpid(), time.time_ns()))
        try:
            # O_EXCL plus a nanosecond-qualified name: concurrent writers
            # never clobber a half-written tmp, even inside one process.
            fd = os.open(str(tmp),
                         os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BIN,
                         0o444)
            try:
                _write_all(fd, raw)
            finally:
                os.close(fd)
            try:
                os.replace(str(tmp), str(blob))
            except OSError:
                if not blob.is_file():
                    raise
                # Another writer won the same content-addressed race while
                # this blob was being written. The path is the sha256 of the
                # same bytes, so this is dedupe success, not data loss.
                deduped = True
                try:
                    _unlink_file(str(tmp))
                except OSError:
                    pass
        except OSError as exc:
            try:
                _unlink_file(str(tmp))
            except OSError:
                pass
            return None, "cannot write blob: %s" % exc

    root.mkdir(parents=True, exist_ok=True)
    inserted = False
    preview = text[:240] if text else ""
    for attempt in range(SQLITE_LOCK_ATTEMPTS):
        try:
            conn = _connect(root)
            try:
                # INSERT OR IGNORE makes same-digest concurrency atomic. A
                # loser of the race is successful dedupe because the identical
                # blob and first metadata row are already durable; it must not
                # error or duplicate the FTS row.
                cursor = conn.execute(
                    "INSERT OR IGNORE INTO entries VALUES (?,?,?,?,?,?,?,?)",
                    (digest, time.time(), tool or "", session or "",
                     len(raw), redactions,
                     "binary" if binary else "utf-8", preview))
                inserted = cursor.rowcount != 0
                if inserted and text:
                    conn.execute(
                        "INSERT INTO entries_fts (sha256, content) VALUES (?,?)",
                        (digest, text))
                conn.commit()
            finally:
                conn.close()
            break
        except sqlite3.OperationalError as exc:
            locked = "locked" in str(exc).lower()
            if not locked or attempt + 1 >= SQLITE_LOCK_ATTEMPTS:
                return None, "sqlite error: %s" % exc
            time.sleep(SQLITE_LOCK_RETRY_BASE_S * (2 ** attempt))
        except sqlite3.Error as exc:
            return None, "sqlite error: %s" % exc
    entry_deduped = not inserted

    return {
        "sha256": digest, "bytes": len(raw), "redactions": redactions,
        "encoding": "binary" if binary else "utf-8",
        "deduped": deduped or entry_deduped,
        "blob": str(blob)}, None


def cmd_put(args):
    root = args.root
    if args.file:
        try:
            raw = Path(args.file).read_bytes()
        except OSError as exc:
            return _fail("cannot read input file: %s" % exc)
    else:
        raw = sys.stdin.buffer.read()
    result, error = put_bytes(
        raw, root, tool=args.tool or "", session=args.session or "")
    if error:
        return _fail(error)
    _emit({"ok": True, "status": "ok", "result": result})
    return 0


def cmd_query(args):
    root = args.root
    if args.limit <= 0:
        return _fail("--limit must be positive")
    if not (root / "index.sqlite3").is_file():
        return _fail("store not initialized - no index at %s" % root)
    try:
        conn = _connect(root)
    except sqlite3.Error as exc:
        return _fail("sqlite error: %s" % exc)
    try:
        rows = conn.execute(
            "SELECT f.sha256, e.ts, e.tool, e.session, e.bytes,"
            " snippet(entries_fts, 1, '[', ']', '...', ?) AS snip,"
            " bm25(entries_fts) AS rank"
            " FROM entries_fts f JOIN entries e ON e.sha256 = f.sha256"
            " WHERE entries_fts MATCH ?"
            " ORDER BY rank LIMIT ?",
            (SNIPPET_TOKENS, args.query, args.limit)).fetchall()
    except sqlite3.Error as exc:
        return _fail("query error: %s" % exc)
    finally:
        conn.close()
    _emit({"ok": True, "status": "ok", "result": {
        "query": args.query,
        "hits": [{"sha256": r[0], "ts": r[1], "tool": r[2],
                  "session": r[3], "bytes": r[4], "snippet": r[5],
                  "rank": r[6], "trust": TRUST_LABEL} for r in rows],
        "count": len(rows)}})
    return 0


def _entry_metadata(root, digest):
    if not (root / "index.sqlite3").is_file():
        return {}
    conn = None
    try:
        conn = _connect(root)
        row = conn.execute(
            "SELECT ts, tool, session, redactions FROM entries WHERE sha256 = ?",
            (digest,)).fetchone()
    except sqlite3.Error:
        return {}
    finally:
        if conn is not None:
            conn.close()
    if not row:
        return {}
    return {"ts": row[0], "tool": row[1], "session": row[2],
            "redactions": row[3]}


def cmd_recall(args):
    root = args.root
    digest = args.sha256.lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        return _fail("sha256 must be 64 lowercase hex chars")
    blob = _blob_path(root, digest)
    if not blob.is_file():
        return _fail("blob not found: %s" % digest)
    try:
        raw = blob.read_bytes()
    except OSError as exc:
        return _fail("cannot read blob: %s" % exc)
    actual = hashlib.sha256(raw).hexdigest()
    if actual != digest:
        return _fail("blob digest mismatch: expected %s, got %s"
                     % (digest, actual))
    metadata = _entry_metadata(root, digest)
    citation = {"trust": TRUST_LABEL,
                "metadata_complete": bool(metadata)}
    citation.update(metadata)
    # --tail accepts an optional byte count: argparse const -1 means the bare
    # flag, a positive integer means exactly that many final bytes. Legacy
    # direct callers pass False/None/True booleans, normalized away here.
    tail_count = (args.tail if isinstance(args.tail, int)
                  and not isinstance(args.tail, bool) else None)
    if tail_count is not None and tail_count != -1 and tail_count <= 0:
        return _fail("--tail byte count must be a positive integer")
    if tail_count is not None and tail_count > 0 \
            and args.max_bytes is not None:
        return _fail("--tail count and --max-bytes are mutually exclusive")
    if args.out and (args.start is not None or args.tail):
        return _fail("--out and ranged recall are mutually exclusive")
    if args.out:
        out_path = Path(args.out)
        if out_path.exists():
            return _fail("output path exists - refusing to overwrite: %s"
                         % args.out)
        try:
            fd = os.open(str(out_path),
                         os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BIN,
                         0o644)
            try:
                _write_all(fd, raw)
            finally:
                os.close(fd)
        except OSError as exc:
            return _fail("cannot write output: %s" % exc)
        result = {"sha256": digest, "bytes": len(raw), "out": str(out_path),
                  "byte_range": {"start": 0, "end_exclusive": len(raw),
                                 "total": len(raw)}}
        result.update(citation)
        _emit({"ok": True, "status": "ok", "result": result})
        return 0
    max_bytes = (DEFAULT_RECALL_MAX_BYTES if args.max_bytes is None
                 else args.max_bytes)
    if tail_count is not None and tail_count > 0:
        max_bytes = tail_count
    if max_bytes <= 0:
        return _fail("--max-bytes must be a positive integer")
    if args.start is not None and args.start < 0:
        return _fail("--start must be a non-negative integer")
    if args.start is not None and args.tail:
        return _fail("--start and --tail are mutually exclusive")
    if args.full and args.start is not None:
        return _fail("--full and --start are mutually exclusive")
    if args.full and args.tail:
        return _fail("--full and --tail are mutually exclusive")
    if args.full and args.max_bytes is not None:
        return _fail("--full and --max-bytes are mutually exclusive")
    start = 0
    if args.full:
        view = raw
    else:
        if args.tail:
            start = max(0, len(raw) - max_bytes)
        else:
            start = 0 if args.start is None else args.start
        if start > len(raw):
            return _fail("--start exceeds blob byte length")
        end = min(len(raw), start + max_bytes)
        view = raw[start:end]
    end = start + len(view)
    truncated = len(view) != len(raw)
    encoding = "binary" if _is_binary(raw) else "utf-8"
    if encoding == "binary":
        content = base64.b64encode(view).decode("ascii")
    else:
        content = view.decode("utf-8", errors="replace")
    result = {
        "sha256": digest, "bytes": len(raw), "encoding": encoding,
        "returned_bytes": len(view), "truncated": truncated,
        "byte_range": {"start": start, "end_exclusive": end,
                       "total": len(raw)},
        "content": content}
    result.update(citation)
    if truncated:
        result["truncation"] = {
            "max_bytes": max_bytes,
            "omitted_bytes": len(raw) - len(view),
            "omitted_prefix_bytes": start,
            "omitted_suffix_bytes": len(raw) - end,
            "complete_file_hint": "use --out PATH to write the complete blob to a file",
            "full_inline_hint": "use --full only when the complete inline payload is intended",
        }
    _emit({"ok": True, "status": "ok", "result": result})
    return 0


def cmd_stats(args):
    root = args.root
    if not (root / "index.sqlite3").is_file():
        return _fail("store not initialized - no index at %s" % root)
    try:
        conn = _connect(root)
    except sqlite3.Error as exc:
        return _fail("sqlite error: %s" % exc)
    try:
        row = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(bytes),0),"
            " COALESCE(SUM(redactions),0) FROM entries").fetchone()
    except sqlite3.Error as exc:
        return _fail("sqlite error: %s" % exc)
    finally:
        conn.close()
    blob_count = 0
    blob_bytes = 0
    blobs_dir = root / "blobs"
    if blobs_dir.is_dir():
        for fanout in blobs_dir.iterdir():
            if fanout.is_dir():
                for b in fanout.iterdir():
                    if b.is_file() and ".tmp-" not in b.name:
                        blob_count += 1
                        blob_bytes += b.stat().st_size
    db_bytes = (root / "index.sqlite3").stat().st_size
    _emit({"ok": True, "status": "ok", "result": {
        "entries": row[0], "content_bytes": row[1],
        "redactions_total": row[2], "blobs": blob_count,
        "blob_bytes": blob_bytes, "index_bytes": db_bytes,
        "root": str(root)}})
    return 0


def gc_store(root, max_age_days=None, apply=True):
    """Orphan and max-age cleanup, reusable by CLI and hook amortization.

    Returns (result, error). Result carries stale_rows/orphan_blobs counts;
    when apply is False the counts describe what a real run would remove.
    """
    if not (root / "index.sqlite3").is_file():
        return None, "store not initialized - no index at %s" % root
    try:
        conn = _connect(root)
    except sqlite3.Error as exc:
        return None, "sqlite error: %s" % exc
    removed_rows = 0
    removed_blobs = []
    try:
        referenced = {r[0] for r in conn.execute("SELECT sha256 FROM entries")}
        if max_age_days is not None:
            cutoff = time.time() - max_age_days * 86400
            stale = [r[0] for r in conn.execute(
                "SELECT sha256 FROM entries WHERE ts < ?", (cutoff,))]
            if apply and stale:
                conn.executemany(
                    "DELETE FROM entries WHERE sha256 = ?",
                    [(h,) for h in stale])
                conn.executemany(
                    "DELETE FROM entries_fts WHERE sha256 = ?",
                    [(h,) for h in stale])
                conn.commit()
                referenced -= set(stale)
            removed_rows = len(stale)
        orphans = []
        blobs_dir = root / "blobs"
        if blobs_dir.is_dir():
            for fanout in blobs_dir.iterdir():
                if not fanout.is_dir():
                    continue
                for b in fanout.iterdir():
                    if (b.is_file() and ".tmp-" not in b.name
                            and b.name not in referenced):
                        orphans.append(b)
        if apply:
            for b in orphans:
                try:
                    # Blobs are written read-only (0o444); plain unlink
                    # raises PermissionError on Windows and the silent
                    # swallow meant orphan cleanup never worked there.
                    _unlink_file(str(b))
                    removed_blobs.append(b.name)
                except OSError:
                    pass
        else:
            removed_blobs = [b.name for b in orphans]
    except sqlite3.Error as exc:
        return None, "sqlite error: %s" % exc
    finally:
        conn.close()
    return {"stale_rows": removed_rows,
            "orphan_blobs": len(removed_blobs)}, None


def cmd_gc(args):
    result, error = gc_store(
        args.root, max_age_days=args.max_age_days, apply=args.yes)
    if error:
        return _fail(error)
    _emit({"ok": True, "status": "ok", "result": {
        "dry_run": not args.yes,
        "stale_rows": result["stale_rows"],
        "orphan_blobs": result["orphan_blobs"],
        "note": "pass --yes to apply" if not args.yes else "applied"}})
    return 0


def _default_root():
    return Path(os.environ.get(
        "OUTPUT_EVIDENCE_ROOT",
        str(Path.cwd() / ".devin" / "output-evidence")))


def main(argv=None):
    parser = JsonArgumentParser(
        description="per-project raw tool output evidence store")
    parser.add_argument("--root", type=Path, default=_default_root(),
                        help="store root (default .devin/output-evidence)")
    root_parent = argparse.ArgumentParser(add_help=False)
    root_parent.add_argument("--root", type=Path, default=argparse.SUPPRESS)
    sub = parser.add_subparsers(
        dest="command", required=True, parser_class=JsonArgumentParser)

    p_put = sub.add_parser("put", parents=[root_parent])
    p_put.add_argument("--tool", default="")
    p_put.add_argument("--session", default="")
    p_put.add_argument("--file", default="")
    p_put.set_defaults(func=cmd_put)

    p_query = sub.add_parser("query", parents=[root_parent])
    p_query.add_argument("query")
    p_query.add_argument("--limit", type=int, default=10)
    p_query.set_defaults(func=cmd_query)

    p_recall = sub.add_parser("recall", parents=[root_parent])
    p_recall.add_argument("sha256")
    p_recall.add_argument("--out", default="")
    p_recall.add_argument("--max-bytes", type=int, default=None,
                          help="inline byte budget, default 8192")
    p_recall.add_argument("--start", type=int, default=None,
                          help="inline recall start byte offset")
    p_recall.add_argument("--tail", nargs="?", const=-1, type=int,
                          default=None,
                          help="recall the final bytes inline; optional byte "
                               "count (default --max-bytes budget)")
    p_recall.add_argument("--full", action="store_true",
                          help="return the complete blob inline")
    p_recall.set_defaults(func=cmd_recall)

    p_stats = sub.add_parser("stats", parents=[root_parent])
    p_stats.set_defaults(func=cmd_stats)

    p_gc = sub.add_parser("gc", parents=[root_parent])
    p_gc.add_argument("--max-age-days", type=float, default=None)
    p_gc.add_argument("--yes", action="store_true")
    p_gc.set_defaults(func=cmd_gc)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
