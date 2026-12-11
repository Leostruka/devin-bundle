#!/usr/bin/env python3
"""Blender operator: launch, drive, and kill headless Blender via a TCP
JSONL exec loop inside it (`blender_server.py`).

No MCP bridge, no addon install, no GUI. The wrapper spawns
`blender -b --factory-startup --python blender_server.py -- --port N`,
which opens a persistent 127.0.0.1:N server evaluating bpy code sent as
one-line JSON requests. Stdlib only.

Usage:
    wrapper.py launch [--blend FILE] [--port N] [--timeout S]
    wrapper.py status
    wrapper.py exec --code "bpy..." | --file script.py [--timeout S]
    wrapper.py exec-file script.py        (alias of exec --file)
    wrapper.py kill
    wrapper.py --self-test
"""
import argparse
import glob
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_PORT = 19693
HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "blender_server.py")
STATE_FILE = os.path.join(tempfile.gettempdir(), "blender-operator-state.json")
LOG_FILE = os.path.join(tempfile.gettempdir(), "blender-operator-server.log")


# ---------- blender discovery ----------

def find_blender(explicit=None):
    """Return path to blender executable or None."""
    candidates = []
    if explicit:
        candidates.append(explicit)
    env = os.environ.get("BLENDER_EXE")
    if env:
        candidates.append(env)
    on_path = shutil.which("blender")
    if on_path:
        candidates.append(on_path)
    if os.name == "nt":
        patterns = [
            r"C:\Program Files\Blender Foundation\Blender*\blender.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Blender*\blender.exe"),
            os.path.expandvars(r"%ProgramFiles%\Blender*\blender.exe"),
        ]
    else:
        patterns = ["/usr/bin/blender", "/usr/local/bin/blender",
                    "/opt/blender*/blender",
                    "/Applications/Blender.app/Contents/MacOS/Blender"]
    for pat in patterns:
        hits = sorted(glob.glob(pat), reverse=True)
        candidates.extend(hits)
    for c in candidates:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


# ---------- state file ----------

