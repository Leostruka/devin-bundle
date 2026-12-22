"""Mouse/keyboard local physical input synthesis enforcement.

Local (non-scoped, non-remote) input synthesis is outside any bound scope
and therefore privileged: it requires physical approval evidence through
the confirm substrate. Scoped-channel delivery to bound windows is exempt
(binding is the authorization act). dry-run never requires approval.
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


def run_cli(script, args, env_extra=None, timeout=20):
    env = dict(os.environ)
    env["CU_CONFIRM_INTERACTIVE"] = "0"
    env.pop("CU_SESSION", None)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(EXT / script), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    lines = [l for l in proc.stdout.strip().splitlines() if l.strip()]
    try:
        out = json.loads(lines[-1])
    except Exception:
        out = {"ok": None, "raw": proc.stdout[-200:], "stderr": proc.stderr[-300:]}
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


class TestMouseGate(unittest.TestCase):
    def test_click_refused_without_daemon(self):
        rc, out = run_cli("mouse.py", ["click", "100", "100"])
        self.assertFalse(out.get("ok", True), f"expected refusal, got {out}")
        self.assertIn("confirm", str(out.get("error", "")).lower())

    def test_move_refused_without_daemon(self):
        rc, out = run_cli("mouse.py", ["move", "100", "100"])
        self.assertFalse(out.get("ok", True))

    def test_scroll_refused_without_daemon(self):
        rc, out = run_cli("mouse.py", ["scroll", "100", "100", "--dy", "3"])
        self.assertFalse(out.get("ok", True))

    def test_dry_run_not_gated(self):
        # dry-run dispatches no input; must pass the gate even with no daemon
        rc, out = run_cli("mouse.py", ["click", "100", "100", "--dry-run"])
        err = str(out.get("error", "")).lower()
        self.assertNotIn("confirm-gate", err)


class TestTypeGate(unittest.TestCase):
    def test_type_refused_without_daemon(self):
        rc, out = run_cli("type_text.py", ["hello"])
        self.assertFalse(out.get("ok", True))
        self.assertIn("confirm", str(out.get("error", "")).lower())

    def test_key_refused_without_daemon(self):
        rc, out = run_cli("type_text.py", ["--key", "enter"])
        self.assertFalse(out.get("ok", True))


@unittest.skipUnless(sys.platform == "win32", "Windows low-level hooks required")
class TestInputGateWithToken(unittest.TestCase):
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

    def test_click_with_mouse_class_token_passes_gate(self):
        rc, out = run_cli("mouse.py", ["click", "100", "100", "--dry-run"],
                          env_extra=self._env_for("mouse:input-synthesis"))
        self.assertNotIn("confirm-gate", str(out.get("error", "")).lower())
        # a real run would synthesize input; dry-run proves gate passage only

    def test_type_with_keyboard_class_token_passes_gate(self):
        rc, out = run_cli("type_text.py", ["--key", "enter", "--dry-run"],
                          env_extra=self._env_for("keyboard:input-synthesis"))
        self.assertNotIn("confirm-gate", str(out.get("error", "")).lower())

    def test_mouse_token_does_not_authorize_keyboard(self):
        rc, out = run_cli("type_text.py", ["hello"],
                          env_extra=self._env_for("mouse:input-synthesis"))
        self.assertFalse(out.get("ok", True))


if __name__ == "__main__":
    unittest.main()
