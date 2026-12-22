#!/usr/bin/env python3
"""hook-cost-report - summarize hook runner latency and context cost.

Reads `.devin/ledgers/metrics.jsonl` hookrun records and reports inner
per-script timing separately from Python process startup. Budget breaches are
warnings in this report only; hook runtime behavior is unchanged.
"""
import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("hook-cost-report")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_METRICS = ROOT / ".devin" / "ledgers" / "metrics.jsonl"
DEFAULT_BUDGETS = ROOT / "data" / "hook-cost-budgets.json"

# Legacy rows predate entry_point attribution. These exact script-list
# signatures are the consolidated entry points already present in metrics.
_LEGACY_ENTRYPOINTS = {
    ("PreToolUse",
     "destructive-gate.py,architecture-gate.py,check-ai-signature.py,"
     "check-push-green.py,validate-tool-args.py,no-em-dash.py,laya-guard.py"):
        "pre-exec-guard.py",
    ("PreToolUse",
     "architecture-gate.py,validate-tool-args.py,no-em-dash.py,"
     "ledger-time-claims.py,check-ai-signature.py,validate-mermaid.py"):
        "pre-write-guard.py",
    ("PreToolUse",
     "architecture-gate.py,validate-tool-args.py,no-em-dash.py,"
     "ledger-time-claims.py"):
        "pre-write-guard.py",
    ("PostToolUse", "dep-audit-gate.py,post-exec.py,untrusted-content-gate.py"):
        "post-exec-guard.py",
    ("PostToolUse", "post-exec.py,untrusted-content-gate.py"):
        "post-exec-guard.py",
    ("PostToolUse", "dep-audit-gate.py,post-exec.py"):
        "post-exec-guard.py",
    ("PostToolUse", "dep-audit-gate.py"):
        "post-exec-guard.py",
    ("PostToolUse", "post-exec.py"):
        "post-exec-guard.py",
    ("PostToolUse", ""):
        "post-exec-guard.py",
    ("UserPromptSubmit",
     "constraint-pinning.py,behavioral-nudge.py,memory-retrieval.py,"
     "skill-picker.py,compact-gate.py,token-saver.py"):
        "user-prompt.py",
    ("SessionStart", "constraint-pinning.py,context-budget.py,hook-drift.py"):
        "session-start.py",
    ("Stop",
     "check-ai-signature.py,refine-review-prompt.py,memory-stop.py,"
     "no-em-dash.py,rl-resume-detect.py,decision-queue.py"):
        "stop-guard.py",
    ("PostToolUse",
     "silent-error-review.py,context-pressure.py,compact-gate.py,"
     "memory-post-exec.py,gh-pr-assignee.py,stuck-detect.py,git-diff-stat.py"):
        "post-exec.py",
    ("PostToolUse",
     "silent-error-review.py,context-pressure.py,compact-gate.py,"
     "memory-post-exec.py,gh-pr-assignee.py,stuck-detect.py,git-diff-stat.py,"
     "output-evidence-hook.py"):
        "post-exec.py",
    ("PostToolUse",
     "memory-post-edit.py,compact-gate.py,file-size-guard.py,"
     "design-lint-gate.py"):
        "post-write-guard.py",
}


def _num(value, default=0.0):
    try:
        if isinstance(value, bool):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _clean_num(value):
    if value is None:
        return None
    value = float(value)
    if value.is_integer():
        return int(value)
    return round(value, 2)


def _percentile(values, pct):
    if not values:
        return None
    xs = sorted(float(v) for v in values)
    pos = (len(xs) - 1) * (pct / 100.0)
    low = int(pos)
    high = min(low + 1, len(xs) - 1)
    frac = pos - low
    return xs[low] * (1.0 - frac) + xs[high] * frac


def _dist(values):
    if not values:
        return {"p50": None, "p95": None, "max": None, "mean": None}
    return {
        "p50": _clean_num(_percentile(values, 50)),
        "p95": _clean_num(_percentile(values, 95)),
        "max": _clean_num(max(values)),
        "mean": _clean_num(sum(values) / len(values)),
    }


def _context_dist(values, samples):
    out = _dist(values)
    out["total"] = _clean_num(sum(values)) if values else 0
    out["samples"] = samples
    return out


def _parse_since(text):
    if text is None or text in ("", "all"):
        return None
    m = re.fullmatch(r"(\d+)([smhdw])", str(text).strip().lower())
    if not m:
        raise ValueError(
            "--since must be all or an integer plus s, m, h, d, or w")
    amount = int(m.group(1))
    scale = {
        "s": 1,
        "m": 60,
        "h": 3600,
        "d": 86400,
        "w": 604800,
    }[m.group(2)]
    return time.time() - amount * scale


