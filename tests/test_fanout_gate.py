"""Subprocess contract tests for scripts/fanout-gate.py."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "fanout-gate.py"
PY = sys.executable
JOURNAL = Path(".devin") / "scratch" / "fanout-gate-overrides.jsonl"


def _run_gate(root, *args):
    return subprocess.run(
        [PY, str(SCRIPT), *args],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20)


def _payload(proc):
    assert proc.stdout, proc.stderr
    return json.loads(proc.stdout)


def _journal_entries(root):
    path = root / JOURNAL
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(
        encoding="utf-8").splitlines() if line.strip()]


def test_over_cap_without_override_exits_nonzero_with_structured_reason(tmp_path):
    proc = _run_gate(tmp_path, "--active", "4")

    assert proc.returncode == 1, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["status"] == "rejected"
    assert obj["decision"] == "block"
    assert obj["assessment"] == "over_cap"
    assert obj["reason"] == {
        "code": "over_cap",
        "message": "active lanes exceed fan-out cap: 4 > 3",
        "active": 4,
        "cap": 3,
        "excess": 1,
    }
    assert obj["api_version"] == 2
    assert obj["meta"]["answered_by"]["wrapper"] == "fanout-gate"
    assert _journal_entries(tmp_path) == []


def test_at_cap_rejects_dispatch_without_override(tmp_path):
    proc = _run_gate(tmp_path, "--active", "3", "--cap", "3")

    assert proc.returncode == 1, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["status"] == "rejected"
    assert obj["decision"] == "block"
    assert obj["assessment"] == "at_cap"
    assert obj["active"] == 3
    assert obj["cap"] == 3
    assert obj["reason"]["code"] == "over_cap"
    assert "dispatch would exceed" in obj["reason"]["message"]
    assert _journal_entries(tmp_path) == []


def test_below_cap_allows_dispatch(tmp_path):
    proc = _run_gate(tmp_path, "--active", "2", "--cap", "3")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is True
    assert obj["status"] == "ok"
    assert obj["decision"] == "allow"
    assert obj["assessment"] == "within_cap"
    assert obj["active"] == 2
    assert obj["cap"] == 3


def test_override_is_recorded_and_exits_zero(tmp_path):
    proc = _run_gate(
        tmp_path, "--active", "4", "--override-reason", "review batch already committed")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is True
    assert obj["decision"] == "override"
    assert obj["assessment"] == "over_cap"
    assert obj["override"]["recorded"] is True
    assert obj["override"]["reason"] == "review batch already committed"

    entries = _journal_entries(tmp_path)
    assert len(entries) == 1
    assert entries[0]["event"] == "fanout_override"
    assert entries[0]["active"] == 4
    assert entries[0]["cap"] == 3
    assert entries[0]["excess"] == 1
    assert entries[0]["reason"] == "review batch already committed"
    assert isinstance(entries[0]["t"], int)


def test_at_cap_override_is_recorded_and_exits_zero(tmp_path):
    proc = _run_gate(
        tmp_path, "--active", "3", "--cap", "3",
        "--override-reason", "three disjoint lanes already committed")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is True
    assert obj["decision"] == "override"
    assert obj["assessment"] == "at_cap"
    assert obj["override"]["recorded"] is True

    entries = _journal_entries(tmp_path)
    assert len(entries) == 1
    assert entries[0]["active"] == 3
    assert entries[0]["cap"] == 3


def test_report_mode_never_fails_and_does_not_write(tmp_path):
    proc = _run_gate(tmp_path, "--report", "--active", "99", "--cap", "1")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is True
    assert obj["decision"] == "report"
    assert obj["assessment"] == "over_cap"
    assert obj["reason"]["code"] == "over_cap"
    assert _journal_entries(tmp_path) == []


def test_report_mode_even_missing_input_exits_zero(tmp_path):
    proc = _run_gate(tmp_path, "--report")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["assessment"] == "input_error"
    assert obj["status"] == "degraded"


def test_configurable_cap_and_state_file_count(tmp_path):
    state = tmp_path / "lanes.json"
    state.write_text(json.dumps({"active": 4}), encoding="utf-8")

    proc = _run_gate(
        tmp_path, "--state-file", "lanes.json", "--cap", "5")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["assessment"] == "within_cap"
    assert obj["input"]["source"] == "state-file"
    assert obj["input"]["state"]["shape"] == "count-field"


def test_trace_state_file_counts_latest_running_lanes(tmp_path):
    trace = tmp_path / ".devin" / "subagent-trace.jsonl"
    trace.parent.mkdir(parents=True)
    rows = [
        {"id": "a", "title": "active lane", "status": "running"},
        {"id": "b", "title": "closed lane", "status": "done"},
    ]
    trace.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8")

    proc = _run_gate(
        tmp_path, "--state-file", ".devin/subagent-trace.jsonl", "--cap", "2")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["active"] == 1
    assert obj["assessment"] == "within_cap"
    assert obj["input"]["source"] == "state-file"
    assert obj["input"]["state"]["shape"] == "jsonl"


def test_fleet_summary_counts_shape_is_accepted(tmp_path):
    summary = tmp_path / "fleet-summary.json"
    summary.write_text(json.dumps({
        "ok": True,
        "mode": "fleet-summary",
        "counts": {"running": 2, "stale-running": 1, "done": 4},
        "records": [],
    }), encoding="utf-8")

    proc = _run_gate(
        tmp_path, "--state-file", "fleet-summary.json", "--cap", "2")

    assert proc.returncode == 1, proc.stderr
    obj = _payload(proc)
    # stale-running excluded by design: zombie-dominated in real trace
    # ledgers (1488 stale vs 12 running measured in production 2026-12-02);
    # counting it makes the gate reject every dispatch forever. active is
    # running-only here, and 2 active + 1 dispatch still exceeds cap 2.
    assert obj["active"] == 2
    assert obj["assessment"] == "at_cap"
    assert obj["input"]["state"]["shape"] == "fleet-counts"
