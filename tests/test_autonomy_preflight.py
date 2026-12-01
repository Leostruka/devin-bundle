"""Contract tests for scripts/autonomy-preflight.py."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "autonomy-preflight.py"


def run_preflight(*args, cwd=None):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), *[str(a) for a in args], "--json"],
        cwd=str(cwd or ROOT),
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc, json.loads(proc.stdout)


def check_item(out, check_id):
    for item in out["checklist"]:
        if item["id"] == check_id:
            return item
    raise AssertionError("missing checklist item " + check_id)


def check_status(out, check_id):
    return check_item(out, check_id)["status"]


def test_sandbox_minimal_spec_invocation_passes_with_envelope():
    proc, out = run_preflight("--mode", "sandbox", "--write-root", ".")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out["ok"] is True
    assert out["status"] == "ok"
    assert out["mode"] == "sandbox"
    assert out["write_roots"]
    assert out["network_posture"] == "restricted"
    assert out["credential_posture"] == "nonprod-only"
    assert out["database_boundary"] == "none"
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "autonomy-preflight"
    assert out["meta"]["answered_by"]["bundle"]


def test_missing_mode_emits_stamped_rejection():
    proc, out = run_preflight()
    assert proc.returncode == 1
    assert out["ok"] is False
    assert out["status"] == "rejected"
    assert out["api_version"] == 2
    assert check_status(out, "mode_selected") == "fail"


def test_sandbox_preflight_is_attestation_not_false_enforcement():
    proc, out = run_preflight("--mode", "sandbox", "--write-root", ".")
    assert proc.returncode == 0
    assert out["sandbox_state"]["detectable_in_session"] is False
    assert out["sandbox_state"]["detection_method"] is None
    assert out["enforcement"]["preflight_enforces_boundary"] is False
    assert out["enforcement"]["permission_config_is_security_boundary"] is False
    assert check_status(out, "sandbox_state_detection") == "warn"


def test_container_mode_passes_without_docker_probe(tmp_path):
    proc, out = run_preflight("--mode", "container", "--write-root", tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out["mode"] == "container"
    assert out["ok"] is True
    assert out["write_roots"] == [str(tmp_path)]


def test_host_mode_without_override_is_rejected(tmp_path):
    proc, out = run_preflight("--mode", "host", "--write-root", tmp_path)
    assert proc.returncode == 1
    assert out["ok"] is False
    assert out["status"] == "rejected"
    assert check_status(out, "host_user_override") == "fail"


def test_host_mode_approval_requires_reason(tmp_path):
    proc, out = run_preflight(
        "--mode", "host", "--write-root", tmp_path, "--approve-host")
    assert proc.returncode == 1
    assert out["ok"] is False
    assert check_status(out, "host_user_override") == "fail"
    assert "reason" in check_item(out, "host_user_override")["detail"]


def test_host_mode_with_explicit_reason_passes(tmp_path):
    reason = "user approved host run because sandbox is unavailable on this machine"
    proc, out = run_preflight(
        "--mode", "host", "--write-root", tmp_path,
        "--approve-host", "--host-override-reason", reason)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out["host_override"]["approved"] is True
    assert out["host_override"]["reason"] == reason
    assert check_status(out, "host_user_override") == "pass"


def test_missing_write_root_is_rejected():
    proc, out = run_preflight("--mode", "sandbox")
    assert proc.returncode == 1
    assert check_status(out, "write_roots_present") == "fail"
    assert out["absence_attestations"]["no_unscoped_home_directory_write_access"] is False


def test_container_internal_write_root_may_not_exist_locally(tmp_path):
    missing = tmp_path / "container-only-workspace"
    proc, out = run_preflight("--mode", "container", "--write-root", missing)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert check_status(out, "write_roots_valid") == "warn"
    assert out["write_roots"] == [str(missing)]


def test_file_write_root_is_rejected(tmp_path):
    file_path = tmp_path / "not-a-directory"
    file_path.write_text("x", encoding="utf-8")
    proc, out = run_preflight("--mode", "sandbox", "--write-root", file_path)
    assert proc.returncode == 1
    assert check_status(out, "write_roots_valid") == "fail"


def test_empty_write_root_is_rejected():
    proc, out = run_preflight("--mode", "sandbox", "--write-root", "")
    assert proc.returncode == 1
    assert check_status(out, "write_roots_valid") == "fail"
    assert out["write_root_details"][0]["error"] == "empty write root"


def test_home_directory_write_root_is_rejected_for_high_risk():
    proc, out = run_preflight(
        "--mode", "sandbox", "--write-root", str(Path.home()))
    assert proc.returncode == 1
    assert check_status(out, "no_unscoped_home_write_access") == "fail"
    assert out["write_root_details"][0]["unscoped_home_or_root"] is True
    assert out["absence_attestations"]["no_unscoped_home_directory_write_access"] is False


def test_unknown_network_posture_is_rejected_for_high_risk(tmp_path):
    proc, out = run_preflight(
        "--mode", "container", "--write-root", tmp_path,
        "--network-posture", "unknown")
    assert proc.returncode == 1
    assert check_status(out, "network_posture_declared") == "fail"


def test_production_credentials_and_database_are_rejected_for_high_risk(tmp_path):
    proc, out = run_preflight(
        "--mode", "container", "--write-root", tmp_path,
        "--credential-posture", "production",
        "--database-boundary", "production")
    assert proc.returncode == 1
    assert check_status(out, "no_production_credentials") == "fail"
    assert check_status(out, "no_production_database") == "fail"
    assert out["absence_attestations"]["no_production_credentials"] is False
    assert out["absence_attestations"]["no_production_database"] is False


def test_low_risk_downgrades_production_posture_to_warning(tmp_path):
    proc, out = run_preflight(
        "--mode", "container", "--write-root", tmp_path, "--risk", "low",
        "--credential-posture", "production",
        "--database-boundary", "unknown")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert check_status(out, "no_production_credentials") == "warn"
    assert check_status(out, "no_production_database") == "warn"


def test_ledger_appends_stamped_jsonl_records(tmp_path):
    ledger = tmp_path / "run-preflight.jsonl"
    reason = "user approved host execution for a local-only dry run - café"
    for _ in range(2):
        proc, out = run_preflight(
            "--mode", "host", "--write-root", tmp_path,
            "--approve-host", "--host-override-reason", reason,
            "--ledger", ledger, "--run-id", "run-é")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert out["ledger"]["appended"] is True
    lines = ledger.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    rows = [json.loads(line) for line in lines]
    assert all(row["api_version"] == 2 for row in rows)
    assert all(row["meta"]["answered_by"]["wrapper"] == "autonomy-preflight" for row in rows)
    assert all(row["host_override"]["reason"] == reason for row in rows)
    assert all(row["run_id"] == "run-é" for row in rows)


def test_ledger_directory_path_is_an_error(tmp_path):
    proc, out = run_preflight(
        "--mode", "container", "--write-root", tmp_path, "--ledger", tmp_path)
    assert proc.returncode == 2
    assert out["ok"] is False
    assert out["status"] == "error"
    assert out["ledger"]["appended"] is False
    assert check_status(out, "ledger_record") == "fail"


def test_empty_ledger_path_is_an_error(tmp_path):
    proc, out = run_preflight(
        "--mode", "container", "--write-root", tmp_path, "--ledger", " ")
    assert proc.returncode == 2
    assert out["ok"] is False
    assert out["status"] == "error"
    assert "empty" in out["ledger"]["error"]


def test_exact_launcher_is_recorded(tmp_path):
    launcher = "devin --sandbox --permission-mode autonomous -p unattended run"
    proc, out = run_preflight(
        "--mode", "sandbox", "--write-root", tmp_path,
        "--launcher", launcher)
    assert proc.returncode == 0
    assert out["launch_command"]["recorded"] == launcher
    assert check_status(out, "launch_command_documented") == "pass"


def test_unattended_skills_document_preflight_launch_gate():
    expectations = {
        "afk-loop": ["autonomy-preflight.py", "before the first unattended dispatch", "--approve-host", "do not infer sandbox mode"],
        "issue-factory": ["autonomy-preflight.py", "before the first lane dispatch", "--approve-host", "do not infer sandbox"],
        "autonomous-gates": ["autonomy-preflight.py", "before the first unattended dispatch", "--approve-host", "do not infer sandbox mode"],
    }
    for skill, needles in expectations.items():
        text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        normalized = " ".join(text.split())
        for needle in needles:
            assert needle in normalized, skill + " missing " + needle
        assert "not a security boundary" in normalized
