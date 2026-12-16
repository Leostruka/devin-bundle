import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "subagent-trace.py"


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_summary(proj, state, extra=None):
    env = dict(os.environ)
    env["DEVIN_PROJECT_DIR"] = str(proj)
    env["DEVIN_STATE_DIR"] = str(state)
    args = [sys.executable, str(SCRIPT), "--summary", "--json"]
    if extra:
        args.extend(extra)
    return subprocess.run(
        args, input="", capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env)


def trace_path(proj):
    return proj / ".devin" / "subagent-trace.jsonl"


def dispatch_path(state):
    return state / "subagent-ledger.jsonl"


def by_title(out):
    return {row["title"]: row for row in out["records"]}


def test_summary_sorts_attention_states_and_preserves_source_semantics(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    manual = [
        {"id": "stale", "agent": "implementer", "title": "stale lane",
         "profile": "swe-2-1-medium", "status": "running", "ts": now - 3600},
        {"id": "review", "agent": "reviewer", "title": "review lane",
         "profile": "swe-2-1-high", "status": "done", "ts": now - 700,
         "updated": now - 120},
        {"id": "fresh", "agent": "implementer", "title": "running lane",
         "profile": "swe-2-1-medium", "status": "running", "ts": now - 20},
        {"id": "closed", "agent": "implementer", "title": "closed lane",
         "profile": "swe-2-1-medium", "status": "done", "ts": now - 500,
         "updated": now - 60, "review_status": "approved"},
    ]
    dispatch = [
        {"ts": now - 3598, "session_id": "sess", "profile": "implementer",
         "title": "stale lane"},
        {"ts": now - 698, "session_id": "sess", "profile": "reviewer",
         "title": "review lane"},
        {"ts": now - 18, "session_id": "sess", "profile": "implementer",
         "title": "running lane"},
        {"ts": now - 498, "session_id": "sess", "profile": "implementer",
         "title": "closed lane"},
    ]
    write_jsonl(trace_path(proj), manual)
    write_jsonl(dispatch_path(state), dispatch)

    r = run_summary(proj, state, extra=["--detail", "full"])
    out = json.loads(r.stdout)
    assert r.returncode == 0 and out["ok"] is True
    assert [row["state"] for row in out["records"]] == [
        "stale-running", "needs-review", "running", "done"]
    states = [row["state"] for row in out["records"]]
    assert states.index("stale-running") < states.index("running")
    assert states.index("needs-review") < states.index("running")

    rows = by_title(out)
    stale = rows["stale lane"]
    assert stale["confidence"] == "low"
    assert stale["correlation"]["status"] == "matched"
    assert stale["correlation"]["confidence"] == "medium"
    assert any("not proof" in reason for reason in stale["reasons"])
    assert stale["manual_profile"] == "swe-2-1-medium"
    assert stale["dispatch_profile"] == "implementer"
    sources = {item["source"]: item for item in stale["provenance"]}
    assert set(sources) == {"manual_trace", "dispatch_ledger"}
    assert "self-report" in sources["manual_trace"]["trust"]
    assert "no lifecycle" in sources["dispatch_ledger"]["trust"]
    assert all(row["provenance"] and row["confidence"] for row in out["records"])
    assert out["counts"]["stale-running"] == 1
    assert out["counts"]["needs-review"] == 1
    assert out["counts"]["running"] == 1
    assert out["counts"]["done"] == 1


def test_dispatch_only_fresh_is_unknown_and_old_is_stale_running(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(dispatch_path(state), [
        {"ts": now - 20, "session_id": "sess", "profile": "implementer",
         "title": "fresh dispatch only"},
        {"ts": now - 3600, "session_id": "sess", "profile": "implementer",
         "title": "old dispatch only"},
        {"ts": "not-a-time", "session_id": "sess", "profile": "implementer",
         "title": "bad timestamp dispatch"},
    ])

    r = run_summary(proj, state, extra=["--detail", "full"])
    out = json.loads(r.stdout)
    assert r.returncode == 0 and out["ok"] is True
    rows = by_title(out)
    fresh = rows["fresh dispatch only"]
    old = rows["old dispatch only"]
    assert fresh["state"] == "unknown"
    assert fresh["confidence"] == "low"
    assert old["state"] == "stale-running"
    assert old["confidence"] == "low"
    assert old["age_seconds"] >= 3500
    assert any("not proof" in reason for reason in old["reasons"])
    assert old["provenance"][0]["source"] == "dispatch_ledger"
    bad_ts = rows["bad timestamp dispatch"]
    assert bad_ts["state"] == "unknown"
    assert bad_ts["age_seconds"] is None


def test_unattributed_dispatch_rows_are_invalid_evidence_not_lanes(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(dispatch_path(state), [
        {"ts": now - 20, "session_id": "", "profile": "domain",
         "title": "legacy empty-session test noise"},
        {"ts": now - 20, "profile": "issue-tracker",
         "title": "legacy missing-session test noise"},
        {"ts": now - 20, "session_id": "sess", "profile": "implementer",
         "title": "attributed dispatch"},
    ])

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    assert [row["title"] for row in out["records"]] == ["attributed dispatch"]
    assert out["sources"]["dispatch_ledger"]["rows_seen"] == 3
    assert out["sources"]["dispatch_ledger"]["invalid_records"] == 2
    assert out["records_total"] == 1
    assert out["status"] == "degraded"


def test_running_row_without_lane_identity_has_low_confidence(tmp_path):
    # Schema hardening made identityless rows invalid evidence rather than a
    # low-confidence lane; preserve the regression as an exclusion assertion.
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "identityless", "status": "running", "ts": now - 5},
    ])

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    assert out["records"] == []
    assert out["sources"]["manual_trace"]["invalid_records"] == 1
    assert out["records_total"] == 0


