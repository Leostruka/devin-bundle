"""Tests for scripts/probe-model-pricing.py.

Free-only model policy (user decision 2026-12-09): operational pins must
stay Free in the live `devin models list` output. The probe parses that
output, compares operational pins, records drift, and maintains the state
file the audit reads offline.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "probe-model-pricing.py"


def _load():
    spec = importlib.util.spec_from_file_location("probe_model_pricing", CLI)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(argv):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT)


SAMPLE_LIST = """Available models (57 families)

SWE-2.1 (swe-2.1)
  swe-2-1-medium                             SWE-2.1 Medium  [262K context, Free]
  swe-2-1-max                                SWE-2.1 Max  [262K context, Free]
  swe-2-1-low-lightning                      SWE-2.1 Ultrafast Low  [262K context, $5 / 1M Input · $0.5 / 1M Cached input · $25 / 1M Output]

SWE-2 Flash (swe-2-flash)
  swe-2-flash-medium                         SWE-2 Flash Medium  [262K context, Free]

Claude Fable 5.2 (claude-fable-5.2)
  claude-fable-5-2-medium                    Claude Fable 5.2 Medium  [1M context, $8 / 1M Input · $0.2 / 1M Cached input · $40 / 1M Output]
"""


def test_parse_models_list_classifies_free_and_paid():
    mod = _load()
    rows = mod.parse_models_list(SAMPLE_LIST)
    assert rows["swe-2-1-medium"]["free"] is True
    assert rows["swe-2-1-max"]["free"] is True
    assert rows["swe-2-flash-medium"]["free"] is True
    assert rows["swe-2-1-low-lightning"]["free"] is False
    assert rows["claude-fable-5-2-medium"]["free"] is False
    assert "Available models" not in rows
    assert "SWE-2.1" not in rows  # family header is not a model row


def test_compare_pins_flags_paid_and_missing_as_drift():
    mod = _load()
    rows = mod.parse_models_list(SAMPLE_LIST)
    result = mod.compare_pins(["swe-2-1-max", "swe-2-1-low-lightning", "nonexistent"], rows)
    assert result["pins"]["swe-2-1-max"]["drift"] is False
    assert result["pins"]["swe-2-1-max"]["live_status"] == "free"
    assert result["pins"]["swe-2-1-low-lightning"]["drift"] is True
    assert result["pins"]["swe-2-1-low-lightning"]["live_status"] == "paid"
    assert result["pins"]["nonexistent"]["drift"] is True
    assert result["pins"]["nonexistent"]["live_status"] == "missing"
    assert result["all_free"] is False
    assert sorted(result["drift"]) == ["nonexistent", "swe-2-1-low-lightning"]


def test_compare_pins_all_free_when_no_drift():
    mod = _load()
    rows = mod.parse_models_list(SAMPLE_LIST)
    result = mod.compare_pins(["swe-2-1-max", "swe-2-flash-medium"], rows)
    assert result["all_free"] is True
    assert result["drift"] == []


def test_operational_pins_cover_registry_roles_and_config(tmp_path):
    mod = _load()
    registry = {
        "default_parent_model": "swe-2-1-max",
        "default_subagent_model": "swe-2-1-max",
        "fast_role_model": "swe-2-flash-medium",
        "medium_role_model": "swe-2-1-medium",
        "max_role_model": "swe-2-1-max",
        "models": [{"id": "x"}],
    }
    config = {"agent": {"model": "swe-2-1-max", "subagent_model": ""}}
    pins = mod.operational_pins(registry, config)
    assert "swe-2-1-max" in pins
    assert "swe-2-flash-medium" in pins
    assert "swe-2-1-medium" in pins
    assert "" not in pins


def test_cli_json_envelope_and_state_file(tmp_path):
    proc = _run(["--json", "--no-write"])
    assert proc.returncode in (0, 1, 3), proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["api_version"] == 2
    assert payload["ok"] is True
    result = payload["result"]
    assert result["policy"] == "free_only"
    assert result["source_command"] == "devin models list"
    assert result["cli_status"] in ("ok", "error", "unavailable")
    if result["cli_status"] == "ok":
        assert result["verification"] == "complete"
        assert isinstance(result["pins"], dict) and result["pins"]
        assert isinstance(result["drift"], list)
    else:
        assert result["verification"] == "incomplete"


def test_cli_out_refuses_overwrite(tmp_path):
    target = tmp_path / "probe.json"
    target.write_text("{}", encoding="utf-8")
    proc = _run(["--json", "--no-write", "--out", str(target)])
    assert proc.returncode == 2
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert "overwrite" in payload["error"]


def test_state_file_written_on_successful_probe(tmp_path, monkeypatch):
    mod = _load()
    report = mod.build_report(
        {"status": "ok", "detail": "", "stdout": SAMPLE_LIST, "returncode": 0},
        {"default_parent_model": "swe-2-1-max", "models": []},
        {"agent": {}},
    )
    assert report["verification"] == "complete"
    state = tmp_path / "state.json"
    mod.write_state(report, str(state))
    loaded = json.loads(state.read_text(encoding="utf-8"))
    assert loaded["cli_status"] == "ok"
    assert "swe-2-1-max" in loaded["pins"]


def test_incomplete_probe_does_not_crash_and_reports_no_pins():
    mod = _load()
    report = mod.build_report(
        {"status": "unavailable", "detail": "devin CLI not on PATH",
         "stdout": "", "returncode": None},
        {"default_parent_model": "swe-2-1-max", "models": []},
        {"agent": {}},
    )
    assert report["verification"] == "incomplete"
    assert report["pins"] == {}
    assert report["all_free"] is None
