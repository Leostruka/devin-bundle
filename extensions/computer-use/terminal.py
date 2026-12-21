#!/usr/bin/env python3
"""Bound-terminal read/control CLI. Prints one JSON object to stdout.

Works only against a terminal explicitly bound for this session
(`terminal.py bind`) — same contract as browser.py. `spawn`/`send-to`/
`recv`/`close`/`kill` manage in-process PTY sessions (never user
terminals); for cross-invocation sessions use the sessions daemon.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile

import cu_actions
import cu_process
import cu_terminal


from cu_envelope import _stamp, _dumps

DAEMON_PATH = os.path.join(tempfile.gettempdir(), "devin-cu-tsdaemon.json")


def fail(msg, code=1):
    print(_dumps({"ok": False, "error": msg}))
    sys.exit(code)


def _gate_or_fail(action, token=None):
    """Privileged-terminalPrimitive enforcement: physical approval evidence
    required (confirm substrate). Fail-closed when the daemon is absent."""
    import cu_confirm
    r = cu_confirm.gate(action, token=token, description=action)
    if not r["allowed"]:
        fail(f"confirm-gate:{r['reason']} privileged terminal action requires "
             "physical approval (cu_confirm.py daemon); see computer-use docs")
    return r


# -- sessions daemon client ----------------------------------------------------

def _daemon_info():
    try:
        with open(DAEMON_PATH, encoding="utf-8") as f:
            d = json.load(f)
        if os.name == "nt" and not cu_process.pid_alive(d["pid"]):
            return None
        return d
    except Exception:
        return None


def _daemon_call(op, arg=None):
    d = _daemon_info()
    if not d:
        return {"ok": False, "error": "sessions daemon not running "
                "(terminal.py sessions start)"}
    try:
        s = socket.create_connection(("127.0.0.1", d["port"]), timeout=60)
        with s:
            env = {"session": d["session"], "op": op}
            if arg is not None:
                env["arg"] = arg
            s.sendall(json.dumps(env).encode() + b"\n")
            data = b""
            while not data.endswith(b"\n"):
                chunk = s.recv(1 << 20)
                if not chunk:
                    break
                data += chunk
        return json.loads(data.decode("utf-8"))
    except Exception as e:
        return {"ok": False, "error": f"sessions daemon: {e}"}


def _daemon_start():
    if _daemon_info():
        return {"ok": True, "started": False, "note": "already running"}
    here = os.path.dirname(os.path.abspath(__file__))
    script = os.path.join(here, "terminal_sessions.py")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | \
        getattr(subprocess, "CREATE_NO_WINDOW", 0)
    kw = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              stdin=subprocess.DEVNULL, close_fds=True)
    if flags:
        kw["creationflags"] = flags
    else:
        kw["start_new_session"] = True
    subprocess.Popen([sys.executable, script, "--daemon"], **kw)
    import time
    for _ in range(100):
        time.sleep(0.1)
        if _daemon_info():
            return {"ok": True, "started": True}
    return {"ok": False, "error": "daemon did not write pidfile"}


def _remote_main(target):
    """Terminal ops inside the env via the guest worker's exec.run.
    Capability-gated; guest output is untrusted data. Host
    system-control DENY/CONFIRM does not apply here — and is never
    bypassed: without the guest 'exec' cap this is a typed rejection."""
    import cu_guest
    import cu_target
    p = argparse.ArgumentParser(prog="terminal.py --env")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("exec")
    e.add_argument("text")
    e.add_argument("--env", default=None)
    args = p.parse_args()
    backend = target["backend"]
    gate = cu_guest.check_operation("exec.run", backend.guest_caps())
    if not gate["allowed"]:
        cu_target.reject_remote(gate["reason"])
    try:
        r = backend.guest_call("exec.run",
                               {"cmd": args.text})
    except Exception as exc:
        cu_target.reject_remote(f"{type(exc).__name__}:{exc}")
    out = {"ok": True, "status": "dispatched",
           "env_id": target["env_id"], "untrusted": True}
    if isinstance(r, dict):
        out.update(r)
    print(_dumps(out))


def main():
    import cu_target
    target = cu_target.cli_guard(sys.argv[1:])
    if target is not None:
        _remote_main(target)
        return
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("bind")
    b.add_argument("--hwnd", type=int, required=True)
    b.add_argument("--pid", type=int, default=None)
    b.add_argument("--mode", default="auto",
                   choices=["auto", "wt", "conhost", "mintty"])

    sub.add_parser("unbind")
    sub.add_parser("status")
    sub.add_parser("info")

    r = sub.add_parser("read")
    r.add_argument("--tail", type=int, default=None)
    r.add_argument("--find", default=None)

    tp = sub.add_parser("type")
    tp.add_argument("text")
    tp.add_argument("--approval-token", default=None)

    k = sub.add_parser("key")
    k.add_argument("name",
                   choices=["enter", "tab", "esc", "up", "down", "left",
                            "right", "ctrl+c"])
    k.add_argument("--approval-token", default=None)

    sc = sub.add_parser("scroll")
    sc.add_argument("direction", choices=["up", "down"])
    sc.add_argument("n", type=int, nargs="?", default=3)

    s = sub.add_parser("send")
    s.add_argument("text")
    s.add_argument("--shell", default=None)
    s.add_argument("--timeout", type=float, default=10.0)
    s.add_argument("--confirm", action="store_true")
    s.add_argument("--approval-token", default=None)

    e = sub.add_parser("exec")
    e.add_argument("text")
    e.add_argument("--shell", default="cmd",
                   choices=["cmd", "powershell", "pwsh", "bash", "wsl"])
    e.add_argument("--wait", default=None, help="regex to wait for")
    e.add_argument("--timeout", type=float, default=10.0)
    e.add_argument("--approval-token", default=None)

    sp = sub.add_parser("spawn")
    sp.add_argument("--shell", default="cmd")
    sp.add_argument("--cols", type=int, default=120)
    sp.add_argument("--rows", type=int, default=30)
    sp.add_argument("--approval-token", default=None)

    st = sub.add_parser("send-to")
    st.add_argument("session")
    st.add_argument("text")
    st.add_argument("--approval-token", default=None)

    rv = sub.add_parser("recv")
    rv.add_argument("session")
    rv.add_argument("--tail", type=int, default=None)
    rv.add_argument("--wait", default=None)
    rv.add_argument("--timeout", type=float, default=10.0)

    cl = sub.add_parser("close")
    cl.add_argument("session")

    kl = sub.add_parser("kill")
    kl.add_argument("session")

    ss = sub.add_parser("sessions")
    ss.add_argument("op", choices=["start", "stop", "status", "list"])

    lk = sub.add_parser("link")
    lk.add_argument("src")
    lk.add_argument("dst")
    lk.add_argument("--limit", type=int, default=0)

    ul = sub.add_parser("unlink")
    ul.add_argument("id")

    sub.add_parser("links")

    args = p.parse_args()

    if args.cmd == "bind":
        probe = None
        if args.pid:
            probe = {args.hwnd: {"class": "", "pid": args.pid}}
            probe = None  # class resolved by real probe
        print(_dumps(cu_terminal.bind(args.hwnd, mode=args.mode)))
        return
    if args.cmd == "unbind":
        print(_dumps(cu_terminal.unbind()))
        return
    if args.cmd == "status":
        b = cu_terminal.binding()
        out = {"ok": True, "bound": b is not None}
        if b:
            out["binding"] = {k: b[k] for k in
                              ("hwnd", "pid", "mode", "title") if k in b}
        print(_dumps(out))
        return
    if args.cmd == "info":
        print(_dumps(cu_terminal.info()))
        return
    if args.cmd == "read":
        print(_dumps(cu_terminal.read(tail=args.tail, find=args.find)))
        return
    if args.cmd == "type":
        _gate_or_fail(f"terminal:type:{args.text}", token=args.approval_token)
        print(_dumps(cu_terminal.type_text(args.text)))
        return
    if args.cmd == "key":
        _gate_or_fail(f"terminal:key:{args.name}", token=args.approval_token)
        print(_dumps(cu_terminal.key(args.name)))
        return
    if args.cmd == "scroll":
        print(_dumps(cu_terminal.scroll(args.direction, args.n)))
        return
    if args.cmd == "send":
        _gate_or_fail(f"terminal:send:{args.text}", token=args.approval_token)
        print(_dumps(cu_terminal.send(args.text, shell=args.shell,
                                          timeout=args.timeout,
                                          confirm=args.confirm)))
        return
    if args.cmd == "exec":
        _gate_or_fail(f"terminal:exec:{args.shell}:{args.text}",
                      token=args.approval_token)
        r = cu_terminal.spawn(shell=args.shell)
        if not r.get("ok"):
            print(_dumps(r))
            return
        sid = r["session"]
        cu_terminal.send_to(sid, args.text + "\r\n")
        out = cu_terminal.recv_from(sid, wait=args.wait,
                                    timeout=args.timeout)
        cu_terminal.close_session(sid)
        print(_dumps(out))
        return
    if args.cmd == "sessions":
        if args.op == "start":
            print(_dumps(_daemon_start()))
        elif args.op == "stop":
            print(_dumps(_daemon_call("stop")))
        else:
            print(_dumps(_daemon_call(args.op)))
        return
    if args.cmd in ("spawn", "send-to", "recv", "close", "kill",
                    "link", "unlink", "links"):
        # persistent sessions live in the daemon — start on demand
        if not _daemon_info():
            r = _daemon_start()
            if not r.get("ok"):
                print(_dumps(r))
                return
        if args.cmd == "spawn":
            _gate_or_fail(f"terminal:spawn:{args.shell}",
                          token=args.approval_token)
            out = _daemon_call("spawn", {"shell": args.shell,
                                         "cols": args.cols,
                                         "rows": args.rows})
        elif args.cmd == "send-to":
            _gate_or_fail(f"terminal:send-to:{args.session}:{args.text}",
                          token=args.approval_token)
            out = _daemon_call("send", {"sid": args.session,
                                        "text": args.text})
        elif args.cmd == "recv":
            out = _daemon_call("recv", {"sid": args.session,
                                        "tail": args.tail,
                                        "wait": args.wait,
                                        "timeout": args.timeout})
        elif args.cmd == "close":
            out = _daemon_call("close", {"sid": args.session})
        elif args.cmd == "kill":
            out = _daemon_call("kill", {"sid": args.session})
        elif args.cmd == "link":
            out = _daemon_call("link", {"src": args.src,
                                        "dst": args.dst,
                                        "limit": args.limit})
        elif args.cmd == "unlink":
            out = _daemon_call("unlink", {"id": args.id})
        else:
            out = _daemon_call("links")
        print(_dumps(out))
        return
    fail(f"unknown cmd {args.cmd}")


if __name__ == "__main__":
    cu_actions.run_cli(main)
