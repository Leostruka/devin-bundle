"""Semantic MCP config comparison: bundle-owned fields, user-owned extras."""

from audit_checks.m_repo import _json_subset_with_masked_wildcards


def test_subset_allows_live_only_extra_servers():
    assert _json_subset_with_masked_wildcards({}, {"local": {"command": "python"}})


def test_subset_detects_changed_bundle_owned_value():
    bundle = {"srv": {"url": "https://example.test/mcp", "transport": "https"}}
    live = {"srv": {"url": "https://changed.example.test/mcp", "transport": "https"}}
    assert not _json_subset_with_masked_wildcards(bundle, live)


def test_masked_scalar_is_wildcard_and_live_keys_may_be_extra():
    bundle = {"srv": {"env": {"API_KEY": "MASKED"}}}
    live = {"srv": {"env": {"API_KEY": "real-token", "EXTRA": "user"}, "local": True}}
    assert _json_subset_with_masked_wildcards(bundle, live)


def test_missing_bundle_owned_server_is_drift():
    bundle = {"srv": {"url": "https://example.test/mcp"}}
    assert not _json_subset_with_masked_wildcards(bundle, {})


import pytest

from audit_checks.m_repo import _validate_mcp_server_config


@pytest.mark.parametrize("cfg", [
    {"command": "python", "args": ["server.py"], "env": {"API_KEY": "MASKED"}},
    {"command": "node"},
    {"url": "https://example.test/mcp"},
    {"url": "https://example.test/mcp", "transport": "http"},
    {"url": "https://example.test/mcp", "transport": "sse", "headers": {"X": "y"}},
])
def test_validate_mcp_server_config_accepts_cli_documented_shapes(cfg):
    assert _validate_mcp_server_config("srv", cfg) == []


@pytest.mark.parametrize("cfg,fragment", [
    ({}, "command or url"),
    ({"command": ""}, "command"),
    ({"command": "python", "url": "https://example.test/mcp"}, "exactly one"),
    ({"command": "python", "args": "server.py"}, "args"),
    ({"command": "python", "env": {"API_KEY": 1}}, "env"),
    ({"url": "http://example.test/mcp"}, "https"),
    ({"url": "https://example.test/mcp", "transport": "https"}, "transport"),
    ({"url": "https://example.test/mcp", "transport": "stdio"}, "transport"),
    ({"url": "https://example.test/mcp", "headers": {"X": 1}}, "headers"),
])
def test_validate_mcp_server_config_rejects_invalid_shapes(cfg, fragment):
    errors = _validate_mcp_server_config("srv", cfg)
    assert errors
    assert any(fragment in err for err in errors)
