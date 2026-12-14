"""Tests for scripts/validate-eval-manifest.py (issue 02, R2+R7).

Validates reproducibility manifests for local/model evaluations: hashes,
seeds, backend, context allocation, decoding params, hardware, raw
outputs, license provenance. Exit non-zero on invalid, envelope v2.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "validate-eval-manifest.py"


def _run(argv):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT)


def _valid_manifest():
    return {
        "schema_version": 1,
        "eval_type": "generative",
        "model": {
            "name": "example-model",
            "checkpoint_sha256": "a" * 64,
            "base_model": "example-base",
            "quantization": "Q4_K_M",
            "license": "apache-2.0",
            "commercial_use_allowed": True,
            "weights_url": "https://example.org/weights",
            "weights_sha256": "b" * 64,
        },
        "backend": {"name": "llama.cpp", "version": "b1234"},
        "packages": {"llama-cpp-python": "0.2.90"},
        "hardware": {
            "gpu": "RTX 4090", "vram_gb": 24, "ram_gb": 64,
            "estimated_memory_gb": 8.5,
        },
        "context": {"num_ctx": 8192},
        "decoding": {"temperature": 0.0, "seed": 42,
                     "worst_case": "temp 1.0 top_p 1.0"},
        "dataset": {"sha256": "c" * 64, "path": "cases.json"},
        "run": {
            "raw_output_path": "out/raw.jsonl",
            "evaluator_sha256": "d" * 64,
            "wall_time_s": 120.5,
            "memory_peak_gb": 9.1,
        },
    }


@pytest.fixture
def valid_file(tmp_path):
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps(_valid_manifest()), encoding="utf-8")
    return str(p)


def test_valid_manifest_passes(valid_file):
    proc = _run([valid_file, "--json"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "validate-eval-manifest"


def test_missing_file_fails(tmp_path):
    proc = _run([str(tmp_path / "nope.json"), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False


def test_invalid_json_fails(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not json", encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    assert json.loads(proc.stdout)["ok"] is False


@pytest.mark.parametrize("section,field", [
    ("model", "checkpoint_sha256"),
    ("model", "license"),
    ("backend", "version"),
    ("hardware", "vram_gb"),
    ("context", "num_ctx"),
    ("decoding", "seed"),
    ("dataset", "sha256"),
    ("run", "raw_output_path"),
    ("run", "evaluator_sha256"),
])
def test_missing_required_field_fails(tmp_path, section, field):
    data = _valid_manifest()
    del data[section][field]
    p = tmp_path / "m.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0, f"{section}.{field} should be required"
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    errs = json.dumps(payload).lower()
    assert field in errs or "missing" in errs


def test_missing_top_section_fails(tmp_path):
    data = _valid_manifest()
    del data["model"]
    p = tmp_path / "m.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0


def test_bad_sha256_format_fails(tmp_path):
    data = _valid_manifest()
    data["model"]["checkpoint_sha256"] = "notahexhash"
    p = tmp_path / "m.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False


def test_wrong_type_fails(tmp_path):
    data = _valid_manifest()
    data["context"]["num_ctx"] = "8192"
    p = tmp_path / "m.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0


def test_commercial_use_flag_false_warns(valid_file):
    """commercial_use_allowed false is a warning, not an error (R7)."""
    data = _valid_manifest()
    data["model"]["commercial_use_allowed"] = False
    p = Path(valid_file).parent / "warn.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    warnings = payload.get("result", {}).get("warnings", [])
    assert any("commercial" in str(w).lower() for w in warnings)


def test_errors_listed_in_result(tmp_path):
    data = _valid_manifest()
    del data["model"]["checkpoint_sha256"]
    del data["decoding"]["seed"]
    p = tmp_path / "m.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    proc = _run([str(p), "--json"])
    payload = json.loads(proc.stdout)
    errors = payload.get("result", {}).get("errors", [])
    assert len(errors) >= 2


def test_text_output_nonzero(tmp_path):
    data = _valid_manifest()
    del data["model"]
    p = tmp_path / "m.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    proc = _run([str(p)])
    assert proc.returncode != 0


# --- eval_type amendment (dogfood-driven, R2 schema iteration) ---
# Schema v1 assumed LLM-generation evals. Dogfooding against the real
# frozen laya encoder-classifier artifacts surfaced the mismatch:
# decoding.seed/worst_case and context.num_ctx are generation concepts
# that do not exist for deterministic discriminative inference, and the
# approved-local-weights policy means no canonical weights URL exists.

def _discriminative_manifest():
    m = _valid_manifest()
    m["eval_type"] = "discriminative"
    del m["decoding"]
    del m["context"]
    m["model"]["weights_url"] = "local-only"
    m["model"]["quantization"] = "none"
    return m


def test_generative_manifest_requires_eval_type(tmp_path):
    m = _valid_manifest()
    del m["eval_type"]
    p = tmp_path / "m.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    assert "eval_type" in proc.stdout


def test_generative_still_requires_decoding_and_context(tmp_path):
    m = _valid_manifest()
    m["eval_type"] = "generative"
    del m["decoding"]
    del m["context"]
    p = tmp_path / "m.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    out = proc.stdout
    assert "decoding" in out and "context" in out


def test_discriminative_valid_without_decoding_context(tmp_path):
    m = _discriminative_manifest()
    p = tmp_path / "m.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout


def test_discriminative_missing_decoding_not_an_error(tmp_path):
    m = _discriminative_manifest()
    # drop even more generation-only remnants: no temperature anywhere
    assert "decoding" not in m
    p = tmp_path / "m.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    proc = _run([str(p)])
    assert proc.returncode == 0


def test_unknown_eval_type_rejected(tmp_path):
    m = _valid_manifest()
    m["eval_type"] = "mystery"
    p = tmp_path / "m.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0
    assert "eval_type" in proc.stdout


def test_local_only_weights_url_accepted(tmp_path):
    m = _valid_manifest()
    m["eval_type"] = "generative"
    m["model"]["weights_url"] = "local-only"
    p = tmp_path / "m.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout


def test_null_memory_peak_valid_with_warning(tmp_path):
    """Probe-found inconsistency: capture_eval degrades memory_peak_gb
    to None when psutil is absent (honest degradation over fabrication),
    but the validator rejected null - the pipeline produced output its
    own validator refused. Null memory is valid-with-warning; wall_time
    stays strict because it is always measurable."""
    m = _discriminative_manifest()
    m["run"]["memory_peak_gb"] = None
    p = tmp_path / "m.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode == 0, proc.stdout
    out = json.loads(proc.stdout)
    warnings = out.get("result", {}).get("warnings") or []
    assert any("memory" in w for w in warnings)


def test_null_wall_time_still_invalid(tmp_path):
    m = _discriminative_manifest()
    m["run"]["wall_time_s"] = None
    p = tmp_path / "m.json"
    p.write_text(json.dumps(m), encoding="utf-8")
    proc = _run([str(p), "--json"])
    assert proc.returncode != 0

# -- adversarial claim schema (issue #748, T02) ------------------------------
# Sophontic replication and HF harness-adapter postmortems: reproducible
# benchmarks can still be gamed by shortcuts, and harness artifacts
# (compaction loops, token caps, verifier timeouts) masquerade as model
# behavior. The adversarial section makes every claim carry baseline,
# split, controls, repetitions, infra classification and a typed verdict.
# Key invariant: infra_failure never counts as behavioral evidence -
# neither for validation nor for rejection.


def _adversarial(**overrides):
    adv = {
        "baseline_ref": ".devin/evals/baseline-20261214.json",
        "split_strategy": "family_grouped",
        "controls": ["base-effort-high", "base-effort-low"],
        "repetitions": 3,
        "infra_classification": "clean",
        "verdict": "validated",
    }
    adv.update(overrides)
    return adv


def _manifest_with_adv(tmp_path, adv):
    data = _valid_manifest()
    if adv is not None:
        data["adversarial"] = adv
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return str(p)


def test_legacy_manifest_without_adversarial_passes(valid_file):
    """Backward compatibility: schema v1 manifests predate the protocol."""
    proc = _run([valid_file, "--json"])
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True


def test_valid_adversarial_validated_passes(tmp_path):
    proc = _run([_manifest_with_adv(tmp_path, _adversarial()), "--json"])
    assert proc.returncode == 0, proc.stdout
    assert json.loads(proc.stdout)["ok"] is True


def test_infra_artifact_with_validated_verdict_fails(tmp_path):
    """Core invariant: harness artifact must not masquerade as validated."""
    adv = _adversarial(infra_classification="harness_artifact",
                       verdict="validated")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert any("infra" in e for e in payload["result"]["errors"])


def test_infra_artifact_with_rejected_verdict_fails(tmp_path):
    """Symmetric: harness artifact must not masquerade as behavioral
    rejection either - the outcome says nothing about behavior."""
    adv = _adversarial(infra_classification="harness_artifact",
                       verdict="rejected")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode != 0


def test_infra_artifact_with_infra_failure_verdict_passes(tmp_path):
    adv = _adversarial(infra_classification="harness_artifact",
                       verdict="infra_failure")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode == 0, proc.stdout


def test_infra_artifact_with_shortcut_verdict_fails(tmp_path):
    adv = _adversarial(infra_classification="harness_artifact",
                       verdict="shortcut_detected")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode != 0


def test_validated_requires_repetitions_ge2(tmp_path):
    adv = _adversarial(repetitions=1)
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("repetitions" in e for e in payload["result"]["errors"])


def test_validated_requires_nonempty_controls(tmp_path):
    adv = _adversarial(controls=[])
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode != 0


def test_validated_requires_baseline_ref(tmp_path):
    adv = _adversarial(baseline_ref="")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode != 0


def test_invalid_verdict_rejected(tmp_path):
    adv = _adversarial(verdict="probably-fine")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert any("verdict" in e for e in payload["result"]["errors"])


def test_random_split_warns_not_errors(tmp_path):
    adv = _adversarial(split_strategy="random")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    payload = json.loads(proc.stdout)
    assert proc.returncode == 0
    assert any("family" in w or "split" in w
               for w in payload["result"]["warnings"])


def test_shortcut_detected_verdict_passes(tmp_path):
    """Honest shortcut discovery is a valid outcome, not a failure."""
    adv = _adversarial(verdict="shortcut_detected")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode == 0, proc.stdout


def test_adversarial_non_object_fails(tmp_path):
    proc = _run([_manifest_with_adv(tmp_path, "yes"), "--json"])
    assert proc.returncode != 0


def test_inconclusive_verdict_passes(tmp_path):
    adv = _adversarial(verdict="inconclusive")
    proc = _run([_manifest_with_adv(tmp_path, adv), "--json"])
    assert proc.returncode == 0, proc.stdout

