"""Subprocess contract tests for scripts/ratchet-gate.py.

The gate is a manual/CI checker, not a hook. These tests use temporary
projects so every write/refresh path is observed through real CLI invocations.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ratchet-gate.py"
PY = sys.executable


def _write_lines(path, count):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join("line {}\n".format(i) for i in range(count)),
        encoding="utf-8")


def _metric(name, baseline, direction="decrease", **extra):
    metric = {
        "name": name,
        "collector": "file-lines",
        "path": "src/legacy.py",
        "direction": direction,
        "owner": "legacy-owner",
    }
    if baseline is not None:
        metric["baseline"] = baseline
    metric.update(extra)
    return metric


def _write_config(root, metrics):
    config = root / ".devin" / "ratchets.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps({
        "version": 1,
        "metrics": metrics,
    }, indent=2) + "\n", encoding="utf-8")
    return config


def _run_gate(root, *args):
    return subprocess.run(
        [PY, str(SCRIPT), *args],
        cwd=str(root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20)


def _payload(proc):
    assert proc.stdout, proc.stderr
    return json.loads(proc.stdout)


def _config_data(root):
    return json.loads((root / ".devin" / "ratchets.json").read_text(
        encoding="utf-8"))


def _ledger_entries(root):
    path = root / ".devin" / "ledgers" / "ratchet-gate.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(
        encoding="utf-8").splitlines() if line.strip()]


def _file_project(tmp_path, lines, baseline, direction="decrease"):
    _write_lines(tmp_path / "src" / "legacy.py", lines)
    _write_config(tmp_path, [_metric("legacy-lines", baseline, direction)])
    return tmp_path


def test_worsened_file_lines_fail_and_do_not_rewrite(tmp_path):
    _file_project(tmp_path, lines=4, baseline=3)

    proc = _run_gate(tmp_path, "--check")

    assert proc.returncode == 1, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["status"] == "fail"
    row = obj["metrics"][0]
    assert row["result"] == "worsened"
    assert row["baseline"] == 3
    assert row["current"] == 4
    assert row["delta"] == 1
    assert _config_data(tmp_path)["metrics"][0]["baseline"] == 3
    assert _ledger_entries(tmp_path) == []


def test_update_never_rewrites_a_regression(tmp_path):
    _file_project(tmp_path, lines=4, baseline=3)

    proc = _run_gate(tmp_path, "--update")

    assert proc.returncode == 1
    obj = _payload(proc)
    assert obj["metrics"][0]["result"] == "worsened"
    assert obj["metrics"][0]["baseline_updated"] is False
    assert _config_data(tmp_path)["metrics"][0]["baseline"] == 3
    assert _ledger_entries(tmp_path) == []


def test_update_lowers_improvements_even_when_another_metric_fails(tmp_path):
    _write_lines(tmp_path / "src" / "legacy.py", 3)
    _write_lines(tmp_path / "src" / "other.py", 4)
    improved = _metric("legacy-lines", 5)
    regressed = _metric(
        "other-lines", 3, path="src/other.py")
    _write_config(tmp_path, [improved, regressed])

    proc = _run_gate(tmp_path, "--update")

    assert proc.returncode == 1
    metrics = _config_data(tmp_path)["metrics"]
    assert metrics[0]["baseline"] == 3
    assert metrics[1]["baseline"] == 3
    entries = _ledger_entries(tmp_path)
    assert len(entries) == 1
    assert [entry["metric"] for entry in entries[0]["entries"]] == [
        "legacy-lines"]


def test_unchanged_file_lines_pass_with_envelope_v2(tmp_path):
    _file_project(tmp_path, lines=3, baseline=3)

    proc = _run_gate(tmp_path, "--check")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["ok"] is True
    assert obj["status"] == "pass"
    assert obj["api_version"] == 2
    assert obj["meta"]["answered_by"]["wrapper"] == "ratchet-gate"
    assert obj["metrics"][0]["result"] == "unchanged"


def test_improvement_check_passes_and_update_lowers_baseline(tmp_path):
    _file_project(tmp_path, lines=3, baseline=5)

    check = _run_gate(tmp_path, "--check")
    assert check.returncode == 0, check.stderr
    check_obj = _payload(check)
    assert check_obj["metrics"][0]["result"] == "improved"
    assert _config_data(tmp_path)["metrics"][0]["baseline"] == 5

    update = _run_gate(tmp_path, "--update")
    assert update.returncode == 0, update.stderr
    update_obj = _payload(update)
    row = update_obj["metrics"][0]
    assert row["result"] == "improved"
    assert row["baseline"] == 5
    assert row["new_baseline"] == 3
    assert row["baseline_updated"] is True
    saved_metric = _config_data(tmp_path)["metrics"][0]
    assert saved_metric["baseline"] == 3
    assert "_ratchet_old_baseline" not in saved_metric

    entries = _ledger_entries(tmp_path)
    assert len(entries) == 1
    assert entries[0]["event"] == "ratchet_baseline_update"
    assert entries[0]["mode"] == "update"
    assert entries[0]["entries"] == [{
        "metric": "legacy-lines",
        "owner": "legacy-owner",
        "direction": "decrease",
        "old_baseline": 5,
        "new_baseline": 3,
        "changed": True,
    }]


def test_refresh_is_explicit_rebaseline_and_leaves_ledger_entry(tmp_path):
    _file_project(tmp_path, lines=5, baseline=3)

    check = _run_gate(tmp_path, "--check")
    assert check.returncode == 1
    assert _config_data(tmp_path)["metrics"][0]["baseline"] == 3

    refresh = _run_gate(tmp_path, "--refresh")
    assert refresh.returncode == 0, refresh.stderr
    obj = _payload(refresh)
    assert obj["ok"] is True
    assert obj["metrics"][0]["result"] == "worsened"
    assert obj["metrics"][0]["baseline_updated"] is True
    assert _config_data(tmp_path)["metrics"][0]["baseline"] == 5

    entries = _ledger_entries(tmp_path)
    assert len(entries) == 1
    assert entries[0]["mode"] == "refresh"
    assert entries[0]["entries"][0]["old_baseline"] == 3
    assert entries[0]["entries"][0]["new_baseline"] == 5
    assert entries[0]["entries"][0]["changed"] is True


def test_missing_baseline_fails_check_and_refresh_initializes_it(tmp_path):
    _file_project(tmp_path, lines=4, baseline=None)

    check = _run_gate(tmp_path, "--check")
    assert check.returncode == 1
    obj = _payload(check)
    assert obj["metrics"][0]["result"] == "missing_baseline"
    assert "baseline" not in _config_data(tmp_path)["metrics"][0]

    refresh = _run_gate(tmp_path, "--refresh")
    assert refresh.returncode == 0, refresh.stderr
    assert _config_data(tmp_path)["metrics"][0]["baseline"] == 4
    entries = _ledger_entries(tmp_path)
    assert entries[-1]["mode"] == "refresh"
    assert entries[-1]["entries"][0]["old_baseline"] is None
    assert entries[-1]["entries"][0]["new_baseline"] == 4


def test_command_collector_accepts_stable_numeric_count(tmp_path):
    helper = tmp_path / "emit_count.py"
    helper.write_text("import sys\nprint(sys.argv[1])\n", encoding="utf-8")
    metric = _metric("lint-violations", 7, collector="command", path=None)
    metric.pop("path")
    metric["command"] = [PY, str(helper), "7"]
    _write_config(tmp_path, [metric])

    proc = _run_gate(tmp_path, "--check")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    row = obj["metrics"][0]
    assert row["collector"] == "command"
    assert row["current"] == 7
    assert row["result"] == "unchanged"


def test_command_collector_rejects_non_numeric_stdout(tmp_path):
    helper = tmp_path / "emit_count.py"
    helper.write_text("print('7 violations')\n", encoding="utf-8")
    metric = _metric("lint-violations", 7, collector="command", path=None)
    metric.pop("path")
    metric["command"] = [PY, str(helper)]
    _write_config(tmp_path, [metric])

    proc = _run_gate(tmp_path, "--check")

    assert proc.returncode == 2
    obj = _payload(proc)
    assert obj["ok"] is False
    assert obj["status"] == "error"
    assert obj["metrics"][0]["result"] == "error"
    assert "numeric literal" in obj["metrics"][0]["error"]


def test_increase_direction_updates_upward_only_in_improvement_direction(tmp_path):
    helper = tmp_path / "emit_count.py"
    helper.write_text("print(8)\n", encoding="utf-8")
    metric = _metric(
        "resolved-todos", 5, direction="increase",
        collector="command", path=None)
    metric.pop("path")
    metric["command"] = [PY, str(helper)]
    _write_config(tmp_path, [metric])

    proc = _run_gate(tmp_path, "--update")

    assert proc.returncode == 0, proc.stderr
    obj = _payload(proc)
    assert obj["metrics"][0]["result"] == "improved"
    assert obj["metrics"][0]["new_baseline"] == 8
    assert _config_data(tmp_path)["metrics"][0]["baseline"] == 8
