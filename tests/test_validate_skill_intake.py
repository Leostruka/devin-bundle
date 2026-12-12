"""Tests for scripts/validate-skill-intake.py (issue 04, R11).

Third-party skill intake contract: provenance, trust class, permissions,
review decision. Objective invariants, not judgment calls.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "validate-skill-intake.py"


def _manifest(**over):
    base = {
        "schema_version": 1,
        "name": "example-skill",
        "source_url": "https://github.com/example/example-skill",
        "author": "example",
        "license": "MIT",
        "trust_class": "quarantine",
        "permissions": {
            "network_egress": False,
            "file_write_scope": "none",
            "subprocess": False,
            "secret_access": False,
        },
        "review": {"decision": "pending"},
    }
    base.update(over)
    return base


def _write(tmp_path, data, name="intake.json"):
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def _run(argv):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_valid_minimal_manifest_passes(tmp_path):
    p = _write(tmp_path, _manifest())
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "validate-skill-intake"
    assert payload["result"]["valid"] is True


@pytest.mark.parametrize("missing", [
    "schema_version", "source_url", "author", "license", "trust_class",
    "permissions", "review",
])
def test_missing_required_field_fails(tmp_path, missing):
    data = _manifest()
    data.pop(missing)
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert missing in json.dumps(payload).lower() or "missing" in json.dumps(payload).lower()


def test_bad_trust_class_fails(tmp_path):
    p = _write(tmp_path, _manifest(trust_class="yolo"))
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False


def test_bad_write_scope_fails(tmp_path):
    data = _manifest()
    data["permissions"]["file_write_scope"] = "everywhere"
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0


def test_trusted_requires_approved_review(tmp_path):
    data = _manifest(trust_class="trusted")
    data["review"] = {"decision": "pending"}
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert "trust" in json.dumps(payload).lower() or "review" in json.dumps(payload).lower()


def test_trusted_with_approved_review_passes(tmp_path):
    data = _adoption_manifest(tmp_path, trust_class="trusted")
    data["review"] = {"decision": "approved", "reviewer": "leo",
                      "date": "2026-12-08"}
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout


def test_network_plus_secrets_warns(tmp_path):
    data = _manifest()
    data["permissions"]["network_egress"] = True
    data["permissions"]["secret_access"] = True
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout
    payload = json.loads(proc.stdout)
    warnings = payload["result"].get("warnings") or []
    assert any("network" in w and "secret" in w for w in warnings)


def test_subprocess_plus_repo_write_warns(tmp_path):
    data = _manifest()
    data["permissions"]["subprocess"] = True
    data["permissions"]["file_write_scope"] = "repo"
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    warnings = payload["result"].get("warnings") or []
    assert any("subprocess" in w for w in warnings)


def test_non_http_source_url_fails(tmp_path):
    p = _write(tmp_path, _manifest(source_url="ftp://x"))
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0


def test_missing_file_fails_envelope(tmp_path):
    proc = _run([str(tmp_path / "nope.json"), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False


def test_invalid_json_fails(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not json", encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False


def test_schema_version_must_be_one(tmp_path):
    p = _write(tmp_path, _manifest(schema_version=2))
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0


def test_version_must_be_a_non_empty_string_when_present(tmp_path):
    p = _write(tmp_path, _manifest(version=""))
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert "version" in json.dumps(payload)


def _adoption_manifest(tmp_path, **over):
    (tmp_path / "LICENSE.upstream").write_text("MIT license text\n", encoding="utf-8")
    (tmp_path / "evidence.md").write_text("# local evaluation\npass\n", encoding="utf-8")
    base = _manifest(
        trust_class="proposal",
        license_evidence="LICENSE.upstream",
        version="1.2.3",
        local_evidence_path="evidence.md",
        reproduction={"command": "python probe.py --offline"},
        transitive_dependency_risk_note="No transitive runtime dependencies identified.",
        rollback_or_non_adoption_path="Do not install; remove the quarantined copy.",
    )
    base.update(over)
    return base


def test_complete_adoption_proposal_passes(tmp_path):
    p = _write(tmp_path, _adoption_manifest(tmp_path))
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["result"]["valid"] is True


def test_adoption_missing_license_evidence_fails(tmp_path):
    data = _adoption_manifest(tmp_path)
    data.pop("license_evidence")
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert "license_evidence" in json.dumps(payload)


@pytest.mark.parametrize("missing", [
    "version", "local_evidence_path", "reproduction",
    "transitive_dependency_risk_note", "rollback_or_non_adoption_path",
])
def test_adoption_missing_required_provenance_field_fails(tmp_path, missing):
    data = _adoption_manifest(tmp_path)
    data.pop(missing)
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert missing in json.dumps(payload)


def test_adoption_accepts_artifact_id_and_commit_pin(tmp_path):
    data = _adoption_manifest(tmp_path)
    data.pop("source_url")
    data.pop("version")
    data["artifact_id"] = "pypi:example-skill==1.2.3"
    data["commit"] = "abcdef1234567890"
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_adoption_requires_upstream_url_or_artifact_id(tmp_path):
    data = _adoption_manifest(tmp_path)
    data.pop("source_url")
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert "artifact_id" in json.dumps(payload)


def test_adoption_accepts_explicit_blocked_reproduction(tmp_path):
    data = _adoption_manifest(
        tmp_path,
        reproduction={"blocked_reason": "Requires a CUDA GPU unavailable on the validation host."},
    )
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_adoption_accepts_license_evidence_url_without_fetching(tmp_path):
    data = _adoption_manifest(
        tmp_path,
        license_evidence="https://example.test/project/LICENSE",
    )
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_adoption_reproduction_rejects_command_plus_blocked_reason(tmp_path):
    data = _adoption_manifest(
        tmp_path,
        reproduction={
            "command": "python probe.py --offline",
            "blocked_reason": "ambiguous",
        },
    )
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert "reproduction" in json.dumps(payload)


def test_adoption_rejects_missing_local_evidence_artifact(tmp_path):
    data = _adoption_manifest(tmp_path, local_evidence_path="missing-evidence.md")
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert "local_evidence_path" in json.dumps(payload)


def test_adoption_rejects_missing_local_license_evidence_file(tmp_path):
    data = _adoption_manifest(tmp_path, license_evidence="missing-LICENSE")
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert "license_evidence" in json.dumps(payload)


def test_quarantine_hypothesis_is_not_blocked_by_adoption_checklist(tmp_path):
    data = _manifest(trust_class="quarantine")
    p = _write(tmp_path, data)
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["result"]["valid"] is True