def test_abort_and_terminal_failure_get_attention_before_running(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "abortme", "agent": "implementer", "title": "abort lane",
         "status": "running", "ts": now - 10},
        {"id": "timedout", "agent": "implementer", "title": "timeout lane",
         "status": "timeout", "ts": now - 500, "updated": now - 100},
        {"id": "fresh", "agent": "implementer", "title": "fresh lane",
         "status": "running", "ts": now - 5},
    ])
    abort_dir = proj / ".devin" / "subagent-abort"
    abort_dir.mkdir(parents=True)
    (abort_dir / "abortme").write_text("{}", encoding="utf-8")

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    rows = by_title(out)
    assert rows["abort lane"]["state"] == "needs-human"
    assert rows["abort lane"]["confidence"] == "high"
    assert rows["timeout lane"]["state"] == "blocked"
    states = [row["state"] for row in out["records"]]
    assert states.index("needs-human") < states.index("running")
    assert states.index("blocked") < states.index("running")


def test_structured_blocked_and_escalation_flags(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "blocked", "title": "blocked lane", "status": "running",
         "blocked": True, "ts": now - 20},
        {"id": "escalated", "title": "escalated lane", "status": "running",
         "needs_human": True, "ts": now - 20},
    ])

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    rows = by_title(out)
    assert rows["blocked lane"]["state"] == "blocked"
    assert rows["escalated lane"]["state"] == "needs-human"


def test_truncated_dispatch_title_correlates_without_profile_merge(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    title = "long lane " + "x" * 100
    write_jsonl(trace_path(proj), [
        {"id": "long", "agent": "implementer", "title": title,
         "profile": "swe-2-1-medium", "status": "running", "ts": now},
    ])
    write_jsonl(dispatch_path(state), [
        {"ts": now + 1, "session_id": "sess", "profile": "implementer",
         "title": title[:80]},
    ])

    r = run_summary(proj, state, extra=["--detail", "full"])
    out = json.loads(r.stdout)
    assert len(out["records"]) == 1
    row = out["records"][0]
    assert row["correlation"]["status"] == "matched"
    assert row["manual_profile"] == "swe-2-1-medium"
    assert row["dispatch_profile"] == "implementer"


def test_done_needs_explicit_review_closure_to_leave_attention_queue(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "done-open", "title": "unreviewed done", "status": "done",
         "ts": now - 100, "updated": now - 20},
        {"id": "done-approved", "title": "approved done", "status": "done",
         "ts": now - 100, "updated": now - 20, "review_status": "approved"},
        {"id": "done-rejected", "title": "rejected done", "status": "done",
         "ts": now - 100, "updated": now - 20,
         "review_status": "changes-requested"},
    ])

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    rows = by_title(out)
    assert rows["unreviewed done"]["state"] == "needs-review"
    assert rows["approved done"]["state"] == "done"
    assert rows["approved done"]["closure_evidence"] == ["review_status=approved"]
    assert rows["rejected done"]["state"] == "needs-human"


def test_summary_envelope_and_malformed_lines_are_visible(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    trace_path(proj).parent.mkdir(parents=True)
    state.mkdir(parents=True)
    trace_path(proj).write_text("not-json\n", encoding="utf-8")
    dispatch_path(state).write_text("[]\n", encoding="utf-8")

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    assert r.returncode == 0 and out["ok"] is True
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "subagent-trace"
    assert "blocked=true" in out["attention_input_contract"]
    assert out["status"] == "degraded"
    assert out["sources"]["manual_trace"]["malformed_lines"] == 1
    assert out["sources"]["dispatch_ledger"]["malformed_lines"] == 1


def test_empty_ledgers_are_empty_not_success_or_failure(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    assert r.returncode == 0 and out["ok"] is True
    assert out["status"] == "ok"
    assert out["data_status"] == "empty"
    assert out["records"] == []
    assert set(out["counts"]) == {
        "needs-human", "blocked", "stale-running", "needs-review",
        "running", "done", "unknown", "inactive"}
    assert all(count == 0 for count in out["counts"].values())


def test_invalid_stale_threshold_is_nonzero_error(tmp_path):
    r = run_summary(tmp_path / "proj", tmp_path / "state",
                    extra=["--stale-minutes", "0"])
    out = json.loads(r.stdout)
    assert r.returncode == 2 and out["ok"] is False

def test_aged_weak_running_evidence_becomes_inactive_and_is_omitted(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "ancient", "agent": "implementer", "title": "ancient lane",
         "status": "running", "ts": now - 3 * 86400},
        {"id": "recent", "agent": "implementer", "title": "recent stale lane",
         "status": "running", "ts": now - 2 * 3600},
    ])

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    rows = by_title(out)
    assert "ancient lane" not in rows
    assert rows["recent stale lane"]["state"] == "stale-running"
    assert out["counts"]["inactive"] == 1
    assert out["counts"]["stale-running"] == 1
    assert out["attention_required"] == 1
    assert out["records_total"] == 2
    assert out["records_returned"] == 1
    assert out["omitted_records"] == 1
    assert out["omitted_by_state"]["inactive"] == 1


