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
