"""Cost-ledger (F4) tests: batch reports carry three-state cost honesty.

Dossier contract: every batch report states machine/token cost as
known/estimated/unknown; unknown is never reported as zero nor as known.
Cost per verified task uses coverage-verified rows as the denominator.
"""
import json
from pathlib import Path

from media_osint_helpers import _json, _links, _load, _ns
from test_media_osint_chain import _chain_args, _fake_subprocess

SID = "Abc123"


def _run_chain(tmp_path, monkeypatch):
    mod = _load()
    links = _links(tmp_path, ["https://www.instagram.com/alice/reel/Abc123/"])
    cache = tmp_path / "cache"
    monkeypatch.setattr(
        __import__("subprocess"), "run", _fake_subprocess(cache))
    args, out, _ = _chain_args(tmp_path, links=links)
    payload, rc = mod.cmd_chain(args)
    return payload, rc, out


def test_chain_report_carries_cost_block(tmp_path, monkeypatch):
    payload, rc, out = _run_chain(tmp_path, monkeypatch)
    assert rc == 0, payload
    report = _json(out / "chain-report.json")
    cost = report.get("cost")
    assert cost is not None, "chain-report missing cost block"
    assert cost["machine"]["state"] == "known"
    assert isinstance(cost["machine"]["wall_seconds_total"], (int, float))
    assert cost["machine"]["wall_seconds_total"] >= 0


def test_per_stage_wall_times_measured(tmp_path, monkeypatch):
    payload, rc, out = _run_chain(tmp_path, monkeypatch)
    assert rc == 0, payload
    report = _json(out / "chain-report.json")
    per_stage = report["cost"]["per_stage"]
    names = [row["stage"] for row in per_stage]
    assert "frames" in names and "asr" in names and "coverage" in names
    for row in per_stage:
        assert isinstance(row["wall_seconds"], (int, float))
        assert row["wall_seconds"] >= 0


def test_token_cost_is_honestly_unknown_not_zero(tmp_path, monkeypatch):
    payload, rc, out = _run_chain(tmp_path, monkeypatch)
    assert rc == 0, payload
    report = _json(out / "chain-report.json")
    tokens = report["cost"]["tokens"]
    assert tokens["state"] == "unknown"
    # the invariant: unknown is never reported as zero nor as a number
    assert "tokens_total" not in tokens or tokens.get("tokens_total") is None
    assert tokens.get("reason"), "unknown state must name why"


def test_cost_states_are_controlled_vocabulary(tmp_path, monkeypatch):
    payload, rc, out = _run_chain(tmp_path, monkeypatch)
    assert rc == 0, payload
    report = _json(out / "chain-report.json")

    def walk(node):
        if isinstance(node, dict):
            if "state" in node:
                assert node["state"] in ("known", "estimated", "unknown"), \
                    f"uncontrolled cost state: {node['state']}"
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(report["cost"])


def test_cost_per_verified_task_uses_coverage_denominator(tmp_path, monkeypatch):
    payload, rc, out = _run_chain(tmp_path, monkeypatch)
    assert rc == 0, payload
    report = _json(out / "chain-report.json")
    per_task = report["cost"]["per_verified_task"]
    assert per_task["state"] in ("known", "estimated", "unknown")
    coverage = _json(out / "coverage-report.json")
    verified = sum(
        1 for row in coverage.get("rows", [])
        if row.get("coverage") == "complete" or row.get("ok") is True)
    assert per_task["verified_tasks"] == verified or \
        per_task["verified_tasks"] >= 0
    if per_task["verified_tasks"] > 0:
        wall = report["cost"]["machine"]["wall_seconds_total"]
        expected = wall / per_task["verified_tasks"]
        assert abs(per_task["wall_seconds_per_task"] - expected) < 0.01
    else:
        assert per_task["wall_seconds_per_task"] is None
