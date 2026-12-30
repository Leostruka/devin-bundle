"""Contract tests for scripts/agent_pipeline_supervisor.py."""
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / ".devin" / "cloud" / "agent-policy.json"


def _load():
    spec = importlib.util.spec_from_file_location(
        "agent_pipeline_supervisor",
        os.path.join(SCRIPTS, "agent_pipeline_supervisor.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


aps = _load()


def _run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = aps.main(argv)
    return rc, json.loads(out.getvalue())


def test_radar_slots_are_twice_daily_with_catchup():
    morning = datetime(2026, 12, 29, 1, 0, tzinfo=timezone.utc)
    midday = datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc)
    evening = datetime(2026, 12, 29, 23, 0, tzinfo=timezone.utc)
    assert aps.latest_radar_slot(morning) == "radar:2026-12-29T0000"
    assert aps.latest_radar_slot(midday) == "radar:2026-12-29T1200"
    assert aps.latest_radar_slot(evening) == "radar:2026-12-29T1200"


def test_digest_slot_is_wednesday_night_brasilia_with_catchup():
    before = datetime(2026, 12, 30, 23, 0, tzinfo=timezone.utc)
    after = datetime(2027, 1, 1, 1, 0, tzinfo=timezone.utc)
    assert aps.latest_digest_slot(before) == "digest:2026-12-24"
    assert aps.latest_digest_slot(after) == "digest:2026-12-31"


def test_policy_slot_parsers_support_minutes_and_custom_weekdays():
    assert aps.radar_slots_from_policy({
        "oracle": {"radar_slots_utc": ["06:30", "18:45"]}
    }) == ((6, 30), (18, 45))
    assert aps.digest_slot_from_policy({
        "oracle": {"weekly_digest_slot_utc": "Friday 02:30"}
    }) == (4, 2, 30)
    now = datetime(2026, 12, 29, 7, 0, tzinfo=timezone.utc)
    assert aps.latest_radar_slot(now, ((6, 30), (18, 45))) == "radar:2026-12-29T0630"


def test_once_execute_dry_run_plans_roles_without_sessions(tmp_path):
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps({
        "ready_issues": [],
        "changes_requested_prs": [],
        "review_needed_prs": [],
        "review_pass_prs": [],
        "main_check_runs": [],
    }), encoding="utf-8")
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_supervisor.py", "--repo", "Leostruka/devin-bundle",
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--fixture", str(fixture),
        "--once", "--execute", "--dry-run"])
    assert rc == 0
    assert out["ok"] is True
    assert out["status"] == "completed"
    assert out["execute"] is False
    assert out["roles"] == [
        "watchdog", "implementer", "reviewer", "merger",
        "radar", "weekly-digest", "daily-planner"]
    assert "radar" in out["scheduled"]
    assert "weekly-digest" in out["scheduled"]
    assert "daily-planner" in out["scheduled"]
    assert len(out["results"]) == 7
    assert all(item["executed"] is False for item in out["results"])
    # rehearsal must not consume schedule slots: no work ran, so the real
    # activation must still get its chance at the current slot
    assert not (state / "radar.slot").exists()
    assert not (state / "weekly-digest.slot").exists()
    assert not (state / "daily-planner.slot").exists()
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "agent-pipeline-supervisor"


def test_written_slots_suppress_duplicate_scheduled_roles(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    now = datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc)
    radar_slot = aps.latest_radar_slot(now)
    digest_slot = aps.latest_digest_slot(now)
    planner_slot = aps.latest_planner_slot(now)
    (state / "radar.slot").write_text(radar_slot + "\n", encoding="utf-8")
    (state / "weekly-digest.slot").write_text(digest_slot + "\n", encoding="utf-8")
    (state / "daily-planner.slot").write_text(planner_slot + "\n", encoding="utf-8")

    class Args:
        state_dir = str(state)

    roles, scheduled = aps.due_roles(Args(), now)
    assert roles == ["watchdog", "implementer", "reviewer", "merger", "radar"]
    assert scheduled == {}


def test_controller_error_details_propagate_to_supervisor_result(monkeypatch, tmp_path):
    class Proc:
        returncode = 1
        stdout = json.dumps({
            "ok": False,
            "status": "error",
            "error": "devin executable not found",
            "role_status": "missing",
            "executed": False,
        })
        stderr = ""

    monkeypatch.setattr(aps.subprocess, "run", lambda *args, **kwargs: Proc())

    class Args:
        repo = "Leostruka/devin-bundle"
        state_dir = str(tmp_path)
        policy = str(POLICY)
        workspace = str(tmp_path)
        devin_bin = "missing-devin"
        fixture = None
        execute = True
        dry_run = False

    result = aps._run_role(Args(), "implementer")
    assert result["ok"] is False
    assert result["error"] == "devin executable not found"
    assert result["role_status"] == "missing"


