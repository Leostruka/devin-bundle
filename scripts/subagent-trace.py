#!/usr/bin/env python3
"""subagent-trace - per-dispatch records + abort flags for orchestrators.

Contract (skills/dispatching-parallel-agents): the orchestrator records each
subagent dispatch at launch, updates its status on return, and checks the
abort flag between polls so a human can kill a runaway subagent.

State:
  .devin/subagent-trace.jsonl   one record per dispatch; `record` with an
                              existing id updates that line in place
  .devin/subagent-abort/<id>    abort flag file; presence = kill requested

CLI modes:
  record                       read record JSON from stdin, or build it from
                               --id/--agent/--title/--profile/--status/--notes;
                               new records require agent, title, or profile
  --list                       print all records (JSON array)
  --pending                    print records with status "running"
  --summary [--json]           attention-first fleet summary across the manual
                               trace and hook dispatch ledgers
  --abort ID                   create abort flag for dispatch ID
  --clear-abort ID             remove abort flag for dispatch ID
  check-abort ID               exit 0 if abort flag set, 1 otherwise

Summary classification is attention-first: needs-human, blocked,
stale-running, needs-review, unknown, running, done, inactive. The automatic dispatch
ledger proves only hook-observed dispatch admission; the manual trace is an
agent-written self-report. They are correlated heuristically but never merged
into one trust identity. Dispatch-only silence is unknown when fresh and
low-confidence stale-running after --stale-minutes (default 30), never proof
of completion or failure. Structured manual-record fields blocked=true and
needs_human=true drive blocked/needs-human; free-text notes are not parsed for
those states. A self-reported done remains needs-review until the record
carries explicit closure evidence such as review_status=approved. Weak running
evidence older than --attention-hours becomes inactive: neither proof of
completion nor proof of running, and not an attention item without fresh
verification. Inactive rows are counted but omitted from records unless
--include-inactive is passed; --max-records bounds the returned rows (0 means
no cap). Summary detail is compact by default for context safety; use
--detail full for provenance, correlation internals, complete trust-contract
text, and source paths required by automation.

JSON envelopes; exit non-zero on {"ok": false}. Fail-open on I/O errors.
"""
import argparse
import json
import math
import os
import re
import sys
import time

import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from bundle_envelope import bind
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookrun
import delegation_contract as _dc


_stamp, _dumps = bind("subagent-trace")


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

STATUSES = ("running", "done", "killed", "timeout")

ATTENTION_ORDER = {
    "needs-human": 0,
    "blocked": 1,
    "stale-running": 2,
    "needs-review": 3,
    "unknown": 4,
    "running": 5,
    "done": 6,
    "inactive": 7,
}
AUTO_MATCH_WINDOW_SECONDS = 600
DEFAULT_ATTENTION_HOURS = 24.0
DEFAULT_MAX_RECORDS = 5
DETAIL_CHOICES = ("compact", "full")
COMPACT_RECORD_FIELDS = (
    "ref", "title", "agent", "manual_profile", "dispatch_profile",
    "session_id", "state", "confidence", "needs_attention", "age_seconds",
    "manual_status", "notes", "closure_evidence", "reasons",
)
TERMINAL_STATUSES = frozenset(("done", "killed", "timeout"))
BLOCKED_STATUSES = frozenset(("blocked", "killed", "timeout"))
REVIEW_PASS_VALUES = frozenset(("approved", "pass", "passed", "clean"))
REVIEW_FAIL_VALUES = frozenset((
    "failed", "fail", "rejected", "changes-requested", "changes_requested"))


def _devin_home():
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        return os.path.join(appdata, "devin")
    return os.path.join(os.path.expanduser("~"), ".config", "devin")


def _state_dir():
    return os.environ.get("DEVIN_STATE_DIR") or os.path.join(
        _devin_home(), "state")


def _dispatch_ledger_path():
    return os.path.join(_state_dir(), "subagent-ledger.jsonl")


def _root():
    return os.environ.get("DEVIN_PROJECT_DIR") or os.getcwd()


def _trace_path():
    return os.path.join(_root(), ".devin", "subagent-trace.jsonl")


def _abort_dir():
    return os.path.join(_root(), ".devin", "subagent-abort")


_ID_RE = re.compile(r"[A-Za-z0-9._-]+\Z")


