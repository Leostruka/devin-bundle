"""memory-stop SessionEnd shallow distillation: today's memory/agent
refinement entries become pending devin-memory proposals (ADR-02 loop
closure). High precision by construction - entries are already curated
lessons; volume capped; keys idempotent; fail-open always."""
import importlib.util
import io
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "memory-stop.py"
spec = importlib.util.spec_from_file_location("memory_stop", SCRIPT)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)

WRAPPER = Path(__file__).resolve().parents[1] / "extensions" / "devin-memory" / "wrapper.py"
TODAY = datetime.now().isoformat(timespec="seconds")


def _entry(cid, ctype="memory", status="applied", ts=None, change="lesson text"):
    return {
        "id": cid, "timestamp": ts or TODAY, "type": ctype, "target": "x",
        "action": "created", "change": change, "evidence": "exec: some proof",
        "vf": "", "session": "s", "status": status, "outcome": None, "class": "INV",
    }


def _setup_project(tmp_path, entries):
    project = tmp_path / "proj"
    (project / ".devin").mkdir(parents=True)
    log = project / ".devin" / "refinements.log.jsonl"
    with open(log, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return project


def _run_hook(tmp_path, monkeypatch, project):
    # Pin the hook clock to the import-time TODAY used for entry timestamps.
    # Without this the hook evaluates date.today() at runtime, so a CI run
    # crossing midnight UTC collects entries stamped "yesterday" and the
    # freshness filter excludes them (latent flake, probed 2026-12-30).
    fixed_date = datetime.fromisoformat(TODAY).date()

    class _FixedDate:
        @staticmethod
        def today():
            return fixed_date

    monkeypatch.setattr(hook, "date", _FixedDate)
    state = tmp_path / "state"
    monkeypatch.setenv("DEVIN_PROJECT_DIR", str(project))
    monkeypatch.setenv("LOCALAPPDATA", str(state))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    monkeypatch.chdir(project)
    err = io.StringIO()
    payload = {"hookEventName": "SessionEnd", "reason": "test", "session_id": "t"}
    with patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
         patch.object(sys, "stderr", err), pytest.raises(SystemExit) as e:
        hook.main()
    return e.value.code, err.getvalue(), state


def _pending_count(state, project):
    env = dict(os.environ, LOCALAPPDATA=str(state), XDG_STATE_HOME=str(state))
    proc = subprocess.run(
        [sys.executable, str(WRAPPER), "--json", "status"],
        cwd=project, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=10)
    data = json.loads(proc.stdout)
    return (data.get("result") or {}).get("pending", 0)


def test_todays_memory_entries_become_pending_proposals(tmp_path, monkeypatch):
    project = _setup_project(tmp_path, [_entry("C1"), _entry("C2", ctype="agent")])
    code, err, state = _run_hook(tmp_path, monkeypatch, project)
    assert code == 0
    assert _pending_count(state, project) == 2
    assert "proposed" in err


def test_old_entries_and_wrong_types_excluded(tmp_path, monkeypatch):
    entries = [
        _entry("C1", ts="2020-01-01T00:00:00"),
        _entry("C2", ctype="script"),
        _entry("C3", status="rolled-back"),
    ]
    project = _setup_project(tmp_path, entries)
    code, err, state = _run_hook(tmp_path, monkeypatch, project)
    assert code == 0
    assert _pending_count(state, project) == 0


def test_cap_three_per_session(tmp_path, monkeypatch):
    entries = [_entry("C%d" % i) for i in range(1, 6)]
    project = _setup_project(tmp_path, entries)
    code, err, state = _run_hook(tmp_path, monkeypatch, project)
    assert code == 0
    assert _pending_count(state, project) == 3


def test_second_run_is_idempotent(tmp_path, monkeypatch):
    project = _setup_project(tmp_path, [_entry("C1")])
    _run_hook(tmp_path, monkeypatch, project)
    code, err, state = _run_hook(tmp_path, monkeypatch, project)
    assert code == 0
    assert _pending_count(state, project) == 1


def test_missing_log_is_silent_success(tmp_path, monkeypatch):
    project = tmp_path / "empty"
    project.mkdir()
    code, err, state = _run_hook(tmp_path, monkeypatch, project)
    assert code == 0


def test_hook_never_blocks_on_wrapper_failure(tmp_path, monkeypatch):
    project = _setup_project(tmp_path, [_entry("C1")])
    monkeypatch.setenv("DEVIN_PROJECT_DIR", str(project))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "nonexistent-deep-path"))
    monkeypatch.chdir(project)
    err = io.StringIO()
    payload = {"hookEventName": "SessionEnd", "reason": "test"}
    with patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
         patch.object(sys, "stderr", err), pytest.raises(SystemExit) as e:
        hook.main()
    assert e.value.code == 0
