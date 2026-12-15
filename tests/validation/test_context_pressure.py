import os
import sys
import json
import subprocess
import importlib.util

# Load scripts/context-pressure.py using importlib (filename has hyphen)
repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location('context_pressure', os.path.join(repo_root, 'scripts', 'context-pressure.py'))
context_pressure = importlib.util.module_from_spec(spec)
spec.loader.exec_module(context_pressure)


def test_estimate_tokens_is_reasonable():
    text = "hello world"
    assert context_pressure.estimate_tokens(text) == len(text) // 4


def test_get_model_window_known_models():
    assert context_pressure.get_model_window('swe-2-high') == 262144
    assert context_pressure.get_model_window('swe-2-max') == 262144


def test_get_model_window_fallback():
    # Unknown model returns a sensible default
    assert context_pressure.get_model_window('unknown-model') > 0


def test_get_thresholds():
    warn, critical, clear = context_pressure.get_thresholds()
    assert warn == 60
    assert critical == 75
    assert clear == 80


def test_get_model_window_flash_models():
    assert context_pressure.get_model_window('swe-2-flash-medium') == 262144
    assert context_pressure.get_model_window('swe-2-flash-high') == 262144
    assert context_pressure.get_model_window('swe-2-flash-max') == 262144


def test_resolve_preferred_model_fast_role(monkeypatch):
    for var in ('BUNDLE_RECIPE_IMPLEMENT_MODEL', 'BUNDLE_FAST_MODEL',
                'BUNDLE_DEFAULT_MODEL', 'BUNDLE_MAX_MODEL',
                'BUNDLE_MEDIUM_MODEL', 'BUNDLE_DEFAULT_SUBAGENT_MODEL'):
        monkeypatch.delenv(var, raising=False)
    recipe = {'name': 'implement', 'preferred_model_role': 'fast', 'preferred_model': None}
    assert context_pressure.resolve_preferred_model(recipe) == 'swe-2-flash-medium'


def test_resolve_preferred_model_fast_env_override(monkeypatch):
    monkeypatch.setenv('BUNDLE_FAST_MODEL', 'swe-2-flash-medium')
    recipe = {'name': 'implement', 'preferred_model_role': 'fast', 'preferred_model': None}
    assert context_pressure.resolve_preferred_model(recipe) == 'swe-2-flash-medium'


def test_resolve_preferred_model_recipe_override_beats_role(monkeypatch):
    monkeypatch.setenv('BUNDLE_RECIPE_IMPLEMENT_MODEL', 'swe-2-max')
    monkeypatch.setenv('BUNDLE_FAST_MODEL', 'swe-2-flash-medium')
    recipe = {'name': 'implement', 'preferred_model_role': 'fast', 'preferred_model': None}
    assert context_pressure.resolve_preferred_model(recipe) == 'swe-2-max'

def run_pressure_hook(payload, appdata):
    env = dict(os.environ)
    env["APPDATA"] = str(appdata)
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, os.path.join(repo_root, "scripts", "context-pressure.py")],
        input=json.dumps(payload), capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, timeout=10)


def test_sessionless_posttooluse_does_not_mutate_shared_marker(tmp_path):
    home = tmp_path / "devin"
    home.mkdir()
    marker = home / "context-pressure.json"
    before = {"tool_output_tokens": 100, "calls": 4,
              "session_start": "2026-12-15T10:00:00",
              "session_id": "real-session"}
    marker.write_text(json.dumps(before), encoding="utf-8")
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "echo x"},
        "tool_response": {"success": True, "output": "x" * 400,
                          "error": None},
    }
    proc = run_pressure_hook(payload, tmp_path)
    assert proc.returncode == 0
    assert proc.stdout == ""
    assert json.loads(marker.read_text(encoding="utf-8")) == before


def test_sessionless_postcompaction_does_not_delete_shared_marker(tmp_path):
    home = tmp_path / "devin"
    home.mkdir()
    marker = home / "context-pressure.json"
    before = {"tool_output_tokens": 100, "calls": 4,
              "session_start": "2026-12-15T10:00:00",
              "session_id": "real-session"}
    marker.write_text(json.dumps(before), encoding="utf-8")
    proc = run_pressure_hook(
        {"hook_event_name": "PostCompaction", "summary": "synthetic"},
        tmp_path)
    assert proc.returncode == 0
    assert json.loads(marker.read_text(encoding="utf-8")) == before


def test_valid_postcompaction_still_resets_own_marker(tmp_path):
    home = tmp_path / "devin"
    home.mkdir()
    marker = home / "context-pressure.json"
    marker.write_text(json.dumps({
        "tool_output_tokens": 100, "calls": 4,
        "session_start": "2026-12-15T10:00:00",
        "session_id": "real-session"}), encoding="utf-8")
    proc = run_pressure_hook(
        {"hook_event_name": "PostCompaction", "summary": "synthetic",
         "session_id": "real-session"},
        tmp_path)
    assert proc.returncode == 0
    assert not marker.exists()


def test_valid_session_posttooluse_still_mutates_own_marker(tmp_path):
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "session_id": "valid-session",
        "tool_input": {"command": "echo x"},
        "tool_response": {"success": True, "output": "x" * 400,
                          "error": None},
    }
    proc = run_pressure_hook(payload, tmp_path)
    assert proc.returncode == 0
    marker = json.loads((tmp_path / "devin" / "context-pressure.json").read_text(
        encoding="utf-8"))
    assert marker["session_id"] == "valid-session"
    assert marker["calls"] == 1
    assert marker["tool_output_tokens"] == 100