def _abort_path(rid):
    # rid is caller-controlled; separators would escape the abort dir.
    # '--abort ../refinements.log.jsonl' truncated the evidence ledger and
    # '--clear-abort ../../file' deleted arbitrary paths (2026-11-24 probe).
    if not isinstance(rid, str) or not _ID_RE.fullmatch(rid) \
            or rid.startswith("."):
        raise ValueError(f"invalid dispatch id for abort path: {rid!r}")
    return os.path.join(_abort_dir(), rid)


def _load(path):
    out = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8", errors="replace"):
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    return out


def _save(path, recs):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def _load_jsonl(path):
    """Load JSONL for reporting, preserving data-quality counts."""
    out = {
        "records": [],
        "rows_seen": 0,
        "malformed_lines": 0,
        "missing": not os.path.exists(path),
        "unreadable": False,
    }
    if out["missing"]:
        return out
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except OSError:
        out["unreadable"] = True
        return out
    for line in lines:
        line = line.strip()
        if not line:
            continue
        out["rows_seen"] += 1
        try:
            row = json.loads(line)
        except ValueError:
            out["malformed_lines"] += 1
            continue
        if not isinstance(row, dict):
            out["malformed_lines"] += 1
            continue
        out["records"].append(row)
    return out


def _num_ts(value):
    if isinstance(value, bool):
        return None
    number = None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value)
        except (ValueError, OverflowError):
            return None
    if number is None or not math.isfinite(number):
        return None
    return number


def _norm_text(value):
    return " ".join(str(value or "").split()).lower()


def _titles_compatible(manual_title, dispatch_title):
    manual = _norm_text(manual_title)
    dispatch = _norm_text(dispatch_title)
    if not manual or not dispatch:
        return False
    if manual == dispatch:
        return True
    # validate-tool-args truncates titles at 80 characters before writing the
    # hook ledger. Treat a long exact prefix as the same title; short prefixes
    # are too ambiguous to correlate safely.
    return len(dispatch) >= 70 and manual.startswith(dispatch)


def _norm_token(value):
    return str(value or "").strip().lower()


def _match_candidate(manual, dispatch):
    if not _titles_compatible(manual.get("title"), dispatch.get("title")):
        return None
    manual_ts = _num_ts(manual.get("ts"))
    dispatch_ts = _num_ts(dispatch.get("ts"))
    if manual_ts is None or dispatch_ts is None:
        return None
    delta = abs(manual_ts - dispatch_ts)
    if delta > AUTO_MATCH_WINDOW_SECONDS:
        return None
    # The ledgers use the same word "profile" under different operational
    # semantics, and historical manual rows have used it inconsistently.
    # Only manual.agent is comparable to the hook ledger's accepted subagent
    # profile. Never compare manual.profile to dispatch.profile.
    manual_agent = _norm_token(manual.get("agent"))
    dispatch_profile = _norm_token(dispatch.get("profile"))
    if manual_agent and dispatch_profile and manual_agent != dispatch_profile:
        return None
    # There is no shared dispatch ID across the ledgers, so even an exact
    # title/agent/time match is heuristic rather than authoritative.
    confidence = "medium" if manual_agent and dispatch_profile else "low"
    return {
        "confidence": confidence,
        "time_delta_seconds": int(delta),
    }


def _correlate(manual_recs, dispatch_recs):
    """Conservatively correlate rows without merging their trust semantics.

    Only mutual one-to-one title/time/agent matches are linked. Ambiguous rows
    stay separate and are marked so the summary does not invent identity.
    """
    manual_candidates = {}
    dispatch_candidates = {}
    for mi, manual in enumerate(manual_recs):
        manual_candidates[mi] = []
        for di, dispatch in enumerate(dispatch_recs):
            match = _match_candidate(manual, dispatch)
            if match is None:
                continue
            manual_candidates[mi].append((di, match))
            dispatch_candidates.setdefault(di, []).append((mi, match))

    matches = {}
    ambiguous_manual = set()
    ambiguous_dispatch = set()
    for mi, candidates in manual_candidates.items():
        if len(candidates) == 1:
            di, match = candidates[0]
            reciprocal = dispatch_candidates.get(di, [])
            if len(reciprocal) == 1 and reciprocal[0][0] == mi:
                matches[mi] = (di, match)
                continue
        if candidates:
            ambiguous_manual.add(mi)
            for di, _match in candidates:
                ambiguous_dispatch.add(di)
    for di, candidates in dispatch_candidates.items():
        if len(candidates) > 1:
            ambiguous_dispatch.add(di)
            for mi, _match in candidates:
                ambiguous_manual.add(mi)
    return matches, ambiguous_manual, ambiguous_dispatch