def _load_metrics(path, cutoff, include_test=False):
    result = {
        "rows": [],
        "rows_seen": 0,
        "rows_malformed": 0,
        "hookrun_rows": 0,
        "test_rows_excluded": 0,
        "empty_reason": "",
    }
    if not path.is_file():
        result["empty_reason"] = "metrics_file_missing"
        return result
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        result["empty_reason"] = "metrics_file_unreadable"
        return result
    for line in lines:
        if not line.strip():
            continue
        result["rows_seen"] += 1
        try:
            row = json.loads(line)
        except ValueError:
            result["rows_malformed"] += 1
            continue
        if not isinstance(row, dict) or row.get("event") != "hookrun":
            continue
        result["hookrun_rows"] += 1
        if cutoff is not None and _num(row.get("t"), 0.0) < cutoff:
            continue
        if row.get("test") is True and not include_test:
            result["test_rows_excluded"] += 1
            continue
        result["rows"].append(row)
    if not result["rows"]:
        if result["test_rows_excluded"]:
            result["empty_reason"] = "only_test_rows_in_window"
        elif result["hookrun_rows"]:
            result["empty_reason"] = "no_hookrun_rows_in_window"
        else:
            result["empty_reason"] = "metrics_file_has_no_hookrun_rows"
    return result


def _entry_point(row):
    ep = row.get("entry_point")
    if isinstance(ep, str) and ep:
        return ep
    key = (str(row.get("hook_event") or ""), str(row.get("scripts") or ""))
    if key in _LEGACY_ENTRYPOINTS:
        return _LEGACY_ENTRYPOINTS[key]
    event = key[0] or "unknown-event"
    return "legacy-unattributed:" + event


_POST_EXEC_CHILD_SCRIPT_LISTS = {
    "silent-error-review.py,context-pressure.py,compact-gate.py,"
    "memory-post-exec.py,gh-pr-assignee.py,stuck-detect.py,git-diff-stat.py",
    "silent-error-review.py,context-pressure.py,compact-gate.py,"
    "memory-post-exec.py,gh-pr-assignee.py,stuck-detect.py,git-diff-stat.py,"
    "output-evidence-hook.py",
}

_POST_EXEC_OUTER_SCRIPT_LISTS = {
    "dep-audit-gate.py,post-exec.py,untrusted-content-gate.py",
    "post-exec.py,untrusted-content-gate.py",
    "dep-audit-gate.py,post-exec.py",
    "post-exec.py",
}


def _legacy_post_exec_child(row):
    return (str(row.get("hook_event") or "") == "PostToolUse"
            and _entry_point(row) == "post-exec.py"
            and str(row.get("scripts") or "") in _POST_EXEC_CHILD_SCRIPT_LISTS)


def _legacy_post_exec_outer(row):
    return (str(row.get("hook_event") or "") == "PostToolUse"
            and _entry_point(row) == "post-exec-guard.py"
            and str(row.get("scripts") or "") in _POST_EXEC_OUTER_SCRIPT_LISTS)


def _infer_legacy_nested(rows):
    """Infer adjacent, correlated pre-schema nested row indexes.

    Explicit nested values are never changed and input rows are not mutated.
    Inference is conservative: the child row must immediately precede a
    post-exec-guard row, both rows must carry compatible payload metadata
    when present, and the outer duration must bound the child duration within
    integer-millisecond noise.
    """
    inferred = set()
    for index in range(len(rows) - 1):
        row = rows[index]
        outer = rows[index + 1]
        if "nested" in row or not _legacy_post_exec_child(row):
            continue
        if not _legacy_post_exec_outer(outer):
            continue
        delta = _num(outer.get("t"), 0.0) - _num(row.get("t"), 0.0)
        if delta < 0 or delta > 2:
            continue
        if (_num(outer.get("duration_ms"), 0.0) + 5
                < _num(row.get("duration_ms"), 0.0)):
            continue
        inner_meta = row.get("payload_meta")
        outer_meta = outer.get("payload_meta")
        if (isinstance(inner_meta, dict) and isinstance(outer_meta, dict)
                and inner_meta != outer_meta):
            continue
        inferred.add(index)
    return inferred


