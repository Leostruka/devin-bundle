"""Persistent owned sessions: a loopback daemon holds spawned
subprocesses across CLI invocations.

Same daemon shape as computer-use terminal_sessions: JSONL
one-request-per-connection on 127.0.0.1:0, atomic pidfile, idle TTL
exit. Sessions are pipe-backed (no PTY); each child tree is bound to a
Windows Job Object / POSIX process group via sc_process so daemon death
kills every owned child.

Envelope {daemon_token, generation, op, arg}: wrong or missing token
and foreign generation are rejected before dispatch. `ping` is the
only token-less op. Per-session ops must also match the session id and
its random token.
"""

import json
import os
import socket
import subprocess
import sys
import time

import sc_contract as contract
import sc_process
import sc_sessions_server as _server
from sc_sessions_server import (
    IDLE_TTL_S,
    MAX_LINE,
    PIDFILE,
    _SEND_MAX,
    _SESSION_KEYS,
    _atomic_write,
    _stream_provider,
)


def daemon_main(pidfile=None, idle_ttl_s=None):
    if pidfile is None:
        pidfile = PIDFILE
    if idle_ttl_s is None:
        idle_ttl_s = IDLE_TTL_S
    return _server.daemon_main(pidfile, idle_ttl_s)


# --- client surface ----------------------------------------------------

def _read_pidfile():
    try:
        with open(PIDFILE, encoding="utf-8") as fh:
            d = json.load(fh)
        if (isinstance(d, dict) and isinstance(d.get("pid"), int)
                and isinstance(d.get("port"), int)):
            return d
    except Exception:
        pass  # fail-soft: cleanup; preserve primary error
    return None


def _pid_alive(pid):
    try:
        if os.name == "nt":
            import ctypes
            h = ctypes.windll.kernel32.OpenProcess(
                0x1000 | 0x00100000, False, pid)
            if not h:
                return False
            try:
                signaled = ctypes.windll.kernel32.WaitForSingleObject(h, 0) == 0
            finally:
                ctypes.windll.kernel32.CloseHandle(h)
            return not signaled
        os.kill(pid, 0)
        # A zombie (dead child never waitpid'ed) still answers signal-0.
        # waitpid reaps it only if it is ours; ChildProcessError means a
        # foreign process — kill() already proved it exists.
        try:
            if os.waitpid(pid, os.WNOHANG)[0] == pid:
                return False
        except OSError:
            pass
        return True
    except Exception:
        return False


