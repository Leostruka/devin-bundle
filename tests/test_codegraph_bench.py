"""Smoke tests for the codegraph benchmark harness (R7).

The comparison outcome is data, not a gate - these tests pin the
harness mechanics: bench file valid, harness runs end-to-end, report
shape stable, overwrite refusal honored.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / ".devin" / "evals" / "codegraph" / "bench_codegraph.py"
BENCH = ROOT / ".devin" / "evals" / "codegraph" / "bench.json"


def test_bench_file_valid():
    bench = json.loads(BENCH.read_text(encoding="utf-8"))
    assert bench["tasks"], "bench must carry tasks"
    for t in bench["tasks"]:
        assert t["type"] in ("defs", "refs"), t
        assert t["gold_files"], t["id"]
        assert t.get("evidence"), "gold without evidence is hearsay"


def test_harness_runs_end_to_end(tmp_path):
    out = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, str(HARNESS), "--out", str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300)
    assert proc.returncode == 0, proc.stderr[-400:]
    assert out.is_file()
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["ok"] is True
    for arm in ("baseline", "precise"):
        assert "macro_precision" in report["aggregate"][arm]
        assert "macro_recall" in report["aggregate"][arm]
        assert report["aggregate"][arm]["mean_query_latency_ms"] > 0
        assert report["aggregate"][arm]["max_query_latency_ms"] > 0
    assert all("query_latency_ms" in row[arm]
               for row in report["tasks"] for arm in ("baseline", "precise"))
    assert report["cost"]["precise_files"] > 100


def test_harness_refuses_overwrite(tmp_path):
    out = tmp_path / "report.json"
    out.write_text("{}", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(HARNESS), "--out", str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=300)
    assert proc.returncode == 2, "existing output must be refused"