def _truthy(value):
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "y")
    return False


def _explicit_escalation(rec):
    return any(_truthy(rec.get(key)) for key in (
        "needs_human", "human_attention", "escalate", "escalation_required"))


def _review_value(rec):
    values = []
    for key in ("review_status", "review_verdict"):
        value = rec.get(key)
        if value is not None:
            values.append((key, str(value).strip().lower()))
    review = rec.get("review")
    if isinstance(review, dict) and review.get("status") is not None:
        values.append(("review.status", str(review.get("status")).strip().lower()))
    return values


def _closure_evidence(rec):
    evidence = []
    for key, value in _review_value(rec):
        if value in REVIEW_PASS_VALUES:
            evidence.append("{}={}".format(key, value))
    for key in ("reviewed", "review_passed", "merged", "pr_merged"):
        if _truthy(rec.get(key)):
            evidence.append("{}=true".format(key))
    pr_status = str(rec.get("pr_status") or "").strip().lower()
    if pr_status == "merged":
        evidence.append("pr_status=merged")
    resolution = str(rec.get("resolution") or "").strip().lower()
    if resolution in ("approved", "closed", "complete", "completed", "merged"):
        evidence.append("resolution=" + resolution)
    return evidence


def _negative_review(rec):
    return any(value in REVIEW_FAIL_VALUES for _key, value in _review_value(rec))


def _abort_requested(rid):
    if not rid:
        return False
    try:
        return os.path.exists(_abort_path(str(rid)))
    except ValueError:
        return False


def _brief(value, limit=160):
    text = str(value or "")
    if len(text) <= limit:
        return text
    return text[:limit - 1] + "…"


def _manual_provenance(rec, path, index):
    return {
        "source": "manual_trace",
        "path": path,
        "record_index": rec.get("_source_record_index", index),
        "id": rec.get("id", ""),
        "status": rec.get("status", ""),
        "ts": rec.get("ts"),
        "updated": rec.get("updated"),
        "trust": "agent-written operational self-report; not process proof",
    }


def _dispatch_provenance(rec, path, index):
    return {
        "source": "dispatch_ledger",
        "path": path,
        "record_index": rec.get("_source_record_index", index),
        "session_id": rec.get("session_id", ""),
        "ts": rec.get("ts"),
        "profile": rec.get("profile", ""),
        "trust": "hook-written dispatch admission evidence; no lifecycle signal",
    }


def _has_lane_identity(record):
    if not isinstance(record, dict):
        return False
    return any(
        isinstance(record.get(key), str) and record.get(key).strip()
        for key in ("agent", "title", "profile"))


def _valid_manual_record(record):
    return (
        isinstance(record, dict)
        and isinstance(record.get("id"), str) and record.get("id").strip()
        and record.get("status") in STATUSES
        and _has_lane_identity(record))


def _valid_dispatch_record(record):
    # validate-tool-args has refused unattributed dispatch records since the
    # session-attribution hardening: without session_id the row cannot support
    # budget accounting, live-session correlation, or control action. Legacy
    # test rows remain evidence-quality noise, not fleet lanes.
    return (
        isinstance(record, dict)
        and isinstance(record.get("session_id"), str)
        and bool(record.get("session_id").strip()))


