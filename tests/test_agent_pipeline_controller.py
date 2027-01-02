"""Contract tests for scripts/agent_pipeline_controller.py."""
import importlib.util
import io
import json
import os
import subprocess
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / ".devin" / "cloud" / "agent-policy.json"


def _load():
    spec = importlib.util.spec_from_file_location(
        "agent_pipeline_controller",
        os.path.join(SCRIPTS, "agent_pipeline_controller.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


apc = _load()


def _run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = apc.main(argv)
    return rc, json.loads(out.getvalue())


def _fixture(tmp_path, payload):
    path = tmp_path / "fixture.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _ready_issue(number=5, title="plain fixture"):
    return {
        "number": number,
        "title": title,
        "labels": [{"name": "agent:ready"}, {"name": "agent:tier0"}],
    }


def test_lane_label_validation_detects_missing_labels(monkeypatch):
    policy = {
        "labels": {
            "ready": "agent:ready",
            "tiers": ["agent:tier0"],
        }
    }

    class Proc:
        returncode = 0
        stdout = json.dumps([{"name": "agent:ready"}])
        stderr = ""

    monkeypatch.setattr(
        apc.subprocess, "run", lambda *args, **kwargs: Proc())
    assert apc._validate_lane_labels("owner/repo", policy) == (
        "missing agent labels: agent:tier0")

    Proc.stdout = json.dumps([
        {"name": "agent:ready"}, {"name": "agent:tier0"}])
    assert apc._validate_lane_labels("owner/repo", policy) is None


def test_implementer_dry_run_plans_without_secret_or_title_echo(tmp_path):
    secret = "cog_" + "b" * 24
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue(title="untrusted " + secret)],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path)])
    assert rc == 0
    assert out["ok"] is True
    assert out["status"] == "planned"
    assert out["executed"] is False
    assert out["target"] == {
        "kind": "issue", "number": 5,
        "tier": "agent:tier0", "reason": "ready-issue"}
    assert out["model"] == "swe-2-1-high"
    prompt = Path(out["prompt_file"]).read_text(encoding="utf-8")
    assert "MODE: lane-implementer" in prompt
    assert "TARGET_KIND: issue" in prompt
    assert "TARGET_NUMBER: 5" in prompt
    assert "lane-implementer/SKILL.md" in prompt
    assert secret not in prompt
    assert secret not in json.dumps(out)
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "agent-pipeline-controller"


def test_no_work_exits_without_prompt_or_execution(tmp_path):
    fixture = _fixture(tmp_path, {
        "ready_issues": [],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path)])
    assert rc == 0
    assert out["status"] == "no-work"
    assert out["executed"] is False
    assert not list(state.glob("*.prompt.md"))


def test_freeze_exits_without_prompt_or_execution(tmp_path):
    fixture = _fixture(tmp_path, {
        "freeze_issues": [{
            "number": 44,
            "labels": [{"name": "agent:freeze"}],
        }],
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path)])
    assert rc == 0
    assert out["status"] == "frozen"
    assert out["preflight_status"] == "frozen"
    assert out["executed"] is False
    assert not list(state.glob("*.prompt.md"))


def test_scheduled_radar_still_stops_when_frozen(tmp_path):
    fixture = _fixture(tmp_path, {
        "freeze_issues": [{
            "number": 44,
            "labels": [{"name": "agent:freeze"}],
        }],
        "intake_issues": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "radar", "--fixture", str(fixture), "--scheduled",
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path)])
    assert rc == 0
    assert out["status"] == "frozen"
    assert out["executed"] is False
    assert not list(state.glob("*.prompt.md"))


def test_reviewer_pr_target_prompt_contains_target_pr(tmp_path):
    fixture = _fixture(tmp_path, {
        "review_needed_prs": [{
            "number": 9,
            "labels": [
                {"name": "agent:review-needed"},
                {"name": "agent:tier1"},
            ],
            "statusCheckRollup": [{
                "__typename": "CheckRun",
                "status": "COMPLETED",
                "conclusion": "SUCCESS",
            }],
        }],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "reviewer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path)])
    assert rc == 0
    assert out["target"] == {
        "kind": "pr", "number": 9,
        "tier": "agent:tier1", "reason": "review-needed"}
    assert out["model"] == "swe-2-1-high"
    prompt = Path(out["prompt_file"]).read_text(encoding="utf-8")
    assert "MODE: lane-reviewer" in prompt
    assert "TARGET_PR: 9" in prompt


def test_scheduled_radar_may_run_without_intake_target(tmp_path):
    fixture = _fixture(tmp_path, {"intake_issues": []})
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "radar", "--fixture", str(fixture), "--scheduled",
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path)])
    assert rc == 0
    assert out["status"] == "planned"
    assert out["target"] is None
    assert out["model"] == "swe-2-1-medium"
    prompt = Path(out["prompt_file"]).read_text(encoding="utf-8")
    assert "MODE: lane-radar" in prompt
    assert "TARGET_KIND" not in prompt


