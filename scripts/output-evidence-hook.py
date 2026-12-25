#!/usr/bin/env python3
"""Archive PostToolUse overflow output into the output-evidence store.

Fast path is exact: no overflow_path means no disk reads, no store creation,
and no stdout. When the CLI reports an overflow file, archive it through the
content-addressed store so complete evidence remains retrievable without
occupying context. Secrets are redacted by the store before persistence.
The hook is advisory and fail-open; storage failures never block tool use.
"""
import importlib.util
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookrun  # noqa: E402

# Measured 4MiB end-to-end capture stays below 300ms on the reference
# workload set after dense-redaction optimization; larger outputs are
# reported as explicit skips instead of being archived partially.
DEFAULT_MAX_BYTES = 4 * 1024 * 1024
# Retention policy (2026-12-25, IN-25-07): unbounded stores measured at
# 33.5MB in 10 days with accelerating growth. gc already existed in the
# store CLI but nothing ever ran it. Archive events piggyback an amortized
# gc: at most once per GC_INTERVAL_S per store, stale entries older than
# OUTPUT_EVIDENCE_GC_MAX_AGE_DAYS (default 7) plus orphan blobs are removed.
# OUTPUT_EVIDENCE_GC=off disables. gc failures never affect archiving.
DEFAULT_GC_MAX_AGE_DAYS = 7.0
GC_INTERVAL_S = 24 * 3600
_STORE = None


def _store_script_path():
    from pathlib import Path
    return (Path(__file__).resolve().parents[1] / "extensions" /
            "output-evidence" / "store.py")


def _store_module():
    global _STORE
    if _STORE is None:
        path = _store_script_path()
        spec = importlib.util.spec_from_file_location(
            "output_evidence_store", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _STORE = mod
    return _STORE


def _max_bytes():
    try:
        value = int(os.environ.get("OUTPUT_EVIDENCE_MAX_BYTES", ""))
        return value if value > 0 else DEFAULT_MAX_BYTES
    except ValueError:
        return DEFAULT_MAX_BYTES


def _store_root():
    from pathlib import Path
    override = os.environ.get("OUTPUT_EVIDENCE_ROOT")
    if override:
        return Path(override).resolve()
    start = Path(os.environ.get("DEVIN_PROJECT_DIR") or os.getcwd()).resolve()
    cur = start
    for _ in range(10):
        if (cur / ".devin").is_dir() or (cur / "manifest.json").is_file():
            return cur / ".devin" / "output-evidence"
        if cur.parent == cur:
            break
        cur = cur.parent
    return start / ".devin" / "output-evidence"


def _payload():
    try:
        _hookrun.pin_stdio_utf8(sys.stdin)
        data = json.load(sys.stdin)
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, EOFError, ValueError, OSError):
        return None


def _shell_quote(value):
    text = str(value)
    if os.name == "nt":
        return '"' + text.replace('"', '') + '"'
    import shlex
    return shlex.quote(text)


def _gc_max_age_days():
    try:
        value = float(os.environ.get("OUTPUT_EVIDENCE_GC_MAX_AGE_DAYS", ""))
        return value if value > 0 else DEFAULT_GC_MAX_AGE_DAYS
    except ValueError:
        return DEFAULT_GC_MAX_AGE_DAYS


def _maybe_gc(root):
    """Amortized retention gc, at most once per GC_INTERVAL_S per store."""
    if os.environ.get("OUTPUT_EVIDENCE_GC", "").lower() == "off":
        return
    marker = root / ".last-gc"
    now = time.time()
    try:
        if marker.is_file() and \
                now - float(marker.read_text(
                    encoding="utf-8").strip()) < GC_INTERVAL_S:
            return
    except (OSError, ValueError):
        pass
    try:
        result, error = _store_module().gc_store(
            root, max_age_days=_gc_max_age_days(), apply=True)
    except Exception as exc:
        _hookrun.emit_metric(
            "output-evidence", gc="exception", error=type(exc).__name__)
        return
    try:
        marker.write_text(str(now), encoding="utf-8")
    except OSError:
        pass
    if error:
        _hookrun.emit_metric("output-evidence", gc="error")
        return
    _hookrun.emit_metric(
        "output-evidence", gc="ran", stale_rows=result["stale_rows"],
        orphan_blobs=result["orphan_blobs"])


def _emit_context(context):
    json.dump({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": context,
    }}, sys.stdout, ensure_ascii=False)
    sys.stdout.write("\n")


def main():
    data = _payload()
    if not data:
        return 0
    response = data.get("tool_response")
    if not isinstance(response, dict):
        return 0
    overflow = response.get("overflow_path")
    if not isinstance(overflow, str) or not overflow:
        return 0
    started = time.monotonic()
    from pathlib import Path
    path = Path(overflow)
    try:
        size = path.stat().st_size
    except OSError:
        _hookrun.emit_metric("output-evidence", skipped="missing-overflow")
        return 0
    max_bytes = _max_bytes()
    if size == 0:
        _hookrun.emit_metric("output-evidence", skipped="size", bytes=size)
        return 0
    if size > max_bytes:
        _hookrun.emit_metric("output-evidence", skipped="size", bytes=size)
        _emit_context(
            "output-evidence: overflow not archived bytes=%s cap=%s; "
            "inspect the overflow_path from the tool response or raise "
            "OUTPUT_EVIDENCE_MAX_BYTES." % (size, max_bytes))
        return 0
    try:
        raw = path.read_bytes()
        result, error = _store_module().put_bytes(
            raw, _store_root(),
            tool=str(data.get("tool_name") or ""),
            session=str(data.get("session_id") or ""))
    except Exception as exc:
        _hookrun.emit_metric(
            "output-evidence", skipped="exception", error=type(exc).__name__)
        return 0
    elapsed_ms = round((time.monotonic() - started) * 1000, 2)
    if error:
        _hookrun.emit_metric(
            "output-evidence", skipped="store-error", elapsed_ms=elapsed_ms)
        return 0
    _hookrun.emit_metric(
        "output-evidence", archived=1, bytes=result["bytes"],
        redactions=result["redactions"], elapsed_ms=elapsed_ms)
    _maybe_gc(_store_root())
    store_cmd = "%s %s --root %s" % (
        _shell_quote(sys.executable), _shell_quote(_store_script_path()),
        _shell_quote(_store_root()))
    context = (
        "output-evidence: archived complete overflow output "
        "sha256=%s bytes=%s redactions=%s encoding=%s. "
        "Recall bounded with `%s recall %s`; "
        "add `--tail` for final bytes or `--out <path>` for complete bytes."
        % (result["sha256"], result["bytes"], result["redactions"],
           result["encoding"], store_cmd, result["sha256"]))
    _emit_context(context)
    return 0


if __name__ == "__main__":
    sys.exit(main())
