"""Hook cost budget instrumentation and report contract tests.

Seams under test: `_hookrun.run()` metric records and the
`scripts/hook-cost-report.py` JSON CLI. Budgets are report warnings only;
these tests pin attribution shape, empty-data behavior, and fast-path cost.
"""
import io
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, "scripts")
import _hookrun  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "scripts" / "hook-cost-report.py"
PY = sys.executable


def test_hookrun_metric_records_context_and_quick_exit(monkeypatch, capsys):
    captured = []
    context = "alphé"
    outputs = {
        "ctx.py": (0, json.dumps({
            "hookSpecificOutput": {"additionalContext": context}
        }), ""),
        "quiet.py": (0, "", ""),
    }
    monkeypatch.setattr(
        _hookrun, "_run_one", lambda name, payload, payload_text=None: outputs[name])
    monkeypatch.setattr(
        _hookrun, "emit_metric",
        lambda *args, **kwargs: captured.append(kwargs))
    monkeypatch.setattr(sys, "argv", ["pre-write-guard.py"])

    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "write",
        "tool_input": {"file_path": "src/x.py", "content": "print(1)"},
    }
    rc = _hookrun.run(["ctx.py", "quiet.py"], payload, event="PreToolUse")

    assert rc == 0
    assert captured, "hookrun must emit one metric record"
    rec = captured[0]
    assert rec["entry_point"] == "pre-write-guard.py"
    assert rec["runner_event"] == "PreToolUse"
    assert rec["timings_ms"].keys() == {"ctx.py", "quiet.py"}
    assert rec["payload_meta"]["state"] == "ok"
    assert rec["payload_meta"]["event"] == "PreToolUse"
    assert rec["payload_meta"]["tool_name"] == "write"
    assert rec["payload_meta"]["tool_input_type"] == "dict"
    assert rec["payload_meta"]["file_ext"] == ".py"
    assert rec["payload_meta"]["payload_chars"] == len(json.dumps(payload))
    serialized = json.dumps(rec)
    assert "src/x.py" not in serialized
    assert "print(1)" not in serialized

    ctx = rec["script_stats"]["ctx.py"]
    assert ctx["context_chars"] == 5
    assert ctx["context_bytes"] == len(context.encode("utf-8"))
    assert ctx["context_tokens_est"] == 2
    assert ctx["quick_exit"] is False
    assert ctx["fired"] is True

    quiet = rec["script_stats"]["quiet.py"]
    assert quiet["context_chars"] == 0
    assert quiet["context_bytes"] == 0
    assert quiet["context_tokens_est"] == 0
    assert quiet["quick_exit"] is True
    assert quiet["fired"] is False
    capsys.readouterr()


def test_exit2_counts_as_blocked_even_without_json(monkeypatch, capsys):
    captured = []
    monkeypatch.setattr(
        _hookrun, "_run_one", lambda name, payload, payload_text=None: (2, "", ""))
    monkeypatch.setattr(
        _hookrun, "emit_metric",
        lambda *args, **kwargs: captured.append(kwargs))
    rc = _hookrun.run(["deny.py"], {
        "hook_event_name": "PreToolUse", "tool_name": "exec",
        "tool_input": {"command": "true"},
    }, event="PreToolUse")
    assert rc == 2
    stat = captured[0]["script_stats"]["deny.py"]
    assert stat["blocked"] is True
    assert stat["fired"] is True
    assert stat["quick_exit"] is False
    capsys.readouterr()


FAST_PROBE = '''
import json
import sys


def main():
    try:
        data = json.load(sys.stdin)
    except (ValueError, EOFError):
        sys.exit(0)
    if not isinstance(data, dict):
        sys.exit(0)
    if data.get("hook_event_name") != "PreToolUse":
        sys.exit(0)
    if data.get("tool_name") != "write":
        sys.exit(0)
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        sys.exit(0)
    if not str(tool_input.get("file_path", "")).endswith(".py"):
        sys.exit(0)
    print(json.dumps({
        "hookSpecificOutput": {"additionalContext": "probe fired"}
    }))
'''


def _install_fast_probe(tmp_path, monkeypatch):
    (tmp_path / "fast-probe.py").write_text(FAST_PROBE, encoding="utf-8")
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(_hookrun, "SCRIPTS_DIR", str(tmp_path))


