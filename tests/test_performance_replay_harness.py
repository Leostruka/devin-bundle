"""Unit tests for the performance skill record/replay harness."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "performance" / "reference"))
import replay_harness as harness  # noqa: E402


def test_capture_decorator_records_jsonl_and_replay_matches(tmp_path):
    log = tmp_path / "calls.jsonl"

    @harness.capture(log)
    def total(values, scale=1):
        return {"total": sum(values) * scale}

    assert total([1, 2], scale=3) == {"total": 9}
    records = harness.read_records(log)
    assert len(records) == 1
    assert records[0]["args"] == [[1, 2]]
    assert records[0]["kwargs"] == {"scale": 3}
    assert records[0]["output"] == {"total": 9}

    report = harness.evaluate_records(total, records)
    assert report["summary"] == {
        "cases": 1, "matched": 1, "mismatches": 0, "timing_errors": 0}


def test_capture_records_inputs_as_seen_before_mutation(tmp_path):
    log = tmp_path / "calls.jsonl"

    @harness.capture(log)
    def mutating(values):
        values.append(3)
        return {"total": sum(values)}

    values = [1, 2]
    assert mutating(values) == {"total": 6}
    assert harness.read_records(log)[0]["args"] == [[1, 2]]


def test_replay_detects_exact_output_difference():
    records = [{
        "format": harness.FORMAT,
        "function": "tests:total",
        "args": [[1, 2]],
        "kwargs": {},
        "output": {"total": 3},
    }]

    def changed(values):
        return {"total": sum(values) + 1}

    report = harness.evaluate_records(changed, records)
    assert report["summary"]["mismatches"] == 1
    assert report["mismatches"][0]["expected"] == {"total": 3}
    assert report["mismatches"][0]["actual"] == {"total": 4}


def test_replay_counts_candidate_exception_as_mismatch():
    records = [{
        "format": harness.FORMAT,
        "function": "tests:total",
        "args": [[]],
        "kwargs": {},
        "output": {"total": 0},
    }]

    def broken(values):
        raise RuntimeError("boom")

    report = harness.evaluate_records(broken, records)
    assert report["summary"]["mismatches"] == 1
    assert "RuntimeError" in report["mismatches"][0]["error"]


def test_interleaved_timing_has_medians_and_paired_residuals():
    state = {"t": 0.0}

    def clock():
        state["t"] += 0.001
        return state["t"]

    result = harness.time_interleaved(
        lambda: None, lambda: None, [], {}, runs=4, warmup=1, clock=clock)
    assert result["runs"] == 4
    assert len(result["rounds"]) == 4
    assert all("residual_ms" in row for row in result["rounds"])
    assert result["median_residual_ms"] == pytest.approx(0.0)
    assert "control_median_ms" in result
    assert "candidate_median_ms" in result


def test_timing_failure_is_reported_as_verification_error():
    records = [{
        "format": harness.FORMAT,
        "function": "tests:stable",
        "args": [],
        "kwargs": {},
        "output": {"ok": True},
    }]
    calls = {"n": 0}

    def repeat_sensitive():
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("not repeatable")
        return {"ok": True}

    report = harness.evaluate_records(
        repeat_sensitive, records, control=lambda: {"ok": True}, runs=1,
        warmup=0)
    assert report["summary"]["mismatches"] == 0
    assert report["summary"]["timing_errors"] == 1
    assert "not repeatable" in report["timing"]["per_case"][0]["error"]


def test_report_write_refuses_overwrite(tmp_path):
    path = tmp_path / "report.json"
    path.write_text("existing", encoding="utf-8")
    with pytest.raises(harness.ReplayError, match="already exists"):
        harness.write_report(path, {"format": harness.REPORT_FORMAT})


def test_cli_record_replay_and_report_artifact(tmp_path):
    module = tmp_path / "demo_mod.py"
    module.write_text(
        "def baseline(values):\n"
        "    return {'total': sum(values)}\n"
        "\n"
        "def candidate(values):\n"
        "    return {'total': sum(values)}\n",
        encoding="utf-8")
    log = tmp_path / "calls.jsonl"
    report_path = tmp_path / "report.json"
    script = ROOT / "skills" / "performance" / "reference" / "replay_harness.py"

    record = subprocess.run(
        [sys.executable, str(script), "record", f"{module}:baseline", str(log),
         "--case", '{"args": [[1, 2]], "kwargs": {}}'],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert record.returncode == 0, record.stderr
    assert len(log.read_text(encoding="utf-8").splitlines()) == 1

    replay = subprocess.run(
        [sys.executable, str(script), "replay", f"{module}:candidate", str(log),
         "--control", f"{module}:baseline", "--runs", "3",
         "--report", str(report_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert replay.returncode == 0, replay.stderr + replay.stdout
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["summary"]["mismatches"] == 0
    assert payload["residuals_ms"]
    assert payload["timing"]["per_case"][0]["rounds"]

    bad_module = tmp_path / "bad_mod.py"
    bad_module.write_text(
        "def candidate(values):\n"
        "    return {'total': sum(values) + 1}\n",
        encoding="utf-8")
    bad_replay = subprocess.run(
        [sys.executable, str(script), "replay", f"{bad_module}:candidate",
         str(log)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert bad_replay.returncode == 1
    assert "1 mismatch(es)" in bad_replay.stdout
