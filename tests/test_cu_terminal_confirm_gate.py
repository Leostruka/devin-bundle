"""Terminal write-path enforcement of the confirm substrate.

Privileged terminal primitives (type/key/send/exec/spawn/send-to) must
refuse without physical approval evidence; read paths stay open.
"""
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


def run_terminal(args, env_extra=None, timeout=20):
    env = dict(os.environ)
    env["CU_CONFIRM_INTERACTIVE"] = "0"
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(EXT / "terminal.py"), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        out = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        out = {"ok": None, "raw": proc.stdout[-300:], "stderr": proc.stderr[-300:]}
    return proc.returncode, out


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


class TestTerminalGateNoDaemon(unittest.TestCase):
    """Fail-closed: no daemon running -> write paths refuse, reads unaffected."""

    def test_type_refused_without_daemon(self):
        rc, out = run_terminal(["type", "echo hi"])
        self.assertFalse(out.get("ok", True))
        self.assertIn("confirm", str(out.get("error", "")).lower())

    def test_send_refused_without_daemon(self):
        rc, out = run_terminal(["send", "echo hi"])
        self.assertFalse(out.get("ok", True))
        self.assertIn("confirm", str(out.get("error", "")).lower())

    def test_exec_refused_without_daemon(self):
        rc, out = run_terminal(["exec", "echo hi"])
        self.assertFalse(out.get("ok", True))
        self.assertIn("confirm", str(out.get("error", "")).lower())

    def test_spawn_refused_without_daemon(self):
        rc, out = run_terminal(["spawn"])
        self.assertFalse(out.get("ok", True))
        self.assertIn("confirm", str(out.get("error", "")).lower())

    def test_status_read_path_ungated(self):
        rc, out = run_terminal(["status"])
        self.assertTrue(out.get("ok"))


@unittest.skipUnless(sys.platform == "win32", "Windows low-level hooks required")
class TestTerminalGateWithToken(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.state_dir = Path(cls.tmp.name)
        cls.daemon = _start_daemon(cls.state_dir)
        info = cu_confirm.daemon_info(cls.state_dir)
        cls.secret = bytes.fromhex(info["secret_hex"])

    @classmethod
    def tearDownClass(cls):
        cls.daemon.terminate()
        try:
            cls.daemon.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.daemon.kill()
        cls.tmp.cleanup()

    def _env_for(self, action):
        ah = cu_confirm.action_hash_for(action)
        tok = cu_confirm.mint_token(self.secret, ah, ttl_s=30)
        return {"CU_APPROVAL_TOKEN": tok,
                "CU_CONFIRM_STATE_DIR": str(self.state_dir)}

    def test_type_with_valid_token_passes_gate(self):
        # token valid for the exact action; the type itself may fail for
        # binding reasons (no terminal bound in test) but must NOT fail at
        # the confirm gate
        rc, out = run_terminal(["type", "echo hi"],
                               env_extra=self._env_for("terminal:type:echo hi"))
        err = str(out.get("error", "")).lower()
        self.assertNotIn("confirm-gate", err)

    def test_type_with_wrong_action_token_refused(self):
        rc, out = run_terminal(["type", "echo hi"],
                               env_extra=self._env_for("terminal:type:rm -rf"))
        self.assertFalse(out.get("ok", True))
        self.assertIn("confirm", str(out.get("error", "")).lower())

    def test_exec_with_valid_token_passes_gate(self):
        rc, out = run_terminal(["exec", "echo hi"],
                               env_extra=self._env_for("terminal:exec:cmd:echo hi"))
        err = str(out.get("error", "")).lower()
        self.assertNotIn("confirm-gate", err)


if __name__ == "__main__":
    unittest.main()
