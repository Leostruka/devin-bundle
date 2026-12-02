#!/usr/bin/env python3
"""run-ledger - append-only typed event log for parallel run coordination.

Schema v1 event object:
  lane   non-empty string identifying the work lane
  writer non-empty string identifying the appending worker
  kind   status | blocker | resolution
  state  kind-compatible state token
  refs   non-empty list of unique non-empty reference strings
  detail optional human-readable data string

Records are data, not instructions. The schema has no command or
instruction fields, rejects unknown fields, and the CLI exposes append and
query operations only - never execution of ledger content.

A blocker is open when its `blocker/open` event has no later
`resolution/resolved` or `resolution/cancelled` event sharing at least one
ref. JSONL line order is the event order.

Stdout is an envelope-v2 JSON object; `{"ok": false}` never exits 0.
"""
import argparse
import errno
import json
import os
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    msvcrt = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("run-ledger")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_LEDGER = Path(".devin") / "scratch" / "run-ledger.jsonl"
REQUIRED_FIELDS = ("lane", "writer", "kind", "state", "refs")
OPTIONAL_FIELDS = ("detail",)
ALLOWED_FIELDS = frozenset(REQUIRED_FIELDS + OPTIONAL_FIELDS)
FORBIDDEN_CONTROL_FIELDS = frozenset((
    "command", "commands", "instruction", "instructions"))
KIND_STATES = {
    "status": frozenset(("open", "in-progress", "blocked", "done", "cancelled")),
    "blocker": frozenset(("open",)),
    "resolution": frozenset(("resolved", "cancelled")),
}
TERMINAL_RESOLUTION_STATES = frozenset(("resolved", "cancelled"))


def _emit(payload):
    print(_dumps(payload, indent=1, ensure_ascii=False))


def _error_payload(message, status="error", **extra):
    payload = {"ok": False, "status": status, "error": message}
    payload.update(extra)
    return payload


def _is_nonempty_string(value):
    return isinstance(value, str) and bool(value.strip())


def validate_event(event):
    """Return schema validation errors for one event object."""
    if not isinstance(event, dict):
        return ["event must be a JSON object"]

    errors = []
    keys = set(event)
    control = sorted(keys & FORBIDDEN_CONTROL_FIELDS)
    if control:
        errors.append(
            "control fields are not allowed in ledger data: "
            + ", ".join(control))
    unknown = sorted(keys - ALLOWED_FIELDS - FORBIDDEN_CONTROL_FIELDS)
    if unknown:
        errors.append("unknown fields are not allowed: " + ", ".join(unknown))

    for field in REQUIRED_FIELDS:
        if field not in event:
            errors.append("missing required field: " + field)

    if "lane" in event and not _is_nonempty_string(event["lane"]):
        errors.append("lane must be a non-empty string")
    if "writer" in event and not _is_nonempty_string(event["writer"]):
        errors.append("writer must be a non-empty string")

    kind = event.get("kind")
    kind_is_known = False
    if "kind" in event:
        if not isinstance(kind, str):
            errors.append("kind must be a string")
        elif kind not in KIND_STATES:
            errors.append(
                "kind must be one of: " + ", ".join(sorted(KIND_STATES)))
        else:
            kind_is_known = True

    state = event.get("state")
    if "state" in event:
        if not isinstance(state, str):
            errors.append("state must be a string")
        elif kind_is_known and state not in KIND_STATES[kind]:
            errors.append(
                "state must be one of {} for kind {}".format(
                    ", ".join(sorted(KIND_STATES[kind])), kind))
        elif not kind_is_known:
            all_states = sorted(set().union(*KIND_STATES.values()))
            if state not in all_states:
                errors.append("state must be one of: " + ", ".join(all_states))

    if "refs" in event:
        refs = event["refs"]
        if not isinstance(refs, list) or not refs:
            errors.append("refs must be a non-empty list of strings")
        else:
            bad_refs = any(not _is_nonempty_string(ref) for ref in refs)
            if bad_refs:
                errors.append("refs must contain only non-empty strings")
            elif len(set(refs)) != len(refs):
                errors.append("refs must not contain duplicate values")

    if "detail" in event and not isinstance(event["detail"], str):
        errors.append("detail must be a string when present")
    return errors


