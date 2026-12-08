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
