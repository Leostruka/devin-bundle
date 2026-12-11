#!/usr/bin/env python3
"""bench_trail_code.py - Trail-Code arm over the codegraph gold tasks.

This harness evaluates an externally built Trail-Code graph. It never runs
`trail init` and never builds the graph itself. The 2026-12-09 spike showed
that the default build can write `.ignore` and `.gitignore` at the repository
root, while explicit persisted build flags can also write `.graft/config.json`.
The hygienic build uses `--no-gitignore` and `--no-ignore` and avoids persisted
default flags. Keeping build outside the harness makes those side effects
explicit instead of hiding them.

Query adaptation:
- defs tasks use `matches[].symbol.path` (definition locations).
- refs tasks use only `matches[].hits[].path` (usage locations). The gold
  corpus measures real usage, not definitions or import edges.

Telemetry is disabled with DO_NOT_TRACK=1 for every query.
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
DEFAULT_TRAIL = (REPO_ROOT / ".devin" / "scratch" / "trail-eval" /
                 "node_modules" / "@trailhq" / "trail-code" / "dist" /
                 "bin" / "trail.js")
DEFAULT_GRAPH = REPO_ROOT / ".devin" / "scratch" / "trail-graph"


def _norm(path):
    return path.replace("\\", "/").lstrip("./")


def score(returned, gold):
    gold = set(gold)
    hit = returned & gold
    prec = len(hit) / len(returned) if returned else 0.0
    rec = len(hit) / len(gold) if gold else 0.0
    return {"precision": round(prec, 3), "recall": round(rec, 3),
            "returned": sorted(returned), "hits": sorted(hit),
            "missed": sorted(gold - returned),
            "noise": sorted(returned - gold)}


def extract_returned(payload, task_type):
    """Project Trail-Code callers JSON onto the gold file-set semantics."""
    returned = set()
    for match in payload.get("matches", []):
        if task_type == "defs":
            path = match.get("symbol", {}).get("path")
            if path:
                returned.add(_norm(path))
        else:
            for hit in match.get("hits", []):
                if hit.get("relation") not in {
                        "calls", "references", "implements", "extends"}:
                    continue
                path = hit.get("path")
                if path:
                    returned.add(_norm(path))
    returned.discard("")
    return returned


def run_trail_query(trail_cli, graph, repo, symbol):
    cmd = ["node", str(trail_cli), "--dir", str(graph), "callers", symbol,
           "--json", "--no-refresh"]
    env = dict(os.environ)
    env["DO_NOT_TRACK"] = "1"
    start = time.perf_counter()
    proc = subprocess.run(
        cmd, cwd=str(repo), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=30)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    if proc.returncode != 0:
        return {"matches": []}, "trail rc %d: %s" % (
            proc.returncode, proc.stderr.strip()[:160]), elapsed_ms
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        return {"matches": []}, "trail output unparsed", elapsed_ms
    return payload, None, elapsed_ms


def _macro(values):
    return round(sum(values) / len(values), 3) if values else 0.0


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(REPO_ROOT))
    parser.add_argument("--trail-cli", default=str(DEFAULT_TRAIL))
    parser.add_argument("--graph", default=str(DEFAULT_GRAPH))
    parser.add_argument("--cost-metadata", default=None,
                        help="optional curated cost/integrability JSON")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    out_path = Path(args.out) if args.out else None
    if out_path and out_path.exists():
        print(json.dumps({"ok": False,
                          "error": "output exists - refusing overwrite",
                          "path": str(out_path)}, indent=1))
        return 2

    trail_cli = Path(args.trail_cli)
    graph = Path(args.graph)
    if not trail_cli.is_file():
        print(json.dumps({"ok": False,
                          "error": "trail cli missing",
                          "path": str(trail_cli)}, indent=1))
        return 2
    if not graph.is_dir():
        print(json.dumps({"ok": False,
                          "error": "trail graph missing",
                          "path": str(graph)}, indent=1))
        return 2

    bench = json.loads(
        (EVAL_DIR / "bench.json").read_text(encoding="utf-8"))

    node = subprocess.run(["node", "--version"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          timeout=10)
    package_path = trail_cli.parents[2] / "package.json"
    package = {}
    if package_path.is_file():
        package = json.loads(package_path.read_text(encoding="utf-8"))

    rows = []
    totals = {"p": [], "r": [], "lat": []}
    for task in bench["tasks"]:
        gold = {_norm(item) for item in task["gold_files"]}
        payload, err, elapsed_ms = run_trail_query(
            trail_cli, graph, args.repo, task["symbol"])
        returned = extract_returned(payload, task["type"])
        arm = score(returned, gold)
        arm["query_latency_ms"] = elapsed_ms
        if err:
            arm["error"] = err
        rows.append({"id": task["id"], "type": task["type"],
                     "symbol": task["symbol"], "trail_code": arm})
        totals["p"].append(arm["precision"])
        totals["r"].append(arm["recall"])
        totals["lat"].append(elapsed_ms)

    report = {
        "ok": True,
        "bench_version": bench["version"],
        "tool": {
            "id": "trail-code",
            "package": package.get("name", "@trailhq/trail-code"),
            "version": package.get("version", "unknown"),
            "license": package.get("license", "unknown"),
            "node": node.stdout.strip() if node.returncode == 0 else "unknown",
        },
        "telemetry": {
            "do_not_track": "1",
            "query_refresh": "disabled with --no-refresh",
            "deep_summaries": "not used",
            "trail_init": "not run",
        },
        "adapter_semantics": {
            "defs": "matches[].symbol.path only",
            "refs": "matches[].hits[].path only; definitions and import edges excluded because gold measures usage files",
        },
        "tasks": rows,
        "aggregate": {
            "macro_precision": _macro(totals["p"]),
            "macro_recall": _macro(totals["r"]),
            "mean_query_latency_ms": round(_macro(totals["lat"]), 1),
            "max_query_latency_ms": round(max(totals["lat"]), 1)
            if totals["lat"] else 0.0,
        },
        "reproduction": {
            "harness": ".devin/evals/codegraph/bench_trail_code.py",
            "install": "npm install @trailhq/trail-code@0.30.5 --ignore-scripts in an isolated scratch prefix",
            "build": "node <trail.js> --dir <scratch-graph> build -e .py --no-gitignore --no-ignore",
            "run": "python .devin/evals/codegraph/bench_trail_code.py --graph <scratch-graph> --cost-metadata .devin/evals/codegraph/trail-code-cost-20261209.json --out <new-report>",
        },
        "limitations": [
            "external package and graph live in scratch, not distributed runtime resources",
            "refs recall is limited by Trail-Code graph edges and by the file-set projection",
            "upstream marketing claims are not evidence; only this local gold report counts",
        ],
    }
    if args.cost_metadata:
        cost_path = Path(args.cost_metadata)
        report["cost"] = json.loads(cost_path.read_text(encoding="utf-8"))

    text = json.dumps(report, indent=1)
    if out_path:
        out_path.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