def _rpc(port, env, timeout=30):
    try:
        s = socket.create_connection(("127.0.0.1", port),
                                     timeout=timeout)
        with s:
            s.sendall(json.dumps(env).encode() + b"\n")
            data = b""
            while not data.endswith(b"\n"):
                if len(data) > MAX_LINE:
                    return {"ok": False, "error": "response too large"}
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
        return json.loads(data.decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": f"sessions daemon: {exc}"}


def _authed(op, arg=None, session=None, timeout=30):
    """Build an authenticated envelope from pidfile or session dict."""
    d = _read_pidfile()
    if session is not None:
        # Fail closed before any socket IO: a session dict is bound to
        # the daemon generation that spawned it. If the pidfile is gone
        # or names a different generation, the stored port is stale (or
        # foreign) — never connect to it.
        if d is None or d.get("generation") != session["generation"]:
            return {"ok": False, "status": "rejected",
                    "error": "stale daemon generation"}
        port, gen, tok = d["port"], d["generation"], \
            session["daemon_token"]
    else:
        if d is None:
            return {"ok": False, "error": "sessions daemon not running"}
        port, gen, tok = d["port"], d.get("generation"), \
            d.get("daemon_token")
    env = {"op": op, "arg": arg or {},
           "generation": gen, "daemon_token": tok}
    return _rpc(port, env, timeout=timeout)


def _valid_session(session):
    """Required keys before any socket IO; returns an error dict or None."""
    if not isinstance(session, dict):
        return {"ok": False, "status": "rejected",
                "error": "invalid session dict"}
    for key in _SESSION_KEYS:
        if key not in session:
            return {"ok": False, "status": "rejected",
                    "error": f"session missing key: {key}"}
    if (not isinstance(session["id"], str)
            or not isinstance(session["token"], str)
            or not isinstance(session["generation"], str)
            or not isinstance(session["daemon_token"], str)
            or isinstance(session["pid"], bool)
            or not isinstance(session["pid"], int)):
        return {"ok": False, "status": "rejected",
                "error": "invalid session dict"}
    return None


def start_daemon():
    """Start the sessions daemon; no-op if a live one answers ping.

    A pidfile whose pid is alive but unreachable is never deleted or
    respawned over — that would orphan a live daemon's sessions.
    """
    # Alive-but-unreachable may mean mid-shutdown: the daemon acks stop,
    # then closes the socket, reaps sessions, and removes the pidfile
    # last. Wait for it instead of orphaning a live daemon or racing its
    # pidfile; a different generation appearing means a new daemon won
    # the race — ping that one.
    deadline = time.time() + 15
    while True:
        d = _read_pidfile()
        if d is not None and _pid_alive(d["pid"]):
            r = _rpc(d["port"], {"op": "ping"}, timeout=5)
            if r.get("ok"):
                return {"ok": True, "started": False,
                        "daemon": {"pid": d["pid"], "port": d["port"],
                                   "generation": d.get("generation")}}
            if time.time() >= deadline:
                return {"ok": False,
                        "error": "daemon busy or unresponsive"}
            time.sleep(0.1)
            continue
        if d is not None:
            try:  # stale pidfile: dead pid
                os.remove(PIDFILE)
            except OSError:
                pass
        break
    kw = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
          "stdin": subprocess.DEVNULL, "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        kw["start_new_session"] = True
    subprocess.Popen([sys.executable,
                      os.path.abspath(__file__), "--daemon",
                      PIDFILE, str(IDLE_TTL_S)], **kw)
    deadline = time.time() + 5
    while time.time() < deadline:
        d = _read_pidfile()
        if d is not None:
            if not _pid_alive(d["pid"]):
                time.sleep(0.05)
                continue
            r = _rpc(d["port"], {"op": "ping"}, timeout=5)
            if r.get("ok"):
                return {"ok": True, "started": True,
                        "daemon": {"pid": d["pid"], "port": d["port"],
                                   "generation": d.get("generation")}}
        time.sleep(0.05)
    return {"ok": False, "error": "daemon did not write pidfile"}


def daemon_status():
    d = _read_pidfile()
    if d is None or not _pid_alive(d["pid"]):
        if d is not None:
            try:
                os.remove(PIDFILE)
            except OSError:
                pass
        return {"ok": True, "running": False, "generation": None,
                "daemon": None, "sessions": 0}
    r = _authed("status")
    if not r.get("ok"):
        return {"ok": True, "running": False, "generation": None,
                "daemon": None, "sessions": 0}
    return {"ok": True, "running": True,
            "generation": r.get("generation"),
            "daemon": {"pid": d["pid"], "port": d["port"],
                       "generation": d.get("generation")},
            "sessions": r.get("sessions", 0)}


def stop_daemon():
    d = _read_pidfile()
    if d is None or not _pid_alive(d["pid"]):
        if d is not None:
            try:
                os.remove(PIDFILE)
            except OSError:
                pass
        return {"ok": True, "running": False}
    r = _authed("stop")
    if not r.get("ok"):
        # Daemon is alive but unreachable: report truthfully, keep the
        # pidfile so a later stop/status can still find it.
        return {"ok": False, "running": True, "stopped": False,
                "error": r.get("error", "stop failed")}
    return {"ok": True, "stopped": True}


def list_sessions():
    d = _read_pidfile()
    if d is None or not _pid_alive(d["pid"]):
        return {"ok": True, "running": False, "sessions": []}
    r = _authed("list")
    if r.get("ok"):
        r["running"] = True
    return r


def spawn_session(argv, *, cwd=None, capacity=2048, idle_ttl_s=900):
    try:
        sc_process.validate_spawn(argv, cwd=cwd)
    except contract.InvalidRequest as exc:
        return {"ok": False, "status": "rejected", "error": str(exc)}
    st = start_daemon()
    if not st.get("ok"):
        return st
    return _authed("spawn", {"argv": list(argv), "cwd": cwd,
                             "capacity": capacity,
                             "idle_ttl_s": idle_ttl_s})


def send(session, data):
    err = _valid_session(session)
    if err:
        return err
    if not isinstance(data, str) or not data:
        return {"ok": False, "status": "rejected",
                "error": "data must be a non-empty string"}
    if len(data.encode("utf-8")) > _SEND_MAX:
        return {"ok": False, "status": "rejected",
                "error": "payload too large"}
    return _authed("send", {"id": session["id"],
                            "token": session["token"], "data": data},
                   session=session)


def recv(session, *, cursor=None, limit=200, tail=None, wait=None,
         timeout_s=10):
    err = _valid_session(session)
    if err:
        return err
    arg = {"id": session["id"], "token": session["token"],
           "limit": limit, "timeout_s": timeout_s}
    if cursor is not None:
        arg["cursor"] = cursor
    if tail is not None:
        arg["tail"] = tail
    if wait is not None:
        arg["wait"] = wait
    return _authed("recv", arg, session=session,
                   timeout=min(float(timeout_s), 60) + 15)


def resize(session, cols, rows):
    err = _valid_session(session)
    if err:
        return err
    return _authed("resize", {"id": session["id"],
                              "token": session["token"],
                              "cols": cols, "rows": rows},
                   session=session)


def close(session):
    err = _valid_session(session)
    if err:
        return err
    return _authed("close", {"id": session["id"],
                             "token": session["token"]},
                   session=session)


def cancel(session):
    err = _valid_session(session)
    if err:
        return err
    return _authed("cancel", {"id": session["id"],
                              "token": session["token"]},
                   session=session)

if __name__ == "__main__":
    if "--daemon" in sys.argv:
        i = sys.argv.index("--daemon")
        daemon_main(*sys.argv[i + 1:i + 3])
