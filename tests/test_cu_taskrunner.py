"""Tests for the detached cu task runner + trace store."""

import json
import os
import subprocess
import sys
import threading
import time

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(REPO, "extensions", "computer-use", "cu_taskrunner.py")


def _cli(*args, timeout=20):
    return subprocess.run([sys.executable, RUNNER, *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          cwd=REPO)


@pytest.fixture
def store(monkeypatch, tmp_path):
    """Redirect the trace store to tmp."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("cu_taskrunner", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "STORE", str(tmp_path / "cu_tasks"))
    return mod


def _wait_terminal(store, tid, timeout=60):
    deadline = time.time() + timeout
    st = None
    while time.time() < deadline:
        st = store.status(tid)
        if st and st["state"] in ("done", "failed", "stopped"):
            break
        time.sleep(0.3)
    return st


def test_start_status_done(store):
    tid = store.start([sys.executable, "-c", "print('hello')"])
    assert len(tid) == 12
    st = _wait_terminal(store, tid)
    assert st["state"] == "done", st
    assert st["ended"] is not None
    with open(os.path.join(store.STORE, tid, "stdout.log"),
              encoding="utf-8") as f:
        assert "hello" in f.read()


def test_failed_returncode(store):
    tid = store.start([sys.executable, "-c", "import sys; sys.exit(3)"])
    st = _wait_terminal(store, tid)
    assert st["state"] == "failed", st
    assert st["returncode"] == 3


@pytest.mark.skipif(os.name != "nt", reason="Windows reader/writer replace lock")
def test_exec_status_write_survives_reader_lock(store):
    tid = "0123456789ab"
    os.makedirs(store._trace_dir(tid), exist_ok=True)
    store._write_status(tid, {
        "trace_id": tid, "state": "queued",
        "command": [sys.executable, "-c", "import sys; sys.exit(3)"],
        "pid": None, "started": time.time(), "ended": None,
        "returncode": None})
    status_path = os.path.join(store._trace_dir(tid), "status.json")
    with open(status_path, encoding="utf-8"):
        worker = threading.Thread(
            target=store._exec,
            args=(tid, [sys.executable, "-c", "import sys; sys.exit(3)"]))
        worker.start()
        time.sleep(0.4)
    worker.join(timeout=20)
    assert not worker.is_alive()
    st = store.status(tid)
    assert st["state"] == "failed", st
    assert st["returncode"] == 3


def test_stop_running_task(store):
    # Short bounded sleeper: enough to observe "running", self-terminates
    # quickly if stop() or the test itself fails (no minute-long stray).
    tid = store.start([sys.executable, "-c", "import time; time.sleep(20)"])
    try:
        # 45s not 15s: CI runners under full xdist load have starved the
        # runner thread past the window (observed windows-py3.14, pid never
        # assigned). The test asserts stop() semantics, not spawn latency,
        # so a wider observation window weakens nothing.
        deadline = time.time() + 45
        st = None
        while time.time() < deadline:
            st = store.status(tid)
            if st and st["state"] == "running":
                break
            time.sleep(0.2)
        assert st["state"] == "running", st
        res = store.stop(tid)
        assert res["state"] == "stopped"
        assert store.status(tid)["state"] == "stopped"
    finally:
        store.stop(tid)  # no-op if already terminal; reaps on failure


def test_trace_id_traversal_rejected(store):
    """status/stop/_trace_dir must not let trace_id escape the store."""
    for bad in ("../", "../../outside", "..\\win", "a/b", "deadbeef000Z",
                "deadbeef0000/../x", "", None, "deadbeef0000 "):
        assert store.status(bad) is None
        res = store.stop(bad)
        assert res == {"error": "no such trace_id"}
    with pytest.raises(ValueError):
        store._trace_dir("../escape")
    # a planted status.json outside the store stays untouched
    outside = os.path.join(os.path.dirname(store.STORE), "victim")
    os.makedirs(outside, exist_ok=True)
    assert store.status("../victim") is None


def test_trace_dir_containment(store):
    d = store._trace_dir("0123456789ab")
    assert os.path.dirname(os.path.realpath(d)) == os.path.realpath(store.STORE)


def test_list_and_missing(store):
    assert store.status("deadbeef0000") is None
    tid = store.start([sys.executable, "-c", "pass"])
    ids = [t["trace_id"] for t in store.list_tasks()]
    assert tid in ids


def test_cli_surface(tmp_path):
    p = _cli("start", "--", sys.executable, "-c", "print(1)")
    assert p.returncode == 0
    tid = p.stdout.strip()
    assert len(tid) == 12
    p = _cli("stop", tid)  # may already be done; both fine
    assert p.returncode == 0
    p = _cli("status", "nosuchid")
    assert p.returncode == 1
    p = _cli("status", "../")  # traversal must not escape the store
    assert p.returncode == 1
    p = _cli("stop", "../x")
    assert p.returncode == 0 and "no such trace_id" in p.stdout
    p = _cli("list")
    assert p.returncode == 0
    json.loads(p.stdout)


def test_exec_retries_transient_spawn_failure(store, monkeypatch):
    """Windows spawn fails transiently under CI xdist load: one OSError
    from Popen must not doom the task - bounded retry absorbs it.
    _exec runs in a spawned subprocess, so drive it in-process here."""
    import subprocess as sp
    real_popen = sp.Popen
    calls = {"n": 0}

    def FlakyPopen(*a, **kw):
        inner = "_exec" not in (a[0] if a else [])
        if inner and calls["n"] == 0:
            calls["n"] += 1
            raise OSError(1455, "paging file too small (simulated CI contention)")
        return real_popen(*a, **kw)

    monkeypatch.setattr(sp, "Popen", FlakyPopen)
    tid = "0123456789ab"
    os.makedirs(store._trace_dir(tid), exist_ok=True)
    store._write_status(tid, {
        "trace_id": tid, "state": "queued", "command": [], "pid": None,
        "started": time.time(), "ended": None, "returncode": None})
    store._exec(tid, [sys.executable, "-c", "print('recovered')"])
    st = store.status(tid)
    assert st["state"] == "done", st
    assert calls["n"] == 1, "transient failure was not exercised"