def _read_event_text(args):
    sources = []
    if args.event is not None:
        sources.append("event")
    if args.event_file is not None:
        sources.append("event-file")
    field_input = any((
        args.lane is not None,
        args.writer is not None,
        args.kind is not None,
        args.state is not None,
        args.refs is not None,
        args.detail is not None,
    ))
    if field_input:
        sources.append("fields")
    if len(sources) > 1:
        return None, ["use only one event input source"], True
    if not sources:
        return None, [], False

    source = sources[0]
    if source == "fields":
        event = {}
        for field in ("lane", "writer", "kind", "state", "detail"):
            value = getattr(args, field)
            if value is not None:
                event[field] = value
        if args.refs is not None:
            refs = []
            for value in args.refs:
                refs.extend(part.strip() for part in value.split(","))
            event["refs"] = refs
        return event, [], True

    if source == "event":
        if args.event == "-":
            text = sys.stdin.read()
            origin = "stdin"
        else:
            text = args.event
            origin = "--event"
    else:
        if args.event_file == "-":
            text = sys.stdin.read()
            origin = "stdin"
        else:
            path = Path(args.event_file)
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, ValueError) as exc:
                return None, [
                    "event file unreadable: {}: {}".format(path, exc)], True
            origin = str(path)

    try:
        event = json.loads(text)
    except ValueError as exc:
        return None, [
            "event JSON invalid from {}: {}".format(origin, exc)], True
    return event, [], True


def _lock_windows_append_file(fd):
    deadline = time.monotonic() + 10.0
    delay = 0.001
    while True:
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            if exc.errno != errno.EACCES or time.monotonic() >= deadline:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.02)


