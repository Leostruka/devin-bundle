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


def test_compatibility_doc_covers_3000_17_27():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    assert "## 3000.17.27 capabilities" in doc
    assert "42de450d5a72" in doc
    assert "78934ca8f2d1" in doc
    assert "byte-identical" in doc
    assert "plugin manifest" in doc.lower() or "Plugin manifest" in doc
    assert "verified 2026-12-21, CLI 3000.17.27" in doc


def test_compatibility_doc_records_hook_probe_shape():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    assert "tool_use_id" in doc
    assert "SessionTitle" in doc
    assert "last_assistant_message" in doc
    assert "PreCompact" in doc


def test_compatibility_doc_records_live_capture_events():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    # the 3000.17.27 section must record the live-captured event set; probe
    # artifacts stay local under .devin/scratch (untracked), so the portable
    # regression surface is the documented evidence, per the ladder pattern.
    section = doc.split("## 3000.17.27 capabilities", 1)[1]
    for event in ("SessionStart", "UserPromptSubmit", "PreToolUse", "PermissionRequest",
                  "PostToolUse", "Stop", "SessionEnd", "SessionTitle"):
        assert "`%s`" % event in section, f"{event} missing from 3000.17.27 capture evidence"
    assert "field sets byte-identical" in section
    assert "tool_response" in section


def test_compatibility_doc_records_packaged_docs_diff():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    section = doc.split("## 3000.17.27 capabilities", 1)[1]
    assert "237 byte-identical" in section
    assert "packaged-share-diff-17.20-vs-17.27.txt" in section
    assert "Hook, sandbox, subagent, permissions contract docs byte-identical" in section


def test_versioned_regression_ladder_is_additive():
    assert (ROOT / "tests/validation/test_cli_3000_17_20_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_17_16_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_16_16_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_16_11_compatibility.py").is_file()
