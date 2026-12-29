"""Contract tests for scripts/agent_pipeline_preflight.py."""
import importlib.util
import io
import json
import os
from datetime import datetime, timezone
from contextlib import redirect_stdout

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")


def _load():
    spec = importlib.util.spec_from_file_location(
        "agent_pipeline_preflight",
        os.path.join(SCRIPTS, "agent_pipeline_preflight.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


app = _load()


def _labels(*names):
    return [{"name": name} for name in names]


def _item(number, *label_names):
    return {"number": number, "labels": _labels(*label_names)}


def _check(status="COMPLETED", conclusion="SUCCESS"):
    return {
        "__typename": "CheckRun",
        "status": status,
        "conclusion": conclusion,
    }


def _run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = app.main(argv)
    return rc, json.loads(out.getvalue())


def test_implementer_prioritizes_review_fix_before_new_issue():
    inputs = {
        "changes_requested_prs": [
            _item(9, "agent:changes-requested", "agent:tier1")],
        "ready_issues": [
            _item(3, "agent:ready", "agent:tier0")],
    }
    target = app.select_implementer(inputs)
    assert target == {
        "kind": "pr",
        "number": 9,
        "reason": "review-changes-requested",
        "tier": "agent:tier1",
    }


def test_implementer_requires_ready_tier_and_no_busy_label():
    inputs = {
        "changes_requested_prs": [],
        "ready_issues": [
            _item(1, "agent:ready", "agent:tier0", "agent:tier1"),
            _item(2, "agent:ready"),
            _item(3, "agent:ready", "agent:tier0", "agent:in-progress"),
            _item(4, "agent:ready", "agent:tier2"),
            _item(5, "agent:ready", "agent:tier0"),
        ],
    }
    target = app.select_implementer(inputs)
    assert target["kind"] == "issue"
    assert target["number"] == 5
    assert target["tier"] == "agent:tier0"


def test_reviewer_selects_lowest_review_needed_pr_with_terminal_checks():
    tier2 = _item(8, "agent:review-needed", "agent:tier2")
    tier2["statusCheckRollup"] = [_check()]
    tier1 = _item(5, "agent:review-needed", "agent:tier1")
    tier1["statusCheckRollup"] = [_check()]
    untiered = _item(4, "agent:review-needed")
    untiered["statusCheckRollup"] = [_check()]
    pending = _item(3, "agent:review-needed", "agent:tier0")
    pending["statusCheckRollup"] = [_check(status="IN_PROGRESS", conclusion=None)]
    inputs = {"review_needed_prs": [tier2, tier1, untiered, pending]}
    target = app.select_reviewer(inputs)
    assert target["number"] == 5
    assert target["tier"] == "agent:tier1"


def test_merger_requires_auto_tier_and_green_checks():
    pending = _item(7, "agent:review-pass", "agent:tier0")
    pending["statusCheckRollup"] = [_check(status="IN_PROGRESS", conclusion=None)]
    failed = _item(6, "agent:review-pass", "agent:tier1")
    failed["statusCheckRollup"] = [_check(conclusion="FAILURE")]
    tier2 = _item(5, "agent:review-pass", "agent:tier2")
    tier2["statusCheckRollup"] = [_check()]
    green = _item(4, "agent:review-pass", "agent:tier1")
    green["statusCheckRollup"] = [_check()]
    inputs = {"review_pass_prs": [pending, failed, tier2, green]}
    target = app.select_merger(inputs)
    assert target["number"] == 4
    assert target["reason"] == "review-pass-checks-green"


def test_merger_selects_terminal_failed_review_pass_for_requeue():
    failed = _item(6, "agent:review-pass", "agent:tier1")
    failed["statusCheckRollup"] = [_check(conclusion="FAILURE")]
    pending = _item(5, "agent:review-pass", "agent:tier0")
    pending["statusCheckRollup"] = [_check(status="IN_PROGRESS", conclusion=None)]
    target = app.select_merger({"review_pass_prs": [pending, failed]})
    assert target["number"] == 6
    assert target["reason"] == "review-pass-checks-failed"


def test_radar_selects_untriaged_human_intake_only():
    inputs = {
        "intake_issues": [
            _item(7, "agent:intake", "agent:candidate"),
            _item(6, "agent:intake", "agent:blocked"),
            _item(5, "agent:intake"),
        ]
    }
    target = app.select_radar(inputs)
    assert target == {
        "kind": "issue",
        "number": 5,
        "reason": "human-intake",
        "tier": None,
    }
    assert app.select_radar({"intake_issues": [
        _item(7, "agent:intake", "agent:ready")]}) is None


def test_conflicting_review_labels_are_fail_closed():
    fixed = _item(9, "agent:changes-requested", "agent:review-pass", "agent:tier1")
    assert app.select_implementer({
        "changes_requested_prs": [fixed], "ready_issues": []}) is None

    duplicate_outcome = _item(
        8, "agent:review-needed", "agent:review-pass", "agent:tier1")
    duplicate_outcome["statusCheckRollup"] = [_check()]
    assert app.select_reviewer({"review_needed_prs": [duplicate_outcome]}) is None

    needs_review = _item(
        7, "agent:review-pass", "agent:review-needed", "agent:tier1")
    needs_review["statusCheckRollup"] = [_check()]
    changes = _item(
        6, "agent:review-pass", "agent:changes-requested", "agent:tier1")
    changes["statusCheckRollup"] = [_check()]
    target = app.select_merger({
        "review_pass_prs": [needs_review, changes]})
    assert target is not None
    assert target["number"] == 7
    assert app.select_merger({"review_pass_prs": [changes]}) is None


def test_freeze_blocks_queue_roles_and_gives_watchdog_freeze_target():
    inputs = {
        "freeze_issues": [_item(44, "agent:freeze")],
        "ready_issues": [_item(5, "agent:ready", "agent:tier0")],
        "changes_requested_prs": [],
    }
    assert app.select_target("implementer", inputs) is None
    assert app.select_target("reviewer", inputs) is None
    assert app.select_target("merger", inputs) is None
    assert app.select_target("radar", inputs) is None
    target = app.select_target("watchdog", inputs)
    assert target == {
        "kind": "issue",
        "number": 44,
        "reason": "freeze-active",
        "tier": None,
    }


def test_cli_frozen_status_writes_empty_target(tmp_path):
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps({
        "freeze_issues": [_item(44, "agent:freeze")],
        "ready_issues": [_item(5, "agent:ready", "agent:tier0")],
        "changes_requested_prs": [],
    }), encoding="utf-8")
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_preflight.py", "--repo", "owner/repo",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state)])
    assert rc == 0
    assert out["status"] == "frozen"
    assert out["reason"] == "agent-freeze-active"
    assert (state / "implementer.target").read_text(encoding="utf-8") == ""


def test_live_scan_fetches_only_role_specific_inputs(monkeypatch):
    calls = []

    def fake_gh(argv):
        calls.append(argv)
        return [], None

    monkeypatch.setattr(app, "_gh_json", fake_gh)
    inputs, error = app.fetch_inputs("owner/repo", role="reviewer")
    assert error is None
    assert sorted(inputs) == ["freeze_issues", "review_needed_prs"]
    assert len(calls) == 2
    assert any("agent:review-needed" in call for call in calls)
    assert any("agent:freeze" in call for call in calls)

    calls.clear()
    inputs, error = app.fetch_inputs("owner/repo", role="implementer")
    assert error is None
    assert sorted(inputs) == [
        "changes_requested_prs", "freeze_issues", "ready_issues"]
    assert len(calls) == 3

    calls.clear()
    inputs, error = app.fetch_inputs("owner/repo", role="radar")
    assert error is None
    assert sorted(inputs) == ["freeze_issues", "intake_issues"]
    assert len(calls) == 2

    calls.clear()
    inputs, error = app.fetch_inputs("owner/repo", role="watchdog")
    assert error is None
    assert sorted(inputs) == [
        "freeze_issues", "in_progress_issues", "in_progress_prs",
        "main_check_runs", "review_needed_prs", "review_pass_prs"]
    assert len(calls) == 6


def test_watchdog_distinguishes_failure_and_pending():
    failure = app.select_watchdog({
        "main_check_runs": [_check(conclusion="failure")]})
    assert failure["reason"] == "main-check-failure"
    pending = app.select_watchdog({
        "main_check_runs": [_check(status="in_progress", conclusion=None)]})
    assert pending["reason"] == "main-check-pending"
    assert app.select_watchdog({
        "main_check_runs": [_check(status="completed", conclusion="success")]
    }) is None


def test_watchdog_selects_stale_in_progress_after_failure_and_freeze():
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    stale_issue = _item(21, "agent:in-progress", "agent:tier0")
    stale_issue["updatedAt"] = "2026-12-29T09:00:00Z"
    fresh_issue = _item(22, "agent:in-progress", "agent:tier0")
    fresh_issue["updatedAt"] = "2026-12-29T11:30:00Z"
    inputs = {
        "main_check_runs": [_check()],
        "in_progress_issues": [fresh_issue, stale_issue],
        "in_progress_prs": [],
    }
    target = app.select_watchdog(inputs, now=now, stale_seconds=7200)
    assert target == {
        "kind": "issue",
        "number": 21,
        "reason": "stale-in-progress",
        "tier": None,
    }

    failure_inputs = dict(inputs)
    failure_inputs["main_check_runs"] = [_check(conclusion="FAILURE")]
    assert app.select_watchdog(
        failure_inputs, now=now, stale_seconds=7200
    )["reason"] == "main-check-failure"

    freeze_inputs = dict(inputs)
    freeze_inputs["freeze_issues"] = [_item(44, "agent:freeze")]
    assert app.select_watchdog(
        freeze_inputs, now=now, stale_seconds=7200
    )["reason"] == "freeze-active"


def test_watchdog_selects_stale_review_queue_pr():
    pr = _item(17, "agent:review-needed", "agent:tier1")
    pr["updatedAt"] = "2026-12-29T10:00:00Z"
    target = app.select_watchdog(
        {
            "main_check_runs": [_check()],
            "review_needed_prs": [pr],
            "review_pass_prs": [],
        },
        now=datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc),
        stale_seconds=7200)
    assert target == {
        "kind": "pr",
        "number": 17,
        "reason": "stale-review-needed",
        "tier": None,
    }


