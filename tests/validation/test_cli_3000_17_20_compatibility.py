import json
import sys
import subprocess
from pathlib import Path


ROOT = Path(__file__).parents[2]


def run_memory_hook(payload):
    return subprocess.run(
        [sys.executable, "scripts/memory-stop.py"],
        input=json.dumps(payload),
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        cwd=ROOT,
        timeout=10,
    )


def test_config_uses_available_free_primary_model():
    import importlib.util
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig"))
    registry = json.loads((ROOT / "data" / "bundle-models.json").read_text(encoding="utf-8-sig"))
    models = {m["id"]: m for m in registry["models"]}
    primary = config["agent"]["model"]
    assert primary in models, f"{primary} not declared in bundle-models.json"
    assert models[primary]["cost_tier"] == "free", f"{primary} is not free-tier"
    spec = importlib.util.spec_from_file_location(
        "context_pressure", ROOT / "scripts" / "context-pressure.py")
    cp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cp)
    account_tier = registry.get("account_context", {}).get("tier", "")
    assert cp.is_currently_free(primary, account_tier=account_tier), (
        f"{primary} is not free for verified account tier {account_tier!r};"
        " re-pin or update policy deliberately")


def test_stop_accepts_last_assistant_message():
    result = run_memory_hook({
        "hook_event_name": "Stop",
        "stop_hook_active": False,
        "last_assistant_message": "completed",
    })
    assert result.returncode == 0


def test_session_end_consumes_reason():
    result = run_memory_hook({"hook_event_name": "SessionEnd", "reason": "logout"})
    assert result.returncode == 0
    assert "session ended: logout" in result.stderr


def test_session_end_hook_is_registered():
    hooks = json.loads((ROOT / "hooks.v1.json").read_text(encoding="utf-8-sig"))
    entries = hooks["SessionEnd"][0]["hooks"]
    assert any("memory-stop.py" in hook["command"] for hook in entries)
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig"))
    assert config["hooks"] == {}


def test_native_plugin_prototype_is_isolated_and_minimal():
    path = ROOT / "tests/fixtures/devin-plugin-prototype/.devin-plugin/plugin.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert manifest["name"] == "devin-bundle-prototype"
    assert manifest["skills"] == []
    assert "mcpServers" not in manifest


def test_readme_names_validated_cli_version():
    identity = json.loads((ROOT / "data" / "bundle-identity.json").read_text(encoding="utf-8-sig"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8-sig")
    assert identity["validated_cli_version"] in readme


def test_validator_accepts_discovered_project_profiles():
    for profile in ("domain", "issue-tracker", "triage-labels"):
        result = subprocess.run(
            [sys.executable, "scripts/validate-tool-args.py"],
            input=json.dumps({
                "hook_event_name": "PreToolUse",
                "tool_name": "run_subagent",
                "tool_input": {"profile": profile, "title": "test", "task": "test"},
            }),
            capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            cwd=ROOT,
            timeout=10,
        )
        assert result.returncode == 0, result.stdout


def test_validated_pin_never_regresses_below_3000_17_20():
    # The original equality assert (pin == 3000.17.20) was time-bombed: any
    # later alignment bump breaks it even though 3000.17.20 compatibility
    # remains validated. Converted 2026-12-21 to the invariant the ladder
    # actually needs - the validated pin never moves backward - preserving
    # regression value without blocking forward alignment. The versioned
    # per-release invariants above are unchanged.
    identity = json.loads((ROOT / "data" / "bundle-identity.json").read_text(encoding="utf-8-sig"))
    def key(v):
        return tuple(int(x) for x in v.split("."))
    assert key(identity["validated_cli_version"]) >= key("3000.17.20")


def test_compatibility_doc_covers_3000_17_20():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    assert "## 3000.17.20 capabilities" in doc
    assert "5f23852263c1" in doc
    assert "enterprise proxy" in doc
    assert "ignored" in doc
    assert "live stable changelog" in doc
    assert "packaged changelog" in doc
    assert "ten documented lifecycle events" in doc


def test_compatibility_doc_records_hook_probe_shape():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    assert "tool_use_id" in doc
    assert "SessionTitle" in doc
    assert "last_assistant_message" in doc
    assert "PreCompact did not fire" in doc


def test_versioned_regression_ladder_is_additive():
    assert (ROOT / "tests/validation/test_cli_3000_17_16_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_16_16_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_16_11_compatibility.py").is_file()