def test_unscheduled_radar_without_intake_is_no_work(tmp_path):
    fixture = _fixture(tmp_path, {"intake_issues": []})
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "radar", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path)])
    assert rc == 0
    assert out["status"] == "no-work"
    assert not list(state.glob("radar.*.prompt.md"))


def test_intake_event_gives_radar_issue_target(tmp_path):
    fixture = _fixture(tmp_path, {"intake_issues": [{
        "number": 12,
        "labels": [{"name": "agent:intake"}],
    }]})
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "radar", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path)])
    assert rc == 0
    assert out["status"] == "planned"
    assert out["target"] == {
        "kind": "issue", "number": 12, "reason": "human-intake"}
    prompt = Path(out["prompt_file"]).read_text(encoding="utf-8")
    assert "TARGET_KIND: issue" in prompt
    assert "TARGET_NUMBER: 12" in prompt


def test_policy_supplies_default_workspace_state_and_runtime_values(tmp_path):
    policy_data = json.loads(POLICY.read_text(encoding="utf-8"))
    custom_state = tmp_path / "policy-state"
    custom_workspace = tmp_path / "policy-workspace"
    policy_data["oracle"]["state_dir"] = str(custom_state)
    policy_data["oracle"]["workspace"] = str(custom_workspace)
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(json.dumps(policy_data), encoding="utf-8")
    fixture = _fixture(tmp_path, {"intake_issues": [{
        "number": 12,
        "labels": [{"name": "agent:intake"}],
    }]})
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "radar", "--fixture", str(fixture),
        "--policy", str(policy_path)])
    assert rc == 0
    assert out["workspace"] == str(custom_workspace)
    assert Path(out["prompt_file"]).parent == custom_state
    assert out["model"] == policy_data["roles"]["radar"]["model"]


def test_invalid_repo_is_rejected(tmp_path):
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "bad",
        "--role", "radar", "--state-dir", str(tmp_path / "state"),
        "--policy", str(POLICY), "--workspace", str(tmp_path)])
    assert rc == 2
    assert out["ok"] is False
    assert "--repo must be owner/repo" in out["error"]


def test_policy_repository_mismatch_is_rejected(tmp_path):
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "owner/other",
        "--role", "radar", "--state-dir", str(state),
        "--policy", str(POLICY), "--workspace", str(tmp_path)])
    assert rc == 2
    assert out["ok"] is False
    assert out["error"] == "repo does not match policy repository"


