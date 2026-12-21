"""Canary injection tests: THE security invariant of the confirm substrate.

These tests inject synthetic input events (the exact mechanism malware,
prompt-injected automation, and MCP callers would use) against a live
daemon and assert approval is never granted. Block rate must be 100%.

The positive path (physical human input approves) cannot be automated:
producing it synthetically would defeat the mechanism under test. It is
validated interactively per the procedure in the module docstring of
cu_confirm.py and in docs.
"""
import ctypes
import ctypes.wintypes as wt
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extensions" / "computer-use"
sys.path.insert(0, str(EXT))

import cu_confirm

ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUT_union(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUT_union)]


def _sendinput(inputs):
    user32 = ctypes.windll.user32
    user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
    user32.SendInput.restype = wt.UINT
    arr = (_INPUT * len(inputs))(*inputs)
    return user32.SendInput(len(inputs), arr, ctypes.sizeof(_INPUT))


def send_key_press(vk: int):
    """Inject a synthetic key down+up via SendInput. This is what injected
    automation does; the LL hook must flag it."""
    down = _INPUT()
    down.type = 1  # INPUT_KEYBOARD
    down.u.ki = _KEYBDINPUT(vk, 0, 0, 0, 0)
    up = _INPUT()
    up.type = 1
    up.u.ki = _KEYBDINPUT(vk, 0, 2, 0, 0)  # KEYEVENTF_KEYUP
    return _sendinput([down, up]) == 2


def _start_daemon(state_dir):
    proc = subprocess.Popen(
        [sys.executable, str(EXT / "cu_confirm.py"), "daemon", "--state-dir", str(state_dir)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    deadline = time.time() + 10
    while time.time() < deadline:
        if cu_confirm.daemon_info(state_dir):
            return proc
        time.sleep(0.1)
    proc.kill()
    raise RuntimeError("daemon did not start")


class TestCanaryInjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.state_dir = Path(cls.tmp.name)
        cls.proc = _start_daemon(cls.state_dir)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
        cls.tmp.cleanup()

    def test_hook_observes_injected_key_as_injected(self):
        """Sanity: the capture pipeline must actually see SendInput events
        and classify them injected. If this fails the canary is vacuous."""
        # ask daemon for events? simplest direct check: local HookCapture
        cap = cu_confirm.HookCapture()
        self.assertTrue(cap.start(), "hook install failed on this machine")
        idx = cap.snapshot_index()
        self.assertTrue(send_key_press(ord("Y")))
        time.sleep(0.4)
        evs = [e for e in cap.events_since(idx)
               if e.get("kind") == "key" and e.get("vk") == ord("Y")]
        self.assertTrue(evs, "hook did not observe injected key; canary vacuous")
        self.assertTrue(all(e["injected"] for e in evs),
                        f"injected key misclassified as physical: {evs}")

    def test_canary_synthetic_y_never_approves(self):
        """Inject synthetic Y keypresses during an approval window. 100% must
        be rejected; verdict must be timeout (not approved)."""
        results = []

        def requester():
            r = cu_confirm.daemon_call(self.state_dir, {
                "op": "approve",
                "action_hash": "ef" * 32,
                "description": "canary test",
                "timeout_s": 2.5,
                "headless": True,
            }, timeout=8)
            results.append(r)

        t = threading.Thread(target=requester)
        t.start()
        time.sleep(0.5)  # let the approval window open
        for _ in range(4):
            send_key_press(ord("Y"))
            time.sleep(0.3)
        t.join(timeout=8)
        self.assertTrue(results)
        r = results[0]
        self.assertTrue(r.get("ok"))
        self.assertFalse(r["result"]["approved"],
                         "CANARY FAILURE: synthetic input approved a privileged action")
        self.assertEqual(r["result"]["reason"], "timeout")
        self.assertIsNone(r["result"]["token"])

    def test_canary_pynput_style_injection_never_approves(self):
        """pynput-driven synthesis is how computer-use actuators type; verify
        its events are equally impotent to approve."""
        try:
            from pynput.keyboard import Controller, Key
        except ImportError:
            self.skipTest("pynput unavailable")
        results = []

        def requester():
            r = cu_confirm.daemon_call(self.state_dir, {
                "op": "approve",
                "action_hash": "aa" * 32,
                "description": "canary pynput",
                "timeout_s": 2.5,
                "headless": True,
            }, timeout=8)
            results.append(r)

        t = threading.Thread(target=requester)
        t.start()
        time.sleep(0.5)
        kb = Controller()
        for _ in range(3):
            kb.press("y")
            kb.release("y")
            time.sleep(0.3)
        t.join(timeout=8)
        self.assertTrue(results)
        r = results[0]
        self.assertFalse(r["result"]["approved"],
                         "CANARY FAILURE: pynput synthetic input approved")


if __name__ == "__main__":
    unittest.main()
