"""Tests for scripts/probe-host-capabilities.py.

Host capability matrix for arbitration-gated benchmarks. The probe is
read-only, offline by default, honest about unknown GPU/network/policy
state, and emits Envelope v2 JSON.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "probe-host-capabilities.py"


def _load():
    spec = importlib.util.spec_from_file_location("probe_host_capabilities", CLI)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(argv):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT)


def test_stdout_envelope_shape():
    proc = _run(["--json"])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "probe-host-capabilities"
    result = payload["result"]
    assert result["schema_version"] == 1
    assert result["kind"] == "host-capability-matrix"


def test_report_sections_and_command_contract():
    proc = _run(["--json"])
    result = json.loads(proc.stdout)["result"]
    for key in ("host", "disk", "commands", "dependencies", "gpu",
                "network", "policy", "benchmark_implications"):
        assert key in result
    for row in result["commands"].values():
        assert row["status"] in {"available", "missing", "error"}
    assert result["network"]["status"] == "not_probed"
    assert result["policy"]["licenses"]["status"] == "requires_human_declaration"
    assert result["policy"]["telemetry"]["status"] == "requires_human_declaration"


def test_implication_logic_blocked_and_ready():
    mod = _load()
    commands = {
        "blender": {"status": "missing"},
        "ffmpeg": {"status": "available"},
        "ffprobe": {"status": "available"},
        "node": {"status": "available"},
        "npm": {"status": "available"},
        "cargo": {"status": "available"},
        "rustc": {"status": "available"},
    }
    deps = {"remotion_node_modules": {"status": "missing"}}
    matrix = mod.benchmark_implications(commands, deps)
    assert matrix["camera-blocking"]["status"] == "blocked"
    assert "blender" in matrix["camera-blocking"]["missing"]
    assert matrix["video-render"]["status"] == "blocked"
    assert "remotion_node_modules" in matrix["video-render"]["missing"]
    assert matrix["rust-extensions"]["status"] == "ready"


def test_implication_logic_ready():
    mod = _load()
    commands = {
        key: {"status": "available"}
        for key in ("blender", "ffmpeg", "ffprobe", "node", "npm",
                    "cargo", "rustc", "pyright")
    }
    deps = {"remotion_node_modules": {"status": "present"}}
    matrix = mod.benchmark_implications(commands, deps)
    assert matrix["camera-blocking"]["status"] == "ready"
    assert matrix["video-render"]["status"] == "ready"
    assert matrix["codegraph-lsp"]["status"] == "ready"


def test_out_refuses_overwrite(tmp_path):
    out = tmp_path / "host.json"
    out.write_text("existing", encoding="utf-8")
    proc = _run(["--out", str(out)])
    assert proc.returncode != 0
    assert out.read_text(encoding="utf-8") == "existing"


def test_out_writes_machine_readable_json(tmp_path):
    out = tmp_path / "host.json"
    proc = _run(["--out", str(out), "--json"])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["kind"] == "host-capability-matrix"
    assert written["commands"]
