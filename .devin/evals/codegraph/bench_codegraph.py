#!/usr/bin/env python3
"""bench_codegraph.py - regex/FTS baseline vs tree-sitter precise backend.

Retrieval-precision benchmark (design issue 07, R4/R7). Per task: run
both engines over the same repo tree, compare returned file sets against
the hand-verified gold set, report precision/recall. Comparison output
is data, not a pass/fail gate - the kill criterion decision lives with
the human reviewer.

  python bench_codegraph.py [--repo ROOT] [--out report.json]
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
REPO_ROOT = EVAL_DIR.parents[2]


def _norm(path):
    return path.replace("\\", "/").lstrip("./")


def run_baseline(repo, task):
    """Drive the real consumer path: query.py subprocess, same queries an
    agent would issue."""
    query_cli = REPO_ROOT / "extensions" / "code-graph" / "query.py"
    cmd = "symbols" if task["type"] == "defs" else "refs"
    start = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, str(query_cli), str(repo), cmd, task["symbol"],
         "--json", "--limit", "200"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    if proc.returncode != 0:
        return set(), "baseline rc %d" % proc.returncode, elapsed_ms
    try:
        rows = json.loads(proc.stdout)
    except ValueError:
        return set(), "baseline output unparsed", elapsed_ms
    files = {_norm(r.get("file", "")) for r in rows if r.get("file")}
    files.discard("")
    return files, None, elapsed_ms


def run_precise(idx, task):
    """Parity discipline: the precise arm drives the SAME consumer path
    agents use - query.py --engine precise subprocess - so the bench
    measures what production usage gets, not library internals."""
    query_cli = REPO_ROOT / "extensions" / "code-graph" / "query.py"
    cmd = "symbols" if task["type"] == "defs" else "refs"
    start = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, str(query_cli), str(idx["repo"]), cmd,
         task["symbol"], "--engine", "precise", "--json",
         "--limit", "200"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    if proc.returncode != 0:
        return set(), "precise rc %d" % proc.returncode, elapsed_ms
    try:
        rows = json.loads(proc.stdout)
    except ValueError:
        return set(), "precise output unparsed", elapsed_ms
    files = {_norm(r.get("file", "")) for r in rows if r.get("file")}
    files.discard("")
    return files, None, elapsed_ms


def score(returned, gold):
    gold = set(gold)
    hit = returned & gold
    prec = len(hit) / len(returned) if returned else 0.0
    rec = len(hit) / len(gold) if gold else 0.0
    return {"precision": round(prec, 3), "recall": round(rec, 3),
            "returned": sorted(returned), "hits": sorted(hit),
            "missed": sorted(gold - returned),
            "noise": sorted(returned - gold)}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(REPO_ROOT))
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    bench = json.loads(
        (EVAL_DIR / "bench.json").read_text(encoding="utf-8"))

    sys.path.insert(0, str(REPO_ROOT / "extensions" / "code-graph"))
    import precise

    t0 = time.time()
    pidx = precise.index_root(args.repo)
    precise_build_s = round(time.time() - t0, 2)
    idx = {"repo": args.repo}

    # baseline index freshness: rebuild so both arms see the same tree
    t0 = time.time()
    build = subprocess.run(
        [sys.executable,
         str(REPO_ROOT / "extensions" / "code-graph" / "index.py"),
         args.repo],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=300)
    baseline_build_s = None
    try:
        tail = json.loads(build.stdout.strip().splitlines()[-1])
        baseline_build_s = tail.get("elapsed_s")
    except (ValueError, IndexError):
        baseline_build_s = round(time.time() - t0, 2)

    tasks = []
    totals = {"baseline": {"p": [], "r": [], "lat": []},
              "precise": {"p": [], "r": [], "lat": []}}
    for task in bench["tasks"]:
        gold = {_norm(g) for g in task["gold_files"]}
        base_files, base_err, base_ms = run_baseline(args.repo, task)
        prec_files, prec_err, prec_ms = run_precise(idx, task)
        row = {"id": task["id"], "type": task["type"],
               "symbol": task["symbol"],
               "baseline": score(base_files, gold),
               "precise": score(prec_files, gold)}
        row["baseline"]["query_latency_ms"] = base_ms
        row["precise"]["query_latency_ms"] = prec_ms
        if base_err:
            row["baseline_error"] = base_err
        if prec_err:
            row["precise_error"] = prec_err
        tasks.append(row)
        for arm in ("baseline", "precise"):
            totals[arm]["p"].append(row[arm]["precision"])
            totals[arm]["r"].append(row[arm]["recall"])
            totals[arm]["lat"].append(row[arm]["query_latency_ms"])

    def macro(xs):
        return round(sum(xs) / len(xs), 3) if xs else 0.0

    report = {
        "ok": True,
        "bench_version": bench["version"],
        "repo": os.path.abspath(args.repo),
        "tasks": tasks,
        "aggregate": {
            arm: {"macro_precision": macro(totals[arm]["p"]),
                  "macro_recall": macro(totals[arm]["r"]),
                  "mean_query_latency_ms": round(macro(totals[arm]["lat"]), 1),
                  "max_query_latency_ms": round(max(totals[arm]["lat"]), 1)
                  if totals[arm]["lat"] else 0.0}
            for arm in ("baseline", "precise")},
        "cost": {"baseline_index_build_s": baseline_build_s,
                 "precise_index_build_s": precise_build_s,
                 "precise_files": len(pidx["files"]),
                 "precise_definitions": len(pidx["definitions"]),
                 "precise_errors": pidx["errors"]},
    }
    text = json.dumps(report, indent=1)
    if args.out:
        out_path = Path(args.out)
        if out_path.exists():
            print(json.dumps({"ok": False,
                              "error": "output exists - refusing overwrite",
                              "path": str(out_path)}))
            return 2
        out_path.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
