"""cu_confirm daemon lifecycle: IPC protocol, fail-closed, verdict flow."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

EXT = Path(__file__).resolve().parent.parent / "extensions" / "computer-use"
sys.path.insert(0, str(EXT))

import cu_confirm


def _start_daemon(state_dir):
    proc = subprocess.Popen(
        [sys.executable, str(EXT / "cu_confirm.py"), "daemon", "--state-dir", str(state_dir)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    deadline = time.time() + 10
    while time.time() < deadline:
        info = cu_confirm.daemon_info(state_dir)
        if info:
            return proc, info
        time.sleep(0.1)
    proc.kill()
    raise RuntimeError("daemon did not start")


@unittest.skipUnless(sys.platform == "win32", "Windows low-level hooks required")
class TestDaemonLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self.tmp.name)
        self.proc, self.info = _start_daemon(self.state_dir)

    def tearDown(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.tmp.cleanup()

    def test_daemon_publishes_info(self):
        self.assertIn("port", self.info)
        self.assertIn("pid", self.info)
        self.assertTrue(cu_confirm.daemon_healthy(self.state_dir))

    def test_status_call(self):
        r = cu_confirm.daemon_call(self.state_dir, {"op": "status"})
        self.assertTrue(r.get("ok"))

    def test_approval_request_times_out_denied(self):
        # no physical input in test harness -> must timeout as denied (fail-closed)
        r = cu_confirm.daemon_call(self.state_dir, {
            "op": "approve",
            "action_hash": "ab" * 32,
            "description": "test action",
            "timeout_s": 1.5,
            "headless": True,
        }, timeout=8)
        self.assertTrue(r.get("ok"))
        self.assertFalse(r["result"]["approved"])
        self.assertIn(r["result"]["reason"], ("timeout", "denied"))

    def test_token_never_minted_without_physical_input(self):
        r = cu_confirm.daemon_call(self.state_dir, {
            "op": "approve",
            "action_hash": "cd" * 32,
            "description": "test",
            "timeout_s": 1.0,
            "headless": True,
        }, timeout=8)
        self.assertIsNone(r["result"].get("token"))

    def test_unknown_op_rejected(self):
        r = cu_confirm.daemon_call(self.state_dir, {"op": "bogus"})
        self.assertFalse(r.get("ok", True))


class TestFailClosed(unittest.TestCase):
    def test_no_daemon_means_no_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(cu_confirm.daemon_healthy(Path(tmp)))
            ok = cu_confirm.require_approval(Path(tmp), "ab" * 32, "cmd", timeout_s=0.5)
            self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
