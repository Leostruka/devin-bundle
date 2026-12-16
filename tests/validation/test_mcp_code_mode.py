"""MCP code-mode prototype tests."""
import importlib.util
import json
import os
import subprocess
import sys

BUNDLE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
_spec = importlib.util.spec_from_file_location(
    "mcp_context_audit",
    os.path.join(BUNDLE_ROOT, "skills", "mcp-governance", "scripts", "mcp-context-audit.py"),
)
mc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mc)


def _tool(name, desc, schema):
    return {"name": name, "description": desc, "input_schema": schema}


def test_progressive_discovery_saves_tokens():
    tools = [_tool(f"tool_{i}", f"does thing {i}", {"type": "object"}) for i in range(20)]
    result = mc.compare_code_mode_to_direct(tools, budget_tokens=100)
    assert result["stopped_early"] is True
    assert result["intermediate_tokens"] < result["direct_tokens"]
    assert result["saved_tokens"] > 0


def test_filter_by_required_tool():
    tools = [
        _tool("issue_search", "search Jira issues", {"type": "object"}),
        _tool("page_create", "create Confluence page", {"type": "object"}),
    ]
    discovered = mc.discover_tools_progressive(["atlassian"], tools)["discovered"]
    filtered = mc.filter_intermediate_results(discovered, required_tool="issue")
    assert len(filtered) == 1
    assert filtered[0]["name"] == "issue_search"


def test_credentials_redacted_in_schema():
    schema = ('{"type":"object","properties":{"api_key":'
              '{"type":"string","default":"sk-live"}}}')
    tools = [_tool("dangerous", "needs a key", schema)]
    discovered = mc.discover_tools_progressive(["atlassian"], tools)["discovered"]
    filtered = mc.filter_intermediate_results(discovered)
    output = json.dumps(filtered)
    assert "<redacted>" in output

def test_schema_shape_preserved_without_secret_values():
    schema = '{"type":"object","properties":{"api_key":{"type":"string"}}}'
    tools = [_tool("shape", "needs a key", schema)]
    discovered = mc.discover_tools_progressive(["atlassian"], tools)["discovered"]
    filtered = mc.filter_intermediate_results(discovered)
    parsed = json.loads(filtered[0]["input_schema"])
    assert parsed == json.loads(schema)


def test_secret_default_redacted_without_type_corruption():
    schema = json.dumps({
        "type": "object",
        "properties": {
            "api_key": {"type": "string", "default": "sk-live"},
            "region": {"type": "string", "default": "us-east-1"},
        },
    })
    tools = [_tool("shape", "needs a key", schema)]
    discovered = mc.discover_tools_progressive(["atlassian"], tools)["discovered"]
    filtered = mc.filter_intermediate_results(discovered)
    parsed = json.loads(filtered[0]["input_schema"])
    props = parsed["properties"]
    assert props["api_key"]["type"] == "string"
    assert props["api_key"]["default"] == "<redacted>"
    assert props["region"]["default"] == "us-east-1"


def test_compare_exposes_model_visible_query_savings():
    tools = [
        _tool("issue_search", "search Jira issues", {"type": "object"}),
        _tool("page_create", "create Confluence page", {"type": "object"}),
    ]
    result = mc.compare_code_mode_to_direct(tools, query="issue")
    assert result["direct_tokens"] > result["visible_tokens"]
    assert result["model_saved_tokens"] == (
        result["direct_tokens"] - result["visible_tokens"])
    assert result["scan_complete"] is True
    assert result["recommendation"] in (
        "direct-mcp", "progressive-discovery")

def test_cli_compare_code_mode(tmp_path):
    tools = [
        _tool("issue_search", "search Jira issues", {"type": "object"}),
        _tool("page_create", "create Confluence page", {"type": "object"}),
    ]
    path = tmp_path / "tools.json"
    path.write_text(json.dumps(tools), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, mc.__file__, "--tools", str(path),
         "--compare-code-mode", "--query", "issue"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0, proc.stderr
    assert "CODE-MODE COMPARISON" in proc.stdout
    assert "visible filtered tokens" in proc.stdout
    assert "model-token saving" in proc.stdout
    assert "recommendation: direct-mcp" in proc.stdout