def _classify_entry(manual, dispatch, correlation, age_seconds,
                    stale_after_seconds, attention_after_seconds):
    """Return (state, confidence, reasons) for one fleet entry."""
    reasons = []
    status = ""
    if manual:
        status = str(manual.get("status") or "").strip().lower()

    if correlation.get("status") == "ambiguous":
        return "needs-human", "low", [
            "manual and dispatch evidence have multiple plausible correlations; "
            "a human must reconcile identity before lifecycle state is trusted"]

    if manual and _explicit_escalation(manual):
        return "needs-human", "high", [
            "manual trace carries an explicit escalation or needs-human flag"]

    blocked_flag = bool(manual and _truthy(manual.get("blocked")))
    if status in BLOCKED_STATUSES or blocked_flag:
        if status in BLOCKED_STATUSES:
            reasons.append("manual lifecycle status is {}".format(status))
        if blocked_flag:
            reasons.append("manual trace carries blocked=true")
        return "blocked", "medium", reasons

    if manual and status == "done" and _negative_review(manual):
        return "needs-human", "medium", [
            "manual status is done but review evidence is negative; lifecycle "
            "evidence conflicts and needs reconciliation"]

    abort_requested = bool(manual and _abort_requested(manual.get("id")))
    if abort_requested and status not in TERMINAL_STATUSES:
        return "needs-human", "high", [
            "abort flag is set and no terminal lifecycle status is recorded"]

    if manual and status == "done":
        closure = _closure_evidence(manual)
        if closure:
            return "done", "medium", [
                "manual status is done and explicit closure evidence exists: "
                + ", ".join(closure)]
        return "needs-review", "medium", [
            "manual status is done, but no explicit review/closure evidence is recorded"]

    if manual and status == "running":
        missing_identity = (
            not dispatch and not manual.get("title") and not manual.get("agent"))
        if age_seconds is not None:
            reasons.append(
                "manual status is running; newest lifecycle evidence is "
                "{} seconds old".format(age_seconds))
        else:
            reasons.append("manual status is running but has no usable timestamp")
        if missing_identity:
            reasons.append(
                "manual row has no title or agent; lane provenance is sparse")
        if age_seconds is not None and age_seconds >= stale_after_seconds:
            if age_seconds >= attention_after_seconds:
                return "inactive", "low", reasons + [
                    "running evidence is older than the attention horizon",
                    "inactive evidence is neither proof of completion nor proof of running",
                    "fresh verification is required before this lane becomes actionable"]
            return "stale-running", "low", reasons + [
                "running evidence is older than the staleness threshold",
                "stale self-report is not proof the process is still running"]
        confidence = "medium" if age_seconds is not None else "low"
        if missing_identity:
            confidence = "low"
        return "running", confidence, reasons

    if manual:
        return "unknown", "low", [
            "manual trace row has missing or unrecognized lifecycle status {!r}".format(status)]

    if dispatch:
        if age_seconds is None:
            return "unknown", "low", [
                "dispatch ledger proves dispatch admission only and has no usable timestamp"]
        reasons.append(
            "only hook dispatch evidence exists; no manual lifecycle record is linked")
        reasons.append("dispatch evidence is {} seconds old".format(age_seconds))
        if age_seconds >= stale_after_seconds:
            reasons.append(
                "absence of a completion record is not proof the process is still running")
            if age_seconds >= attention_after_seconds:
                return "inactive", "low", reasons + [
                    "dispatch-only evidence is older than the attention horizon",
                    "inactive evidence is neither proof of completion nor proof of running",
                    "fresh verification is required before this lane becomes actionable"]
            return "stale-running", "low", reasons
        reasons.append(
            "fresh dispatch silence is unknown, not evidence of running or completion")
        return "unknown", "low", reasons

    return "unknown", "low", ["no lifecycle evidence available"]


def _entry_last_ts(manual, dispatch):
    stamps = []
    if manual:
        stamps.extend((
            _num_ts(manual.get("updated")),
            _num_ts(manual.get("ts")),
        ))
    if dispatch:
        stamps.append(_num_ts(dispatch.get("ts")))
    stamps = [ts for ts in stamps if ts is not None]
    return max(stamps) if stamps else None