def _save_state(**kw):
    state = {}
    if os.path.exists(STATE_FILE):
        try:
            state = json.load(open(STATE_FILE, encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    state.update(kw)
    json.dump(state, open(STATE_FILE, "w", encoding="utf-8"), indent=1)


def _load_state():
    try:
        return json.load(open(STATE_FILE, encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


# ---------- protocol ----------

def nonce_file_for(port):
    """Path where blender_server writes its per-port auth nonce."""
    return os.path.join(tempfile.gettempdir(),
                        f"blender-operator-{port}.nonce")


def _load_nonce(port):
    try:
        with open(nonce_file_for(port), encoding="utf-8") as f:
            n = f.read().strip()
        return n or None
    except OSError:
        return None


def _request(port, payload, timeout=30):
    if "nonce" not in payload:
        n = _load_nonce(port)
        if n:
            payload = dict(payload, nonce=n)
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
        f = s.makefile("rw", encoding="utf-8", newline="\n")
        f.write(json.dumps(payload) + "\n")
        f.flush()
        line = f.readline()
        if not line:
            return {"ok": False, "error": "server closed without reply"}
        return json.loads(line)


def _alive(port):
    try:
        r = _request(port, {"id": "ping", "op": "ping"}, timeout=3)
        return r.get("ok"), r
    except (OSError, json.JSONDecodeError):
        return False, {}


# ---------- process helpers ----------

def _find_pids(image=None, cmdline_contains=None):
    """Find process ids whose image/cmdline match all requested needles."""
    if isinstance(cmdline_contains, str):
        needles = (cmdline_contains,) if cmdline_contains else ()
    elif cmdline_contains:
        needles = tuple(str(x) for x in cmdline_contains)
    else:
        needles = ()
    if not image and not needles:
        return []
    pids = []
    if os.name == "nt":
        def psq(value):
            return str(value).replace("'", "''")
        clauses = []
        if image:
            clauses.append("$_.Name -eq '%s'" % psq(image))
        for needle in needles:
            clauses.append("$_.CommandLine -like '*%s*'" % psq(needle))
        q = "Get-CimInstance Win32_Process"
        q += " | Where-Object {" + " -and ".join(
            "(" + clause + ")" for clause in clauses) + "}"
        q += " | Select-Object -ExpandProperty ProcessId"
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", q],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=15,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        pids = [int(x) for x in out.split() if x.strip().isdigit()]
    else:
        out = subprocess.run(
            ["ps", "-axo", "pid,comm,args"], capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=15
        , creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        for line in out.splitlines():
            parts = line.split(None, 2)
            if len(parts) < 3:
                continue
            ok = (not image or image in parts[1]) and all(
                needle in parts[2] for needle in needles)
            if ok and "wrapper.py" not in parts[2]:
                pids.append(int(parts[0]))
    return pids


def _kill_pid(pid):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            os.kill(pid, signal.SIGTERM)
            for _ in range(20):
                try:
                    os.kill(pid, 0)
                except OSError:
                    return
                time.sleep(0.25)
            os.kill(pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass


# ---------- commands ----------

_BUNDLE_VERSION = None


def _bundle_version():
    """Bundle version from the nearest manifest.json ancestor, cached.

    manifest.json sits at the install root in both the repo layout
    (extensions/<name>/ -> repo root) and the live install
    (%APPDATA%/devin/extensions/<name>/ -> %APPDATA%/devin). Only a
    JSON object with a "name" key counts as the bundle manifest;
    malformed or unrelated JSON yields "" rather than a guess.
    """
    global _BUNDLE_VERSION
    if _BUNDLE_VERSION is None:
        _BUNDLE_VERSION = ""
        for parent in Path(__file__).absolute().parents:
            mf = parent / "manifest.json"
            if mf.is_file():
                try:
                    data = json.loads(mf.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    break
                if isinstance(data, dict) and data.get("name"):
                    _BUNDLE_VERSION = str(data.get("version") or "")
                break
    return _BUNDLE_VERSION


def _answered_by():
    return {"bundle": _bundle_version(), "wrapper": "blender-operator"}


def _stamp(payload):
    """Assert envelope contract v2 on a response dict (in place)."""
    if not isinstance(payload, dict):
        return payload
    payload["api_version"] = 2
    if not isinstance(payload.get("meta"), dict):
        payload["meta"] = {}
    payload["meta"].setdefault("answered_by", _answered_by())
    return payload




def cmd_launch(args):
    blender = find_blender(args.exe)
    if not blender:
        return {"ok": False,
                "error": "blender executable not found",
                "hint": "set BLENDER_EXE env var or --exe; install from blender.org (free, GPL)"}
    if not os.path.isfile(SERVER):
        return {"ok": False, "error": f"server script missing: {SERVER}"}
    alive, info = _alive(args.port)
    if alive:
        return {"ok": True, "already_running": True, "blender": info}
    try:
        os.remove(nonce_file_for(args.port))  # stale nonce from a prior run
    except OSError:
        pass
    argv = [blender, "-b", "--factory-startup",
            "--python", SERVER, "--", "--port", str(args.port),
            "--nonce-file", nonce_file_for(args.port)]
    if args.blend:
        argv.insert(4, args.blend)
    log = open(LOG_FILE, "ab")
    kw = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": log}
    if os.name == "nt":
        kw["creationflags"] = (subprocess.CREATE_NEW_PROCESS_GROUP
                               | subprocess.DETACHED_PROCESS)
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(argv, **kw)
    _save_state(pid=proc.pid, port=args.port, blender=blender)
    deadline = time.time() + args.timeout
    while time.time() < deadline:
        alive, info = _alive(args.port)
        if alive:
            _save_state(pid=proc.pid, port=args.port, blender=blender,
                        blender_version=info.get("blender"))
            return {"ok": True, "pid": proc.pid, "port": args.port,
                    "blender": info.get("blender"), "log": LOG_FILE}
        if proc.poll() is not None:
            return {"ok": False, "error": "blender exited during startup",
                    "exit_code": proc.returncode, "log": LOG_FILE}
        time.sleep(0.3)
    return {"ok": False,
            "error": f"server not ready within {args.timeout}s",
            "log": LOG_FILE}


def cmd_status(args):
    alive, info = _alive(args.port)
    state = _load_state()
    try:
        blender_pids = _find_pids(
            image="blender.exe" if os.name == "nt" else "blender")
        pids_error = None
    except (OSError, subprocess.TimeoutExpired) as exc:
        blender_pids = []
        pids_error = str(exc) or type(exc).__name__
    out = {"ok": True,
           "server": "up" if alive else "down",
           "port": args.port,
           "blender": info.get("blender"),
           "scene": info.get("scene"),
           "pid": state.get("pid"),
           "exe": state.get("blender") or find_blender(args.exe),
           "blender_pids": blender_pids}
    if pids_error:
        out["blender_pids_error"] = pids_error
    return out


def cmd_exec(args):
    if args.file:
        try:
            code = open(args.file, encoding="utf-8").read()
        except OSError as e:
            return {"ok": False, "error": f"cannot read {args.file}: {e}"}
    else:
        code = args.code
    if not code:
        return {"ok": False, "error": "no code given (--code or --file)"}
    r = _request(args.port,
                 {"id": "w1", "op": "exec", "code": code},
                 timeout=args.timeout)
    return r


def cmd_kill(args):
    out = {"ok": True}
    alive, _ = _alive(args.port)
    if alive:
        try:
            _request(args.port, {"id": "k", "op": "shutdown"}, timeout=5)
            out["shutdown_sent"] = True
        except OSError:
            out["shutdown_sent"] = False
        time.sleep(1)
    state = _load_state()
    killed = []
    needles = ("blender_server.py", "--port %s" % args.port)
    image = "blender.exe" if os.name == "nt" else "blender"
    matching = _find_pids(image=image, cmdline_contains=needles)
    matching_set = set(matching)
    pid = state.get("pid")
    if pid in matching_set:
        _kill_pid(pid)
        killed.append(pid)
    for p in matching:
        if p == pid:
            continue
        _kill_pid(p)
        killed.append(p)
    try:
        os.remove(nonce_file_for(args.port))
    except OSError:
        pass
    _save_state(pid=None)
    out["killed_pids"] = killed
    out["server"] = "down" if not _alive(args.port)[0] else "still-up"
    return out


def cmd_self_test(args):
    blender = find_blender(args.exe)
    out = {"ok": True, "checks": {
        "server_script": os.path.isfile(SERVER),
        "blender_found": blender,
        "state_file": STATE_FILE,
        "log_file": LOG_FILE,
        "port": args.port,
    }}
    if blender:
        try:
            v = subprocess.run([blender, "--version"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace",
                               timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.splitlines()
            out["checks"]["blender_version"] = v[0] if v else None
        except (OSError, subprocess.TimeoutExpired) as e:
            out["checks"]["blender_version_error"] = str(e)
    else:
        out["checks"]["blender_version"] = None
        out["ok"] = False
        out["error"] = "blender not installed; install from blender.org or set BLENDER_EXE"
    return out


def main():
    ap = argparse.ArgumentParser(description="Blender headless operator")
    ap.add_argument("--port", type=int,
                    default=int(os.environ.get("BLENDER_OPERATOR_PORT",
                                               DEFAULT_PORT)))
    ap.add_argument("--exe", default=None, help="blender.exe override")
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("launch")
    p.add_argument("--blend", default=None, help=".blend file to open")
    p.add_argument("--timeout", type=int, default=60)
    sub.add_parser("status")
    p = sub.add_parser("exec")
    p.add_argument("--code", default=None)
    p.add_argument("--file", default=None)
    p.add_argument("--timeout", type=int, default=300)
    p = sub.add_parser("exec-file")
    p.add_argument("script")
    p.add_argument("--timeout", type=int, default=300)
    sub.add_parser("kill")

    args = ap.parse_args()
    if args.self_test:
        result = cmd_self_test(args)
    elif args.cmd == "launch":
        result = cmd_launch(args)
    elif args.cmd == "status":
        result = cmd_status(args)
    elif args.cmd == "exec":
        result = cmd_exec(args)
    elif args.cmd == "exec-file":
        args.file = args.script
        args.code = None
        result = cmd_exec(args)
    elif args.cmd == "kill":
        result = cmd_kill(args)
    else:
        ap.print_help()
        sys.exit(2)
    if isinstance(result, list):
        result = {"ok": True, "items": result}
    _stamp(result)
    print(json.dumps(result, indent=1))
    sys.exit(0 if result.get("ok") else 1)


if __name__ == "__main__":
    main()
