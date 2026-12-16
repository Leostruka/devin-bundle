import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "fleet-monitor.py"


def run(args, cwd=None, env_extra=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(cwd or ROOT), env=env)


def write_summary(tmp_path, records):
    path = tmp_path / "fleet-summary.json"
    path.write_text(json.dumps({
        "ok": True,
        "status": "ok",
        "mode": "fleet-summary",
        "counts": {},
        "records": records,
    }), encoding="utf-8")
    return path


def stale_record(**overrides):
    record = {
        "ref": "manual:s1",
        "title": "implement issue 02",
        "agent": "implementer",
        "session_id": "sess-live",
        "state": "stale-running",
        "confidence": "low",
        "age_seconds": 3600,
        "manual_status": "running",
        "correlation": {
            "status": "matched",
            "method": "title+agent+time",
            "confidence": "medium",
        },
        "reasons": ["running evidence is older than the staleness threshold"],
    }
    record.update(overrides)
    return record


def base_args(tmp_path, summary, no_devin=True):
    args = [
        "--root", str(tmp_path),
        "--summary-file", str(summary),
        "--cooldown-seconds", "3600",
    ]
    if no_devin:
        args.append("--no-devin-ls")
    return args


def journal_path(tmp_path):
    return tmp_path / ".devin" / "scratch" / "fleet-monitor" / "actions.jsonl"


def journal_rows(tmp_path):
    path = journal_path(tmp_path)
    if not path.exists():
        return []
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_devin_ls(tmp_path, sessions):
    path = tmp_path / "devin-ls.json"
    path.write_text(json.dumps(sessions), encoding="utf-8")
    return path


def write_dispatch_manifest(tmp_path):
    path = tmp_path / "dispatch-manifest.json"
    path.write_text(json.dumps({
        "dispatches": [
            {"id": "s1", "lane": "manual:s1", "session_id": "sess-live"},
        ],
    }), encoding="utf-8")
    return path


def live_session(session_id="sess-live"):
    return {
        "id": session_id,
        "working_directory": "D:/work/project",
        "last_activity_at": "2026-12-02T08:00:00Z",
        "title": "live lane",
        "state": "running",
    }


def test_dry_run_emits_recommendation_and_writes_nothing(tmp_path):
    summary = write_summary(tmp_path, [stale_record()])
    result = run(base_args(tmp_path, summary))
    out = json.loads(result.stdout)

    assert result.returncode == 0, result.stderr + result.stdout
    assert out["ok"] is True and out["mode"] == "dry-run"
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "fleet-monitor"
    assert [row["action"] for row in out["actions"]] == ["resume_nudge"]
    assert out["actions"][0]["applied"] is False
    assert not (tmp_path / ".devin" / "scratch" / "fleet-monitor").exists()
    assert not (tmp_path / ".devin" / "subagent-abort").exists()


def test_default_input_invokes_subagent_trace_summary(tmp_path):
    devin_dir = tmp_path / ".devin"
    devin_dir.mkdir()
    old = int(time.time()) - 3600
    records = [{
        "id": "sdirect{}".format(index),
        "status": "running",
        "ts": old,
        "updated": old,
        "title": "direct trace lane {}".format(index),
        "agent": "implementer",
    } for index in range(7)]
    (devin_dir / "subagent-trace.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8")

    result = run([
        "--root", str(tmp_path),
        "--no-devin-ls",
        "--cooldown-seconds", "3600",
    ], env_extra={"DEVIN_STATE_DIR": str(tmp_path / "state")})
    out = json.loads(result.stdout)

    assert result.returncode == 0, result.stderr + result.stdout
    assert out["inputs"]["summary_source"] == "subagent-trace --summary"
    assert [row["action"] for row in out["actions"]] == ["resume_nudge"] * 7
    assert {row["lane"] for row in out["actions"]} == {
        "manual:sdirect{}".format(index) for index in range(7)}


def test_apply_journals_one_action_and_second_apply_is_cooldown_suppressed(tmp_path):
    summary = write_summary(tmp_path, [stale_record()])
    args = base_args(tmp_path, summary) + ["--apply"]

    first = run(args)
    first_out = json.loads(first.stdout)
    assert first.returncode == 0, first.stderr + first.stdout
    assert first_out["counts"]["journal_entries_written"] == 1
    rows = journal_rows(tmp_path)
    assert len(rows) == 1
    assert rows[0]["action"] == "resume_nudge"
    assert rows[0]["lane"] == "manual:s1"

    second = run(args)
    second_out = json.loads(second.stdout)
    assert second.returncode == 0, second.stderr + second.stdout
    assert second_out["actions"] == []
    assert len(second_out["suppressed"]) == 1
    assert second_out["suppressed"][0]["reason"] == "cooldown"
    assert len(journal_rows(tmp_path)) == 1


def test_blocked_lane_escalates_with_structured_record(tmp_path):
    record = stale_record(state="blocked", manual_status="running")
    summary = write_summary(tmp_path, [record])
    result = run(base_args(tmp_path, summary) + ["--apply"])
    out = json.loads(result.stdout)

    assert result.returncode == 0, result.stderr + result.stdout
    assert [row["action"] for row in out["actions"]] == ["escalation"]
    escalation = out["actions"][0]["escalation"]
    assert escalation["kind"] == "blocked-lane"
    assert escalation["severity"] == "human-attention"
    rows = journal_rows(tmp_path)
    assert len(rows) == 1 and rows[0]["escalation"]["kind"] == "blocked-lane"


