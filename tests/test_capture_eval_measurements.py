"""capture_eval run-measurement coverage (dogfood-driven, R2).

The eval-manifest reproducibility schema (validate-eval-manifest)
requires run.wall_time_s and run.memory_peak_gb. capture_eval never
recorded either - a provenance hole surfaced by schema dogfooding
against the frozen laya artifacts. These tests pin the measurement
behavior without needing torch/laya: any subprocess works.
"""
import subprocess
import sys
import time

import pytest

sys.path.insert(0, "extensions/laya-tools")
import capture_eval  # noqa: E402


def test_memory_sampler_tracks_real_subprocess_peak():
    proc = subprocess.Popen(
        [sys.executable, "-c",
         "import time; x = bytearray(8 * 1024 * 1024); x[:] = b'\\x01' * len(x); time.sleep(2)"],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        sampler = capture_eval.MemorySampler(proc.pid, interval_s=0.05)
        sampler.start()
        time.sleep(1.0)
        sampler.stop()
        peak = sampler.peak_gb
        if peak is None:
            pytest.skip("psutil unavailable - sampler degrades to None")
        # python + 8MB ballast is comfortably over 10MB
        assert peak > 0.010
        assert peak < 2.0
    finally:
        proc.kill()
        proc.wait()


def test_memory_sampler_none_without_psutil(monkeypatch):
    monkeypatch.setattr(capture_eval, "_psutil", None)
    sampler = capture_eval.MemorySampler(99999999, interval_s=0.01)
    sampler.start()
    sampler.stop()
    assert sampler.peak_gb is None


def test_wall_clock_measures_real_elapsed():
    t0 = time.perf_counter()
    time.sleep(0.15)
    elapsed = capture_eval.wall_elapsed_s(t0)
    assert elapsed >= 0.15
    assert elapsed < 2.0