def _run_probe(monkeypatch, capsys, payload, payload_state=None):
    captured = []
    monkeypatch.setattr(
        _hookrun, "emit_metric",
        lambda *args, **kwargs: captured.append(kwargs))
    monkeypatch.setattr(sys, "argv", ["pre-write-guard.py"])
    kwargs = {}
    if payload_state is not None:
        kwargs["payload_state"] = payload_state
    rc = _hookrun.run(["fast-probe.py"], payload,
                      event=payload.get("hook_event_name"), **kwargs)
    out = capsys.readouterr().out
    return rc, out, captured[0]["script_stats"]["fast-probe.py"], captured[0]


@pytest.mark.parametrize("case,payload,payload_state", [
    ("irrelevant-file-type", {
        "hook_event_name": "PreToolUse", "tool_name": "write",
        "tool_input": {"file_path": "notes.txt", "content": "x"},
    }, None),
    ("unrelated-tool", {
        "hook_event_name": "PreToolUse", "tool_name": "exec",
        "tool_input": {"command": "cat x.py"},
    }, None),
    ("malformed-payload", {}, "invalid_json"),
    ("non-matching-event", {
        "hook_event_name": "Stop", "tool_name": "write",
        "tool_input": {"file_path": "x.py", "content": "x"},
    }, None),
])
def test_synthetic_fast_paths_stay_cheap(
        tmp_path, monkeypatch, capsys, case, payload, payload_state):
    _install_fast_probe(tmp_path, monkeypatch)
    samples = []
    for _ in range(5):
        rc, out, stat, rec = _run_probe(
            monkeypatch, capsys, payload, payload_state)
        assert rc == 0, case
        assert out == "", case
        assert stat["quick_exit"] is True, case
        assert stat["fired"] is False, case
        assert stat["silent"] is True, case
        samples.append(stat["ms"])
    assert sorted(samples)[len(samples) // 2] < 50, (case, samples)
    if case == "malformed-payload":
        assert rec["payload_meta"]["state"] == "invalid_json"


def test_hookrun_serializes_payload_once_per_batch(
        tmp_path, monkeypatch, capsys):
    _install_fast_probe(tmp_path, monkeypatch)
    monkeypatch.setattr(
        _hookrun, "emit_metric", lambda *args, **kwargs: None)
    monkeypatch.setattr(sys, "argv", ["post-exec.py"])
    real_dumps = json.dumps
    calls = []

    def counting_dumps(*args, **kwargs):
        calls.append(1)
        return real_dumps(*args, **kwargs)

    monkeypatch.setattr(json, "dumps", counting_dumps)
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "echo hook batch"},
        "large_output": "x" * 10000,
    }
    rc = _hookrun.run(
        ["fast-probe.py", "fast-probe.py", "fast-probe.py"],
        payload, event="PreToolUse")
    assert rc == 0
    assert len(calls) == 1
    capsys.readouterr()


def test_hookrun_main_malformed_json_marks_payload_state(
        tmp_path, monkeypatch, capsys):
    _install_fast_probe(tmp_path, monkeypatch)
    captured = []
    monkeypatch.setattr(
        _hookrun, "emit_metric",
        lambda *args, **kwargs: captured.append(kwargs))
    monkeypatch.setattr(sys, "argv", ["pre-write-guard.py"])
    monkeypatch.setattr(sys, "stdin", io.StringIO("{not-json"))
    with pytest.raises(SystemExit) as exc:
        _hookrun.main(["fast-probe.py"], event="PreToolUse")
    assert exc.value.code == 0
    rec = captured[0]
    assert rec["payload_meta"]["state"] == "invalid_json"
    assert rec["script_stats"]["fast-probe.py"]["quick_exit"] is True
    capsys.readouterr()


def test_nested_hookrun_metric_is_marked(tmp_path, monkeypatch, capsys):
    _install_fast_probe(tmp_path, monkeypatch)
    (tmp_path / "post-exec.py").write_text(
        "import _hookrun\n"
        "def main():\n"
        "    _hookrun.main(['fast-probe.py'], event='PostToolUse')\n",
        encoding="utf-8")
    captured = []
    monkeypatch.setattr(
        _hookrun, "emit_metric",
        lambda *args, **kwargs: captured.append(kwargs))
    monkeypatch.setattr(sys, "argv", ["post-exec-guard.py"])
    payload = {
        "hook_event_name": "PostToolUse", "tool_name": "exec",
        "tool_input": {"command": "true"},
    }
    rc = _hookrun.run(["post-exec.py"], payload, event="PostToolUse")
    assert rc == 0
    assert len(captured) == 2
    assert captured[0]["entry_point"] == "post-exec.py"
    assert captured[0]["nested"] is True
    assert captured[1]["entry_point"] == "post-exec-guard.py"
    assert captured[1]["nested"] is False
    capsys.readouterr()


