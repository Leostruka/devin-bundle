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


def test_raea_constraints_are_pinned_before_probe():
    path = ROOT / ".devin" / "evals" / "video-render" / "raea-constraints-20261210.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["status"] == "constraints_pinned_before_probe"
    assert data["upstream_snapshot"]["license"] == "FSL-1.1-ALv2"
    assert data["upstream_snapshot"]["latest_release_tag"] == "v0.1.17"
    pinned = data["pinned_constraints"]
    assert any("internal use only" in row for row in pinned["license"])
    assert any("Do not execute" in row for row in pinned["acquisition"])
    assert any("RAEA_OFFLINE=1" in row for row in pinned["privacy_network"])
    assert any("structural plan validation" in row for row in pinned["output_equivalence"])
    assert "No adoption" in data["decision_context"]["non_goal"]
    assert data["local_toolchain_preflight"]["bun"] == "absent"
    assert "NVIDIA" in data["local_toolchain_preflight"]["gpu"]


def test_raea_local_probe_records_errors_and_decodeable_output():
    path = ROOT / ".devin" / "evals" / "video-render" / "raea-probe-20261210.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert data["acquisition"]["sha256_match"] is True
    assert data["privacy"]["offline_env"] == "RAEA_OFFLINE=1"
    assert data["tool"]["version"] == "0.1.17"
    commands = {row["id"]: row for row in data["commands"]}
    assert commands["version"]["rc"] == 0
    assert commands["help"]["rc"] == 0
    assert commands["initial_mp4"]["rc"] == 1
    assert "safe-area" in commands["initial_mp4"]["classification"]
    assert commands["clean_mp4"]["rc"] == 0
    ffprobe = data["artifacts"]["clean_mp4"]["ffprobe"]
    assert ffprobe["width"] == 1920
    assert ffprobe["height"] == 1080
    assert ffprobe["nb_frames"] == 90
    assert ffprobe["duration_s"] == 3.0
    assert data["visual_inspection"]["clean_frame_text"] == "Hello"
    assert data["integration"]["adopted"] is False
    assert data["integration"]["remotion_replaced"] is False
    assert "not visual-quality equivalence" in data["limits"]
    assert "D:/" not in path.read_text(encoding="utf-8")
    assert "ai_workspace" not in path.read_text(encoding="utf-8")


def test_raea_scorecard_and_registry_keep_probe_deferred():
    scorecard_path = ROOT / ".devin" / "evals" / "video-render" / "scorecard-20261210.json"
    scorecard = json.loads(scorecard_path.read_text(encoding="utf-8"))
    assert scorecard["verdict"] == "defer"
    assert scorecard["comparison"]["alternative_evaluation"] == "measured"
    latency = next(item for item in scorecard["dimensions"] if item["id"] == "latency")
    assert latency["alternative"]["mp4_90frame_total_ms"] == 12204.8
    assert latency["alternative"]["single_frame_total_median_ms"] == 11651.27
    assert "render initialization dominates" in latency["evidence"]
    assert any("not yet a drop-in Remotion replacement" in item for item in scorecard["inferences"])
    assert "not equivalence" in scorecard["human_judgment"]["notes"]

    data = json.loads((ROOT / "data/tool-categories.json").read_text(encoding="utf-8"))
    category = data["categories"]["video-render"]
    assert category["scorecard"] == ".devin/evals/video-render/scorecard-20261210.json"
    assert category["next_review_at"] == "2027-06-08"
    raea = next(item for item in category["alternatives"] if item["id"] == "raea")
    assert "Not adopted or integrated" in raea["notes"]
    assert ".devin/evals/video-render/raea-probe-20261210.json" in raea["evidence"]
    # user rejected raea 2026-12-19: the arbitration left pending_details
    # and lives as a write-once decision record with the same blocks.
    decisions = category["human_arbitration"]["decisions"]
    decision = next(
        item for item in decisions
        if item["id"] == "raea-reference-or-optional-backend-after-local-probe")
    assert decision["decision"] == "reject"
    assert decision["decided_by"] == "user"
    assert "integration" in decision["blocks"]
    assert "remotion_replacement" in decision["blocks"]