def _script_rows(row):
    stats = row.get("script_stats")
    if isinstance(stats, dict) and stats:
        out = []
        timings = row.get("timings_ms") if isinstance(row.get("timings_ms"), dict) else {}
        for name, stat in stats.items():
            if not isinstance(stat, dict):
                continue
            merged = dict(stat)
            if "ms" not in merged:
                merged["ms"] = timings.get(name, 0)
            out.append((str(name), merged, True))
        return out
    timings = row.get("timings_ms") if isinstance(row.get("timings_ms"), dict) else {}
    return [(str(name), {"ms": ms}, False) for name, ms in timings.items()]


def _new_acc():
    return {
        "count": 0,
        "latencies": [],
        "quick_latencies": [],
        "contexts": [],
        "context_samples": 0,
        "tokens": [],
        "blocks": 0,
        "block_samples": 0,
        "quick_count": 0,
        "quick_samples": 0,
    }


def _finish_acc(acc):
    count = acc["count"]
    quick_samples = acc["quick_samples"]
    block_samples = acc["block_samples"]
    return {
        "count": count,
        "latency_ms": _dist(acc["latencies"]),
        "quick_exit_latency_ms": _dist(acc["quick_latencies"]),
        "context_bytes": _context_dist(acc["contexts"], acc["context_samples"]),
        "context_tokens_est": _context_dist(acc["tokens"], acc["context_samples"]),
        "blocks": acc["blocks"] if block_samples else 0,
        "block_rate": _clean_num(acc["blocks"] / block_samples) if block_samples else None,
        "block_attribution_samples": block_samples,
        "quick_exit_rate": _clean_num(acc["quick_count"] / quick_samples) if quick_samples else None,
        "quick_exit_samples": quick_samples,
    }


def _accumulate(rows, inferred_nested=None):
    inferred_nested = inferred_nested or set()
    entries = {}
    scripts = {}
    dims = {
        "events": Counter(),
        "payload_events": Counter(),
        "runner_events": Counter(),
        "tools": Counter(),
        "payload_states": Counter(),
        "file_exts": Counter(),
        "entry_points": Counter(),
    }
    for index, row in enumerate(rows):
        ep = _entry_point(row)
        is_nested = row.get("nested") is True or index in inferred_nested
        if not is_nested:
            eacc = entries.setdefault(ep, _new_acc())
            eacc["count"] += 1
            eacc["latencies"].append(_num(row.get("duration_ms"), 0.0))
            if _num(row.get("exit_code"), 0.0) == 2:
                eacc["blocks"] += 1
            eacc["block_samples"] += 1
            dims["events"][str(row.get("hook_event") or "unknown")] += 1
            if row.get("runner_event"):
                dims["runner_events"][str(row.get("runner_event"))] += 1
            dims["entry_points"][ep] += 1

            meta = row.get("payload_meta")
            if isinstance(meta, dict):
                if meta.get("event"):
                    dims["payload_events"][str(meta.get("event"))] += 1
                if meta.get("tool_name"):
                    dims["tools"][str(meta.get("tool_name"))] += 1
                if meta.get("state"):
                    dims["payload_states"][str(meta.get("state"))] += 1
                if meta.get("file_ext"):
                    dims["file_exts"][str(meta.get("file_ext"))] += 1

        row_context = 0
        row_tokens = 0
        row_instrumented = False
        row_quick = True
        for name, stat, instrumented in _script_rows(row):
            sacc = scripts.setdefault(name, _new_acc())
            sacc["count"] += 1
            latency = _num(stat.get("ms"), 0.0)
            sacc["latencies"].append(latency)
            if instrumented:
                row_instrumented = True
                ctx_bytes = _num(stat.get("context_bytes"), 0.0)
                ctx_tokens = _num(stat.get("context_tokens_est"), 0.0)
                row_context += ctx_bytes
                row_tokens += ctx_tokens
                sacc["contexts"].append(ctx_bytes)
                sacc["tokens"].append(ctx_tokens)
                sacc["context_samples"] += 1
                sacc["block_samples"] += 1
                if stat.get("blocked") is True:
                    sacc["blocks"] += 1
                quick = stat.get("quick_exit") is True
                sacc["quick_samples"] += 1
                if quick:
                    sacc["quick_count"] += 1
                    sacc["quick_latencies"].append(latency)
                else:
                    row_quick = False
            else:
                row_quick = False
        entry_instrumented = (
            row_instrumented or row.get("cost_schema") == 1
            or isinstance(row.get("script_stats"), dict))
        if isinstance(row.get("entry_quick_exit"), bool):
            row_quick = row.get("entry_quick_exit")
        if not is_nested and entry_instrumented:
            eacc["contexts"].append(row_context)
            eacc["tokens"].append(row_tokens)
            eacc["context_samples"] += 1
            eacc["quick_samples"] += 1
            if row_quick:
                eacc["quick_count"] += 1
                eacc["quick_latencies"].append(_num(row.get("duration_ms"), 0.0))
    return entries, scripts, dims


