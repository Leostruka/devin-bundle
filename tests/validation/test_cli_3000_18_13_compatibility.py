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


def test_validated_pin_never_regresses_below_3000_18_13():
    identity = json.loads((ROOT / "data" / "bundle-identity.json").read_text(encoding="utf-8-sig"))

    def key(v):
        return tuple(int(x) for x in v.split("."))
    assert key(identity["validated_cli_version"]) >= key("3000.18.13")


def test_compatibility_doc_covers_3000_18_13():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    assert "## 3000.18.13 capabilities" in doc
    assert "ff4183aacc5a" in doc
    assert "270 files per tree" in doc
    assert "13 differ" in doc or "13 differing" in doc
    assert "tool_provenance" in doc
    assert "verified 2026-12-25, CLI 3000.18.13" in doc


def test_compatibility_doc_records_3000_18_13_hook_probe():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    section = doc.split("## 3000.18.13 capabilities", 1)[1]
    for event in ("SessionStart", "UserPromptSubmit", "PreToolUse",
                  "PostToolUse", "Stop", "SessionEnd", "SessionTitle"):
        assert "`%s`" % event in section, f"{event} missing from 3000.18.13 capture evidence"
    assert "tool_provenance" in section
    assert "additive-only" in section
    assert "PermissionRequest" in section
    assert "tool_use_id" in section


def test_compatibility_doc_records_3000_18_13_surface_probe():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    section = doc.split("## 3000.18.13 capabilities", 1)[1]
    assert "byte-identical" in section
    assert "autonomous-no-sandbox" in section
    assert "31 of 36" in section
    assert "swe-2-1-max" in section
    assert "show_timestamps" in section


def test_versioned_regression_ladder_is_additive():
    assert (ROOT / "tests/validation/test_cli_3000_18_2_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_17_27_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_17_20_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_17_16_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_16_16_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_16_11_compatibility.py").is_file()