def test_synthetic_probe_matching_input_is_real_work(
        tmp_path, monkeypatch, capsys):
    _install_fast_probe(tmp_path, monkeypatch)
    rc, out, stat, _rec = _run_probe(monkeypatch, capsys, {
        "hook_event_name": "PreToolUse", "tool_name": "write",
        "tool_input": {"file_path": "x.py", "content": "print(1)"},
    })
    assert rc == 0
    assert "probe fired" in out
    assert stat["quick_exit"] is False
    assert stat["fired"] is True
    assert stat["context_bytes"] == len("probe fired".encode("utf-8"))


def _write_rows(path, rows):
    path.write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _run_report(metrics_path, *extra):
    return subprocess.run(
        [PY, str(REPORT), "--metrics", str(metrics_path),
         "--since", "7d", "--json", *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(ROOT), timeout=20)


def _script_stat(ms, context_bytes=0, quick=True, blocked=False):
    return {
        "ms": ms,
        "exit_code": 2 if blocked else 0,
        "stdout_bytes": context_bytes,
        "stderr_bytes": 0,
        "json_lines": 1 if context_bytes or blocked else 0,
        "context_chars": context_bytes,
        "context_bytes": context_bytes,
        "context_tokens_est": (context_bytes + 3) // 4,
        "decision": "block" if blocked else "",
        "blocked": blocked,
        "updated_input": False,
        "fired": bool(context_bytes or blocked),
        "quick_exit": quick,
        "silent": not context_bytes and not blocked,
    }


def _row(duration, stats, entry="pre-write-guard.py", exit_code=0, t=None):
    return {
        "t": int(time.time()) if t is None else t,
        "event": "hookrun",
        "entry_point": entry,
        "hook_event": "PreToolUse",
        "scripts": ",".join(stats),
        "duration_ms": duration,
        "exit_code": exit_code,
        "timings_ms": {k: v["ms"] for k, v in stats.items()},
        "script_stats": stats,
        "payload_meta": {
            "state": "ok", "event": "PreToolUse", "tool_name": "write",
            "tool_input_type": "dict",
            "file_ext": ".py", "command_chars": 0,
        },
    }


def test_report_text_output_names_since_window(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    _write_rows(metrics, [_row(10, {"fast.py": _script_stat(4)})])

    proc = subprocess.run(
        [PY, str(REPORT), "--metrics", str(metrics), "--since", "1h"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(ROOT), timeout=20)

    assert proc.returncode == 0, proc.stderr
    first = (proc.stdout.splitlines() or [""])[0]
    assert "since=1h" in first


def test_report_aggregates_entry_and_inner_script_metrics(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    rows = [
        _row(10, {
            "fast.py": _script_stat(4),
            "ctx.py": _script_stat(6, 100, quick=False),
        }),
        _row(20, {
            "fast.py": _script_stat(5),
            "ctx.py": _script_stat(15, 100, quick=False, blocked=True),
        }, exit_code=2),
        {
            "t": int(time.time()), "event": "hookrun",
            "hook_event": "PreToolUse",
            "scripts": "legacy.py", "duration_ms": 12, "exit_code": 0,
            "timings_ms": {"legacy.py": 12},
        },
    ]
    _write_rows(metrics, rows)

    proc = _run_report(metrics)
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["ok"] is True
    assert obj["status"] == "ok"
    assert obj["api_version"] == 2
    assert obj["meta"]["answered_by"]["wrapper"] == "hook-cost-report"
    manifest_version = json.loads(
        (ROOT / "manifest.json").read_text(encoding="utf-8"))["version"]
    assert obj["meta"]["answered_by"]["bundle"] == manifest_version
    assert obj["data_status"] == "populated"
    assert obj["boot_timing_included"] is False

    entry = obj["entry_points"]["pre-write-guard.py"]
    assert entry["count"] == 2
    assert entry["latency_ms"]["p50"] == 15
    assert entry["latency_ms"]["p95"] == 19.5
    assert entry["latency_ms"]["max"] == 20
    assert entry["blocks"] == 1
    assert entry["block_rate"] == 0.5
    assert entry["context_bytes"]["total"] == 200

    fast = obj["scripts"]["fast.py"]
    assert fast["count"] == 2
    assert fast["latency_ms"]["p50"] == 4.5
    assert fast["quick_exit_rate"] == 1.0
    ctx = obj["scripts"]["ctx.py"]
    assert ctx["context_bytes"]["total"] == 200
    assert ctx["context_bytes"]["p50"] == 100
    assert ctx["block_rate"] == 0.5

    legacy = obj["scripts"]["legacy.py"]
    assert legacy["count"] == 1
    assert legacy["latency_ms"]["max"] == 12
    assert legacy["context_bytes"]["samples"] == 0
    assert legacy["quick_exit_rate"] is None


def test_report_nested_rows_inform_scripts_not_entrypoints(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    outer = _row(40, {"post-exec.py": _script_stat(35)},
                 entry="post-exec-guard.py")
    nested = _row(35, {"silent-error-review.py": _script_stat(5)},
                  entry="post-exec.py")
    nested["nested"] = True
    for row in (outer, nested):
        row["hook_event"] = "PostToolUse"
        row["payload_meta"]["event"] = "PostToolUse"
    _write_rows(metrics, [outer, nested])

    proc = _run_report(metrics)
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["rows_used"] == 2
    assert obj["entry_rows"] == 1
    assert obj["nested_rows"] == 1
    assert list(obj["entry_points"]) == ["post-exec-guard.py"]
    assert obj["dimensions"]["entry_points"] == {"post-exec-guard.py": 1}
    assert obj["scripts"]["post-exec.py"]["count"] == 1
    assert obj["scripts"]["silent-error-review.py"]["count"] == 1


def _post_exec_child_scripts(include_output_evidence=True):
    scripts = [
        "silent-error-review.py", "context-pressure.py", "compact-gate.py",
        "memory-post-exec.py", "gh-pr-assignee.py", "stuck-detect.py",
        "git-diff-stat.py",
    ]
    if include_output_evidence:
        scripts.append("output-evidence-hook.py")
    return ",".join(scripts)


def _post_exec_rows_without_attribution(include_output_evidence=True):
    child_scripts = _post_exec_child_scripts(include_output_evidence)
    child_stats = {
        name: _script_stat(5) for name in child_scripts.split(",")}
    nested = _row(35, child_stats, entry="post-exec.py", t=1000)
    nested.pop("entry_point")
    nested.pop("nested", None)
    outer_stats = {
        "dep-audit-gate.py": _script_stat(2),
        "post-exec.py": _script_stat(35),
        "untrusted-content-gate.py": _script_stat(2),
    }
    outer = _row(40, outer_stats, entry="post-exec-guard.py", t=1000)
    outer.pop("entry_point")
    outer.pop("nested", None)
    for row in (nested, outer):
        row["hook_event"] = "PostToolUse"
        row["payload_meta"]["event"] = "PostToolUse"
    return nested, outer


@pytest.mark.parametrize("include_output_evidence", [True, False])
def test_report_infers_only_correlated_unmarked_nested_rows(
        tmp_path, include_output_evidence):
    metrics = tmp_path / "metrics.jsonl"
    nested, outer = _post_exec_rows_without_attribution(
        include_output_evidence)
    _write_rows(metrics, [nested, outer])

    proc = _run_report(metrics, "--since", "all")
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["rows_used"] == 2
    assert obj["entry_rows"] == 1
    assert obj["nested_rows"] == 1
    assert obj["nested_inferred_rows"] == 1
    assert list(obj["entry_points"]) == ["post-exec-guard.py"]
    assert obj["scripts"]["post-exec.py"]["count"] == 1
    assert obj["scripts"]["silent-error-review.py"]["count"] == 1


def test_build_report_legacy_inference_is_idempotent():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "hook_cost_report", REPORT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    nested, outer = _post_exec_rows_without_attribution()
    rows = [nested, outer]

    first = mod.build_report(rows, {}, {})
    second = mod.build_report(rows, {}, {})

    assert first["nested_inferred_rows"] == 1
    assert second["nested_inferred_rows"] == 1
    assert first["nested_rows"] == second["nested_rows"] == 1
    assert rows[0].get("nested") is not True


def test_report_does_not_infer_uncorrelated_unmarked_child_row(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    nested, _outer = _post_exec_rows_without_attribution()
    _write_rows(metrics, [nested])

    proc = _run_report(metrics, "--since", "all")
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["rows_used"] == 1
    assert obj["entry_rows"] == 1
    assert obj["nested_rows"] == 0
    assert obj["nested_inferred_rows"] == 0
    assert list(obj["entry_points"]) == ["post-exec.py"]


def test_report_excludes_pytest_rows_by_default(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    operational = _row(10, {"fast.py": _script_stat(4)})
    suite = _row(90, {"slow.py": _script_stat(90)})
    suite["test"] = True
    _write_rows(metrics, [operational, suite])

    proc = _run_report(metrics)
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["rows_used"] == 1
    assert obj["test_rows_excluded"] == 1
    assert obj["entry_points"]["pre-write-guard.py"]["count"] == 1
    assert obj["entry_points"]["pre-write-guard.py"]["latency_ms"]["max"] == 10

    proc = _run_report(metrics, "--include-test")
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["rows_used"] == 2
    assert obj["test_rows_excluded"] == 0
    assert obj["entry_points"]["pre-write-guard.py"]["count"] == 2


def test_report_all_test_rows_empty_reason_is_explicit(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    suite = _row(90, {"slow.py": _script_stat(90)})
    suite["test"] = True
    _write_rows(metrics, [suite])

    proc = _run_report(metrics)
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["rows_used"] == 0
    assert obj["test_rows_excluded"] == 1
    assert obj["data_status"] == "empty"
    assert obj["empty_reason"] == "only_test_rows_in_window"


def test_report_counts_empty_script_list_as_instrumented_quick_exit(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    row = _row(2, {}, entry="post-exec-guard.py")
    row["cost_schema"] = 1
    row["entry_quick_exit"] = True
    _write_rows(metrics, [row])

    proc = _run_report(metrics)
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    entry = obj["entry_points"]["post-exec-guard.py"]
    assert entry["count"] == 1
    assert entry["quick_exit_rate"] == 1.0
    assert entry["quick_exit_latency_ms"]["p50"] == 2


def test_report_empty_metrics_is_explicit_and_successful(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    metrics.write_text("", encoding="utf-8")
    proc = _run_report(metrics)
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["ok"] is True
    assert obj["data_status"] == "empty"
    assert obj["empty_reason"] == "metrics_file_has_no_hookrun_rows"
    assert obj["entry_points"] == {}
    assert obj["scripts"] == {}
    assert obj["warnings"] == []


def test_report_missing_metrics_is_explicit_and_successful(tmp_path):
    proc = _run_report(tmp_path / "absent.jsonl")
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["ok"] is True
    assert obj["data_status"] == "empty"
    assert obj["empty_reason"] == "metrics_file_missing"


def test_budget_waits_for_metric_specific_quick_samples(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    rows = []
    for _ in range(20):
        rows.append({
            "t": int(time.time()), "event": "hookrun",
            "entry_point": "pre-write-guard.py",
            "hook_event": "PreToolUse", "scripts": "mixed.py",
            "duration_ms": 5, "exit_code": 0,
            "timings_ms": {"mixed.py": 5},
        })
    for _ in range(7):
        rows.append(_row(80, {
            "mixed.py": _script_stat(80, 0, quick=True),
        }))
    _write_rows(metrics, rows)

    proc = _run_report(metrics)
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert not any(
        w["scope"] == "script" and w["name"] == "mixed.py"
        and w["metric"] == "quick_exit_p95_ms"
        for w in obj["warnings"])


def test_budget_flags_slow_noisy_fixture_but_not_quick_exit(tmp_path):
    metrics = tmp_path / "metrics.jsonl"
    rows = [
        _row(130, {
            "slow-noisy.py": _script_stat(120, 5000, quick=False),
        }) for _ in range(20)]
    rows += [
        _row(90, {
            "slow-quick.py": _script_stat(80, 0, quick=True),
        }) for _ in range(20)]
    rows.append(_row(8, {
        "quick.py": _script_stat(5, 0, quick=True),
    }))
    _write_rows(metrics, rows)

    proc = _run_report(metrics)
    assert proc.returncode == 0, proc.stderr
    obj = json.loads(proc.stdout)
    assert obj["budget_status"] == "warn"
    slow_warnings = [
        w for w in obj["warnings"]
        if w["scope"] == "script" and w["name"] == "slow-noisy.py"]
    assert any(w["metric"] == "p95_ms" for w in slow_warnings)
    assert any(w["metric"] == "context_bytes_p95" for w in slow_warnings)
    assert any(
        w["scope"] == "script" and w["name"] == "slow-quick.py"
        and w["metric"] == "quick_exit_p95_ms"
        for w in obj["warnings"])
    assert not any(
        w["scope"] == "script" and w["name"] == "quick.py"
        for w in obj["warnings"])