def _load_budgets(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, str(exc)
    if not isinstance(data, dict):
        return None, "budget file is not a JSON object"
    return data, ""


def _warn(scope, name, metric, value, budget, samples):
    return {
        "level": "warning",
        "scope": scope,
        "name": name,
        "metric": metric,
        "value": _clean_num(value),
        "budget": _clean_num(budget),
        "samples": samples,
        "message": "{} {} {} exceeds warning budget {} ({} samples)".format(
            scope, name, metric, _clean_num(budget), samples),
    }


def _evaluate_budgets(entries, scripts, budgets):
    if not isinstance(budgets, dict):
        return []
    defaults = budgets.get("defaults") if isinstance(budgets.get("defaults"), dict) else {}
    min_samples = int(_num(defaults.get("min_samples"), 1.0)) or 1
    warnings = []

    entry_budgets = budgets.get("entry_points")
    if not isinstance(entry_budgets, dict):
        entry_budgets = {}
    for name, acc in sorted(entries.items()):
        if acc["count"] < min_samples:
            continue
        cfg = entry_budgets.get(name)
        if not isinstance(cfg, dict):
            cfg = {}
        budget = _num(cfg.get("p95_ms"), _num(defaults.get("entry_p95_ms"), 0.0))
        p95 = _percentile(acc["latencies"], 95)
        if budget > 0 and p95 is not None and p95 > budget:
            warnings.append(_warn(
                "entry_point", name, "p95_ms", p95, budget, acc["count"]))

    script_budgets = budgets.get("scripts")
    if not isinstance(script_budgets, dict):
        script_budgets = {}
    for name, acc in sorted(scripts.items()):
        if acc["count"] < min_samples:
            continue
        cfg = script_budgets.get(name)
        if not isinstance(cfg, dict):
            cfg = {}
        budget = _num(cfg.get("p95_ms"), _num(defaults.get("script_p95_ms"), 0.0))
        p95 = _percentile(acc["latencies"], 95)
        if budget > 0 and p95 is not None and p95 > budget:
            warnings.append(_warn(
                "script", name, "p95_ms", p95, budget, acc["count"]))

        quick_budget = _num(
            cfg.get("quick_exit_p95_ms"),
            _num(defaults.get("quick_exit_p95_ms"), 0.0))
        quick_p95 = _percentile(acc["quick_latencies"], 95)
        if (quick_budget > 0 and len(acc["quick_latencies"]) >= min_samples
                and quick_p95 is not None and quick_p95 > quick_budget):
            warnings.append(_warn(
                "script", name, "quick_exit_p95_ms", quick_p95,
                quick_budget, len(acc["quick_latencies"])))

        ctx_budget = _num(
            cfg.get("context_bytes_p95"),
            _num(defaults.get("context_bytes_p95"), 0.0))
        ctx_p95 = _percentile(acc["contexts"], 95)
        if (ctx_budget > 0 and acc["context_samples"] >= min_samples
                and ctx_p95 is not None and ctx_p95 > ctx_budget):
            warnings.append(_warn(
                "script", name, "context_bytes_p95", ctx_p95,
                ctx_budget, acc["context_samples"]))

        ctx_max_budget = _num(
            cfg.get("context_bytes_max"),
            _num(defaults.get("context_bytes_max"), 0.0))
        if (ctx_max_budget > 0 and acc["context_samples"] >= min_samples
                and acc["contexts"]
                and max(acc["contexts"]) > ctx_max_budget):
            warnings.append(_warn(
                "script", name, "context_bytes_max", max(acc["contexts"]),
                ctx_max_budget, acc["context_samples"]))
    return warnings


def build_report(rows, budgets, meta):
    inferred_nested = _infer_legacy_nested(rows)
    nested_inferred_rows = len(inferred_nested)
    entries_acc, scripts_acc, dims = _accumulate(rows, inferred_nested)
    warnings = _evaluate_budgets(entries_acc, scripts_acc, budgets)
    entry_points = {
        name: _finish_acc(acc) for name, acc in sorted(entries_acc.items())}
    scripts = {
        name: _finish_acc(acc) for name, acc in sorted(scripts_acc.items())}
    data_status = "populated" if rows else "empty"
    nested_rows = sum(
        1 for index, row in enumerate(rows)
        if row.get("nested") is True or index in inferred_nested)
    report = {
        "ok": True,
        "status": "ok",
        "data_status": data_status,
        "empty_reason": "" if rows else meta.get("empty_reason", "no_data"),
        "metrics_path": meta.get("metrics_path", ""),
        "since": meta.get("since", ""),
        "rows_seen": meta.get("rows_seen", 0),
        "rows_malformed": meta.get("rows_malformed", 0),
        "hookrun_rows": meta.get("hookrun_rows", 0),
        "test_rows_excluded": meta.get("test_rows_excluded", 0),
        "rows_used": len(rows),
        "entry_rows": len(rows) - nested_rows,
        "nested_rows": nested_rows,
        "nested_inferred_rows": nested_inferred_rows,
        "boot_timing_included": False,
        "timing_scope": "inner hook runner and per-script wall time only",
        "quick_exit_definition": (
            "script emitted no hook protocol effect; payload_meta event, "
            "tool, state, and file extension distinguish matcher fast "
            "paths from silent scans"),
        "context_attribution_note": (
            "entry point context is authoritative for injected bytes; "
            "nested aggregator rows can also show the same bytes at a "
            "pass-through boundary"),
        "entry_points": entry_points,
        "scripts": scripts,
        "dimensions": {
            key: dict(counter) for key, counter in dims.items()},
        "budget_status": "warn" if warnings else (
            "pass" if isinstance(budgets, dict) else "unavailable"),
        "warnings": warnings,
    }
    if not isinstance(budgets, dict):
        report["budget_error"] = meta.get("budget_error", "budget file unavailable")
    return report


def _text_report(report):
    if report["data_status"] == "empty":
        return "hook-cost-report: empty ({})\n".format(report["empty_reason"])
    lines = [
        "hook-cost-report: {} rows ({} entry, {} nested), since={}, boot timing excluded".format(
            report["rows_used"], report["entry_rows"], report["nested_rows"],
            report["since"]),
        "",
        "entry points:",
    ]
    for name, item in report["entry_points"].items():
        lat = item["latency_ms"]
        lines.append(
            "  {} count={} p50={}ms p95={}ms max={}ms block_rate={} ctx_p95={}B".format(
                name, item["count"], lat["p50"], lat["p95"], lat["max"],
                item["block_rate"], item["context_bytes"]["p95"]))
    lines.append("")
    lines.append("inner scripts:")
    for name, item in report["scripts"].items():
        lat = item["latency_ms"]
        lines.append(
            "  {} count={} p50={}ms p95={}ms max={}ms block_rate={} ctx_p95={}B quick={}".format(
                name, item["count"], lat["p50"], lat["p95"], lat["max"],
                item["block_rate"], item["context_bytes"]["p95"],
                item["quick_exit_rate"]))
    if report["warnings"]:
        lines.append("")
        lines.append("budget warnings:")
        for warning in report["warnings"]:
            lines.append("  " + warning["message"])
    return "\n".join(lines) + "\n"


def _error_payload(message):
    return {"ok": False, "status": "error", "error": message}


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Summarize hook latency and injected context cost")
    parser.add_argument("--since", default="7d",
                        help="window: all or integer plus s, m, h, d, w")
    parser.add_argument("--metrics", default=str(DEFAULT_METRICS),
                        help="metrics.jsonl path")
    parser.add_argument("--budgets", default=str(DEFAULT_BUDGETS),
                        help="budget JSON path")
    parser.add_argument("--include-test", action="store_true",
                        help="include pytest-origin rows tagged by emit_metric")
    parser.add_argument("--json", action="store_true",
                        help="emit envelope v2 JSON")
    args = parser.parse_args(argv)

    try:
        cutoff = _parse_since(args.since)
    except ValueError as exc:
        payload = _error_payload(str(exc))
        if args.json:
            print(_dumps(payload, indent=1, ensure_ascii=False))
        else:
            print(str(exc), file=sys.stderr)
        return 2

    metrics_path = Path(args.metrics)
    loaded = _load_metrics(
        metrics_path, cutoff, include_test=args.include_test)
    budgets, budget_error = _load_budgets(Path(args.budgets))
    meta = {
        "metrics_path": str(metrics_path),
        "since": args.since,
        "rows_seen": loaded["rows_seen"],
        "rows_malformed": loaded["rows_malformed"],
        "hookrun_rows": loaded["hookrun_rows"],
        "test_rows_excluded": loaded["test_rows_excluded"],
        "empty_reason": loaded["empty_reason"],
        "budget_error": budget_error,
    }
    report = build_report(loaded["rows"], budgets, meta)
    if args.json:
        print(_dumps(report, indent=1, ensure_ascii=False))
    else:
        sys.stdout.write(_text_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
