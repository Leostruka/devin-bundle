"""Windows process-liveness regressions for owned daemon pidfiles."""
import ctypes
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cu_load  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LAYA_DIR = ROOT / "extensions" / "laya-tools"
if str(LAYA_DIR) not in sys.path:
    sys.path.insert(0, str(LAYA_DIR))

cu_browser = cu_load.load("cu_browser")
cu_env = cu_load.load("cu_env")
terminal_cli = cu_load.load("terminal")
browser_cli = cu_load.load("browser")
session_dispatch = cu_load.load("cu_session_dispatch")

import laya_client  # noqa: E402


def _load_compact_gate():
    spec = importlib.util.spec_from_file_location(
        "compact_gate_script", ROOT / "scripts" / "compact-gate.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


compact_gate = _load_compact_gate()


def _exited_pid_with_open_handle(code="pass"):
    proc = subprocess.Popen([sys.executable, "-c", code])
    access = 0x1000 | 0x00100000
    handle = ctypes.windll.kernel32.OpenProcess(access, False, proc.pid)
    assert handle, "probe must hold the process object open"
    proc.wait(timeout=5)
    return proc.pid, handle


def _close_handle(handle):
    ctypes.windll.kernel32.CloseHandle(handle)


def _running_python():
    return subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"])


def _stop_process(proc):
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process-handle semantics")
@pytest.mark.parametrize("probe", [
    ("cu_browser", cu_browser._pid_alive),
    ("laya_client", laya_client._pid_alive),
    ("compact_gate", compact_gate._pid_alive),
], ids=lambda row: row[0])
def test_pid_alive_false_for_exited_process_with_open_handle(probe):
    _, pid_alive = probe
    pid, handle = _exited_pid_with_open_handle()
    try:
        assert pid_alive(pid) is False
    finally:
        _close_handle(handle)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process-handle semantics")
@pytest.mark.parametrize("module_name,info_name,path_name", [
    ("terminal", "_daemon_info", "DAEMON_PATH"),
    ("browser", "_events_info", "EVENTS_PATH"),
    ("cu_session_dispatch", "_daemon_info", "DAEMON_PATH"),
])
def test_daemon_info_rejects_exited_process_with_open_handle(
        module_name, info_name, path_name, tmp_path, monkeypatch):
    mod = {
        "terminal": terminal_cli,
        "browser": browser_cli,
        "cu_session_dispatch": session_dispatch,
    }[module_name]
    pid, handle = _exited_pid_with_open_handle()
    pidfile = tmp_path / "daemon.json"
    pidfile.write_text(json.dumps({
        "pid": pid, "port": 1, "auth_token": "x", "session": "s",
    }), encoding="utf-8")
    monkeypatch.setattr(mod, path_name, str(pidfile))
    try:
        assert getattr(mod, info_name)() is None
    finally:
        _close_handle(handle)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process-handle semantics")
def test_pid_alive_true_for_running_process():
    proc = _running_python()
    try:
        for label, pid_alive in (
                ("cu_browser", cu_browser._pid_alive),
                ("laya_client", laya_client._pid_alive),
                ("compact_gate", compact_gate._pid_alive)):
            assert pid_alive(proc.pid) is True, label
    finally:
        _stop_process(proc)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process-handle semantics")
@pytest.mark.parametrize("module_name,info_name,path_name", [
    ("terminal", "_daemon_info", "DAEMON_PATH"),
    ("browser", "_events_info", "EVENTS_PATH"),
    ("cu_session_dispatch", "_daemon_info", "DAEMON_PATH"),
])
def test_daemon_info_accepts_running_process(
        module_name, info_name, path_name, tmp_path, monkeypatch):
    mod = {
        "terminal": terminal_cli,
        "browser": browser_cli,
        "cu_session_dispatch": session_dispatch,
    }[module_name]
    proc = _running_python()
    pidfile = tmp_path / "daemon.json"
    pidfile.write_text(json.dumps({
        "pid": proc.pid, "port": 1, "auth_token": "x", "session": "s",
    }), encoding="utf-8")
    monkeypatch.setattr(mod, path_name, str(pidfile))
    try:
        info = getattr(mod, info_name)()
        assert info is not None and info["pid"] == proc.pid
    finally:
        _stop_process(proc)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process-handle semantics")
def test_cu_env_exit_code_259_is_not_alive():
    pid, handle = _exited_pid_with_open_handle(
        "import sys; sys.exit(259)")
    try:
        assert cu_env._pid_alive(pid) is False
    finally:
        _close_handle(handle)