def _make_entry(manual, manual_index, dispatch, dispatch_index,
                correlation, trace_path, dispatch_path, now,
                stale_after_seconds, attention_after_seconds):
    last_ts = _entry_last_ts(manual, dispatch)
    age_seconds = None
    if last_ts is not None:
        age_seconds = max(0, int(now - last_ts))
    state, confidence, reasons = _classify_entry(
        manual, dispatch, correlation, age_seconds, stale_after_seconds,
        attention_after_seconds)

    provenance = []
    if manual:
        provenance.append(_manual_provenance(manual, trace_path, manual_index))
    if dispatch:
        provenance.append(
            _dispatch_provenance(dispatch, dispatch_path, dispatch_index))

    manual_id = str(manual.get("id") or "") if manual else ""
    if manual_id:
        ref = "manual:" + manual_id
    elif manual:
        ref = "manual-row-{}".format(manual_index + 1)
    else:
        ref = "dispatch-row-{}".format((dispatch_index or 0) + 1)

    closure = _closure_evidence(manual) if manual else []
    entry = {
        "ref": ref,
        "title": _brief((manual or {}).get("title")
                        or (dispatch or {}).get("title") or ""),
        "agent": (manual or {}).get("agent", ""),
        "manual_profile": (manual or {}).get("profile", ""),
        "dispatch_profile": (dispatch or {}).get("profile", ""),
        "session_id": (dispatch or {}).get("session_id", ""),
        "state": state,
        "confidence": confidence,
        "needs_attention": state not in ("running", "done", "inactive"),
        "attention_rank": ATTENTION_ORDER[state],
        "age_seconds": age_seconds,
        "last_evidence_ts": int(last_ts) if last_ts is not None else None,
        "manual_status": (manual or {}).get("status", ""),
        "notes": _brief((manual or {}).get("notes") or "", 240),
        "closure_evidence": closure,
        "correlation": correlation,
        "provenance": provenance,
        "reasons": reasons,
    }
    return entry


def _fleet_entries(manual_recs, dispatch_recs, trace_path, dispatch_path,
                   now, stale_after_seconds, attention_after_seconds):
    matches, ambiguous_manual, ambiguous_dispatch = _correlate(
        manual_recs, dispatch_recs)
    entries = []
    used_dispatch = set()

    for mi, manual in enumerate(manual_recs):
        dispatch = None
        dispatch_index = None
        method = "unmatched"
        match_confidence = "none"
        time_delta = None
        if mi in matches:
            dispatch_index, match = matches[mi]
            dispatch = dispatch_recs[dispatch_index]
            used_dispatch.add(dispatch_index)
            method = "title+agent+time"
            match_confidence = match["confidence"]
            time_delta = match["time_delta_seconds"]
        elif mi in ambiguous_manual:
            method = "ambiguous"
            match_confidence = "low"
        correlation = {
            "status": "matched" if dispatch is not None else method,
            "method": "title+agent+time" if dispatch is not None else "",
            "confidence": match_confidence,
            "time_delta_seconds": time_delta,
            "note": "correlation is heuristic; trust semantics remain separate",
        }
        entries.append(_make_entry(
            manual, mi, dispatch, dispatch_index, correlation,
            trace_path, dispatch_path, now, stale_after_seconds,
            attention_after_seconds))

    for di, dispatch in enumerate(dispatch_recs):
        if di in used_dispatch:
            continue
        correlation = {
            "status": "ambiguous" if di in ambiguous_dispatch else "unmatched",
            "method": "",
            "confidence": "low" if di in ambiguous_dispatch else "none",
            "time_delta_seconds": None,
            "note": "correlation is heuristic; trust semantics remain separate",
        }
        entries.append(_make_entry(
            None, -1, dispatch, di, correlation,
            trace_path, dispatch_path, now, stale_after_seconds,
            attention_after_seconds))
    return entries


def _source_info(path, loaded):
    return {
        "path": path,
        "present": not loaded["missing"],
        "unreadable": loaded["unreadable"],
        "rows_seen": loaded["rows_seen"],
        "malformed_lines": loaded["malformed_lines"],
        "records_used": len(loaded["records"]),
    }


def _compact_source_info(info):
    return {
        key: info[key]
        for key in ("present", "unreadable", "rows_seen", "malformed_lines",
                    "records_used", "invalid_records")
        if key in info
    }


def _compact_fleet_report(report):
    compact = dict(report)
    compact["detail"] = "compact"
    compact["full_detail_hint"] = (
        "use --detail full for provenance, correlation internals, source paths, "
        "and complete trust-contract text")
    compact["source_semantics"] = {
        "manual_trace": "self-report; completion is not process proof",
        "dispatch_ledger": "dispatch admission evidence only",
        "correlation": "heuristic linking only; trust semantics stay separate",
    }
    compact["confidence_semantics"] = (
        "lifecycle confidence from visible evidence; low means verify before acting")
    compact["attention_input_contract"] = (
        "structured blocked=true or needs_human=true drive attention states")
    compact["closure_evidence_contract"] = (
        "done leaves attention only with explicit review/closure evidence")
    compact["sources"] = {
        name: _compact_source_info(info)
        for name, info in report["sources"].items()
    }
    compact["records"] = [
        {key: row.get(key) for key in COMPACT_RECORD_FIELDS}
        for row in report["records"]
    ]
    return compact