def test_watchdog_main_check_api_error_is_fail_closed_target():
    target = app.select_watchdog({
        "main_check_runs": [],
        "main_check_runs_error": "api unavailable",
    })
    assert target == {
        "kind": "main",
        "number": 0,
        "reason": "main-check-unknown",
        "tier": None,
    }


def test_cli_fixture_writes_state_without_echoing_untrusted_text(tmp_path):
    fixture = tmp_path / "fixture.json"
    secret = "cog_" + "a" * 24
    issue = _item(12, "agent:ready", "agent:tier0")
    issue["title"] = "untrusted token " + secret
    fixture.write_text(json.dumps({
        "ready_issues": [issue],
        "changes_requested_prs": [],
    }), encoding="utf-8")
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_preflight.py", "--repo", "owner/repo",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state)])
    assert rc == 0
    assert out["ok"] is True
    assert out["status"] == "target"
    assert out["target"]["number"] == 12
    assert (state / "implementer.target").read_text(
        encoding="utf-8") == "issue:12\n"
    saved = json.loads((state / "implementer.json").read_text(encoding="utf-8"))
    assert saved["target"]["number"] == 12
    assert secret not in json.dumps(out)
    assert secret not in (state / "implementer.json").read_text(encoding="utf-8")
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "agent-pipeline-preflight"


def test_no_work_writes_empty_target(tmp_path):
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps({
        "ready_issues": [],
        "changes_requested_prs": [],
    }), encoding="utf-8")
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_preflight.py", "--repo", "owner/repo",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state)])
    assert rc == 0
    assert out["status"] == "no-work"
    assert (state / "implementer.target").read_text(encoding="utf-8") == ""


def test_invalid_repo_is_rejected(tmp_path):
    rc, out = _run([
        "agent_pipeline_preflight.py", "--repo", "not-a-repo",
        "--role", "implementer", "--fixture", str(tmp_path / "missing.json")])
    assert rc == 2
    assert out["ok"] is False
    assert "--repo must be owner/repo" in out["error"]
