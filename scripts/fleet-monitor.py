#!/usr/bin/env python3
"""fleet-monitor - cooldown-controlled actor for attention-first fleet lanes.

Default mode is dry-run: recommendations are emitted, nothing is written.
``--apply`` journals resume nudges/escalations and creates abort flags. Runtime
journal state lives under ``.devin/scratch/fleet-monitor/``; abort flags use the
existing ``.devin/subagent-abort/<id>`` contract. This tool never kills a
process and never emulates wake-on-mention.

Input is a fleet summary produced by ``scripts/subagent-trace.py --summary``,
either invoked directly (default) or supplied with ``--summary-file PATH``
(``-`` reads stdin). When available, ``devin ls --format json`` is consulted
for live session evidence. Title/path and title+agent+time correlations are
heuristic and are never sufficient for destructive control decisions.

Abort policy is fail-closed. ``--auto-abort`` or a policy file containing
``{"auto_abort": true}`` enables the global policy. A lane policy file may
instead contain::

    {
      "human_approved": true,
      "lanes": {
        "manual:s1": {"auto_abort": true, "approved_by": "human"}
      }
    }

Lane keys may be the fleet ``ref`` (for example ``manual:s1``) or the manual
dispatch id (``s1``). Even with policy approval, abort flags require an
authoritative controller-written dispatch manifest whose session id is live in
``devin ls``. The default optional manifest path is
``.devin/subagent-dispatch-manifest.json``; ``--dispatch-manifest`` overrides
it. Accepted forms are::

    {"dispatches": [{"id": "s1", "session_id": "sess-live"}]}
    {"lanes": {"manual:s1": {"session_id": "sess-live"}}}

Without that authoritative exact-session binding the abort action is skipped.

JSON stdout is envelope v2. Any emitted ``{"ok": false}`` exits non-zero.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("fleet-monitor")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_COOLDOWN_SECONDS = 900.0
DEFAULT_STALE_MINUTES = 30.0
DEVIN_LS_TIMEOUT_SECONDS = 8.0
STATE_RELATIVE = Path(".devin") / "scratch" / "fleet-monitor"
DISPATCH_MANIFEST_RELATIVE = Path(".devin") / "subagent-dispatch-manifest.json"
JOURNAL_NAME = "actions.jsonl"
ABORT_ID_RE = re.compile(r"[A-Za-z0-9._-]+\Z")
ACTION_RESUME_NUDGE = "resume_nudge"
ACTION_ESCALATION = "escalation"
ACTION_ABORT_FLAG = "abort_flag"


def _emit(payload):
    print(_dumps(payload, indent=1, ensure_ascii=False))


def _error_payload(message, **extra):
    payload = {"ok": False, "status": "error", "error": message}
    payload.update(extra)
    return payload


def _brief(value, limit=180):
    text = str(value or "")
    if len(text) <= limit:
        return text
    return text[:limit - 1] + "…"


def _finite_number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value)
        except (ValueError, OverflowError):
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def _resolve_path(root, raw):
    path = Path(str(raw))
    if not path.is_absolute():
        path = root / path
    return path


def _read_json_file(path):
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except FileNotFoundError:
        return None, "file not found: " + str(path)
    except (OSError, ValueError) as exc:
        return None, "invalid or unreadable JSON in {}: {}".format(path, exc)


def _validate_summary_payload(data):
    if isinstance(data, list):
        data = {"ok": True, "records": data, "counts": {}}
    if not isinstance(data, dict):
        return None, "fleet summary root must be a JSON object"
    if data.get("ok") is False:
        return None, "fleet summary reports ok=false: " + _brief(
            data.get("error") or data.get("status") or "unspecified error")
    records = data.get("records")
    if not isinstance(records, list):
        return None, "fleet summary must contain a records array"
    return data, ""


def _load_summary(args, root):
    if args.summary_file:
        if args.summary_file == "-":
            try:
                data = json.loads(sys.stdin.read())
            except ValueError as exc:
                return None, "invalid fleet summary JSON on stdin: " + str(exc), "stdin"
            source = "stdin"
        else:
            path = _resolve_path(root, args.summary_file)
            data, error = _read_json_file(path)
            if error:
                return None, error, str(path)
            source = "file:" + str(path)
    else:
        script = Path(__file__).with_name("subagent-trace.py")
        source = "subagent-trace --summary"
        if not script.is_file():
            return None, "missing fleet summary producer: " + str(script), source
        env = dict(os.environ)
        env["DEVIN_PROJECT_DIR"] = str(root)
        try:
            proc = subprocess.run(
                [sys.executable, str(script), "--summary", "--detail", "full",
                 "--max-records", "0",
                 "--stale-minutes", str(args.stale_minutes)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=30, env=env)
        except subprocess.TimeoutExpired:
            return None, "subagent-trace --summary timed out", source
        except OSError as exc:
            return None, "subagent-trace failed to start: " + str(exc), source
        if proc.returncode != 0:
            return None, (
                "subagent-trace --summary exited {}: {}".format(
                    proc.returncode, _brief(proc.stderr or proc.stdout, 240))), source
        try:
            data = json.loads(proc.stdout)
        except ValueError as exc:
            return None, "subagent-trace emitted invalid JSON: " + str(exc), source
    return _validate_summary_payload(data) + (source,)


def _session_list(payload):
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if not isinstance(payload, dict):
        return []
    if isinstance(payload.get("id"), str):
        return [payload]
    for key in ("sessions", "items", "results", "data"):
        rows = payload.get(key)
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    return []


def _load_devin_ls(args, root):
    info = {
        "available": False,
        "source": "disabled",
        "sessions_seen": 0,
        "warning": "",
    }
    if args.no_devin_ls:
        return None, info

    if args.devin_ls_file:
        path = _resolve_path(root, args.devin_ls_file)
        data, error = _read_json_file(path)
        info["source"] = "file:" + str(path)
        if error:
            info["warning"] = error
            return None, info
    else:
        exe = shutil.which("devin")
        info["source"] = "devin ls --format json"
        if not exe:
            info["warning"] = "devin executable not found"
            return None, info
        try:
            proc = subprocess.run(
                [exe, "ls", "--format", "json"], capture_output=True,
                text=True, encoding="utf-8", errors="replace",
                timeout=DEVIN_LS_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            info["warning"] = "devin ls timed out"
            return None, info
        except OSError as exc:
            info["warning"] = "devin ls failed to start: " + str(exc)
            return None, info
        if proc.returncode != 0:
            info["warning"] = "devin ls exited {}: {}".format(
                proc.returncode, _brief(proc.stderr or proc.stdout, 240))
            return None, info
        try:
            data = json.loads(proc.stdout)
        except ValueError as exc:
            info["warning"] = "devin ls emitted invalid JSON: " + str(exc)
            return None, info

    sessions = _session_list(data)
    info["sessions_seen"] = len(sessions)
    if not sessions:
        info["warning"] = "devin ls JSON contained no session objects"
        return None, info
    info["available"] = True
    return sessions, info


def _canonical_authoritative_key(key):
    key = str(key or "").strip()
    if key.startswith("manual:") and key[len("manual:"):]:
        return key[len("manual:"):]
    return key


def _put_authoritative_session(mapping, key, session_id, source, errors):
    key = _canonical_authoritative_key(key)
    session_id = str(session_id or "").strip()
    if not key or not session_id:
        errors.append("authoritative dispatch rows require a lane/id and session_id")
        return
    existing = mapping.get(key)
    if existing and existing["session_id"] != session_id:
        errors.append(
            "conflicting authoritative session ids for {}: {} vs {}".format(
                key, existing["session_id"], session_id))
        return
    mapping[key] = {"session_id": session_id, "source": source}


def _load_dispatch_manifest(path):
    """Load controller-written exact lane/session bindings.

    The file itself is the authority boundary: it is not inferred from titles,
    timestamps, or ledger proximity. Invalid or conflicting content fails
    closed because auto-abort depends on it.
    """
    mapping = {}
    errors = []
    data, error = _read_json_file(path)
    if error:
        return mapping, [error]
    if not isinstance(data, dict):
        return mapping, ["dispatch manifest root must be a JSON object"]

    saw_shape = False
    lanes = data.get("lanes")
    if isinstance(lanes, dict):
        saw_shape = True
        for lane, cfg in lanes.items():
            if isinstance(cfg, str):
                session_id = cfg
            elif isinstance(cfg, dict):
                session_id = cfg.get("session_id") or cfg.get("live_session_id")
            else:
                errors.append("dispatch manifest lanes.{} must be a string or object".format(lane))
                continue
            _put_authoritative_session(
                mapping, lane, session_id, "dispatch-manifest", errors)
    elif lanes is not None:
        errors.append("dispatch manifest lanes must be an object")

    rows = data.get("dispatches", data.get("records"))
    if rows is not None:
        saw_shape = True
        if not isinstance(rows, list):
            errors.append("dispatch manifest dispatches/records must be a list")
        else:
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    errors.append("dispatch manifest row {} must be an object".format(index))
                    continue
                session_id = row.get("session_id") or row.get("live_session_id")
                keys = []
                lane = row.get("lane") or row.get("ref")
                dispatch_id = row.get("id") or row.get("dispatch_id")
                if lane:
                    keys.append(lane)
                if dispatch_id:
                    keys.append(dispatch_id)
                if not keys:
                    errors.append(
                        "dispatch manifest row {} requires id, dispatch_id, lane, or ref".format(index))
                    continue
                for key in keys:
                    _put_authoritative_session(
                        mapping, key, session_id, "dispatch-manifest", errors)

    if not saw_shape:
        errors.append("dispatch manifest requires a lanes object or dispatches/records list")
    return mapping, errors


def _load_policy(path, cli_auto_abort):
    policy = {
        "global_auto_abort": bool(cli_auto_abort),
        "lanes": {},
        "sources": ["--auto-abort"] if cli_auto_abort else [],
        "rejected_lane_policies": [],
    }
    errors = []
    if not path:
        return policy, errors

    data, error = _read_json_file(path)
    if error:
        errors.append(error)
        return policy, errors
    if not isinstance(data, dict):
        errors.append("abort policy root must be a JSON object")
        return policy, errors

    policy["sources"].append(str(path))
    if data.get("auto_abort") is True:
        policy["global_auto_abort"] = True
    file_approved = data.get("human_approved") is True

    lanes_obj = data.get("lanes", data.get("lane_policies", {}))
    lane_items = []
    if isinstance(lanes_obj, dict):
        for lane, cfg in lanes_obj.items():
            lane_items.append((str(lane), cfg))
    elif isinstance(lanes_obj, list):
        for cfg in lanes_obj:
            lane = ""
            if isinstance(cfg, dict):
                lane = str(cfg.get("lane") or cfg.get("ref") or cfg.get("id") or "")
            lane_items.append((lane, cfg))
    elif lanes_obj not in ({}, [], None):
        policy["rejected_lane_policies"].append({
            "lane": "", "reason": "lanes must be an object or list"})

    for lane, cfg in lane_items:
        if not lane or not isinstance(cfg, dict):
            policy["rejected_lane_policies"].append({
                "lane": lane, "reason": "lane policy must be an object with a lane key"})
            continue
        enabled = any(cfg.get(key) is True for key in (
            "auto_abort", "abort", "abort_allowed"))
        if not enabled:
            continue
        approved_by = str(cfg.get("approved_by") or cfg.get("approver") or "").strip()
        approved = (file_approved or cfg.get("approved") is True
                    or bool(approved_by))
        if not approved:
            policy["rejected_lane_policies"].append({
                "lane": lane,
                "reason": "auto-abort lane policy lacks human approval"})
            continue
        policy["lanes"][lane] = {
            "auto_abort": True,
            "approved_by": approved_by or "human-approved policy file",
            "approved_at": cfg.get("approved_at"),
        }
    return policy, errors


def _policy_allows(policy, lane, manual_id):
    if policy.get("global_auto_abort") is True:
        return True, "explicit global auto-abort policy"
    for key in (lane, manual_id):
        if key and key in policy.get("lanes", {}):
            lane_policy = policy["lanes"][key]
            return True, "human-approved lane policy for {} (approved_by: {})".format(
                key, lane_policy.get("approved_by") or "unknown")
    return False, ""


def _manual_dispatch_id(record):
    ref = str(record.get("ref") or "")
    if ref.startswith("manual:"):
        return ref[len("manual:"):]
    provenance = record.get("provenance")
    if isinstance(provenance, list):
        for row in provenance:
            if isinstance(row, dict) and row.get("source") == "manual_trace":
                rid = str(row.get("id") or "")
                if rid:
                    return rid
    return ""


def _valid_abort_id(rid):
    return bool(isinstance(rid, str) and rid
                and ABORT_ID_RE.fullmatch(rid) and not rid.startswith("."))


def _abort_path(root, rid):
    if not _valid_abort_id(rid):
        raise ValueError("invalid dispatch id for abort path: {!r}".format(rid))
    return root / ".devin" / "subagent-abort" / rid


def _public_live_session(session):
    return {
        "id": session.get("id", ""),
        "state": session.get("state", ""),
        "title": _brief(session.get("title") or "", 120),
        "working_directory": session.get("working_directory", ""),
        "last_activity_at": session.get("last_activity_at", ""),
    }


def _heuristic_correlation_confidence(record):
    correlation = record.get("correlation")
    confidence = ""
    if isinstance(correlation, dict):
        confidence = str(correlation.get("confidence") or "").strip().lower()
    if confidence in ("medium", "high"):
        return "medium"
    return "low"


def _authoritative_binding(authoritative_sessions, lane, manual_id):
    for key in (lane, manual_id):
        key = _canonical_authoritative_key(key)
        if key and key in authoritative_sessions:
            return key, authoritative_sessions[key]
    return "", None


def _live_correlation(record, live_by_id, authoritative_sessions=None,
                      lane="", manual_id=""):
    session_id = str(record.get("session_id") or "")
    authoritative_sessions = authoritative_sessions or {}
    binding_key, binding = _authoritative_binding(
        authoritative_sessions, lane, manual_id)

    if binding is not None:
        authoritative_id = binding.get("session_id", "")
        if authoritative_id in live_by_id:
            return {
                "status": "authoritative-exact-session-id",
                "confidence": "high",
                "authoritative": True,
                "session_id": authoritative_id,
                "binding_key": binding_key,
                "source": binding.get("source", "dispatch-manifest"),
                "scope": (
                    "controller-written dispatch manifest exact session id; "
                    "not a heuristic lane correlation"),
                "session": _public_live_session(live_by_id[authoritative_id]),
            }
        return {
            "status": "authoritative-session-not-live",
            "confidence": "none",
            "authoritative": False,
            "session_id": authoritative_id,
            "binding_key": binding_key,
            "source": binding.get("source", "dispatch-manifest"),
            "note": "authoritative binding exists but the session is not live",
        }

    if session_id and session_id in live_by_id:
        return {
            "status": "heuristic-session-id-match",
            "confidence": _heuristic_correlation_confidence(record),
            "authoritative": False,
            "session_id": session_id,
            "scope": (
                "heuristic title+agent+time correlation capped at medium; "
                "insufficient for auto-abort"),
            "session": _public_live_session(live_by_id[session_id]),
        }
    return {
        "status": "no-exact-session-match",
        "confidence": "none",
        "authoritative": False,
        "session_id": session_id,
        "note": "heuristic correlation is not trusted for control actions",
    }


def _lane_ref(record, index):
    ref = str(record.get("ref") or "").strip()
    if ref:
        return ref
    return "record-row-{}".format(index + 1)


def _base_action(action, record, lane, live):
    return {
        "action": action,
        "lane": lane,
        "lane_state": record.get("state", ""),
        "title": _brief(record.get("title") or "", 160),
        "agent": record.get("agent", ""),
        "session_id": record.get("session_id", ""),
        "confidence": record.get("confidence", ""),
        "age_seconds": record.get("age_seconds"),
        "reasons": list(record.get("reasons") or [])[:6],
        "live_correlation": live,
        "applied": False,
        "journaled": False,
    }


def _resume_nudge(record, lane, live):
    action = _base_action(ACTION_RESUME_NUDGE, record, lane, live)
    session_id = str(record.get("session_id") or "")
    action["recommendation"] = {
        "kind": "resume-nudge",
        "target_session_id": session_id or None,
        "message": (
            "Ask the lane owner/session to refresh status or resume work; "
            "stale evidence is not proof of process state."),
        "delivery": "recommendation-only; wake-on-mention is not emulated",
    }
    return action


def _escalation(record, lane, live):
    action = _base_action(ACTION_ESCALATION, record, lane, live)
    title = action["title"] or lane
    action["escalation"] = {
        "kind": "blocked-lane",
        "severity": "human-attention",
        "summary": "Blocked lane requires a human/controller decision: " + title,
        "requested_decision": "unblock, reprioritize, close, or explicitly approve abort",
        "evidence": action["reasons"],
    }
    return action


def _abort_action(record, lane, live, manual_id, policy_source, root):
    action = _base_action(ACTION_ABORT_FLAG, record, lane, live)
    action["abort"] = {
        "dispatch_id": manual_id,
        "path": str(_abort_path(root, manual_id)),
        "policy_source": policy_source,
        "note": ("the flag requests abort through the existing subagent-trace "
                 "contract; fleet-monitor does not kill processes"),
    }
    return action


def _plan_actions(records, live_by_id, policy, root, authoritative_sessions=None):
    planned = []
    skipped = []
    invalid_records = 0
    authoritative_sessions = authoritative_sessions or {}
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            invalid_records += 1
            continue
        state = str(record.get("state") or "")
        lane = _lane_ref(record, index)
        manual_id = _manual_dispatch_id(record)
        live = _live_correlation(
            record, live_by_id, authoritative_sessions, lane, manual_id)
        if state == "blocked":
            planned.append(_escalation(record, lane, live))
            continue
        if state != "stale-running":
            continue

        planned.append(_resume_nudge(record, lane, live))
        allowed, policy_source = _policy_allows(policy, lane, manual_id)
        if not allowed:
            continue
        if not _valid_abort_id(manual_id):
            skipped.append({
                "action": ACTION_ABORT_FLAG,
                "lane": lane,
                "reason": "no valid manual dispatch id for the abort-flag contract",
            })
            continue
        if live.get("authoritative") is not True:
            skipped.append({
                "action": ACTION_ABORT_FLAG,
                "lane": lane,
                "reason": ("authoritative exact live-session correlation "
                           "unavailable; heuristic correlation cannot enable "
                           "auto-abort for this lane"),
            })
            continue
        planned.append(_abort_action(
            record, lane, live, manual_id, policy_source, root))
    return planned, skipped, invalid_records


def _load_journal(path):
    entries = []
    malformed = 0
    unreadable = False
    if not path.exists():
        return entries, malformed, unreadable
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
    except OSError:
        return entries, malformed, True
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            malformed += 1
            continue
        if isinstance(row, dict):
            entries.append(row)
        else:
            malformed += 1
    return entries, malformed, unreadable


def _last_action_times(entries):
    last = {}
    for row in entries:
        lane = str(row.get("lane") or "")
        action = str(row.get("action") or "")
        ts = _finite_number(row.get("ts"))
        if not lane or not action or ts is None:
            continue
        key = (lane, action)
        if key not in last or ts > last[key]:
            last[key] = ts
    return last


def _select_fresh_actions(planned, last, now, cooldown_seconds):
    fresh = []
    suppressed = []
    seen = set()
    for action in planned:
        key = (action["lane"], action["action"])
        if key in seen:
            suppressed.append({
                "lane": action["lane"],
                "action": action["action"],
                "reason": "duplicate lane+action in this batch",
            })
            continue
        seen.add(key)
        last_ts = last.get(key)
        if last_ts is not None and now - last_ts < cooldown_seconds:
            remaining = max(0.0, cooldown_seconds - (now - last_ts))
            suppressed.append({
                "lane": action["lane"],
                "action": action["action"],
                "reason": "cooldown",
                "last_action_ts": last_ts,
                "cooldown_remaining_seconds": int(math.ceil(remaining)),
            })
            continue
        fresh.append(action)
    return fresh, suppressed


def _journal_record(action, now, cooldown_seconds):
    record = {
        "event": "fleet_monitor_action",
        "ts": now,
        "dedupe_key": action["lane"] + "\x1f" + action["action"],
        "cooldown_seconds": cooldown_seconds,
    }
    for key in ("action", "lane", "lane_state", "title", "agent", "session_id",
                "confidence", "age_seconds", "reasons", "live_correlation",
                "recommendation", "escalation", "abort"):
        if key in action:
            record[key] = action[key]
    return record


def _write_abort_flag(root, rid, now):
    path = _abort_path(root, rid)
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists()
    if existed:
        return path, False
    tmp = path.parent / ".fleet-monitor-{}-{}.tmp".format(
        os.getpid(), time.time_ns())
    payload = {"id": rid, "ts": int(now)}
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path, True


def _append_journal(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _apply_actions(fresh, journal_path, root, now, cooldown_seconds):
    write_errors = []
    journal_records = []
    abort_flags_created = 0
    abort_flags_present = 0

    for action in fresh:
        if action["action"] == ACTION_ABORT_FLAG:
            rid = action["abort"]["dispatch_id"]
            try:
                path, created = _write_abort_flag(root, rid, now)
            except (OSError, ValueError) as exc:
                action["write_error"] = "abort flag write failed: " + str(exc)
                write_errors.append(action["write_error"])
                continue
            action["abort"]["path"] = str(path)
            action["abort"]["created"] = created
            action["abort"]["present"] = True
            abort_flags_present += 1
            if created:
                abort_flags_created += 1
            action["applied"] = True
        journal_records.append((action, _journal_record(action, now, cooldown_seconds)))

    journal_entries_written = 0
    if journal_records:
        try:
            _append_journal(journal_path, [record for _action, record in journal_records])
            journal_entries_written = len(journal_records)
            for action, _record in journal_records:
                action["applied"] = True
                action["journaled"] = True
        except OSError as exc:
            write_errors.append("journal write failed: " + str(exc))

    return {
        "errors": write_errors,
        "journal_entries_written": journal_entries_written,
        "abort_flags_created": abort_flags_created,
        "abort_flags_present": abort_flags_present,
    }


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Emit/journal cooldown-controlled fleet recovery actions")
    parser.add_argument("--root", default=".",
                        help="project root (default: current directory)")
    parser.add_argument("--summary-file", "--summary", dest="summary_file",
                        default=None,
                        help="fleet summary JSON path; '-' reads stdin (default: invoke subagent-trace)")
    parser.add_argument("--devin-ls-file", "--devin-ls-json", dest="devin_ls_file",
                        default=None,
                        help="JSON captured from devin ls --format json")
    parser.add_argument("--dispatch-manifest", default=None,
                        help="controller-written authoritative lane/session manifest")
    parser.add_argument("--no-devin-ls", action="store_true",
                        help="do not invoke or read live devin session data")
    parser.add_argument("--policy-file", default=None,
                        help="explicit abort policy JSON path")
    parser.add_argument("--auto-abort", action="store_true",
                        help="explicit global auto-abort policy; still requires authoritative exact live-session correlation")
    parser.add_argument("--apply", action="store_true",
                        help="write journal entries and approved abort flags (default: dry-run)")
    parser.add_argument("--state-dir", default=str(STATE_RELATIVE),
                        help="runtime journal directory (default: ROOT/.devin/scratch/fleet-monitor)")
    parser.add_argument("--cooldown-seconds", type=float,
                        default=DEFAULT_COOLDOWN_SECONDS,
                        help="lane+action cooldown window (default: 900)")
    parser.add_argument("--stale-minutes", type=float,
                        default=DEFAULT_STALE_MINUTES,
                        help="staleness threshold when invoking subagent-trace (default: 30)")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)

    if not math.isfinite(args.cooldown_seconds) or args.cooldown_seconds <= 0:
        _emit(_error_payload("--cooldown-seconds must be greater than zero",
                             cooldown_seconds=args.cooldown_seconds))
        return 2
    if not math.isfinite(args.stale_minutes) or args.stale_minutes <= 0:
        _emit(_error_payload("--stale-minutes must be greater than zero",
                             stale_minutes=args.stale_minutes))
        return 2

    root = Path(args.root).resolve()
    if not root.is_dir():
        _emit(_error_payload("root is not a directory: " + str(root),
                             root=str(root)))
        return 2

    state_dir = _resolve_path(root, args.state_dir)
    journal_path = state_dir / JOURNAL_NAME
    policy_path = _resolve_path(root, args.policy_file) if args.policy_file else None
    if args.dispatch_manifest:
        dispatch_manifest_path = _resolve_path(root, args.dispatch_manifest)
    else:
        default_manifest = root / DISPATCH_MANIFEST_RELATIVE
        dispatch_manifest_path = default_manifest if default_manifest.exists() else None

    summary, summary_error, summary_source = _load_summary(args, root)
    if summary_error:
        _emit(_error_payload(summary_error, summary_source=summary_source,
                             root=str(root)))
        return 2

    devin_sessions, devin_info = _load_devin_ls(args, root)
    policy, policy_errors = _load_policy(policy_path, args.auto_abort)
    if policy_errors:
        _emit(_error_payload("invalid abort policy", errors=policy_errors,
                             policy_file=str(policy_path) if policy_path else ""))
        return 2

    authoritative_sessions = {}
    dispatch_manifest_info = {
        "source": str(dispatch_manifest_path) if dispatch_manifest_path else "absent",
        "entries": 0,
    }
    if dispatch_manifest_path is not None:
        authoritative_sessions, manifest_errors = _load_dispatch_manifest(
            dispatch_manifest_path)
        if manifest_errors:
            _emit(_error_payload(
                "invalid authoritative dispatch manifest",
                errors=manifest_errors,
                dispatch_manifest=str(dispatch_manifest_path)))
            return 2
        dispatch_manifest_info["entries"] = len(authoritative_sessions)

    now = time.time()
    journal_entries, malformed_journal, unreadable_journal = _load_journal(journal_path)
    live_by_id = {}
    for session in devin_sessions or []:
        sid = str(session.get("id") or "")
        if sid:
            live_by_id[sid] = session

    records = summary.get("records", [])
    planned, skipped, invalid_records = _plan_actions(
        records, live_by_id, policy, root, authoritative_sessions)
    last = _last_action_times(journal_entries)
    fresh, suppressed = _select_fresh_actions(
        planned, last, now, args.cooldown_seconds)

    writes = {
        "errors": [],
        "journal_entries_written": 0,
        "abort_flags_created": 0,
        "abort_flags_present": 0,
    }
    if args.apply and (unreadable_journal or malformed_journal):
        if unreadable_journal:
            writes["errors"].append(
                "journal unreadable; refusing apply because cooldown state "
                "is unavailable")
        if malformed_journal:
            writes["errors"].append(
                "journal malformed_lines={}; refusing apply because cooldown "
                "state is untrustworthy".format(malformed_journal))
    elif args.apply and fresh:
        writes = _apply_actions(fresh, journal_path, root, now,
                                args.cooldown_seconds)

    warnings = []
    if devin_info.get("warning"):
        warnings.append("devin ls: " + devin_info["warning"])
    if malformed_journal:
        warnings.append("journal had {} malformed line(s)".format(malformed_journal))
    if unreadable_journal:
        warnings.append("journal unreadable; cooldown state may be incomplete")
    if invalid_records:
        warnings.append("summary had {} non-object record(s)".format(invalid_records))
    if policy.get("rejected_lane_policies"):
        warnings.append("{} lane abort policy entries rejected".format(
            len(policy["rejected_lane_policies"])))

    degraded = (summary.get("status") == "degraded" or bool(warnings))
    status = "error" if writes["errors"] else ("degraded" if degraded else "ok")
    payload = {
        "ok": not writes["errors"],
        "status": status,
        "mode": "apply" if args.apply else "dry-run",
        "generated_at": int(now),
        "root": str(root),
        "state_dir": str(state_dir),
        "journal": str(journal_path),
        "cooldown_seconds": args.cooldown_seconds,
        "inputs": {
            "summary_source": summary_source,
            "summary_status": summary.get("status", ""),
            "summary_records": len(records),
            "summary_counts": summary.get("counts", {}),
            "devin_ls": devin_info,
            "dispatch_manifest": dispatch_manifest_info,
        },
        "policy": {
            "global_auto_abort": policy.get("global_auto_abort") is True,
            "lane_policies": len(policy.get("lanes", {})),
            "sources": policy.get("sources", []),
            "rejected_lane_policies": policy.get("rejected_lane_policies", []),
        },
        "safety": {
            "dry_run_default": True,
            "process_kill": "not performed; abort flag contract only",
            "wake_on_mention": "not emulated",
            "abort_control": ("requires --apply, explicit policy, valid manual "
                              "dispatch id, and authoritative exact live-session "
                              "correlation from a controller-written dispatch manifest"),
        },
        "counts": {
            "planned": len(planned),
            "emitted": len(fresh),
            "suppressed": len(suppressed),
            "skipped": len(skipped),
            "journal_entries_written": writes["journal_entries_written"],
            "abort_flags_created": writes["abort_flags_created"],
        },
        "actions": fresh,
        "suppressed": suppressed,
        "skipped": skipped,
        "warnings": warnings,
    }
    if writes["errors"]:
        payload["error"] = "; ".join(writes["errors"])
        payload["write_errors"] = writes["errors"]
    _emit(payload)
    return 2 if writes["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
