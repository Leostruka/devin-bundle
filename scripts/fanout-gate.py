#!/usr/bin/env python3
"""fanout-gate - lightweight pre-dispatch fan-out budget check.

Primary input is the controller-declared number of currently active lanes:

    fanout-gate.py --active 4 --cap 3

A JSON/JSONL state file can supply the count instead. Supported shapes are
intentionally simple: an object with `active`, `active_lanes`, or
`active_count`; an object with a lane list under `lanes` or `records`; a top-
level lane list; or JSONL lane snapshots. When both inputs are present,
`--active` is authoritative because it is the controller's declaration.

Exit 0 pass/override/report, 1 over-cap rejection, 2 input or journal error.
Stdout is an envelope-v2 JSON object; `{"ok": false}` never exits 0.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("fanout-gate")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_CAP = 3
DEFAULT_JOURNAL = Path(".devin") / "scratch" / "fanout-gate-overrides.jsonl"
# stale-running is deliberately absent: in real subagent-trace ledgers it is
# zombie-dominated (lanes whose sessions ended without closure accumulate
# forever - measured 1488 stale vs 12 genuinely running on 2026-12-02), so
# counting it makes the gate reject every dispatch permanently. Zombies
# consume no compute, which is what the cap limits. Live-but-quiet workers
# surface through fleet-monitor attention paths instead. blocked stays: a
# blocked lane still holds its worktree/branch namespace and unresolved
# blocked work is exactly when adding fresh parallelism is wrong.
ACTIVE_STATES = {
    "active", "running", "in_progress", "in-progress", "dispatched",
    "started", "blocked",
}
INACTIVE_STATES = {
    "done", "complete", "completed", "closed", "stopped", "failed",
    "failure", "error", "timeout", "cancelled", "canceled", "needs-review",
}
COUNT_KEYS = ("active", "active_lanes", "active_count")
LANE_LIST_KEYS = ("lanes", "records", "dispatches", "agents")


def _emit(payload):
    print(_dumps(payload, indent=1, ensure_ascii=False))


def _rooted(path_text, root):
    path = Path(path_text)
    if not path.is_absolute():
        path = root / path
    return path


def _count_value(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value >= 0:
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _row_status(row):
    for key in ("status", "state", "phase"):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    if row.get("active") is True or row.get("running") is True:
        return "running"
    if row.get("active") is False or row.get("running") is False:
        return "done"
    return ""


def _row_is_active(row):
    status = _row_status(row)
    if status in ACTIVE_STATES:
        return True
    if status in INACTIVE_STATES:
        return False
    if status:
        return False
    # A lane record without lifecycle metadata is treated as active only
    # when it carries lane identity. This keeps simple active-lane state
    # files useful without counting arbitrary malformed objects.
    return any(row.get(key) for key in ("id", "lane_id", "title", "task"))


def _lane_key(row, index):
    for key in ("id", "lane_id", "title", "task"):
        value = row.get(key)
        if value not in (None, ""):
            return key + ":" + str(value)
    return "row:{}".format(index)


def _count_lane_rows(rows):
    latest = {}
    for index, row in enumerate(rows):
        if isinstance(row, dict):
            latest[_lane_key(row, index)] = row
    return sum(1 for row in latest.values() if _row_is_active(row))


def _count_from_json(data):
    if isinstance(data, list):
        rows = [row for row in data if isinstance(row, dict)]
        return _count_lane_rows(rows), {"shape": "json-list", "lane_rows": len(rows)}, ""
    if not isinstance(data, dict):
        return None, {}, "state root must be an object or list"

    for key in COUNT_KEYS:
        if key in data:
            direct = _count_value(data.get(key))
            if direct is not None:
                return direct, {"shape": "count-field", "field": key}, ""
            if isinstance(data.get(key), list):
                rows = [row for row in data[key] if isinstance(row, dict)]
                return (_count_lane_rows(rows),
                        {"shape": "lane-list", "field": key, "lane_rows": len(rows)}, "")
            return None, {}, "state field {} must be a non-negative integer or lane list".format(key)

    counts = data.get("counts")
    if isinstance(counts, dict):
        total = 0
        found = False
        for state in ACTIVE_STATES:
            value = _count_value(counts.get(state))
            if value is not None:
                total += value
                found = True
        if found:
            return total, {"shape": "fleet-counts", "field": "counts"}, ""

    for key in LANE_LIST_KEYS:
        if isinstance(data.get(key), list):
            rows = [row for row in data[key] if isinstance(row, dict)]
            return (_count_lane_rows(rows),
                    {"shape": "lane-list", "field": key, "lane_rows": len(rows)}, "")

    if any(key in data for key in ("status", "state", "id", "lane_id", "title", "task")):
        return int(_row_is_active(data)), {"shape": "single-lane"}, ""
    return None, {}, "state object has no active count or lane list"


def _read_state(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, {}, "state file unreadable: " + str(exc)
    if not text.strip():
        return None, {}, "state file is empty"

    try:
        data = json.loads(text)
    except ValueError:
        rows = []
        malformed = 0
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                malformed += 1
                continue
            if isinstance(row, dict):
                rows.append(row)
        if malformed:
            return None, {}, "state file has {} malformed JSONL lines".format(malformed)
        if not rows:
            return None, {}, "state file is neither JSON nor JSONL lane records"
        return (_count_lane_rows(rows),
                {"shape": "jsonl", "lane_rows": len(rows)}, "")
    return _count_from_json(data)


def _structured_reason(active, cap):
    excess = active - cap
    if active == cap:
        message = (
            "dispatch would exceed fan-out cap: "
            "{} active + 1 dispatch > cap {}"
        ).format(active, cap)
    else:
        message = (
            "active lanes exceed fan-out cap: {} > {}").format(active, cap)
    return {
        "code": "over_cap",
        "message": message,
        "active": active,
        "cap": cap,
        "excess": excess,
    }


def _assessment(active, cap):
    if active > cap:
        return "over_cap"
    if active == cap:
        return "at_cap"
    return "within_cap"


def _append_journal(path, entry):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _base_payload(root, cap, report):
    return {
        "ok": True,
        "status": "ok",
        "root": str(root),
        "cap": cap,
        "default_cap": DEFAULT_CAP,
        "report_only": bool(report),
    }


def _input_error(payload, message, report):
    payload.update({
        "assessment": "input_error",
        "decision": "report" if report else "error",
        "error": message,
    })
    if report:
        payload["ok"] = True
        payload["status"] = "degraded"
        return 0
    payload["ok"] = False
    payload["status"] = "error"
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check the controller-declared active-lane fan-out budget")
    parser.add_argument("--active", type=int, metavar="N",
                        help="controller-declared count of currently active lanes")
    parser.add_argument("--state-file", default=None,
                        help="JSON/JSONL lane state file")
    parser.add_argument("--cap", type=int, default=DEFAULT_CAP,
                        help="maximum active lanes (default: 3)")
    parser.add_argument("--override-reason", default=None,
                        help="required non-empty reason for an over-cap override")
    parser.add_argument("--report", action="store_true",
                        help="report only; never fail and never write the override journal")
    parser.add_argument("--root", default=".",
                        help="project root for relative state/journal paths")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    report = bool(args.report)
    payload = _base_payload(root, args.cap, report)

    if not root.is_dir():
        code = _input_error(payload, "root is not a directory: " + str(root), report)
        _emit(payload)
        return code
    if args.cap < 1:
        code = _input_error(payload, "cap must be a positive integer", report)
        _emit(payload)
        return code
    if args.active is not None and args.active < 0:
        code = _input_error(payload, "active must be a non-negative integer", report)
        _emit(payload)
        return code

    override_reason = (args.override_reason or "").strip()
    if args.override_reason is not None and not override_reason:
        code = _input_error(payload, "override reason must be non-empty", report)
        _emit(payload)
        return code

    explicit_state = args.state_file is not None
    state_path = _rooted(args.state_file, root) if args.state_file else None

    active = None
    source = ""
    state_detail = {}
    input_error = ""

    if args.active is not None:
        active = args.active
        source = "explicit"
        if explicit_state:
            state_count, state_detail, state_error = _read_state(state_path)
            if state_error:
                input_error = state_error
            else:
                state_detail["count"] = state_count
                source = "explicit+state-file"
    elif state_path is not None:
        active, state_detail, input_error = _read_state(state_path)
        source = "state-file"
    else:
        input_error = "active lane count unavailable: pass --active N or --state-file PATH"

    if input_error or active is None:
        code = _input_error(payload, input_error or "active lane count unavailable", report)
        _emit(payload)
        return code

    assessment = _assessment(active, args.cap)
    over_cap = assessment == "over_cap"
    would_exceed_cap = active >= args.cap
    payload.update({
        "active": active,
        "assessment": assessment,
        "over_cap": over_cap,
        "would_exceed_cap": would_exceed_cap,
        "input": {
            "source": source,
            "state_file": str(state_path) if state_path is not None else None,
            "state": state_detail,
        },
        "override": {
            "provided": bool(override_reason),
            "recorded": False,
        },
    })

    if report:
        payload["decision"] = "report"
        if would_exceed_cap:
            payload["reason"] = _structured_reason(active, args.cap)
        _emit(payload)
        return 0

    if not would_exceed_cap:
        payload["decision"] = "allow"
        if override_reason:
            payload["override"]["reason"] = override_reason
            payload["override"]["not_needed"] = True
        _emit(payload)
        return 0

    payload["reason"] = _structured_reason(active, args.cap)
    if not override_reason:
        payload["ok"] = False
        payload["status"] = "rejected"
        payload["decision"] = "block"
        _emit(payload)
        return 1

    journal_path = root / DEFAULT_JOURNAL
    entry = {
        "event": "fanout_override",
        "t": int(time.time()),
        "active": active,
        "cap": args.cap,
        "excess": active - args.cap,
        "reason": override_reason,
        "source": source,
        "state_file": str(state_path) if state_path is not None else None,
    }
    try:
        _append_journal(journal_path, entry)
    except OSError as exc:
        payload["ok"] = False
        payload["status"] = "error"
        payload["decision"] = "error"
        payload["error"] = "override journal write failed: " + str(exc)
        _emit(payload)
        return 2

    payload["decision"] = "override"
    payload["override"].update({
        "recorded": True,
        "reason": override_reason,
        "journal": str(journal_path),
    })
    _emit(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
