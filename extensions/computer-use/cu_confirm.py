#!/usr/bin/env python3
"""Substrate-enforced confirmation for privileged desktop automation actions.

Invariant: synthetic input events (SendInput, keybd_event, pynput-driven
automation, MCP callers) can never approve. Approval requires physical
human input observed through low-level hooks with the INJECTED flag clear.
Absent daemon = fail-closed refusal.

Threat model: prompt injection steering the agent's decision pathway, not
same-user malware (which can exec directly and needs no actuator). The
HMAC secret binds approvals to one exact action hash + expiry, blocking
approval replay across actions; it is published in the state file because
secrecy from same-user processes is not the boundary being enforced.

CLI:
  cu_confirm.py daemon --state-dir DIR     run the confirm daemon
  cu_confirm.py status [--state-dir DIR]   daemon health probe
  cu_confirm.py approve --action-hash H --description D [--timeout-s N]
  cu_confirm.py verify --token T --action-hash H
Prints one JSON object per line on stdout.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import hmac
import json
import os
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

from cu_envelope import _stamp, _dumps

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
LLKHF_INJECTED = 0x10
LLKHF_LOWER_INJECTED = 0x02
LLMHF_INJECTED = 0x01
LLMHF_LOWER_INJECTED = 0x02
WM_KEYDOWN = 0x0100
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202

DEFAULT_STATE_DIR = Path(os.environ.get("TEMP", ".")) / "devin-cu-confirm"
STATE_FILE = "cu-confirm-daemon.json"
DEFAULT_TIMEOUT_S = 30.0
TOKEN_TTL_S = 60.0


# ---------------------------------------------------------------- crypto

def generate_secret() -> bytes:
    return secrets.token_bytes(32)


def mint_token(secret: bytes, act_hash: str, ttl_s: float = TOKEN_TTL_S) -> str:
    expiry_ms = int((time.time() + ttl_s) * 1000)
    nonce = secrets.token_hex(8)
    msg = f"{act_hash}|{expiry_ms}|{nonce}".encode("utf-8")
    sig = hmac.new(secret, msg, hashlib.sha256).hexdigest()
    return f"{expiry_ms}.{nonce}.{sig}"


def verify_token(secret, token, act_hash: str) -> bool:
    if not token or not isinstance(token, str) or not secret:
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    expiry_s, nonce, sig = parts
    try:
        expiry_ms = int(expiry_s)
    except ValueError:
        return False
    if time.time() * 1000 > expiry_ms:
        return False
    msg = f"{act_hash}|{expiry_s}|{nonce}".encode("utf-8")
    expect = hmac.new(secret, msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expect, sig)


def action_hash_for(action: str) -> str:
    return hashlib.sha256(action.encode("utf-8")).hexdigest()


# ------------------------------------------------------- event classification

def is_physical_key(flags: int) -> bool:
    return not (flags & LLKHF_INJECTED or flags & LLKHF_LOWER_INJECTED)


def is_physical_mouse(flags: int) -> bool:
    return not (flags & LLMHF_INJECTED or flags & LLMHF_LOWER_INJECTED)


def evaluate_approval(events, timeout_t: float, approve_rect=None) -> bool:
    """Pure verdict over observed events. First decisive physical event wins:
    physical Y = approve; physical N/Escape = deny; physical click inside
    approve_rect = approve. Injected events never decide anything."""
    for ev in events:
        if ev.get("injected"):
            continue
        if ev.get("kind") == "key":
            vk = ev.get("vk")
            if vk in (ord("Y"), ord("y")):
                return True
            if vk in (ord("N"), ord("n"), 0x1B):
                return False
        elif ev.get("kind") == "mouse" and approve_rect is not None:
            if ev.get("event") == "lbu":
                x1, y1, x2, y2 = approve_rect
                if x1 <= ev.get("x", -1) <= x2 and y1 <= ev.get("y", -1) <= y2:
                    return True
    return False


def evaluate_denied(events) -> bool:
    for ev in events:
        if ev.get("injected"):
            continue
        if ev.get("kind") == "key" and ev.get("vk") in (ord("N"), ord("n"), 0x1B):
            return True
    return False


# --------------------------------------------------------------- hook capture

class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD),
                ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD),
                ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class HookCapture:
    """System-wide low-level keyboard/mouse capture in a dedicated thread
    with its own message loop. Records event dicts into self.events."""

    def __init__(self):
        self.events = []
        self.lock = threading.Lock()
        self._ready = threading.Event()
        self._failed = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> bool:
        self._thread.start()
        ok = self._ready.wait(timeout=5)
        return ok and not self._failed.is_set()

    def snapshot_index(self) -> int:
        with self.lock:
            return len(self.events)

    def events_since(self, idx: int):
        with self.lock:
            return list(self.events[idx:])

    def _record(self, ev):
        with self.lock:
            self.events.append(ev)

    def _run(self):
        user32 = ctypes.windll.user32
        # pointer-sized types: wintypes.LPARAM/WPARAM are 32-bit even on x64,
        # which truncates hook struct pointers and crashes CallNextHookEx
        user32.CallNextHookEx.argtypes = (ctypes.c_void_p, ctypes.c_int,
                                          ctypes.c_size_t, ctypes.c_ssize_t)
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                      ctypes.c_size_t, ctypes.c_ssize_t)

        def keyboard_proc(nCode, wParam, lParam):
            if nCode == 0 and wParam == WM_KEYDOWN:
                kb = ctypes.cast(lParam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
                self._record({
                    "kind": "key", "vk": kb.vkCode,
                    "scan": kb.scanCode,
                    "extra": int(kb.dwExtraInfo or 0),
                    "injected": not is_physical_key(kb.flags),
                    "t": time.time(),
                })
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        def mouse_proc(nCode, wParam, lParam):
            if nCode == 0 and wParam in (WM_LBUTTONDOWN, WM_LBUTTONUP):
                ms = ctypes.cast(lParam, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents
                self._record({
                    "kind": "mouse",
                    "event": "lbd" if wParam == WM_LBUTTONDOWN else "lbu",
                    "x": ms.pt.x, "y": ms.pt.y,
                    "injected": not is_physical_mouse(ms.flags),
                    "t": time.time(),
                })
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        self._kb_cb = HOOKPROC(keyboard_proc)
        self._ms_cb = HOOKPROC(mouse_proc)
        kh = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_cb, None, 0)
        mh = user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms_cb, None, 0)
        if not kh or not mh:
            self._failed.set()
            self._ready.set()
            return
        self._ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


# ------------------------------------------------------------------ daemon

class ConfirmDaemon:
    def __init__(self, state_dir: Path):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.secret = generate_secret()
        self.hooks = HookCapture()
        self._srv = None
        self._dialog_lock = threading.Lock()

    def serve(self):
        if not self.hooks.start():
            print(_dumps({"ok": False, "error": "low-level hook install failed; refusing to serve (fail-closed)"}))
            sys.exit(2)
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(8)
        port = self._srv.getsockname()[1]
        state = {
            "port": port,
            "pid": os.getpid(),
            "secret_hex": self.secret.hex(),
            "started": time.time(),
        }
        (self.state_dir / STATE_FILE).write_text(json.dumps(state), encoding="utf-8")
        print(_dumps({"ok": True, "port": port}), flush=True)
        while True:
            conn, _ = self._srv.accept()
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        try:
            data = conn.makefile("r", encoding="utf-8").readline()
            req = json.loads(data)
            resp = self._dispatch(req)
        except Exception as e:
            resp = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        try:
            conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
        finally:
            conn.close()

    def _dispatch(self, req):
        op = req.get("op")
        if op == "status":
            return {"ok": True, "result": {"pid": os.getpid(), "hooks": True}}
        if op == "approve":
            return self._op_approve(req)
        if op == "verify":
            ok = verify_token(self.secret, req.get("token"), req.get("action_hash", ""))
            return {"ok": True, "result": {"valid": ok}}
        return {"ok": False, "error": f"unknown op: {op}"}

    def _op_approve(self, req):
        act_hash = req.get("action_hash", "")
        desc = req.get("description", "")[:400]
        timeout_s = float(req.get("timeout_s", DEFAULT_TIMEOUT_S))
        ttl_s = min(float(req.get("ttl_s", TOKEN_TTL_S)), 300.0)
        headless = bool(req.get("headless"))
        # one dialog at a time: concurrent approvals would confuse the human
        with self._dialog_lock:
            start_idx = self.hooks.snapshot_index()
            stop = threading.Event()
            if not headless:
                threading.Thread(
                    target=_show_dialog, args=(desc, timeout_s, stop), daemon=True
                ).start()
            deadline = time.time() + timeout_s
            verdict = None
            while time.time() < deadline:
                evs = self.hooks.events_since(start_idx)
                if evaluate_approval(evs, timeout_t=deadline):
                    verdict = "approved"
                    break
                if evaluate_denied(evs):
                    verdict = "denied"
                    break
                time.sleep(0.05)
            stop.set()
            if verdict == "approved":
                return {"ok": True, "result": {
                    "approved": True,
                    "reason": "physical-input",
                    "token": mint_token(self.secret, act_hash, ttl_s),
                }}
            return {"ok": True, "result": {
                "approved": False,
                "reason": verdict or "timeout",
                "token": None,
            }}


def _show_dialog(desc: str, timeout_s: float, stop: threading.Event):
    """Always-on-top tkinter dialog; purely visual. The authoritative verdict
    comes from the hook stream, never from GUI events."""
    try:
        import tkinter as tk
        root = tk.Tk()
        root.title("Devin confirm: privileged action")
        root.attributes("-topmost", True)
        root.configure(bg="#1a1a2e")
        w, h = 520, 180
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 3}")
        tk.Label(root, text="Automation requests approval:",
                 fg="#e0e0e0", bg="#1a1a2e", font=("Segoe UI", 11, "bold")).pack(pady=(14, 4))
        tk.Label(root, text=desc, fg="#ffca3a", bg="#1a1a2e",
                 wraplength=490, justify="left", font=("Consolas", 9)).pack(pady=4)
        tk.Label(root, text="Press physical  Y = approve    N/Esc = deny\n(synthetic input cannot approve)",
                 fg="#8ac926", bg="#1a1a2e", font=("Segoe UI", 10)).pack(pady=8)

        def tick():
            if stop.is_set():
                root.destroy()
                return
            root.after(100, tick)
        root.after(100, tick)
        root.mainloop()
    except Exception:
        pass


# -------------------------------------------------------------- client side

def resolve_state_dir(state_dir=None) -> Path:
    if state_dir is not None:
        return Path(state_dir)
    env = os.environ.get("CU_CONFIRM_STATE_DIR", "").strip()
    if env:
        return Path(env)
    return DEFAULT_STATE_DIR


def daemon_info(state_dir=None):
    state_dir = resolve_state_dir(state_dir)
    try:
        d = json.loads((state_dir / STATE_FILE).read_text(encoding="utf-8"))
        if os.name == "nt":
            import cu_process
            if not cu_process.pid_alive(d["pid"]):
                return None
        return d
    except Exception:
        return None


def daemon_healthy(state_dir=None) -> bool:
    return daemon_info(state_dir) is not None


def daemon_call(state_dir, payload: dict, timeout: float = 10) -> dict:
    info = daemon_info(state_dir)
    if not info:
        return {"ok": False, "error": "confirm daemon not running"}
    try:
        with socket.create_connection(("127.0.0.1", info["port"]), timeout=timeout) as s:
            s.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            line = s.makefile("r", encoding="utf-8").readline()
            return json.loads(line)
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def require_approval(state_dir, act_hash: str, description: str, timeout_s: float = DEFAULT_TIMEOUT_S) -> bool:
    """Synchronous privileged-action gate. Fail-closed: any transport or
    daemon problem means no approval."""
    r = daemon_call(state_dir, {
        "op": "approve", "action_hash": act_hash,
        "description": description, "timeout_s": timeout_s,
    }, timeout=timeout_s + 5)
    if not r.get("ok"):
        return False
    return bool(r.get("result", {}).get("approved"))


def gate(action: str, token=None, state_dir=None, interactive=True,
         timeout_s: float = DEFAULT_TIMEOUT_S, description=None) -> dict:
    """Actuator-side policy gate for privileged actions.

    Resolution order:
      1. explicit token valid for this exact action hash -> allow
      2. CU_APPROVAL_TOKEN env var valid for this action hash -> allow
      3. daemon present + interactive -> blocking physical approval request
      4. anything else -> fail-closed refusal

    Returns {"allowed": bool, "reason": str, "token": str|None}.
    """
    if os.environ.get("CU_CONFIRM_INTERACTIVE", "").strip() in ("0", "false", "no"):
        interactive = False
    act_hash = action_hash_for(action)
    secret = load_secret(state_dir)
    if secret is not None:
        for cand in (token, os.environ.get("CU_APPROVAL_TOKEN")):
            if cand and verify_token(secret, cand, act_hash):
                return {"allowed": True, "reason": "token", "token": cand}
    if not daemon_healthy(state_dir):
        return {"allowed": False, "reason": "daemon-absent", "token": None}
    if not interactive:
        return {"allowed": False, "reason": "no-valid-token", "token": None}
    r = daemon_call(state_dir, {
        "op": "approve", "action_hash": act_hash,
        "description": description if description is not None else action,
        "timeout_s": timeout_s,
    }, timeout=timeout_s + 5)
    if r.get("ok") and r.get("result", {}).get("approved"):
        return {"allowed": True, "reason": "physical-approval",
                "token": r["result"].get("token")}
    reason = "denied"
    if not r.get("ok"):
        reason = "transport-error"
    elif r.get("result"):
        reason = r["result"].get("reason", "denied")
    return {"allowed": False, "reason": reason, "token": None}


def load_secret(state_dir=None):
    info = daemon_info(state_dir)
    if not info:
        return None
    try:
        return bytes.fromhex(info["secret_hex"])
    except Exception:
        return None


# ---------------------------------------------------------------------- cli

def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daemon")
    d.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    for name in ("status", "approve", "verify"):
        p = sub.add_parser(name)
        p.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
        if name == "approve":
            p.add_argument("--action-hash", required=True)
            p.add_argument("--description", default="")
            p.add_argument("--timeout-s", type=float, default=DEFAULT_TIMEOUT_S)
        if name == "verify":
            p.add_argument("--token", required=True)
            p.add_argument("--action-hash", required=True)
    args = ap.parse_args(argv)

    if args.cmd == "daemon":
        ConfirmDaemon(Path(args.state_dir)).serve()
        return 0
    if args.cmd == "status":
        ok = daemon_healthy(Path(args.state_dir))
        print(_dumps({"ok": ok, "status": "running" if ok else "absent"}))
        return 0 if ok else 1
    if args.cmd == "approve":
        r = daemon_call(Path(args.state_dir), {
            "op": "approve", "action_hash": args.action_hash,
            "description": args.description, "timeout_s": args.timeout_s,
        }, timeout=args.timeout_s + 5)
        print(_dumps(r))
        return 0 if r.get("ok") else 1
    if args.cmd == "verify":
        secret = load_secret(Path(args.state_dir))
        ok = secret is not None and verify_token(secret, args.token, args.action_hash)
        print(_dumps({"ok": True, "result": {"valid": ok}}))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