def test_failed_scheduled_role_does_not_consume_slot(tmp_path, monkeypatch):
    state = tmp_path / "state"

    def failed_role(args, role, scheduled=False):
        return {
            "role": role, "ok": False, "status": "failed",
            "rc": 1, "target": None, "executed": True}

    monkeypatch.setattr(aps, "_run_role", failed_role)

    class Args:
        state_dir = str(state)
        execute = True
        dry_run = False

    result = aps.run_iteration(
        Args(), datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc))
    assert result["ok"] is False
    assert "radar" in result["scheduled"]
    assert not (state / "radar.slot").exists()
    assert not (state / "weekly-digest.slot").exists()


def test_successful_real_execution_consumes_scheduled_slots(tmp_path, monkeypatch):
    state = tmp_path / "state"

    def ok_role(args, role, scheduled=False):
        return {
            "role": role, "ok": True, "status": "executed",
            "rc": 0, "target": None, "executed": True}

    monkeypatch.setattr(aps, "_run_role", ok_role)

    class Args:
        state_dir = str(state)
        execute = True
        dry_run = False

    result = aps.run_iteration(
        Args(), datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc))
    assert result["ok"] is True
    assert (state / "radar.slot").read_text(
        encoding="utf-8").strip() == "radar:2026-12-29T1200"
    assert (state / "weekly-digest.slot").is_file()
    assert (state / "daily-planner.slot").read_text(
        encoding="utf-8").strip() == "planner:2026-12-29T0900"


def test_daily_planner_slot_math_and_catchup():
    # before the slot the latest due slot is yesterday's; after it, today's
    before = datetime(2026, 12, 30, 8, 0, tzinfo=timezone.utc)
    after = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)
    assert aps.latest_planner_slot(before) == "planner:2026-12-29T0900"
    assert aps.latest_planner_slot(after) == "planner:2026-12-30T0900"
    assert aps.planner_slot_from_policy({
        "oracle": {"daily_planner_slot_utc": "07:30"}}) == (7, 30)
    assert aps.latest_planner_slot(after, (7, 30)) == "planner:2026-12-30T0730"


def test_dry_run_rehearsal_does_not_consume_slots(tmp_path, monkeypatch):
    state = tmp_path / "state"

    def planned_role(args, role, scheduled=False):
        return {
            "role": role, "ok": True, "status": "planned",
            "rc": 0, "target": None, "executed": False}

    monkeypatch.setattr(aps, "_run_role", planned_role)

    class Args:
        state_dir = str(state)
        execute = True
        dry_run = True

    result = aps.run_iteration(
        Args(), datetime(2026, 12, 29, 13, 0, tzinfo=timezone.utc))
    assert result["ok"] is True
    assert not (state / "radar.slot").exists()
    assert not (state / "weekly-digest.slot").exists()


def test_cleanup_removes_only_old_lane_generated_files(tmp_path):
    old = tmp_path / "implementer.1.prompt.md"
    old.write_text("{}\n", encoding="utf-8")
    fresh = tmp_path / "implementer.2.prompt.md"
    fresh.write_text("{}\n", encoding="utf-8")
    attempt = tmp_path / "implementer.attempt.json"
    attempt.write_text("{}\n", encoding="utf-8")
    unrelated = tmp_path / "notes.txt"
    unrelated.write_text("keep\n", encoding="utf-8")
    now = 1_800_000_000
    old_time = now - 8 * 86400
    os.utime(old, (old_time, old_time))
    os.utime(fresh, (now, now))
    os.utime(attempt, (old_time, old_time))
    os.utime(unrelated, (old_time, old_time))
    assert aps.cleanup_state(tmp_path, now=now) == 1
    assert not old.exists()
    assert fresh.exists()
    assert attempt.exists()
    assert unrelated.exists()


def test_invalid_repo_is_rejected(tmp_path):
    rc, out = _run([
        "agent_pipeline_supervisor.py", "--repo", "bad",
        "--state-dir", str(tmp_path / "state"), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--once"])
    assert rc == 2
    assert out["ok"] is False
    assert "--repo must be owner/repo" in out["error"]
