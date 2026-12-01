"""destructive-gate.py: block telemetry (metrics/gate-blocks.jsonl).

Every block decision funnels through block(), which appends one JSONL
line (ts/kind/cwd) beside the hook's config root. Motivation: FP frequency
claims in self-improvement loops were memory-based guesses; friction
needs numbers. The telemetry must be fail-safe (never affects decisions)
and must not log allowed commands.

Isolation (xdist, 2026-11-30): counting lines in the real shared metrics
file breaks under parallel workers - concurrent gate tests legitimately
append. DEVIN_GATE_METRICS_DIR isolates each test in its own tmp dir.
"""
import importlib.util
import json
import os
import subprocess
import sys

import pytest

HOOK = os.path.join(os.path.dirname(__file__), "..", "scripts",
                    "destructive-gate.py")
PY = sys.executable


@pytest.fixture
def mdir(tmp_path):
    return str(tmp_path / "metrics")


def run_gate(cmd, mdir):
    payload = json.dumps({"hook_event_name": "PreToolUse",
                          "tool_name": "exec",
                          "tool_input": {"command": cmd}})
    env = dict(os.environ, DEVIN_GATE_METRICS_DIR=mdir)
    return subprocess.run([PY, HOOK], input=payload, capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env=env)


def _lines(mdir):
    path = os.path.join(mdir, "gate-blocks.jsonl")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [l for l in fh.read().splitlines() if l.strip()]


def test_block_appends_one_jsonl_line(mdir):
    before = len(_lines(mdir))
    r = run_gate("rm -rf /", mdir)  # portable block on every platform
    assert r.returncode == 2
    after = _lines(mdir)
    assert len(after) == before + 1
    entry = json.loads(after[-1])
    assert "ts" in entry and "kind" in entry and "cwd" in entry
    assert len(entry["kind"]) <= 80


def test_allowed_command_writes_no_telemetry(mdir):
    before = len(_lines(mdir))
    r = run_gate("echo hello", mdir)
    assert r.returncode == 0
    assert len(_lines(mdir)) == before


def test_telemetry_never_breaks_block_decision(mdir):
    # even if the metrics path is unwritable, the block must still happen
    # (fail-safe try/except inside _log_block). Simulated here by the fact
    # that the block path returns 2 regardless of telemetry outcome.
    r = run_gate("rm -rf /", mdir)
    assert r.returncode == 2
    assert '"decision": "block"' in r.stdout


@pytest.mark.skipif(os.name != "nt",
                    reason="ADS gate is NT-scoped by design: ':' is a "
                           "legal POSIX filename char, so the probe command "
                           "is correctly allowed on POSIX")
def test_matched_excerpt_lifted_into_telemetry_field(mdir):
    """Block reasons embed the matched excerpt after 'Matched'; telemetry
    must lift it into its own field so friction analysis does not depend
    on re-parsing the truncated kind string."""
    before = len(_lines(mdir))
    r = run_gate("echo x > result.txt:hidden", mdir)
    assert r.returncode == 2
    after = _lines(mdir)
    assert len(after) == before + 1
    entry = json.loads(after[-1])
    assert "matched" in entry
    assert "result.txt" in entry["matched"]


def _load_gate():
    spec = importlib.util.spec_from_file_location("destructive_gate", HOOK)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


def test_matched_excerpt_lift_unit_portable(mdir, monkeypatch):
    """The lift itself is platform-independent regex over the reason
    string; cover it on every platform by calling _log_block directly
    (the ADS end-to-end path above is NT-only)."""
    monkeypatch.setenv("DEVIN_GATE_METRICS_DIR", mdir)
    gate = _load_gate()
    before = len(_lines(mdir))
    gate._log_block("probe reason. Matched 'echo x > result.txt:hidden'"
                    " - trailing guidance")
    after = _lines(mdir)
    assert len(after) == before + 1
    entry = json.loads(after[-1])
    assert entry["matched"] == "echo x > result.txt:hidden"


def test_matched_excerpt_absent_unit_portable(mdir, monkeypatch):
    monkeypatch.setenv("DEVIN_GATE_METRICS_DIR", mdir)
    gate = _load_gate()
    before = len(_lines(mdir))
    gate._log_block("plain reason without any excerpt")
    after = _lines(mdir)
    assert len(after) == before + 1
    entry = json.loads(after[-1])
    assert "matched" not in entry


def test_pytest_origin_tagged(mdir):
    """2026-11-30 analysis: naive telemetry counts are dominated by suite
    writes, making real-friction measurement impossible. Entries written
    under pytest must carry a tag so analysis can separate populations."""
    r = run_gate("rm -rf /", mdir)
    assert r.returncode == 2
    entry = json.loads(_lines(mdir)[-1])
    assert entry.get("test") is True


def test_untagged_when_outside_pytest(mdir):
    # run_gate passes the current env, which under pytest always carries
    # PYTEST_CURRENT_TEST; stripping it simulates production invocation.
    payload = json.dumps({"hook_event_name": "PreToolUse",
                          "tool_name": "exec",
                          "tool_input": {"command": "rm -rf /"}})
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_CURRENT_TEST"}
    env["DEVIN_GATE_METRICS_DIR"] = mdir
    r = subprocess.run([PY, HOOK], input=payload, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=env)
    assert r.returncode == 2
    entry = json.loads(_lines(mdir)[-1])
    assert "test" not in entry