def test_watchdog_pending_checks_do_not_launch_session(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)
    fixture = _fixture(tmp_path, {
        "main_check_runs": [{
            "__typename": "CheckRun",
            "status": "IN_PROGRESS",
            "conclusion": None,
        }],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "watchdog", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute"])
    assert rc == 0
    assert out["status"] == "no-work"
    assert out["reason"] == "watchdog-pending-checks-do-not-need-session"
    assert out["executed"] is False
    assert not list(state.glob("watchdog.*.log"))


def test_execute_same_target_inside_cooldown_skips_before_launch(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    state.mkdir()
    signature = json.dumps({"kind": "issue", "number": 5}, sort_keys=True)
    (state / "implementer.attempt.json").write_text(json.dumps({
        "signature": signature,
        "time": apc.time.time(),
        "rc": 1,
    }), encoding="utf-8")
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute", "--devin-bin", "missing-devin"])
    assert rc == 0
    assert out["status"] == "cooldown"
    assert out["executed"] is False
    assert out["cooldown_remaining_seconds"] > 0


def test_global_agent_session_lock_blocks_other_roles(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)

    def fake_acquire(path):
        if path.name == "agent-session.lock":
            return None
        return path

    monkeypatch.setattr(apc, "_lock_acquire", fake_acquire)
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(tmp_path / "state"), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute", "--devin-bin", "missing-devin"])
    assert rc == 0
    assert out["status"] == "locked"
    assert out["reason"] == "agent-session-active"
    assert out["executed"] is False


def test_launch_start_failure_records_failure_count(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute", "--devin-bin", "missing-devin"])
    assert rc == 1
    assert out["ok"] is False
    attempt = json.loads((state / "implementer.attempt.json").read_text(encoding="utf-8"))
    assert attempt["rc"] == 1
    assert attempt["failure_count"] == 1


def test_free_role_failure_uses_cooldown_before_scheduled_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)
    fixture = _fixture(tmp_path, {"intake_issues": []})
    state = tmp_path / "state"
    state.mkdir()
    (state / "radar.attempt.json").write_text(json.dumps({
        "signature": "free-role",
        "time": apc.time.time() - 100,
        "rc": 1,
        "failure_count": 1,
    }), encoding="utf-8")
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "radar", "--fixture", str(fixture), "--scheduled",
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute", "--devin-bin", "missing-devin"])
    assert rc == 0
    assert out["status"] == "cooldown"
    assert out["executed"] is False


def test_repeated_target_failures_increase_cooldown(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    state.mkdir()
    signature = json.dumps({"kind": "issue", "number": 5}, sort_keys=True)
    (state / "implementer.attempt.json").write_text(json.dumps({
        "signature": signature,
        "time": apc.time.time() - 500,
        "rc": 1,
        "failure_count": 2,
    }), encoding="utf-8")
    policy = json.loads(POLICY.read_text(encoding="utf-8"))
    policy["oracle"]["max_target_attempts"] = 4
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(json.dumps(policy), encoding="utf-8")
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(policy_path),
        "--workspace", str(tmp_path), "--execute", "--devin-bin", "missing-devin"])
    assert rc == 0
    assert out["status"] == "cooldown"
    assert out["cooldown_remaining_seconds"] > 900


def test_watchdog_freeze_target_uses_longer_review_cooldown(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)
    fixture = _fixture(tmp_path, {
        "freeze_issues": [{
            "number": 44,
            "labels": [{"name": "agent:freeze"}],
        }],
        "main_check_runs": [],
    })
    state = tmp_path / "state"
    state.mkdir()
    signature = json.dumps({"kind": "issue", "number": 44}, sort_keys=True)
    (state / "watchdog.attempt.json").write_text(json.dumps({
        "signature": signature,
        "time": apc.time.time() - 1000,
        "rc": 0,
    }), encoding="utf-8")
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "watchdog", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute", "--devin-bin", "missing-devin"])
    assert rc == 0
    assert out["status"] == "cooldown"
    assert out["cooldown_remaining_seconds"] > 2000


def test_role_final_failed_status_marks_session_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)

    class Proc:
        stdout = "work\nSTATUS: FAILED\n"
        stderr = ""
        returncode = 0

    monkeypatch.setattr(
        apc, "_launch_devin", lambda *args, **kwargs: (Proc(), None))
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute"])
    assert rc == 1
    assert out["ok"] is False
    assert out["status"] == "failed"
    assert out["role_status"] == "FAILED"
    attempt = json.loads((state / "implementer.attempt.json").read_text(encoding="utf-8"))
    assert attempt["failure_count"] == 1


def test_role_final_pass_status_counts_as_success(tmp_path, monkeypatch):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)

    class Proc:
        stdout = "work\nSTATUS: PASS\n"
        stderr = ""
        returncode = 0

    monkeypatch.setattr(
        apc, "_launch_devin", lambda *args, **kwargs: (Proc(), None))
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute"])
    assert rc == 0
    assert out["ok"] is True
    assert out["status"] == "executed"
    assert out["role_status"] == "PASS"


