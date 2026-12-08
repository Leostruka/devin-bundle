"""media_preflight validator tests (synthesis R7, heavy-media generation).

The last unticketed synthesis recommendation: cheap preview, resource
preflight, license provenance, and render approval before heavy media
generation. The validator consumes a generation-request manifest and
returns pass/warn/block with provenance in the envelope. Offline,
deterministic, stdlib only.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "extensions" / "media-tools" / "media_preflight.py"


def _run(argv):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT)


def _valid():
    return {
        "schema_version": 1,
        "tool": "trellis-text-to-3d",
        "output_path": "out/render-001.mp4",
        "license": {"weights_license": "apache-2.0",
                    "commercial_use_allowed": True},
        "resources": {"weights_size_gb": 2.0, "estimated_vram_gb": 8.0,
                      "estimated_ram_gb": 16.0, "estimated_render_min": 5},
        "privacy": {"real_people_events": False,
                    "data_boundary": "local-only"},
        "preview": {"cheap_preview_available": True},
    }


def _write(tmp_path, manifest):
    p = tmp_path / "preflight.json"
    p.write_text(json.dumps(manifest), encoding="utf-8")
    return p


def _result(proc):
    out = json.loads(proc.stdout)
    return out.get("result", {}), out


def test_valid_manifest_passes(tmp_path):
    p = _write(tmp_path, _valid())
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    assert proc.returncode == 0, proc.stdout
    res, out = _result(proc)
    assert res.get("verdict") == "pass"
    assert out.get("api_version") == 2


def test_existing_output_path_refused(tmp_path):
    m = _valid()
    victim = tmp_path / "exists.mp4"
    victim.write_bytes(b"x")
    m["output_path"] = str(victim)
    p = _write(tmp_path, m)
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    res, _ = _result(proc)
    assert res.get("verdict") == "block"
    assert any("overwrite" in str(e).lower() or "exists" in str(e).lower()
               for e in res.get("blocks", []))


def test_insufficient_disk_blocked(tmp_path):
    # 2GB weights * 3x headroom rule = 6GB needed; only 5 free
    p = _write(tmp_path, _valid())
    proc = _run([str(p), "--json", "--host-free-disk-gb", "5",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    res, _ = _result(proc)
    assert res.get("verdict") == "block"
    assert any("disk" in str(e).lower() for e in res.get("blocks", []))


def test_vram_shortfall_blocked(tmp_path):
    p = _write(tmp_path, _valid())
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "4", "--host-ram-gb", "64"])
    res, _ = _result(proc)
    assert res.get("verdict") == "block"


def test_noncommercial_license_warns(tmp_path):
    m = _valid()
    m["license"]["commercial_use_allowed"] = False
    p = _write(tmp_path, m)
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    res, _ = _result(proc)
    assert res.get("verdict") in ("pass", "warn")
    assert any("commercial" in str(w).lower() or "license" in str(w).lower()
               for w in res.get("warnings", []))


def test_commercial_use_with_nc_license_blocked(tmp_path):
    m = _valid()
    m["license"]["commercial_use_allowed"] = False
    m["commercial_use"] = True
    p = _write(tmp_path, m)
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    res, _ = _result(proc)
    assert res.get("verdict") == "block"


def test_real_people_requires_boundary_and_warns(tmp_path):
    m = _valid()
    m["privacy"]["real_people_events"] = True
    p = _write(tmp_path, m)
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    res, _ = _result(proc)
    assert any("unverified" in str(w).lower() or "people" in str(w).lower()
               for w in res.get("warnings", []))


def test_missing_license_provenance_blocked(tmp_path):
    m = _valid()
    del m["license"]
    p = _write(tmp_path, m)
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    assert proc.returncode != 0 or \
        _result(proc)[0].get("verdict") == "block"


def test_expensive_render_without_preview_warns(tmp_path):
    m = _valid()
    m["preview"]["cheap_preview_available"] = False
    m["resources"]["weights_size_gb"] = 12.0
    p = _write(tmp_path, m)
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    res, _ = _result(proc)
    assert any("preview" in str(w).lower() for w in res.get("warnings", []))


def test_missing_file_fails_loud(tmp_path):
    proc = _run([str(tmp_path / "nope.json"), "--json"])
    assert proc.returncode != 0
    out = json.loads(proc.stdout)
    assert out["ok"] is False


def test_provenance_in_result(tmp_path):
    """Refinement: provenance in the result metadata - generated unseen
    content is an unverified visual assertion by default."""
    p = _write(tmp_path, _valid())
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    res, _ = _result(proc)
    prov = res.get("provenance", {})
    assert prov.get("content_verification") == "unverified-visual-assertion"


def test_malformed_numeric_fields_never_crash(tmp_path):
    """Probe-found defect: float() coercion on malformed resource values
    crashed with a traceback instead of a validation verdict. A validator
    must never crash on the input it exists to validate."""
    m = _valid()
    m["resources"]["weights_size_gb"] = "abc-not-a-number"
    m["resources"]["estimated_vram_gb"] = "lots"
    p = _write(tmp_path, m)
    proc = _run([str(p), "--json", "--host-free-disk-gb", "100",
                 "--host-vram-gb", "24", "--host-ram-gb", "64"])
    assert "Traceback" not in proc.stderr
    out = json.loads(proc.stdout)
    res = out.get("result", {})
    assert res.get("verdict") == "block"
    assert any("numeric" in str(e).lower() or "invalid" in str(e).lower()
               for e in res.get("blocks", []))