def build_fleet_summary(trace_loaded, dispatch_loaded, trace_path,
                        dispatch_path, now, stale_after_seconds,
                        attention_after_seconds=DEFAULT_ATTENTION_HOURS * 3600.0,
                        include_inactive=False,
                        max_records=DEFAULT_MAX_RECORDS,
                        detail="compact"):
    manual_records = []
    invalid_manual_records = 0
    for index, row in enumerate(trace_loaded["records"]):
        if _valid_manual_record(row):
            row = dict(row)
            row["_source_record_index"] = index
            manual_records.append(row)
        else:
            invalid_manual_records += 1
    dispatch_records = []
    invalid_dispatch_records = 0
    for index, row in enumerate(dispatch_loaded["records"]):
        if _valid_dispatch_record(row):
            row = dict(row)
            row["_source_record_index"] = index
            dispatch_records.append(row)
        else:
            invalid_dispatch_records += 1
    entries = _fleet_entries(
        manual_records, dispatch_records,
        trace_path, dispatch_path, now, stale_after_seconds,
        attention_after_seconds)
    entries.sort(key=lambda row: (
        row["attention_rank"],
        -(row["age_seconds"] if row["age_seconds"] is not None else -1),
        row["title"],
        row["ref"],
    ))
    counts = {state: 0 for state in ATTENTION_ORDER}
    for row in entries:
        counts[row["state"]] += 1
    visible = entries if include_inactive else [
        row for row in entries if row["state"] != "inactive"]
    if max_records > 0:
        visible = visible[:max_records]
    visible_ids = {id(row) for row in visible}
    omitted = [row for row in entries if id(row) not in visible_ids]
    omitted_by_state = {state: 0 for state in ATTENTION_ORDER}
    for row in omitted:
        omitted_by_state[row["state"]] += 1
    degraded = (
        trace_loaded["unreadable"] or dispatch_loaded["unreadable"]
        or trace_loaded["malformed_lines"] or dispatch_loaded["malformed_lines"]
        or invalid_manual_records or invalid_dispatch_records)
    manual_source = _source_info(trace_path, trace_loaded)
    manual_source["invalid_records"] = invalid_manual_records
    dispatch_source = _source_info(dispatch_path, dispatch_loaded)
    dispatch_source["invalid_records"] = invalid_dispatch_records
    return {
        "ok": True,
        "status": "degraded" if degraded else "ok",
        "mode": "fleet-summary",
        "detail": detail,
        "generated_at": int(now),
        "stale_after_seconds": int(stale_after_seconds),
        "data_status": "populated" if entries else "empty",
        "source_semantics": {
            "manual_trace": (
                "agent-written operational self-report; completion is not "
                "process proof"),
            "dispatch_ledger": (
                "hook-written enforcement-state evidence of dispatch "
                "admission only; an absent ledger does not prove no "
                "dispatches occurred"),
            "correlation": (
                "heuristic evidence linking only; the ledgers keep separate "
                "security semantics"),
        },
        "confidence_semantics": (
            "confidence in the underlying lifecycle interpretation from "
            "visible evidence; low means verify before acting and never "
            "proves the hidden process state"),
        "attention_input_contract": (
            "structured manual fields blocked=true or needs_human=true drive "
            "blocked/needs-human; free-text notes are not parsed for those states"),
        "closure_evidence_contract": (
            "done leaves the attention queue only with explicit review/closure "
            "fields: review_status or review_verdict approved/pass/passed/clean, "
            "reviewed or review_passed true, merged or pr_merged true, "
            "pr_status=merged, or resolution approved/closed/complete/completed/merged"),
        "sources": {
            "manual_trace": manual_source,
            "dispatch_ledger": dispatch_source,
        },
        "counts": counts,
        "attention_required": sum(
            counts[state] for state in counts
            if state not in ("running", "done", "inactive")),
        "records": visible,
        "records_total": len(entries),
        "records_returned": len(visible),
        "omitted_records": len(omitted),
        "omitted_by_state": {
            state: count for state, count in omitted_by_state.items() if count},
        "record_window": {
            "attention_after_seconds": attention_after_seconds,
            "include_inactive": bool(include_inactive),
            "max_records": int(max_records),
            "uncapped": max_records == 0,
        },
    }


