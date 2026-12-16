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