def test_session_runs_in_writable_scratch_not_readonly_workspace(tmp_path, monkeypatch):
    """The CLI sandbox treats the session working directory as writable (it
    creates .bash_profile there). Lane /workspace is read-only input by
    design, so sessions must run with cwd in a fresh scratch dir; roles
    address /workspace by absolute path. Probed on Oracle 2026-12-30:
    bwrap "Can't create file /workspace/.bash_profile" killed exec."""
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)
    captured = {}

    class Proc:
        stdout = "work\nSTATUS: PASS\n"
        stderr = ""
        returncode = 0

    def fake_launch(*args, **kwargs):
        scratch = kwargs.get("session_cwd")
        captured["scratch"] = scratch
        captured["existed_during_launch"] = bool(scratch) and os.path.isdir(scratch)
        return Proc(), None

    monkeypatch.setattr(apc, "_launch_devin", fake_launch)
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute"])
    assert rc == 0
    scratch = captured.get("scratch")
    assert scratch, "controller must pass session_cwd"
    assert os.path.realpath(scratch) != os.path.realpath(str(tmp_path))
    assert captured["existed_during_launch"] is True
    assert not os.path.exists(scratch), "scratch must be cleaned after the session"


def test_launch_devin_uses_sandboxed_autonomous_cli_contract(tmp_path, monkeypatch):
    captured = {}

    class Proc:
        stdout = "ok"
        stderr = ""
        returncode = 0

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return Proc()

    monkeypatch.setattr(apc.subprocess, "run", fake_run)
    proc, error = apc._launch_devin(
        "devin", tmp_path, tmp_path / "prompt.md", "swe-2-1-medium", 10,
        config_path="/opt/pipeline/devin-config.json")
    assert error is None
    assert proc.stdout == "ok"
    argv = captured["argv"]
    assert argv[1] == "--sandbox"
    assert argv[2:4] == ["--config", "/opt/pipeline/devin-config.json"]
    assert "--print" in argv
    assert "--permission-mode" in argv
    assert argv[argv.index("--permission-mode") + 1] == "autonomous"
    assert "--yes" not in argv

    monkeypatch.setattr(apc.subprocess, "run", fake_run)
    apc._launch_devin(
        "devin", tmp_path, tmp_path / "prompt.md", "swe-2-1-medium", 10,
        sandbox=False)
    assert "--sandbox" not in captured["argv"]


def test_workspace_integrity_accepts_clean_policy_repo_and_rejects_drift(tmp_path):
    subprocess.run(["git", "init"], cwd=tmp_path, check=True,
                   capture_output=True, text=True, encoding="utf-8")
    subprocess.run([
        "git", "remote", "add", "origin",
        "https://github.com/Leostruka/devin-bundle.git"],
        cwd=tmp_path, check=True, capture_output=True, text=True,
        encoding="utf-8")
    assert apc._workspace_integrity(tmp_path, "Leostruka/devin-bundle") is None
    (tmp_path / "dirty.txt").write_text("drift\n", encoding="utf-8")
    assert apc._workspace_integrity(tmp_path, "Leostruka/devin-bundle") == \
        "workspace has uncommitted or untracked changes"


def test_workspace_integrity_rejects_wrong_remote(tmp_path):
    subprocess.run(["git", "init"], cwd=tmp_path, check=True,
                   capture_output=True, text=True, encoding="utf-8")
    subprocess.run([
        "git", "remote", "add", "origin",
        "https://github.com/Leostruka/Backup-email.git"],
        cwd=tmp_path, check=True, capture_output=True, text=True,
        encoding="utf-8")
    assert apc._workspace_integrity(tmp_path, "Leostruka/devin-bundle") == \
        "workspace remote is not policy repository"


def test_redact_common_secret_shapes():
    text = "cog_" + "c" * 24 + " github_pat_" + "d" * 30
    redacted = apc._redact(text)
    assert "cog_" not in redacted
    assert "github_pat_" not in redacted
    assert "[REDACTED_devin_api_key]" in redacted
    assert "[REDACTED_github_token]" in redacted


def _fake_proc(tmp_path, entries):
    root = tmp_path / "proc"
    root.mkdir()
    for pid, cmdline in entries.items():
        d = root / str(pid)
        d.mkdir()
        (d / "cmdline").write_bytes(cmdline)
    (root / "self").mkdir()
    return root