def _summary(args):
    if not math.isfinite(args.stale_minutes) or args.stale_minutes <= 0:
        print(_dumps({"ok": False,
                      "error": "--stale-minutes must be greater than zero"}))
        return 2
    if not math.isfinite(args.attention_hours) or args.attention_hours <= 0:
        print(_dumps({"ok": False,
                      "error": "--attention-hours must be greater than zero"}))
        return 2
    if args.max_records < 0:
        print(_dumps({"ok": False,
                      "error": "--max-records must be zero or greater"}))
        return 2
    trace_path = _trace_path()
    dispatch_path = _dispatch_ledger_path()
    trace_loaded = _load_jsonl(trace_path)
    dispatch_loaded = _load_jsonl(dispatch_path)
    report = build_fleet_summary(
        trace_loaded, dispatch_loaded, trace_path, dispatch_path,
        time.time(), args.stale_minutes * 60.0,
        attention_after_seconds=args.attention_hours * 3600.0,
        include_inactive=args.include_inactive,
        max_records=args.max_records,
        detail=args.detail)
    if args.detail == "compact":
        report = _compact_fleet_report(report)
    print(_dumps(report, indent=1, ensure_ascii=False))
    return 0


def _record(args, piped=None):
    payload_error = ""
    try:
        _hookrun.pin_stdio_utf8(sys.stdin)
        if piped is not None:
            payload = json.loads(piped)
        elif not sys.stdin.isatty():
            data = sys.stdin.read()
            payload = json.loads(data) if data.strip() else {}
        else:
            payload = {}
    except (ValueError, OSError):
        payload = {}
        payload_error = "record payload must be valid JSON"
    if not payload_error and not isinstance(payload, dict):
        payload_error = "record payload must be a JSON object"
    if not payload_error and isinstance(payload, dict) and payload.get("hook_event_name"):
        payload_error = "hook event payloads are not dispatch records"
    if payload_error:
        print(_dumps({"ok": False, "error": payload_error}))
        return 2
    rec = dict(payload)
    for k in ("id", "agent", "title", "profile", "status", "notes",
              "closure_evidence"):
        v = getattr(args, k, None)
        if v is not None:
            rec[k] = v
    if not rec.get("id"):
        rec["id"] = f"s{int(time.time() * 1000)}"
    rec.setdefault("status", "running")
    if rec["status"] not in STATUSES:
        print(_dumps({"ok": False,
                          "error": f"status must be one of {STATUSES}"}))
        return 2
    path = _trace_path()
    recs = _load(path)
    now = int(time.time())
    existing = next((r for r in recs if r.get("id") == rec["id"]), None)
    if existing is None and not _has_lane_identity(rec):
        print(_dumps({"ok": False,
                      "error": "new dispatch records require lane identity: "
                               "agent, title, or profile"}))
        return 2
    # typed delegation contract (ticket 04): --contract validates the
    # document BEFORE anything is written; invalid contracts fail closed.
    contract_path = getattr(args, "contract", None) or rec.get("contract")
    if contract_path:
        try:
            with open(contract_path, encoding="utf-8") as fh:
                contract_data = json.load(fh)
            contract_errors = _dc.validate_contract(contract_data)
        except (OSError, ValueError) as exc:
            contract_errors = ["cannot read contract: %s" % exc]
        if contract_errors:
            print(_dumps({"ok": False,
                          "error": "contract invalid - refusing to record",
                          "contract_errors": contract_errors}))
            return 2
        rec["contract_hash"] = _dc.contract_hash(contract_data)
        rec["contract_path"] = contract_path

    # closure enforcement: a contract-bound dispatch closing as done must
    # carry closure evidence - the artifact the contract promised. A bare
    # status flip without evidence stays open.
    bound_hash = rec.get("contract_hash") or         (existing or {}).get("contract_hash")
    if bound_hash and rec.get("status") == "done":
        evidence = rec.get("closure_evidence") or             (existing or {}).get("closure_evidence")
        if not (isinstance(evidence, str) and evidence.strip()):
            print(_dumps({"ok": False,
                          "error": "contract-bound dispatch closing as done "
                                   "requires --closure-evidence"}))
            return 2
    for r in recs:
        if r.get("id") == rec["id"]:
            rec.setdefault("ts", r.get("ts", now))
            rec["updated"] = now
            r.update(rec)
            break
    else:
        rec.setdefault("ts", now)
        recs.append(rec)
    _save(path, recs)
    print(_dumps({"ok": True, "id": rec["id"], "record": rec}))
    return 0


