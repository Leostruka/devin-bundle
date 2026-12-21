"""Actuator-side gate: policy resolution for privileged actions.

Resolution order:
1. explicit --approval-token valid for this action hash -> allow
2. CU_APPROVAL_TOKEN env var valid for this action hash -> allow
3. daemon present -> blocking interactive approval (attended path)
4. anything else -> fail-closed refusal
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extensions" / "computer-use"))

import cu_confirm


class TestGatePure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_fail_closed_without_daemon(self):
        r = cu_confirm.gate("terminal:send-to:rm x", state_dir=self.state_dir,
                            interactive=False)
        self.assertFalse(r["allowed"])
        self.assertEqual(r["reason"], "daemon-absent")

    def test_valid_explicit_token_allows_without_daemon(self):
        # tokens are verifiable offline against the published secret file;
        # simulate a state dir left by a dead-but-recent daemon? No: secret
        # must come from a live daemon. Use a live fixture instead.
        secret = cu_confirm.generate_secret()
        ah = cu_confirm.action_hash_for("terminal:send-to:echo hi")
        tok = cu_confirm.mint_token(secret, ah, ttl_s=30)
        # write a state file manually (simulating live daemon layout)
        import json as _json
        (self.state_dir / cu_confirm.STATE_FILE).write_text(_json.dumps({
            "port": 1, "pid": 99999999, "secret_hex": secret.hex(),
        }), encoding="utf-8")
        with mock.patch.object(cu_confirm, "daemon_healthy", return_value=True), \
             mock.patch.object(cu_confirm, "load_secret", return_value=secret):
            r = cu_confirm.gate("terminal:send-to:echo hi", token=tok,
                                state_dir=self.state_dir, interactive=False)
        self.assertTrue(r["allowed"])

    def test_wrong_action_token_denied(self):
        secret = cu_confirm.generate_secret()
        tok = cu_confirm.mint_token(secret, cu_confirm.action_hash_for("a"), ttl_s=30)
        with mock.patch.object(cu_confirm, "daemon_healthy", return_value=True), \
             mock.patch.object(cu_confirm, "load_secret", return_value=secret):
            r = cu_confirm.gate("b", token=tok, state_dir=self.state_dir,
                                interactive=False)
        self.assertFalse(r["allowed"])

    def test_env_token_accepted(self):
        secret = cu_confirm.generate_secret()
        ah = cu_confirm.action_hash_for("mouse:click")
        tok = cu_confirm.mint_token(secret, ah, ttl_s=30)
        with mock.patch.object(cu_confirm, "daemon_healthy", return_value=True), \
             mock.patch.object(cu_confirm, "load_secret", return_value=secret), \
             mock.patch.dict(os.environ, {"CU_APPROVAL_TOKEN": tok}):
            r = cu_confirm.gate("mouse:click", state_dir=self.state_dir,
                                interactive=False)
        self.assertTrue(r["allowed"])

    def test_action_key_normalization(self):
        # the action hash must be over the exact canonical action string
        ah = cu_confirm.action_hash_for("terminal:send-to:echo hi")
        secret = cu_confirm.generate_secret()
        tok = cu_confirm.mint_token(secret, ah, ttl_s=30)
        with mock.patch.object(cu_confirm, "daemon_healthy", return_value=True), \
             mock.patch.object(cu_confirm, "load_secret", return_value=secret):
            ok = cu_confirm.gate("terminal:send-to:echo hi", token=tok,
                                 state_dir=self.state_dir, interactive=False)
            bad = cu_confirm.gate("terminal:send-to:echo hi ", token=tok,
                                  state_dir=self.state_dir, interactive=False)
        self.assertTrue(ok["allowed"])
        self.assertFalse(bad["allowed"])


if __name__ == "__main__":
    unittest.main()
