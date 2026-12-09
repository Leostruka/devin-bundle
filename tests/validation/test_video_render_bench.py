"""Structural video-render benchmark contract (ISSUE-07 second pilot)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / ".devin" / "evals" / "video-render" / "bench.json"
HARNESS = ROOT / ".devin" / "evals" / "video-render" / "bench_video_render.py"


def _run(bench, out):
    return subprocess.run(
        [sys.executable, str(HARNESS), "--bench", str(bench), "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=120)


def test_bench_manifest_has_positive_and_mutant_oracle_cases():
    data = json.loads(BENCH.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["category"] == "video-render"
    tasks = data["tasks"]
    assert len(tasks) >= 4
    positive = [t for t in tasks if t["expect"].get("plan_check_ok") is True]
    negative = [t for t in tasks if t["expect"].get("plan_check_ok") is False]
    assert positive, "benchmark needs a positive control"
    assert len(negative) >= 3, "benchmark needs mutant negative controls"
    assert any(t["expect"].get("dry_materialize_ok") is True for t in positive)


def test_structural_benchmark_green_and_timed(tmp_path):
    report = tmp_path / "report.json"
    proc = _run(BENCH, report)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    data = json.loads(report.read_text(encoding="utf-8"))
    aggregate = data["aggregate"]
    assert aggregate["tasks_total"] >= 4
    assert aggregate["tasks_passed"] == aggregate["tasks_total"]
    assert aggregate["pass_rate"] == 1.0
    assert aggregate["mean_task_latency_ms"] > 0
    assert aggregate["max_task_latency_ms"] > 0
    assert all("task_latency_ms" in row for row in data["tasks"])
    for row in data["tasks"]:
        materialize = row["evidence"].get("dry_materialize")
        if materialize is not None:
            assert "workdir" not in materialize
            assert materialize["materialized"] is True


def test_flipped_expectation_fails_benchmark_oracle(tmp_path):
    source = json.loads(BENCH.read_text(encoding="utf-8"))
    source["tasks"][0]["expect"]["plan_check_ok"] = False
    mutant = tmp_path / "mutant-bench.json"
    mutant.write_text(json.dumps(source), encoding="utf-8")
    report = tmp_path / "report.json"
    proc = _run(mutant, report)
    assert proc.returncode != 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["aggregate"]["tasks_failed"] >= 1


def test_out_refuses_to_overwrite_existing_report(tmp_path):
    report = tmp_path / "report.json"
    report.write_text("existing", encoding="utf-8")
    proc = _run(BENCH, report)
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert payload["error"] == "output_exists"
    assert report.read_text(encoding="utf-8") == "existing"