def main(argv=None):
    argv = argv if argv is not None else sys.argv
    p = argparse.ArgumentParser(prog="subagent-trace")
    p.add_argument("mode", nargs="?", default=None,
                   choices=["record", "check-abort"])
    p.add_argument("id_arg", nargs="?", default=None)
    p.add_argument("--id", dest="id", default=None)
    p.add_argument("--agent", default=None)
    p.add_argument("--title", default=None)
    p.add_argument("--profile", default=None)
    p.add_argument("--status", default=None)
    p.add_argument("--notes", default=None)
    p.add_argument("--contract", default=None,
                   help="path to typed delegation contract JSON")
    p.add_argument("--closure-evidence", dest="closure_evidence",
                   default=None)
    p.add_argument("--list", action="store_true")
    p.add_argument("--pending", action="store_true")
    p.add_argument("--summary", action="store_true",
                   help="emit attention-first fleet summary")
    p.add_argument("--json", action="store_true",
                   help="emit JSON (the script's output is already JSON)")
    p.add_argument("--stale-minutes", type=float, default=30.0,
                   help="age threshold for stale-running classification")
    p.add_argument("--attention-hours", type=float,
                   default=DEFAULT_ATTENTION_HOURS,
                   help="age horizon after which weak running evidence becomes inactive")
    p.add_argument("--include-inactive", action="store_true",
                   help="include inactive rows in records (they are always counted)")
    p.add_argument("--max-records", type=int, default=DEFAULT_MAX_RECORDS,
                   help="cap returned record rows; 0 means uncapped")
    p.add_argument("--detail", choices=DETAIL_CHOICES, default="compact",
                   help="summary detail level; full preserves provenance and correlation internals")
    p.add_argument("--abort", default=None)
    p.add_argument("--clear-abort", dest="clear_abort", default=None)
    args = p.parse_args(argv[1:])
    try:
        return _main(args)
    except Exception as e:  # fail-open envelope, but never exit 0 on it
        print(_dumps({"ok": False, "error": str(e)}))
        return 2


def _main(args):
    path = _trace_path()
    if args.summary:
        return _summary(args)
    if args.list or args.pending:
        recs = _load(path)
        if args.pending:
            recs = [r for r in recs if r.get("status") == "running"]
        print(_dumps({"ok": True, "pending": len(recs),
                          "records": recs}, indent=1))
        return 0
    if args.abort is not None:
        os.makedirs(_abort_dir(), exist_ok=True)
        with open(_abort_path(args.abort), "w", encoding="utf-8") as f:
            json.dump({"id": args.abort, "ts": int(time.time())}, f)
        print(_dumps({"ok": True, "aborted": args.abort}))
        return 0
    if args.clear_abort is not None:
        try:
            os.remove(_abort_path(args.clear_abort))
            removed = True
        except OSError:
            removed = False
        print(_dumps({"ok": True, "cleared": args.clear_abort,
                          "removed": removed}))
        return 0
    if args.mode == "check-abort":
        rid = args.id_arg or args.id
        if not rid:
            print(_dumps({"ok": False,
                              "error": "check-abort <id>"}))
            return 2
        aborted = os.path.exists(_abort_path(rid))
        print(_dumps({"ok": True, "id": rid, "abort": aborted}))
        return 0 if aborted else 1
    if args.mode == "record":
        return _record(args)
    # no args: treat piped non-empty stdin as a record payload
    try:
        _hookrun.pin_stdio_utf8(sys.stdin)
        if not sys.stdin.isatty():
            data = sys.stdin.read()
            if data.strip():
                return _record(args, piped=data)
    except OSError:
        pass
    print(_dumps({"ok": False,
                      "error": "usage: record|--list|--pending|--summary [--json]|"
                               "--abort ID|--clear-abort ID|check-abort ID"}))
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
