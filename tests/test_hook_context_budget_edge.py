"""context-budget.py - SessionStart hook / CLI reporter. Edge tests:
JSON mode, missing file, human output to stderr only, simulate flag."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "context-budget.py")


def _run(args, stdin_payload=None, cwd=None, env=None):
    return subprocess.run(
        [sys.executable, SCRIPT, *args],
        input=json.dumps(stdin_payload) if stdin_payload else "",
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=cwd or ROOT, env=env, timeout=20)


def _isolated_env(tmp_path):
    env = dict(os.environ)
    env.update({
        "DEVIN_PROJECT_DIR": str(tmp_path),
        "APPDATA": str(tmp_path / "appdata"),
        "XDG_CONFIG_HOME": str(tmp_path / "xdg"),
        "HOME": str(tmp_path / "home"),
    })
    return env


def _write_project_mcp(tmp_path, servers):
    devin = tmp_path / ".devin"
    devin.mkdir(parents=True, exist_ok=True)
    (devin / "mcp_config.json").write_text(
        json.dumps({"mcpServers": servers}), encoding="utf-8")


def test_json_report_on_real_agents_md():
    p = _run(["--json",
              os.path.join(ROOT, "AGENTS.md")])
    assert p.returncode == 0
    out = json.loads(p.stdout)
    assert out["estimated_tokens"] > 0
    assert out["chars"] > 0 and out["lines"] > 0


def test_human_output_emits_additional_context(tmp_path):
    """C80: under the session-start runner child stderr is dropped, so the
    report must emit hookSpecificOutput.additionalContext on stdout. Still
    kept to a single emission per SessionStart (Rule 18)."""
    import json as _json
    f = tmp_path / "AGENTS.md"
    f.write_text("# rules\n" + "x" * 400, encoding="utf-8")
    p = _run([str(f)])
    assert p.returncode == 0
    assert "tokens" in p.stderr
    obj = _json.loads(p.stdout.strip())
    assert "tokens" in obj["hookSpecificOutput"]["additionalContext"]


def test_missing_file_reports_error(tmp_path):
    p = _run([str(tmp_path / "nope.md")])
    assert p.returncode == 1
    assert "cannot read" in p.stderr


def test_no_agents_md_found_fails_open(tmp_path, monkeypatch):
    env = dict(os.environ, DEVIN_PROJECT_DIR=str(tmp_path),
               APPDATA=str(tmp_path / "appdata"))
    p = subprocess.run([sys.executable, SCRIPT],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(tmp_path), env=env, timeout=20)
    assert p.returncode == 0
    assert "no AGENTS.md" in p.stderr


def test_hook_stdin_payload_drained():
    p = _run(["--json", os.path.join(ROOT, "AGENTS.md")],
             stdin_payload={"hook_event_name": "SessionStart"})
    assert p.returncode == 0
    json.loads(p.stdout)


def test_simulate_smart_zone_nudge():
    p = _run(["--simulate", "200000"])
    assert p.returncode == 0
    assert "SMART ZONE NUDGE" in p.stderr


def test_simulate_json():
    p = _run(["--json", "--simulate", "4000"])
    out = json.loads(p.stdout)
    assert out["estimated_tokens"] == 4000


def test_full_json_section_contract_isolated(tmp_path):
    """--full is a stable CLI contract: fixed sections always report status."""
    (tmp_path / "AGENTS.md").write_text("# rules\n" + "x" * 400,
                                        encoding="utf-8")
    _write_project_mcp(tmp_path, {})
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    assert out["api_version"] == 2
    assert out["mode"] == "full"
    assert out["rules"]["status"] == "measured"
    assert out["project_rules"]["status"] == "measured"
    assert out["mcp"]["status"] == "measured"
    assert out["mcp"]["static_config"]["status"] == "measured"
    assert out["mcp"]["tool_definitions"]["status"] == "measured"
    assert out["plugins"]["status"] == "unmeasured"
    assert isinstance(out["total_estimated_tokens"], int)
    assert out["total"]["measured_only"] is True
    assert "plugins" in out["total"]["unmeasured_sections"]


def test_full_honors_agents_standard_false(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# project rules\n", encoding="utf-8")
    devin = tmp_path / ".devin"
    devin.mkdir()
    (devin / "config.json").write_text(json.dumps({
        "read_config_from": {"agents_standard": False},
    }), encoding="utf-8")
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    rules = json.loads(p.stdout)["rules"]
    assert rules["agents_standard_enabled"] is False
    assert rules["estimated_tokens"] == 0
    assert rules["files"] == []


def test_full_without_agents_md_still_fails_open(tmp_path):
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    out = json.loads(p.stdout)
    assert out["rules"]["status"] == "measured"
    assert out["rules"]["estimated_tokens"] == 0


def test_full_measures_project_root_mcp_config(tmp_path):
    (tmp_path / "mcp_config.json").write_text(json.dumps({
        "mcpServers": {"root_srv": {"command": "root-srv"}},
    }), encoding="utf-8")
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    static = json.loads(p.stdout)["mcp"]["static_config"]
    root_cfgs = [c for c in static["config_files"]
                 if c["file"].endswith("mcp_config.json")
                 and c["scope"] == "project"]
    assert any(c["servers"] == ["root_srv"] for c in root_cfgs)


def test_full_measures_embedded_devin_config_mcpservers(tmp_path):
    devin = tmp_path / ".devin"
    devin.mkdir()
    (devin / "config.json").write_text(json.dumps({
        "read_config_from": {"agents_standard": True},
        "mcpServers": {"embedded_srv": {"command": "embedded"}},
    }), encoding="utf-8")
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    static = json.loads(p.stdout)["mcp"]["static_config"]
    embedded = [c for c in static["config_files"]
                if c["config_part"] == "mcpServers"]
    assert embedded and embedded[0]["servers"] == ["embedded_srv"]
    assert embedded[0]["chars"] < embedded[0]["source_chars"]


def test_full_mcp_missing_config_is_unmeasured_not_zero(tmp_path):
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    mcp = json.loads(p.stdout)["mcp"]
    assert mcp["status"] == "unmeasured"
    assert mcp["estimated_tokens"] is None
    assert mcp["static_config"]["status"] == "unmeasured"
    assert mcp["static_config"]["estimated_tokens"] is None
    assert mcp["tool_definitions"]["status"] == "unmeasured"


def test_full_mcp_missing_tool_dump_is_unmeasured_not_zero(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# rules\n", encoding="utf-8")
    _write_project_mcp(tmp_path, {
        "alpha": {"command": "uvx", "args": ["alpha-server"]},
    })
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    out = json.loads(p.stdout)
    tools = out["mcp"]["tool_definitions"]
    assert tools["status"] == "unmeasured"
    assert tools["estimated_tokens"] is None
    assert tools["unmeasured_servers"] == ["alpha"]
    assert "no local tool dump" in tools["servers"][0]["reason"]
    assert out["mcp"]["status"] == "partial"
    assert "mcp" in out["total"]["unmeasured_sections"]


def test_full_mcp_tool_dump_auto_discovery_measured(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# rules\n", encoding="utf-8")
    _write_project_mcp(tmp_path, {
        "alpha": {"command": "uvx", "args": ["alpha-server"]},
    })
    dump = [{
        "name": "alpha_search",
        "description": "search alpha records",
        "input_schema": {"type": "object", "properties": {}},
    }]
    (tmp_path / "tools_alpha.json").write_text(json.dumps(dump),
                                               encoding="utf-8")
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    out = json.loads(p.stdout)
    tools = out["mcp"]["tool_definitions"]
    assert tools["status"] == "measured"
    assert tools["measured_servers"] == 1
    assert tools["servers"][0]["tool_count"] == 1
    assert tools["estimated_tokens"] > 0
    assert out["mcp"]["status"] == "measured"


def test_full_mcp_malformed_server_entry_is_unmeasured(tmp_path):
    _write_project_mcp(tmp_path, {"alpha": "not-a-config-object"})
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    tools = json.loads(p.stdout)["mcp"]["tool_definitions"]
    assert tools["status"] == "unmeasured"
    assert tools["unmeasured_servers"] == ["alpha"]
    assert tools["disabled_servers"] == []


def test_full_mcp_empty_tool_dump_is_measured_zero(tmp_path):
    _write_project_mcp(tmp_path, {"alpha": {"command": "alpha"}})
    (tmp_path / "tools_alpha.json").write_text('{"tools": []}', encoding="utf-8")
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    tools = json.loads(p.stdout)["mcp"]["tool_definitions"]
    assert tools["status"] == "measured"
    assert tools["estimated_tokens"] == 0
    assert tools["servers"][0]["tool_count"] == 0


def test_full_mcp_tool_dump_explicit_mapping(tmp_path):
    _write_project_mcp(tmp_path, {
        "beta": {"url": "https://example.invalid/mcp", "transport": "http"},
    })
    dumps_dir = tmp_path / "dumps"
    dumps_dir.mkdir()
    (dumps_dir / "live.json").write_text(json.dumps({"tools": [{
        "name": "beta_get", "description": "get", "input_schema": {},
    }]}), encoding="utf-8")
    env = _isolated_env(tmp_path)
    p = _run(["--full", "--json", "--mcp-tools",
              f"beta={dumps_dir / 'live.json'}"], cwd=str(tmp_path), env=env)
    assert p.returncode == 0
    tools = json.loads(p.stdout)["mcp"]["tool_definitions"]
    assert tools["status"] == "measured"
    assert tools["servers"][0]["dump"].endswith("live.json")


def test_full_project_rule_triggers_and_plugin_surface(tmp_path):
    devin = tmp_path / ".devin"
    (devin / "rules").mkdir(parents=True)
    (devin / "global_rules.md").write_text("always project rule",
                                           encoding="utf-8")
    (devin / "rules" / "scoped.md").write_text(
        "---\ntrigger: glob\n---\nconditional", encoding="utf-8")
    (devin / "rules" / "manual.md").write_text(
        "---\ntrigger: manual\n---\nmanual", encoding="utf-8")

    plugin = tmp_path / "plugin-one"
    (plugin / ".devin-plugin").mkdir(parents=True)
    (plugin / ".devin-plugin" / "plugin.json").write_text(
        json.dumps({"name": "plugin-one", "skills": ["one"]}), encoding="utf-8")
    (plugin / ".devin").mkdir()
    (plugin / ".devin" / "global_rules.md").write_text("plugin rules",
                                                       encoding="utf-8")
    skill = plugin / "skills" / "one"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: one\ndescription: plugin skill\n---\nbody",
        encoding="utf-8")
    (plugin / "mcp_config.json").write_text(json.dumps({"mcpServers": {}}),
                                            encoding="utf-8")

    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    out = json.loads(p.stdout)
    assert out["project_rules"]["measured_estimated_tokens"] > 0
    assert len(out["project_rules"]["conditional_files"]) == 1
    assert len(out["project_rules"]["excluded_files"]) == 1
    assert out["plugins"]["status"] == "partial"
    assert out["plugins"]["measured_estimated_tokens"] > 0
    plugin_cfgs = [c for c in out["mcp"]["static_config"]["config_files"]
                   if c["scope"] == "plugin"]
    assert plugin_cfgs, "plugin MCP config was not measured"


def test_full_is_read_only_for_project_files(tmp_path):
    devin = tmp_path / ".devin"
    devin.mkdir()
    rule = devin / "global_rules.md"
    rule.write_text("stable rule", encoding="utf-8")
    before = {str(p.relative_to(tmp_path)): p.read_bytes()
              for p in tmp_path.rglob("*") if p.is_file()}
    p = _run(["--full", "--json"], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    after = {str(p.relative_to(tmp_path)): p.read_bytes()
             for p in tmp_path.rglob("*") if p.is_file()}
    assert after == before


def test_full_human_output_is_compact(tmp_path):
    (tmp_path / "AGENTS.md").write_text("# rules\n", encoding="utf-8")
    p = _run(["--full"], cwd=str(tmp_path), env=_isolated_env(tmp_path))
    assert p.returncode == 0
    lines = [line for line in p.stderr.splitlines() if line.strip()]
    assert len(lines) <= 12
    assert "TOTAL measured subtotal" in p.stderr
    obj = json.loads(p.stdout.strip())
    assert "TOTAL measured subtotal" in obj["hookSpecificOutput"]["additionalContext"]


def test_same_parent_subagent_model_share_reported_once(tmp_path):
    """Duplicate default parent/subagent roles must not duplicate share lines."""
    (tmp_path / "AGENTS.md").write_text("# rules\n" + "x" * 400,
                                        encoding="utf-8")
    devin = tmp_path / ".devin"
    devin.mkdir()
    (devin / "global_rules.md").write_text("extra rules\n", encoding="utf-8")
    data = tmp_path / "data"
    data.mkdir()
    model = {
        "id": "same-model", "name": "Same Model", "context_window": 100000,
        "is_default_parent": True, "is_default_subagent": True,
    }
    (data / "bundle-models.json").write_text(json.dumps({
        "models": [model]}), encoding="utf-8")
    p = _run([str(tmp_path / "AGENTS.md")], cwd=str(tmp_path),
             env=_isolated_env(tmp_path))
    assert p.returncode == 0
    assert p.stderr.count("same-model share (Same Model):") == 1
    assert p.stderr.count("TOTAL same-model share:") == 1
    full = _run(["--full", "--json"], cwd=str(tmp_path),
                env=_isolated_env(tmp_path))
    assert full.returncode == 0
    shares = json.loads(full.stdout)["window_shares"]
    assert [row["model_id"] for row in shares] == ["same-model"]


def test_full_skills_loader_json_calibration(tmp_path):
    """An exported `devin skills list --json` file calibrates the conservative
    disk scan without the hook invoking the Devin CLI."""
    skill = tmp_path / "appdata" / "devin" / "skills" / "demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: demo\ndescription: Use when demoing calibration.\n---\nbody\n",
        encoding="utf-8")
    rows = [
        {"name": "demo", "description": "Use when demoing calibration.",
         "triggers": ["user", "model"], "warnings": [], "errors": []},
        {"name": "other", "description": "Use for other work.",
         "triggers": ["user"], "warnings": [], "errors": []},
    ]
    loader = tmp_path / "skills-list.json"
    loader.write_text(json.dumps(rows), encoding="utf-8")
    p = _run(["--full", "--json", "--skills-loader-json", str(loader)],
             cwd=str(tmp_path), env=_isolated_env(tmp_path))
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    disk = out["skills"]["measured_estimated_tokens"]
    cal = out["skills"]["loader_calibration"]
    assert cal["status"] == "measured"
    assert cal["rows"] == 2
    assert cal["trigger_counts"] == {"user": 2, "model": 1}
    assert cal["error_rows"] == 0
    assert cal["warning_rows"] == 0
    assert cal["estimated_tokens"] > 0
    assert cal["disk_minus_loader_tokens"] == disk - cal["estimated_tokens"]
    assert cal["source"].endswith("skills-list.json")
    expected_total = out["total_estimated_tokens"] - disk + cal["estimated_tokens"]
    assert out["total"]["loader_calibrated_estimated_tokens"] == expected_total


def test_full_skills_loader_json_malformed_is_unmeasured(tmp_path):
    loader = tmp_path / "bad.json"
    loader.write_text('{"not":"a rows list"}', encoding="utf-8")
    p = _run(["--full", "--json", "--skills-loader-json", str(loader)],
             cwd=str(tmp_path), env=_isolated_env(tmp_path))
    assert p.returncode == 0, p.stderr
    cal = json.loads(p.stdout)["skills"]["loader_calibration"]
    assert cal["status"] == "unmeasured"
    assert cal["estimated_tokens"] is None
    assert "rows list" in cal["reason"]


def test_full_skills_loader_json_incomplete_rows_are_unmeasured(tmp_path):
    """Rows missing name/description must not silently undercount the active
    prompt surface as if the missing text were zero-cost."""
    loader = tmp_path / "incomplete.json"
    loader.write_text(json.dumps([{"name": "demo"}]), encoding="utf-8")
    p = _run(["--full", "--json", "--skills-loader-json", str(loader)],
             cwd=str(tmp_path), env=_isolated_env(tmp_path))
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    cal = out["skills"]["loader_calibration"]
    assert cal["status"] == "unmeasured"
    assert cal["estimated_tokens"] is None
    assert "name and description" in cal["reason"]
    assert "loader_calibrated_estimated_tokens" not in out["total"]