def test_include_inactive_opt_in_returns_aged_row_with_honest_reason(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(dispatch_path(state), [
        {"ts": now - 3 * 86400, "session_id": "sess",
         "profile": "implementer", "title": "ancient dispatch"},
    ])

    r = run_summary(proj, state, extra=["--include-inactive"])
    out = json.loads(r.stdout)
    row = out["records"][0]
    assert row["state"] == "inactive"
    assert row["confidence"] == "low"
    assert row["needs_attention"] is False
    assert any("attention horizon" in reason for reason in row["reasons"])
    assert any("neither proof" in reason for reason in row["reasons"])
    assert out["records_returned"] == 1


def test_explicit_blocked_state_does_not_age_into_inactive(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "blocked", "title": "old blocked lane", "status": "running",
         "blocked": True, "ts": now - 3 * 86400},
    ])

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    assert out["records"][0]["state"] == "blocked"
    assert out["counts"]["inactive"] == 0


def test_summary_records_cap_is_explicit_and_counted(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "b1", "title": "blocked 1", "status": "running",
         "blocked": True, "ts": now - 10},
        {"id": "b2", "title": "blocked 2", "status": "running",
         "blocked": True, "ts": now - 20},
        {"id": "b3", "title": "blocked 3", "status": "running",
         "blocked": True, "ts": now - 30},
    ])

    r = run_summary(proj, state, extra=["--max-records", "2"])
    out = json.loads(r.stdout)
    assert len(out["records"]) == 2
    assert out["counts"]["blocked"] == 3
    assert out["records_total"] == 3
    assert out["records_returned"] == 2
    assert out["omitted_records"] == 1
    assert out["omitted_by_state"]["blocked"] == 1


def test_compact_default_omits_verbose_evidence_and_full_preserves_it(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "compact", "agent": "implementer", "title": "compact lane",
         "status": "running", "blocked": True, "ts": now - 10},
    ])

    compact = json.loads(run_summary(proj, state).stdout)
    row = compact["records"][0]
    assert compact["detail"] == "compact"
    assert "correlation" not in row
    assert "provenance" not in row
    assert "attention_rank" not in row
    assert "path" not in compact["sources"]["manual_trace"]
    assert compact["full_detail_hint"]
    assert row["state"] == "blocked"
    assert row["reasons"]

    full = json.loads(run_summary(
        proj, state, extra=["--detail", "full"]).stdout)
    full_row = full["records"][0]
    assert full["detail"] == "full"
    assert "correlation" in full_row
    assert "provenance" in full_row
    assert "path" in full["sources"]["manual_trace"]


def test_invalid_attention_horizon_is_nonzero_error(tmp_path):
    r = run_summary(tmp_path / "proj", tmp_path / "state",
                    extra=["--attention-hours", "0"])
    out = json.loads(r.stdout)
    assert r.returncode == 2 and out["ok"] is False

def test_summary_ignores_schema_invalid_manual_rows_but_reports_them(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "noise", "status": "running", "ts": now - 10},
        {"id": "valid", "agent": "implementer", "title": "valid lane",
         "status": "running", "ts": now - 10},
    ])

    r = run_summary(proj, state, extra=["--detail", "full"])
    out = json.loads(r.stdout)
    assert [row["title"] for row in out["records"]] == ["valid lane"]
    assert out["records_total"] == 1
    assert out["sources"]["manual_trace"]["invalid_records"] == 1
    assert out["records"][0]["provenance"][0]["record_index"] == 1


def test_default_summary_cap_is_context_safe(tmp_path):
    proj = tmp_path / "proj"
    state = tmp_path / "state"
    now = int(time.time())
    write_jsonl(trace_path(proj), [
        {"id": "b{}".format(i), "agent": "implementer",
         "title": "blocked {}".format(i), "status": "running",
         "blocked": True, "ts": now - i}
        for i in range(25)
    ])

    r = run_summary(proj, state)
    out = json.loads(r.stdout)
    assert len(out["records"]) == 5
    assert out["counts"]["blocked"] == 25
    assert out["records_returned"] == 5
    assert out["omitted_records"] == 20

