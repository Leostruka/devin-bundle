"""Tests for scripts/delegation_contract.py (ticket 04, F3 of #746).

Typed delegation contracts: ownership, budget, artifact schema, stop
conditions, closure evidence. Invalid contracts fail closed with typed
errors; path traversal in ownership is rejected; cost marked unknown
never becomes a fabricated number.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "delegation_contract.py"
TRACE = ROOT / "scripts" / "subagent-trace.py"


def run_cli(argv, expect_rc=None):
    proc = subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30)
    if expect_rc is not None:
        assert proc.returncode == expect_rc, (
            "rc %d\nstdout: %s\nstderr: %s"
            % (proc.returncode, proc.stdout[:400], proc.stderr[:400]))
    return proc


def parse(proc):
    return json.loads(proc.stdout)


def valid_contract():
    return {
        "schema_version": 1,
        "task": "implement bounded slice with tests",
        "ownership": {"write_allowlist": ["scripts/", "tests/test_x.py"]},
        "budget": {"max_minutes": 45, "cost_class": "estimated",
                   "estimated_tokens": 50000},
        "artifact_schema": {"required_fields": ["summary", "evidence"]},
        "stop_conditions": ["budget exceeded", "scope ambiguity"],
        "closure": {"evidence_command": "python -m pytest tests/test_x.py -q",
                    "expect": "exit 0"},
    }


def write_contract(tmp_path, data):
    p = tmp_path / "contract.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return str(p)


# -- valid baseline -----------------------------------------------------------

def test_valid_contract_passes(tmp_path):
    path = write_contract(tmp_path, valid_contract())
    proc = run_cli(["validate", path, "--json"], expect_rc=0)
    env = parse(proc)
    assert env["ok"] is True
    assert env["api_version"] == 2
    assert env["meta"]["answered_by"]["wrapper"] == "delegation-contract"
    assert len(env["result"]["contract_hash"]) == 64


def test_hash_is_deterministic(tmp_path):
    path = write_contract(tmp_path, valid_contract())
    h1 = parse(run_cli(["validate", path, "--json"], expect_rc=0))["result"]["contract_hash"]
    h2 = parse(run_cli(["validate", path, "--json"], expect_rc=0))["result"]["contract_hash"]
    assert h1 == h2


# -- typed failures ------------------------------------------------------------

def test_missing_task_fails(tmp_path):
    c = valid_contract()
    c["task"] = ""
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"])
    assert proc.returncode != 0
    env = parse(proc)
    assert env["ok"] is False
    assert any("task" in e for e in env["result"]["errors"])


def test_empty_stop_conditions_fails(tmp_path):
    c = valid_contract()
    c["stop_conditions"] = []
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"])
    assert proc.returncode != 0
    assert any("stop_conditions" in e
               for e in parse(proc)["result"]["errors"])


@pytest.mark.parametrize("evil", [
    "../escape.py",
    "scripts/../../outside.py",
    "..\\windows-escape.py",
    "/absolute/posix/path.py",
    "C:/absolute/windows.py",
    "scripts/../../../etc/passwd",
])
def test_path_traversal_rejected(tmp_path, evil):
    c = valid_contract()
    c["ownership"]["write_allowlist"] = [evil]
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"])
    assert proc.returncode != 0
    errors = parse(proc)["result"]["errors"]
    assert any("ownership" in e or "traversal" in e or "absolute" in e
               for e in errors), errors


@pytest.mark.parametrize("ok_path", [
    "scripts/foo.py",
    "tests/",
    "extensions/output-evidence/store.py",
    ".devin/ledgers/x.md",
])
def test_legitimate_paths_accepted(tmp_path, ok_path):
    c = valid_contract()
    c["ownership"]["write_allowlist"] = [ok_path]
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"],
                   expect_rc=0)


# -- cost honesty invariant ------------------------------------------------------

def test_unknown_cost_with_numeric_estimate_fails(tmp_path):
    """cost_class unknown must never carry a fabricated number."""
    c = valid_contract()
    c["budget"]["cost_class"] = "unknown"
    c["budget"]["estimated_tokens"] = 50000
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"])
    assert proc.returncode != 0
    assert any("unknown" in e or "cost" in e
               for e in parse(proc)["result"]["errors"])


def test_unknown_cost_without_numbers_passes(tmp_path):
    c = valid_contract()
    c["budget"] = {"max_minutes": 30, "cost_class": "unknown"}
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"],
                   expect_rc=0)


def test_invalid_cost_class_fails(tmp_path):
    c = valid_contract()
    c["budget"]["cost_class"] = "free-ish"
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"])
    assert proc.returncode != 0


def test_missing_budget_fails(tmp_path):
    c = valid_contract()
    del c["budget"]
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"])
    assert proc.returncode != 0


def test_zero_max_minutes_fails(tmp_path):
    c = valid_contract()
    c["budget"]["max_minutes"] = 0
    proc = run_cli(["validate", write_contract(tmp_path, c), "--json"])
    assert proc.returncode != 0


def test_malformed_json_fails_closed(tmp_path):
    p = tmp_path / "broken.json"
    p.write_text("{not json", encoding="utf-8")
    proc = run_cli(["validate", str(p), "--json"])
    assert proc.returncode != 0
    assert parse(proc)["ok"] is False


def test_missing_file_fails_closed(tmp_path):
    proc = run_cli(["validate", str(tmp_path / "nope.json"), "--json"])
    assert proc.returncode != 0


# -- subagent-trace integration ---------------------------------------------------

def _trace(tmp_path, argv, stdin_text=None):
    env = dict(**os.environ, DEVIN_PROJECT_DIR=str(tmp_path))
    return subprocess.run(
        [sys.executable, str(TRACE), *argv],
        input=stdin_text, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30, env=env)


import os  # noqa: E402  (kept close to the integration tests using it)


def test_trace_record_carries_contract_hash(tmp_path):
    path = write_contract(tmp_path, valid_contract())
    proc = _trace(tmp_path, [
        "record", "--id", "t04-test", "--title", "contract test",
        "--status", "running", "--contract", path])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = _trace(tmp_path, ["--list"])
    records = json.loads(out.stdout)["records"]
    rec = [r for r in records if r.get("id") == "t04-test"]
    assert rec, "record not found in trace ledger"
    assert len(rec[0].get("contract_hash", "")) == 64


def test_trace_rejects_invalid_contract(tmp_path):
    c = valid_contract()
    c["ownership"]["write_allowlist"] = ["../evil.py"]
    path = write_contract(tmp_path, c)
    proc = _trace(tmp_path, [
        "record", "--id", "t04-evil", "--title", "evil",
        "--status", "running", "--contract", path])
    assert proc.returncode != 0
    # fail closed: no record written
    out = _trace(tmp_path, ["--list"])
    records = json.loads(out.stdout)["records"]
    assert not any(r.get("id") == "t04-evil" for r in records)


def test_trace_done_requires_closure_evidence_with_contract(tmp_path):
    """A contract-bound dispatch closing as done must carry closure
    evidence - the artifact keys the contract promised."""
    path = write_contract(tmp_path, valid_contract())
    proc = _trace(tmp_path, [
        "record", "--id", "t04-close", "--title", "closure test",
        "--status", "running", "--contract", path])
    assert proc.returncode == 0
    # closing without closure evidence must be rejected
    proc = _trace(tmp_path, [
        "record", "--id", "t04-close", "--status", "done"])
    assert proc.returncode != 0, "done without closure evidence accepted"
    # closing with evidence accepted
    proc = _trace(tmp_path, [
        "record", "--id", "t04-close", "--status", "done",
        "--closure-evidence",
        "python -m pytest tests/test_x.py -q -> exit 0 (21 passed)"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