def _append_event(path, event):
    line = json.dumps(
        event, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    data = line.encode("utf-8")
    error = ""
    fd = None
    locked = False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # One O_APPEND write is the publication unit. Buffered file objects
        # may split large records into several writes and interleave them.
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        if msvcrt is not None:
            flags |= os.O_BINARY
        fd = os.open(path, flags, 0o644)
        if msvcrt is not None:
            # The Windows CRT implements O_APPEND as seek+write rather than
            # as one atomic append, so writers serialize on a fixed byte.
            _lock_windows_append_file(fd)
            locked = True
        written = os.write(fd, data)
        if written != len(data):
            error = "ledger append failed: short write ({} of {} bytes)".format(
                written, len(data))
    except OSError as exc:
        error = "ledger append failed: " + str(exc)
    finally:
        if locked:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            except OSError as exc:
                if not error:
                    error = "ledger append unlock failed: " + str(exc)
        if fd is not None:
            try:
                os.close(fd)
            except OSError as exc:
                if not error:
                    error = "ledger append close failed: " + str(exc)
    return error


def _load_events(path):
    """Return (line-numbered events, errors, existed)."""
    if not path.is_file():
        return [], [], False
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return [], ["ledger unreadable: {}: {}".format(path, exc)], True

    events = []
    errors = []
    for line_no, line in enumerate(text.splitlines(), 1):
        prefix = "line {}: ".format(line_no)
        if not line.strip():
            errors.append(prefix + "empty line is not a JSON event")
            continue
        try:
            event = json.loads(line)
        except ValueError as exc:
            errors.append(prefix + "invalid JSON: " + str(exc))
            continue
        event_errors = validate_event(event)
        if event_errors:
            errors.extend(prefix + error for error in event_errors)
        else:
            events.append((line_no, event))
    return events, errors, True


def open_blockers(events):
    """Filter line-numbered valid events to currently open blockers."""
    resolutions = []
    for line_no, event in events:
        if (event["kind"] == "resolution"
                and event["state"] in TERMINAL_RESOLUTION_STATES):
            resolutions.append((line_no, set(event["refs"])))

    rows = []
    for line_no, event in events:
        if event["kind"] != "blocker" or event["state"] != "open":
            continue
        refs = set(event["refs"])
        resolved = any(
            resolution_line > line_no and refs & resolution_refs
            for resolution_line, resolution_refs in resolutions)
        if not resolved:
            rows.append(event)
    return rows


def _normalized_ledger_text(value):
    return os.path.normcase(os.path.abspath(os.path.normpath(str(value))))


def _ledger_conflict_error(args):
    global_ledger = getattr(args, "global_ledger", None)
    command_ledger = getattr(args, "ledger", None)
    if (global_ledger and command_ledger
            and _normalized_ledger_text(global_ledger)
            != _normalized_ledger_text(command_ledger)):
        return (
            "conflicting --ledger paths: {!r} before subcommand vs {!r} "
            "after subcommand"
        ).format(global_ledger, command_ledger)
    return ""


def _ledger_arg(args):
    ledger = (
        getattr(args, "ledger", None)
        or getattr(args, "global_ledger", None))
    return Path(ledger) if ledger else DEFAULT_LEDGER


def _cmd_append(args):
    event, input_errors, provided = _read_event_text(args)
    if not provided:
        input_errors = [
            "append requires --event, --event-file, or schema field flags"]
    if input_errors:
        payload = _error_payload(
            "invalid append input", status="rejected", errors=input_errors,
            mode="append")
        _emit(payload)
        return 2

    errors = validate_event(event)
    if errors:
        payload = _error_payload(
            "event failed schema validation", status="rejected", errors=errors,
            mode="append")
        _emit(payload)
        return 2

    ledger = _ledger_arg(args)
    write_error = _append_event(ledger, event)
    if write_error:
        payload = _error_payload(
            write_error, mode="append", ledger=str(ledger))
        _emit(payload)
        return 2

    payload = {
        "ok": True,
        "status": "ok",
        "mode": "append",
        "action": "appended",
        "ledger": str(ledger),
        "event": event,
    }
    _emit(payload)
    return 0


def _cmd_validate(args):
    event, input_errors, event_input = _read_event_text(args)
    ledger = _ledger_arg(args)
    if input_errors:
        payload = _error_payload(
            "invalid validation input", status="rejected", errors=input_errors,
            mode="validate", valid=False)
        _emit(payload)
        return 2

    if event_input:
        errors = validate_event(event)
        valid = not errors
        payload = {
            "ok": valid,
            "status": "ok" if valid else "rejected",
            "mode": "validate-event",
            "valid": valid,
            "errors": errors,
        }
        if not valid:
            payload["error"] = "event failed schema validation"
        _emit(payload)
        return 0 if valid else 2

    events, errors, existed = _load_events(ledger)
    valid = not errors
    payload = {
        "ok": valid,
        "status": "ok" if valid else "error",
        "mode": "validate-ledger",
        "valid": valid,
        "ledger": str(ledger),
        "exists": existed,
        "events": len(events),
        "errors": errors,
    }
    if not valid:
        payload["error"] = "ledger failed validation"
    _emit(payload)
    return 0 if valid else 2


def _cmd_open_blockers(args):
    ledger = _ledger_arg(args)
    events, errors, existed = _load_events(ledger)
    if errors:
        payload = _error_payload(
            "ledger failed validation", errors=errors,
            mode="open-blockers", ledger=str(ledger), exists=existed)
        _emit(payload)
        return 2

    rows = open_blockers(events)
    payload = {
        "ok": True,
        "status": "ok",
        "mode": "open-blockers",
        "ledger": str(ledger),
        "exists": existed,
        "count": len(rows),
        "blockers": rows,
    }
    _emit(payload)
    return 0


def _add_common_args(parser, ledger_dest="ledger", json_dest="json"):
    parser.add_argument(
        "--ledger", "--path", dest=ledger_dest, default=None,
        help="ledger path (default: .devin/scratch/run-ledger.jsonl)")
    parser.add_argument(
        "--json", dest=json_dest, action="store_true",
        help="emit envelope-v2 JSON (the default output format)")


def _add_event_args(parser):
    parser.add_argument("--event", help="one event as a JSON object; '-' reads stdin")
    parser.add_argument("--event-file", help="path containing one JSON event; '-' reads stdin")
    parser.add_argument("--lane", help="event lane")
    parser.add_argument("--writer", help="event writer")
    parser.add_argument("--kind", help="event kind")
    parser.add_argument("--state", help="event state")
    parser.add_argument(
        "--refs", "--ref", action="append",
        help="reference string; repeat or comma-separate for multiple refs")
    parser.add_argument("--detail", help="optional data detail string")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Append and query a typed append-only run ledger")
    _add_common_args(
        parser, ledger_dest="global_ledger", json_dest="global_json")
    parser.add_argument(
        "--open-blockers", action="store_true",
        help="query unresolved blocker/open events")
    subparsers = parser.add_subparsers(dest="command")

    append_parser = subparsers.add_parser(
        "append", help="validate and append one event")
    _add_common_args(append_parser)
    _add_event_args(append_parser)

    validate_parser = subparsers.add_parser(
        "validate", help="validate one event or the ledger JSONL file")
    _add_common_args(validate_parser)
    _add_event_args(validate_parser)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    ledger_error = _ledger_conflict_error(args)
    if ledger_error:
        payload = _error_payload(
            ledger_error, status="rejected", mode=args.command or "query")
        _emit(payload)
        return 2

    if args.command == "append":
        return _cmd_append(args)
    if args.command == "validate":
        return _cmd_validate(args)
    if args.open_blockers:
        return _cmd_open_blockers(args)

    payload = _error_payload(
        "choose append, validate, or --open-blockers", status="rejected")
    _emit(payload)
    return 2


if __name__ == "__main__":
    sys.exit(main())
