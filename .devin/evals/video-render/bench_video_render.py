#!/usr/bin/env python3
"""bench_video_render.py - structural video-render oracle benchmark.

Scope is deliberately narrow: scene-plan validation plus dry-run Remotion
project materialization. It does not run npm, Chromium, Remotion, ffmpeg, or
any heavyweight render, and it does not infer aesthetic quality. The oracle is
the explicit expected accept/reject outcome in bench.json; mutant negative
cases prove the gate is not a rubber stamp.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BENCH = Path(__file__).with_name("bench.json")
PLAN_CHECK = ROOT / "extensions" / "remotion-render" / "plan_check.py"
RENDER = ROOT / "extensions" / "remotion-render" / "render.py"


def _run_json(argv, timeout=30):
    proc = subprocess.run(
        [sys.executable, *argv], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout)
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        payload = {"ok": False, "unparsed_stdout": proc.stdout[-500:]}
    return proc.returncode, payload, proc.stderr[-500:]


def _run_task(task, workroot):
    start = time.perf_counter()
    task_dir = Path(workroot) / task["id"]
    task_dir.mkdir(parents=True, exist_ok=True)
    plan_path = task_dir / "plan.json"
    plan_path.write_text(
        json.dumps(task["plan"], ensure_ascii=False, indent=2),
        encoding="utf-8")

    mismatches = []
    evidence = {}
    rc, payload, stderr = _run_json([str(PLAN_CHECK), str(plan_path)])
    actual_plan_ok = bool(payload.get("ok")) and rc == 0
    evidence["plan_check"] = {
        "returncode": rc,
        "ok": payload.get("ok"),
        "errors": payload.get("errors", [])[:4],
    }
    if stderr:
        evidence["plan_check"]["stderr"] = stderr
    expected_plan_ok = task["expect"].get("plan_check_ok")
    if expected_plan_ok is not None and actual_plan_ok != expected_plan_ok:
        mismatches.append(
            f"plan_check_ok expected {expected_plan_ok}, got {actual_plan_ok}")

    if "dry_materialize_ok" in task["expect"]:
        workdir = task_dir / "materialized"
        rc, payload, stderr = _run_json([
            str(RENDER), str(plan_path), "--workdir", str(workdir), "--dry"])
        actual_materialize = bool(payload.get("ok")) and rc == 0 \
            and (workdir / "src" / "plan.json").is_file()
        evidence["dry_materialize"] = {
            "returncode": rc,
            "ok": payload.get("ok"),
            "materialized": (workdir / "src" / "plan.json").is_file(),
        }
        if stderr:
            evidence["dry_materialize"]["stderr"] = stderr
        expected_materialize = task["expect"]["dry_materialize_ok"]
        if actual_materialize != expected_materialize:
            mismatches.append(
                f"dry_materialize_ok expected {expected_materialize}, got {actual_materialize}")

    latency_ms = (time.perf_counter() - start) * 1000.0
    return {
        "id": task["id"],
        "kind": task.get("kind", "task"),
        "passed": not mismatches,
        "mismatches": mismatches,
        "task_latency_ms": round(latency_ms, 3),
        "evidence": evidence,
    }


def run_bench(bench_path, out_path):
    bench = json.loads(Path(bench_path).read_text(encoding="utf-8"))
    tasks = bench.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("bench.tasks must be a non-empty list")
    with tempfile.TemporaryDirectory(prefix="video-render-bench-") as tmp:
        rows = [_run_task(task, tmp) for task in tasks]
    passed = sum(1 for row in rows if row["passed"])
    latencies = [row["task_latency_ms"] for row in rows]
    aggregate = {
        "tasks_total": len(rows),
        "tasks_passed": passed,
        "tasks_failed": len(rows) - passed,
        "pass_rate": round(passed / len(rows), 6),
        "mean_task_latency_ms": round(sum(latencies) / len(latencies), 3),
        "max_task_latency_ms": round(max(latencies), 3),
    }
    report = {
        "schema_version": 1,
        "category": bench.get("category"),
        "benchmark_scope": bench.get("scope"),
        "oracle": bench.get("oracle"),
        "aggregate": aggregate,
        "tasks": rows,
    }
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="bench_video_render.py")
    parser.add_argument("--bench", default=str(DEFAULT_BENCH))
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if Path(args.out).exists():
        print(json.dumps({
            "ok": False,
            "error": "output_exists",
            "path": args.out,
        }))
        return 2
    try:
        report = run_bench(args.bench, args.out)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2
    print(json.dumps({
        "ok": report["aggregate"]["tasks_failed"] == 0,
        "aggregate": report["aggregate"],
        "report": args.out,
    }))
    return 0 if report["aggregate"]["tasks_failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
