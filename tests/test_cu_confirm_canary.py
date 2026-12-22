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
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012
LLKHF_INJECTED = 0x10
LLKHF_LOWER_INJECTED = 0x02
WH_KEYBOARD_LL = 13
CANARY_EXTRA = 0xC0A1A7E57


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
    down.u.ki = _KEYBDINPUT(vk, 0, 0, 0, CANARY_EXTRA)
    up = _INPUT()
    up.type = 1
    up.u.ki = _KEYBDINPUT(vk, 0, 2, 0, CANARY_EXTRA)  # KEYEVENTF_KEYUP
    return _sendinput([down, up]) == 2


class _InjectedYSuppressor:
    """Contain canary key synthesis so tests never type into the user's focus.

    Installed before the confirm daemon. Windows prepends newer hooks, so the
    daemon observes the injected Y first; this older hook then swallows it
    before delivery. Physical Y is never swallowed.
    """

    def __init__(self):
        self._count = 0
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._failed = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread_id = None

    def start(self) -> bool:
        self._thread.start()
        return self._ready.wait(timeout=5) and not self._failed.is_set()

    def stop(self):
        if self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(
                self._thread_id, WM_QUIT, 0, 0)
        self._thread.join(timeout=3)

    def suppressed_count(self) -> int:
        with self._lock:
            return self._count

    def _record_suppressed(self):
        with self._lock:
            self._count += 1

    def _run(self):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.CallNextHookEx.argtypes = (ctypes.c_void_p, ctypes.c_int,
                                          ctypes.c_size_t, ctypes.c_ssize_t)
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                      ctypes.c_size_t, ctypes.c_ssize_t)
        user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC,
                                             ctypes.c_void_p, wt.DWORD)
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.UnhookWindowsHookEx.argtypes = (ctypes.c_void_p,)

        def keyboard_proc(nCode, wParam, lParam):
            if nCode == 0 and wParam in (cu_confirm.WM_KEYDOWN, WM_KEYUP,
                                         WM_SYSKEYDOWN, WM_SYSKEYUP):
                kb = ctypes.cast(
                    lParam,
                    ctypes.POINTER(cu_confirm._KBDLLHOOKSTRUCT)).contents
                injected = bool(kb.flags & (
                    LLKHF_INJECTED | LLKHF_LOWER_INJECTED))
                if kb.vkCode == ord("Y") and injected:
                    self._record_suppressed()
                    return 1
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        self._kb_cb = HOOKPROC(keyboard_proc)
        self._thread_id = kernel32.GetCurrentThreadId()
        hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb_cb, None, 0)
        if not hook:
            self._failed.set()
            self._ready.set()
            return
        self._ready.set()
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(hook)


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


@unittest.skipUnless(sys.platform == "win32", "Windows low-level hooks required")
class TestCanaryInjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guard = _InjectedYSuppressor()
        if not cls.guard.start():
            raise RuntimeError("injected-Y suppressor hook install failed")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.state_dir = Path(cls.tmp.name)
        try:
            cls.proc = _start_daemon(cls.state_dir)
        except Exception:
            cls.guard.stop()
            cls.tmp.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
        cls.guard.stop()
        cls.tmp.cleanup()

    def _suppressed_delta(self, start, minimum, timeout=1.5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            delta = self.guard.suppressed_count() - start
            if delta >= minimum:
                return delta
            time.sleep(0.03)
        return self.guard.suppressed_count() - start

    def test_hook_observes_injected_key_as_injected(self):
        """Sanity: the capture pipeline must actually see SendInput events
        and classify them injected. If this fails the canary is vacuous."""
        # ask daemon for events? simplest direct check: local HookCapture
        cap = cu_confirm.HookCapture()
        self.assertTrue(cap.start(), "hook install failed on this machine")
        idx = cap.snapshot_index()
        guard_start = self.guard.suppressed_count()
        self.assertTrue(send_key_press(ord("Y")))
        time.sleep(0.4)
        evs = [e for e in cap.events_since(idx)
               if e.get("kind") == "key" and e.get("vk") == ord("Y")
               and e.get("extra") == CANARY_EXTRA]
        self.assertTrue(evs, "hook did not observe injected key; canary vacuous")
        self.assertTrue(all(e["injected"] for e in evs),
                        f"injected key misclassified as physical: {evs}")
        self.assertEqual(
            len(evs), 1, f"unexpected duplicate canary keydowns: {evs}")
        self.assertGreaterEqual(
            self._suppressed_delta(guard_start, 2), 2,
            "injected Y was not contained before target delivery")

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
        guard_start = self.guard.suppressed_count()
        for _ in range(4):
            send_key_press(ord("Y"))
            time.sleep(0.3)
        t.join(timeout=8)
        self.assertGreaterEqual(
            self._suppressed_delta(guard_start, 8), 8,
            "synthetic canary Y events were not contained before target delivery")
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
        guard_start = self.guard.suppressed_count()
        for _ in range(3):
            kb.press("y")
            kb.release("y")
            time.sleep(0.3)
        t.join(timeout=8)
        self.assertGreaterEqual(
            self._suppressed_delta(guard_start, 6), 6,
            "pynput canary Y events were not contained before target delivery")
        self.assertTrue(results)
        r = results[0]
        self.assertFalse(r["result"]["approved"],
                         "CANARY FAILURE: pynput synthetic input approved")


if __name__ == "__main__":
    unittest.main()
