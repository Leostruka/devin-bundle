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


def test_validated_pin_never_regresses_below_3000_18_2():
    identity = json.loads((ROOT / "data" / "bundle-identity.json").read_text(encoding="utf-8-sig"))

    def key(v):
        return tuple(int(x) for x in v.split("."))
    assert key(identity["validated_cli_version"]) >= key("3000.18.2")


def test_compatibility_doc_covers_3000_18_2():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    assert "## 3000.18.2 capabilities" in doc
    assert "b22fc24837bd" in doc
    assert "78fe0870b238" in doc
    assert "231 byte-identical" in doc
    assert "show_timestamps" in doc
    assert "Computer(*)" in doc
    assert "verified 2026-12-22, CLI 3000.18.2" in doc


def test_compatibility_doc_records_3000_18_2_hook_probe():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    section = doc.split("## 3000.18.2 capabilities", 1)[1]
    for event in ("SessionStart", "UserPromptSubmit", "PreToolUse", "PermissionRequest",
                  "PostToolUse", "Stop", "SessionEnd", "SessionTitle"):
        assert "`%s`" % event in section, f"{event} missing from 3000.18.2 capture evidence"
    assert "SessionTitle fired in print, normal, and smart probes" in section
    assert "tool_use_id" in section
    assert "tool_response" in section
    assert "title" in section


def test_compatibility_doc_records_3000_18_2_surface_probe():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    section = doc.split("## 3000.18.2 capabilities", 1)[1]
    assert "packaged-share-diff-17.27-vs-18.2.txt" in section
    assert "Hook, sandbox, subagent, permissions contract docs byte-identical" in section
    assert "devin ls --format json" in section
    assert "devin computer-use setup" in section
    assert "12 windows" in section
    assert "autonomous-no-sandbox" in section


def test_versioned_regression_ladder_is_additive():
    assert (ROOT / "tests/validation/test_cli_3000_17_27_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_17_20_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_17_16_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_16_16_compatibility.py").is_file()
    assert (ROOT / "tests/validation/test_cli_3000_16_11_compatibility.py").is_file()


def test_compatibility_doc_records_builtin_computer_overlap_audit():
    doc = (ROOT / ".devin" / "docs" / "DEVIN-CLI-COMPATIBILITY.md").read_text(encoding="utf-8")
    section = doc.split("## 3000.18.2 capabilities", 1)[1]
    assert "### Built-in/bundle overlap audit" in section
    for text in (
        "integrate: built-in `computer` first",
        "host desktop observe/screenshot/act",
        "terminal PTY/session links",
        "external browser CDP/BiDi",
        "recording/contact sheets",
        "output-evidence remains justified",
        "system-control remains a structured/consent boundary",
        "persistent memory remains a bundle differential",
        "native `/goal` overlaps `afk-loop`",
        "plugin distribution overlaps the bundle installer",
        "stdio MCP command entries are valid CLI configuration",
        "external MCP wrapper remains unproven, not redundant",
        "62 Python files",
        "47 of them top-level",
        "Phi Browser agent Spaces",
        "ui-oracle is a verification/evidence surface",
        "credential-free YouTube/RSS reach",
        "session-janitor classifies ownership before using native deletion",
        "context-budget measures fixed prompt cost",
        "api-bridge adapts the CLI rather than replacing it",
        "1,231 deduplicated exec tool calls",
        "tests shared the same CU audit log",
        "agent-desktop is a deprecation candidate",
        "zero direct exec invocations for the niche CU CLIs",
        "core input/capture primitives remain fallback infrastructure",
        "computer-use category verdict is complement",
    ):
        assert text in section
    import json as _json
    registry = _json.loads((ROOT / "data" / "tool-categories.json").read_text(encoding="utf-8"))
    cu_category = registry["categories"]["computer-use"]
    assert cu_category["verdict"] == "complement"
    assert cu_category["overlap_review"]["removal_authorized"] is False


def test_computer_use_skills_route_native_computer_first():
    cu = (ROOT / "skills" / "computer-use" / "SKILL.md").read_text(encoding="utf-8")
    assert "Use the built-in `computer` tool first" in cu
    assert "Use the extension only when a named differential is required" in cu
    assert "terminal PTY/session links" in cu
    assert "external browser CDP/BiDi" in cu
    rt = (ROOT / "skills" / "cu-realtime" / "SKILL.md").read_text(encoding="utf-8")
    rt_flat = " ".join(rt.split())
    assert "built-in `computer` cannot satisfy the latency or deterministic-wait requirement" in rt_flat
    sc = (ROOT / "skills" / "system-control" / "SKILL.md").read_text(encoding="utf-8")
    assert "Use the native `exec` tool for ordinary shell work" in sc
    usage = (ROOT / "extensions" / "computer-use" / "USAGE.md").read_text(encoding="utf-8")
    assert "Use the built-in `computer` tool first" in usage
    desc = next(line for line in cu.splitlines() if line.startswith("description:"))
    assert "built-in computer is unavailable or insufficient" in desc
    import json as _json
    manifest = _json.loads((ROOT / "manifest.json").read_text(encoding="utf-8-sig"))
    cu_entry = next(x for x in manifest["skills"] if x["name"] == "computer-use")
    assert "built-in computer is unavailable or insufficient" in cu_entry["purpose"]