def test_reap_session_relays_kills_orphan_socats(tmp_path, monkeypatch):
    proc = _fake_proc(tmp_path, {
        101: b"/usr/bin/socat\x00UNIX-LISTEN:/tmp/claude-http-abc.sock,fork\x00",
        102: b"/usr/bin/socat\x00UNIX-LISTEN:/tmp/claude-socks-abc.sock,fork\x00",
        103: b"/usr/bin/socat\x00UNIX-LISTEN:/tmp/other.sock\x00",
        104: b"python3\x00scripts/agent_pipeline_controller.py\x00",
    })
    tmpdir = tmp_path / "tmp"
    tmpdir.mkdir()
    for name in ("claude-http-abc.sock", "claude-socks-abc.sock", "keep.sock"):
        (tmpdir / name).touch()
    killed = []
    monkeypatch.setattr(apc.os, "kill", lambda pid, sig: killed.append(pid))
    result = apc._reap_session_relays(proc_root=str(proc), tmp_root=str(tmpdir))
    assert sorted(killed) == [101, 102]
    assert result["reaped"] == 2
    assert result["sockets_removed"] == 2
    assert not (tmpdir / "claude-http-abc.sock").exists()
    assert (tmpdir / "keep.sock").exists()


def test_reap_session_relays_survives_missing_proc(tmp_path):
    result = apc._reap_session_relays(
        proc_root=str(tmp_path / "absent"), tmp_root=str(tmp_path))
    assert result == {"reaped": 0, "sockets_removed": 0}


def test_reap_session_relays_ignores_unreadable_cmdline(tmp_path, monkeypatch):
    proc = _fake_proc(tmp_path, {
        101: b"/usr/bin/socat\x00UNIX-LISTEN:/tmp/claude-http-abc.sock\x00",
    })
    empty = proc / "102"
    empty.mkdir()
    killed = []
    monkeypatch.setattr(apc.os, "kill", lambda pid, sig: killed.append(pid))
    result = apc._reap_session_relays(
        proc_root=str(proc), tmp_root=str(tmp_path))
    assert killed == [101]
    assert result["reaped"] == 1


def _exec_env(tmp_path, monkeypatch, stdout="work\nSTATUS: PASS\n"):
    monkeypatch.setattr(apc, "_workspace_integrity", lambda workspace, repo: None)

    class Proc:
        returncode = 0
    Proc.stdout = stdout
    Proc.stderr = ""
    monkeypatch.setattr(apc, "_launch_devin", lambda *a, **k: (Proc(), None))


def test_prompt_declares_tier_and_attempt_budget(tmp_path, monkeypatch):
    _exec_env(tmp_path, monkeypatch)
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute"])
    assert rc == 0
    prompt = (state / out["prompt_file"].split("\\")[-1].split("/")[-1])
    if not prompt.exists():
        prompt = next(state.glob("implementer.*.prompt.md"))
    text = prompt.read_text(encoding="utf-8")
    assert "TARGET_TIER: agent:tier0" in text
    assert "ATTEMPT_NUMBER: 1" in text
    assert "MAX_ATTEMPTS: 2" in text


def test_attempt_cap_blocks_session_after_max_failures(tmp_path, monkeypatch):
    _exec_env(tmp_path, monkeypatch)
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    argv = [
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute"]
    failing = "x\nSTATUS: FAILED\n"

    class FailProc:
        stdout = failing
        stderr = ""
        returncode = 1

    launches = []
    monkeypatch.setattr(
        apc, "_launch_devin",
        lambda *a, **k: launches.append(1) or (FailProc(), None))
    argv = argv + ["--cooldown-seconds", "0"]
    for expected in ("failed", "failed", "attempt-capped"):
        rc, out = _run(argv)
        assert out["status"] == expected, out
    assert len(launches) == 2, "third dispatch must not launch a session"


def test_telemetry_records_executed_session(tmp_path, monkeypatch):
    _exec_env(tmp_path, monkeypatch)
    fixture = _fixture(tmp_path, {
        "ready_issues": [_ready_issue()],
        "changes_requested_prs": [],
    })
    state = tmp_path / "state"
    rc, out = _run([
        "agent_pipeline_controller.py", "--repo", "Leostruka/devin-bundle",
        "--role", "implementer", "--fixture", str(fixture),
        "--state-dir", str(state), "--policy", str(POLICY),
        "--workspace", str(tmp_path), "--execute"])
    assert rc == 0
    lines = (state / "lane-telemetry.jsonl").read_text(
        encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["role"] == "implementer"
    assert record["outcome"] == "executed"
    assert record["tier"] == "agent:tier0"
    assert record["target_number"] == 5
    assert record["attempt"] == 1
    assert "duration_seconds" in record and "ts" in record
    assert record["model"]