def test_abort_is_not_created_without_explicit_policy(tmp_path):
    summary = write_summary(tmp_path, [stale_record()])
    sessions = write_devin_ls(tmp_path, [live_session()])
    args = base_args(tmp_path, summary, no_devin=False) + [
        "--devin-ls-file", str(sessions), "--apply"]

    result = run(args)
    out = json.loads(result.stdout)
    assert result.returncode == 0, result.stderr + result.stdout
    assert [row["action"] for row in out["actions"]] == ["resume_nudge"]
    assert not (tmp_path / ".devin" / "subagent-abort" / "s1").exists()


def test_auto_abort_without_exact_live_session_is_skipped(tmp_path):
    summary = write_summary(tmp_path, [stale_record(session_id="sess-missing")])
    sessions = write_devin_ls(tmp_path, [live_session()])
    args = base_args(tmp_path, summary, no_devin=False) + [
        "--devin-ls-file", str(sessions), "--auto-abort", "--apply"]

    result = run(args)
    out = json.loads(result.stdout)
    assert result.returncode == 0, result.stderr + result.stdout
    assert [row["action"] for row in out["actions"]] == ["resume_nudge"]
    assert any(row["action"] == "abort_flag" for row in out["skipped"])
    assert not (tmp_path / ".devin" / "subagent-abort" / "s1").exists()


def test_heuristic_session_match_with_policy_never_creates_abort(tmp_path):
    summary = write_summary(tmp_path, [stale_record()])
    sessions = write_devin_ls(tmp_path, [live_session()])
    args = base_args(tmp_path, summary, no_devin=False) + [
        "--devin-ls-file", str(sessions), "--auto-abort", "--apply"]

    result = run(args)
    out = json.loads(result.stdout)
    assert result.returncode == 0, result.stderr + result.stdout
    assert [row["action"] for row in out["actions"]] == ["resume_nudge"]
    live = out["actions"][0]["live_correlation"]
    assert live["status"] == "heuristic-session-id-match"
    assert live["confidence"] in ("low", "medium")
    assert live["authoritative"] is False
    assert any(row["action"] == "abort_flag" for row in out["skipped"])
    assert not (tmp_path / ".devin" / "subagent-abort" / "s1").exists()


def test_auto_abort_with_authoritative_live_session_creates_flag_once(tmp_path):
    summary = write_summary(tmp_path, [stale_record()])
    sessions = write_devin_ls(tmp_path, [live_session()])
    manifest = write_dispatch_manifest(tmp_path)
    args = base_args(tmp_path, summary, no_devin=False) + [
        "--devin-ls-file", str(sessions),
        "--dispatch-manifest", str(manifest),
        "--auto-abort", "--apply"]

    first = run(args)
    first_out = json.loads(first.stdout)
    assert first.returncode == 0, first.stderr + first.stdout
    assert [row["action"] for row in first_out["actions"]] == [
        "resume_nudge", "abort_flag"]
    abort_file = tmp_path / ".devin" / "subagent-abort" / "s1"
    assert abort_file.exists()
    flag = json.loads(abort_file.read_text(encoding="utf-8"))
    assert flag["id"] == "s1" and flag["ts"]
    assert sorted(row["action"] for row in journal_rows(tmp_path)) == [
        "abort_flag", "resume_nudge"]

    second = run(args)
    second_out = json.loads(second.stdout)
    assert second.returncode == 0, second.stderr + second.stdout
    assert second_out["actions"] == []
    assert len(second_out["suppressed"]) == 2
    assert len(journal_rows(tmp_path)) == 2


def test_human_approved_lane_policy_allows_abort(tmp_path):
    summary = write_summary(tmp_path, [stale_record()])
    sessions = write_devin_ls(tmp_path, [live_session()])
    policy = tmp_path / "lane-policy.json"
    policy.write_text(json.dumps({
        "human_approved": True,
        "lanes": {
            "manual:s1": {
                "auto_abort": True,
                "approved_by": "test human",
            },
        },
    }), encoding="utf-8")
    manifest = write_dispatch_manifest(tmp_path)
    args = base_args(tmp_path, summary, no_devin=False) + [
        "--devin-ls-file", str(sessions),
        "--dispatch-manifest", str(manifest),
        "--policy-file", str(policy),
        "--apply",
    ]

    result = run(args)
    out = json.loads(result.stdout)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "abort_flag" in [row["action"] for row in out["actions"]]
    assert (tmp_path / ".devin" / "subagent-abort" / "s1").exists()


def test_apply_refuses_unreadable_cooldown_journal(tmp_path):
    summary = write_summary(tmp_path, [stale_record()])
    journal_path(tmp_path).mkdir(parents=True)

    result = run(base_args(tmp_path, summary) + ["--apply"])
    out = json.loads(result.stdout)

    assert result.returncode == 2
    assert out["ok"] is False
    assert "cooldown state" in out["error"]


def test_apply_refuses_malformed_cooldown_journal(tmp_path):
    summary = write_summary(tmp_path, [stale_record()])
    path = journal_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text("{malformed\n", encoding="utf-8")

    result = run(base_args(tmp_path, summary) + ["--apply"])
    out = json.loads(result.stdout)

    assert result.returncode == 2
    assert out["ok"] is False
    assert "malformed_lines=1" in out["error"]
    assert any("refusing apply" in row for row in out["write_errors"])
    assert path.read_text(encoding="utf-8") == "{malformed\n"


def test_invalid_summary_is_ok_false_and_nonzero(tmp_path):
    bad = tmp_path / "bad-summary.json"
    bad.write_text(json.dumps({"ok": False, "error": "boom"}), encoding="utf-8")
    result = run(base_args(tmp_path, bad))
    out = json.loads(result.stdout)
    assert result.returncode != 0
    assert out["ok"] is False and out["api_version"] == 2
