"""Unit tests for the performance skill record/replay harness."""
import json
import subprocess
import sys
import threading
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


def test_report_write_exclusive_creation_survives_overwrite_race(
        tmp_path, monkeypatch):
    path = tmp_path / "race-report.json"
    barrier = threading.Barrier(2)
    real_exists = Path.exists

    def synchronized_exists(self):
        if self == path:
            barrier.wait(timeout=5)
        return real_exists(self)

    # The old check-then-write implementation used Path.exists(); synchronizing
    # that check makes both writers pass it before either writes. The O_EXCL
    # implementation does not depend on that check at all.
    monkeypatch.setattr(Path, "exists", synchronized_exists)
    outcomes = []

    def writer():
        try:
            harness.write_report(path, {"format": harness.REPORT_FORMAT})
            outcomes.append("written")
        except harness.ReplayError as exc:
            assert "already exists" in str(exc)
            outcomes.append("refused")

    threads = [threading.Thread(target=writer) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert not any(thread.is_alive() for thread in threads)
    assert sorted(outcomes) == ["refused", "written"]
    assert json.loads(path.read_text(encoding="utf-8"))["format"] == \
        harness.REPORT_FORMAT


def _constant_rounds(control_ms, candidate_ms, count=5):
    return [
        {"control_ms": control_ms, "candidate_ms": candidate_ms,
         "residual_ms": candidate_ms - control_ms}
        for _ in range(count)
    ]


def test_timing_regression_assessment_uses_fixed_margin_when_noise_is_zero():
    timing = {"case": 1, "rounds": _constant_rounds(100.0, 104.0)}
    assessment = harness._assess_timing_regressions(
        [timing], clock_resolution_ms=0.0001)
    assert assessment["status"] == "pass"
    timing["rounds"] = _constant_rounds(100.0, 106.0)
    assessment = harness._assess_timing_regressions(
        [timing], clock_resolution_ms=0.0001)
    assert assessment["status"] == "fail"
    assert assessment["regressions"][0]["case"] == 1
    assert "noise_estimator" in assessment["criterion"]


def test_timing_regression_inconclusive_when_too_few_rounds():
    timing = {"case": 1, "rounds": _constant_rounds(100.0, 106.0, count=3)}
    assessment = harness._assess_timing_regressions(
        [timing], clock_resolution_ms=0.0001)
    assert assessment["status"] == "inconclusive"
    assert not assessment["regressions"]
    assert assessment["inconclusive"][0]["reason"] == "insufficient-runs"


def test_timing_regression_inconclusive_below_timer_resolution():
    # CI flake shape from 2026-12-02: identical bare-sum functions differed
    # by exactly one Windows QueryPerformanceCounter quantum (0.0001 ms).
    timing = {"case": 1, "rounds": _constant_rounds(0.0004, 0.0005)}
    assessment = harness._assess_timing_regressions(
        [timing], clock_resolution_ms=0.0001)
    assert assessment["status"] == "inconclusive"
    assert not assessment["regressions"]
    assert assessment["inconclusive"][0]["reason"] == \
        "material-effect-below-measurement-floor"


def test_timing_regression_inconclusive_when_noise_hides_margin():
    timing = {
        "case": 1,
        "rounds": [
            {"control_ms": 100.0, "candidate_ms": 96.0, "residual_ms": -4.0},
            {"control_ms": 100.0, "candidate_ms": 114.0, "residual_ms": 14.0},
            {"control_ms": 100.0, "candidate_ms": 96.0, "residual_ms": -4.0},
            {"control_ms": 100.0, "candidate_ms": 114.0, "residual_ms": 14.0},
            {"control_ms": 100.0, "candidate_ms": 105.0, "residual_ms": 5.0},
        ],
    }
    assessment = harness._assess_timing_regressions(
        [timing], clock_resolution_ms=0.0001)
    assert assessment["status"] == "inconclusive"
    assert not assessment["regressions"]
    assert assessment["inconclusive"][0]["reason"] == \
        "material-effect-below-measurement-floor"


def test_timing_regression_slower_despite_unresolvable_margin():
    # Pins the verdict ordering fixed after CI run 47100048969: a 700%
    # excess resolvable above the noise floor IS a slowdown even when the
    # five percent material margin itself is below the measurement floor.
    # Previously the floor guard fired first and reported inconclusive.
    timing = {"case": 1, "rounds": _constant_rounds(1.0, 8.0)}
    assessment = harness._assess_timing_regressions(
        [timing], clock_resolution_ms=1.0)
    # resolution floor 2ms makes the 50us material margin unresolvable,
    # but the constant 7ms excess clears every floor: slower, not inconclusive
    assert assessment["status"] == "fail"
    assert assessment["regressions"][0]["reason"] == \
        "material-slowdown-above-noise"
    assert not assessment["inconclusive"]


def test_timing_regression_inconclusive_when_control_mean_zero():
    timing = {"case": 1, "rounds": _constant_rounds(0.0, 0.001)}
    assessment = harness._assess_timing_regressions(
        [timing], clock_resolution_ms=0.0001)
    assert assessment["status"] == "inconclusive"
    assert assessment["inconclusive"][0]["reason"] == "control-mean-zero"


def test_timing_regression_fail_dominates_inconclusive_across_cases():
    inconclusive = {"case": 1, "rounds": _constant_rounds(0.0004, 0.0005)}
    slower = {"case": 2, "rounds": _constant_rounds(100.0, 106.0)}
    assessment = harness._assess_timing_regressions(
        [inconclusive, slower], clock_resolution_ms=0.0001)
    assert assessment["status"] == "fail"
    assert len(assessment["inconclusive"]) == 1
    assert len(assessment["regressions"]) == 1


def test_cli_record_replay_and_report_artifact(tmp_path):
    module = tmp_path / "demo_mod.py"
    # Measurable-work functions (busy-spin), not bare sum(): nanosecond-scale
    # bodies make clock quantization dominate the paired residuals, the noise
    # floor becomes unmeasurable, and the fixed-margin floor then flips on pure
    # scheduling jitter (windows-latest CI flake 2026-12-02). Interleaved
    # pairing cancels load noise only when the work itself is resolvable.
    # 100ms not 0.5ms: the material margin is 5% of the work quantum, so a
    # 0.5ms spin demands resolving 25us effects - impossible on loaded shared
    # CI runners, where preemption noise is hundreds of us and the resulting
    # inconclusive verdict correctly exits 3 (macos-latest py3.11 failure,
    # run 47098245714). 20ms (1ms margin) still flaked on windows-latest
    # py3.14 (run 47100048969), whose noise floor exceeded 1ms under xdist
    # oversubscription. 100ms yields a 5ms margin; the pass path requires
    # floor < margin by design, so the margin must beat realistic CI noise,
    # not local noise. Cost is ~1.5s wall for this one end-to-end test.
    module.write_text(
        "import time\n"
        "def _spin():\n"
        "    end = time.perf_counter() + 0.1\n"
        "    while time.perf_counter() < end:\n"
        "        pass\n"
        "def baseline(values):\n"
        "    _spin()\n"
        "    return {'total': sum(values)}\n"
        "\n"
        "def candidate(values):\n"
        "    _spin()\n"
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
         "--control", f"{module}:baseline", "--runs", "5",
         "--report", str(report_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    # rc in (0, 3), not rc == 0: exit 3 means behavior matched but timing
    # evidence was inconclusive, and measurement quality on shared CI is an
    # environmental property no spin quantum can guarantee (100ms/5ms margin
    # still inconclusive on windows-latest py3.11, run 47103316754). This
    # end-to-end test asserts plumbing - record/replay/report artifact -
    # while the verdict taxonomy is covered deterministically by the unit
    # tests above. rc == 1 (a false slowdown verdict, the original flake
    # class) still fails this test.
    assert replay.returncode in (0, 3), replay.stderr + replay.stdout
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


def test_cli_identical_nanosecond_functions_exit_inconclusive(tmp_path):
    module = tmp_path / "bare_mod.py"
    module.write_text(
        "def baseline(values):\n"
        "    return {'total': sum(values)}\n"
        "def candidate(values):\n"
        "    return {'total': sum(values)}\n",
        encoding="utf-8")
    log = tmp_path / "calls.jsonl"
    report_path = tmp_path / "bare-report.json"
    script = ROOT / "skills" / "performance" / "reference" / "replay_harness.py"

    record = subprocess.run(
        [sys.executable, str(script), "record", f"{module}:baseline", str(log),
         "--case", '{"args": [[1, 2]], "kwargs": {}}'],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert record.returncode == 0, record.stderr

    replay = subprocess.run(
        [sys.executable, str(script), "replay", f"{module}:candidate", str(log),
         "--control", f"{module}:baseline", "--runs", "3", "--warmup", "0",
         "--report", str(report_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")

    assert replay.returncode == 3, replay.stderr + replay.stdout
    assert "inconclusive timing case(s): 1" in replay.stdout
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["summary"]["mismatches"] == 0
    assert payload["summary"]["timing_regressions"] == 0
    assert payload["summary"]["timing_inconclusive"] == 1
    assert payload["timing"]["regression_check"]["status"] == "inconclusive"


def test_cli_replay_rejects_candidate_slower_beyond_noise(tmp_path):
    module = tmp_path / "timed_mod.py"
    module.write_text(
        "import time\n"
        "def spin(seconds):\n"
        "    end = time.perf_counter() + seconds\n"
        "    while time.perf_counter() < end:\n"
        "        pass\n"
        # 2ms/80ms not 1ms/8ms: the detection path requires excess above the
        # noise floor. Floors above 5ms were observed on windows-latest py3.11
        # (run 47103316754), and a 23ms excess still flaked inconclusive under
        # local xdist load on 2026-12-16; a 78ms excess keeps the regression
        # resolvable for well under one second of added wall time.
        "def baseline(values):\n"
        "    spin(0.002)\n"
        "    return {'total': sum(values)}\n"
        "def candidate(values):\n"
        "    spin(0.080)\n"
        "    return {'total': sum(values)}\n",
        encoding="utf-8")
    log = tmp_path / "calls.jsonl"
    report_path = tmp_path / "slow-report.json"
    script = ROOT / "skills" / "performance" / "reference" / "replay_harness.py"

    record = subprocess.run(
        [sys.executable, str(script), "record", f"{module}:baseline", str(log),
         "--case", '{"args": [[1, 2]], "kwargs": {}}'],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert record.returncode == 0, record.stderr

    replay = subprocess.run(
        [sys.executable, str(script), "replay", f"{module}:candidate", str(log),
         "--control", f"{module}:baseline", "--runs", "5", "--warmup", "0",
         "--report", str(report_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")

    assert replay.returncode == 1, replay.stderr + replay.stdout
    assert "slower candidate" in replay.stdout
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["summary"]["mismatches"] == 0
    assert payload["summary"]["timing_regressions"] == 1
    check = payload["timing"]["regression_check"]
    assert check["status"] == "fail"
    assert check["criterion"]["ratio_margin"] == 1.05
    assert check["regressions"][0]["mean_ratio"] > 1.05
