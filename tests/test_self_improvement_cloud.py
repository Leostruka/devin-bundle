"""Contract tests for scripts/self_improvement_cloud.py."""
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")


def _load():
    spec = importlib.util.spec_from_file_location(
        "self_improvement_cloud",
        os.path.join(SCRIPTS, "self_improvement_cloud.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sic = _load()


def _run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = sic.main(argv)
    return rc, json.loads(out.getvalue())


def test_dry_run_existing_prompt_file(tmp_path):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Run a careful self-improvement review.", encoding="utf-8")
    rc, out = _run(["self_improvement_cloud.py", "--dry-run", "--prompt-file", str(prompt)])
    assert rc == 0
    assert out["ok"] is True
    assert out["dry_run"] is True
    assert out["prompt_source"] == "file"
    assert out["command"] == [
        "devin", "--cloud", "-p", "--prompt-file", "<effective-prompt-in-memory>"]
    assert out["repo_guard"] is True
    assert out["source_prompt_path"] == str(prompt)
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "self-improvement-cloud"


def test_missing_prompt_file_is_stamped_error(tmp_path):
    missing = tmp_path / "missing.md"
    rc, out = _run(["self_improvement_cloud.py", "--dry-run", "--prompt-file", str(missing)])
    assert rc == 1
    assert out["ok"] is False
    assert out["status"] == "missing"
    assert out["api_version"] == 2


def test_secret_like_prompt_is_rejected(tmp_path):
    prompt = tmp_path / "secret.md"
    prompt.write_text('api_key = "abcdef1234567890"', encoding="utf-8")
    rc, out = _run(["self_improvement_cloud.py", "--dry-run", "--prompt-file", str(prompt)])
    assert rc == 2
    assert out["ok"] is False
    assert out["status"] == "rejected"
    assert "assigned_secret" in out["secret_patterns"]
    assert "abcdef1234567890" not in json.dumps(out)


def test_generated_prompt_embeds_contract_without_cloud_call(tmp_path):
    rc, out = _run(["self_improvement_cloud.py",
        "--dry-run", "--objective", "Probe only; do not edit files",
        "--repo", "owner/repo", "--date", "2026-12-26", "--show-prompt"])
    assert rc == 0
    assert out["prompt_source"] == "generated"
    assert "skills/continuous-improvement/SKILL.md" in out["prompt"]
    assert "Do not modify `tests/held-out/`" in out["prompt"]
    assert "Do not push." in out["prompt"]
    assert not (tmp_path / ".devin").exists()


def test_execute_builds_prompt_file_command(tmp_path, monkeypatch):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Reply exactly ok:true", encoding="utf-8")
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return SimpleNamespace(returncode=0, stdout="ok:true\n", stderr="")

    monkeypatch.setattr(sic.subprocess, "run", fake_run)
    scratch = tmp_path / "scratch"
    rc, out = _run(["self_improvement_cloud.py", "--execute", "--prompt-file", str(prompt),
                    "--repo", "owner/repo", "--scratch-dir", str(scratch), "--timeout", "5"])
    assert rc == 0
    assert calls
    argv, kwargs = calls[0]
    assert argv[:3] == ["devin", "--cloud", "-p"]
    assert argv[3] == "--prompt-file"
    effective = Path(argv[4])
    assert effective.parent == scratch
    effective_text = effective.read_text(encoding="utf-8")
    assert "Mandatory repository safety guard" in effective_text
    assert "Reply exactly ok:true" in effective_text
    assert kwargs["timeout"] == 5
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["errors"] == "replace"
    assert out["stdout"] == "ok:true\n"
    assert out["elapsed_s"] >= 0


def test_execute_failure_is_nonzero_and_redacted(tmp_path, monkeypatch):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("safe prompt", encoding="utf-8")
    secret = "cog_" + "a" * 24

    def fake_run(argv, **kwargs):
        return SimpleNamespace(returncode=7, stdout="", stderr="token " + secret)

    monkeypatch.setattr(sic.subprocess, "run", fake_run)
    rc, out = _run(["self_improvement_cloud.py", "--execute", "--prompt-file", str(prompt), "--repo", "owner/repo"])
    assert rc == 1
    assert out["ok"] is False
    assert out["returncode"] == 7
    assert secret not in json.dumps(out)
    assert "REDACTED_devin_api_key" in out["stderr"]


def test_probe_reports_missing_drs_entitlement(monkeypatch):
    def fake_run(argv, **kwargs):
        if argv[:2] == ["devin", "--version"]:
            return SimpleNamespace(returncode=0, stdout="devin 3000.18.13\n", stderr="")
        if argv[2:] == ["drs", "whoami"]:
            return SimpleNamespace(
                returncode=0,
                stdout='{"org_id":"org-secret","devin_api_url":"https://api.devin.ai","api_key_set":true}',
                stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="Error: Organization not found")

    monkeypatch.setattr(sic.subprocess, "run", fake_run)
    rc, out = _run(["self_improvement_cloud.py", "--probe"])
    assert rc == 0
    assert out["ok"] is True
    assert out["cloud"]["api_key_set"] is True
    assert out["cloud"]["org_id_present"] is True
    assert "org-secret" not in json.dumps(out)
    assert out["drs"]["status"] == "organization_not_found"
    assert out["drs"]["entitled"] is False


def test_existing_out_path_is_rejected_before_execution(tmp_path, monkeypatch):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("safe prompt", encoding="utf-8")
    out_path = tmp_path / "result.json"
    out_path.write_text("already here", encoding="utf-8")

    def fake_run(argv, **kwargs):
        raise AssertionError("subprocess must not run")

    monkeypatch.setattr(sic.subprocess, "run", fake_run)
    rc, out = _run(["self_improvement_cloud.py",
        "--execute", "--prompt-file", str(prompt), "--repo", "owner/repo",
        "--out", str(out_path)])
    assert rc == 2
    assert out["ok"] is False
    assert out["status"] == "rejected"
    assert "already exists" in out["error"]
    assert out_path.read_text(encoding="utf-8") == "already here"


def test_probe_existing_out_path_is_rejected_before_cloud(tmp_path, monkeypatch):
    out_path = tmp_path / "probe.json"
    out_path.write_text("occupied", encoding="utf-8")

    def fake_run(argv, **kwargs):
        raise AssertionError("subprocess must not run")

    monkeypatch.setattr(sic.subprocess, "run", fake_run)
    rc, out = _run(["self_improvement_cloud.py", "--probe",
                    "--out", str(out_path)])
    assert rc == 2
    assert out["ok"] is False
    assert out["status"] == "rejected"
    assert "already exists" in out["error"]
    assert out_path.read_text(encoding="utf-8") == "occupied"


def test_export_transcript_path_must_not_exist(tmp_path):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("safe prompt", encoding="utf-8")
    export = tmp_path / "transcript.json"
    export.write_text("occupied", encoding="utf-8")
    rc, out = _run(["self_improvement_cloud.py",
        "--dry-run", "--prompt-file", str(prompt),
        "--export-transcript", str(export)])
    assert rc == 2
    assert out["status"] == "rejected"
    assert export.read_text(encoding="utf-8") == "occupied"


def test_unknown_repository_is_rejected(monkeypatch):
    monkeypatch.setattr(sic, "_infer_repo", lambda: None)
    rc, out = _run(["self_improvement_cloud.py", "--dry-run"])
    assert rc == 2
    assert out["ok"] is False
    assert out["status"] == "rejected"
    assert "pass --repo owner/repo" in out["error"]


def test_missing_export_transcript_after_success_is_degraded(tmp_path, monkeypatch):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("safe prompt", encoding="utf-8")
    export = tmp_path / "transcript.json"

    def fake_run(argv, **kwargs):
        return SimpleNamespace(returncode=0, stdout="ok:true\n", stderr="")

    monkeypatch.setattr(sic.subprocess, "run", fake_run)
    rc, out = _run(["self_improvement_cloud.py",
        "--execute", "--prompt-file", str(prompt), "--repo", "owner/repo",
        "--export-transcript", str(export)])
    assert rc == 1
    assert out["ok"] is False
    assert out["status"] == "degraded"
    assert out["export_transcript_observed"] is False
    assert "not created" in out["error"]


def test_invalid_repo_shape_is_rejected():
    rc, out = _run(["self_improvement_cloud.py", "--dry-run", "--repo", "bad repo"])
    assert rc == 2
    assert out["status"] == "rejected"
    assert "owner/repo" in out["error"]


def test_nonpositive_timeout_is_rejected_before_probe():
    rc, out = _run(["self_improvement_cloud.py", "--probe", "--timeout", "0"])
    assert rc == 2
    assert out["status"] == "rejected"
    assert "--timeout must be positive" in out["error"]


def test_timeout_bytes_are_decoded_without_crash(tmp_path, monkeypatch):
    prompt = tmp_path / "prompt.md"
    prompt.write_text("safe prompt", encoding="utf-8")
    secret = "cog_" + "a" * 24

    def fake_run(argv, **kwargs):
        raise sic.subprocess.TimeoutExpired(
            argv, kwargs["timeout"], output=b"partial-out", stderr=b"cog_" + b"a" * 24)

    monkeypatch.setattr(sic.subprocess, "run", fake_run)
    rc, out = _run(["self_improvement_cloud.py",
        "--execute", "--prompt-file", str(prompt), "--repo", "owner/repo",
        "--scratch-dir", str(tmp_path / "scratch"), "--timeout", "1"])
    assert rc == 1
    assert out["status"] == "timeout"
    assert out["stdout"] == "partial-out"
    assert secret not in json.dumps(out)
    assert "REDACTED_devin_api_key" in out["stderr"]
