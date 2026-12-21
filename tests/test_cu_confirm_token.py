"""cu_confirm token cryptography: HMAC-signed approval tokens.

Invariant: a token proves physical approval happened inside the daemon.
Tokens are minted only by the daemon (secret in daemon memory), bound to
an exact action hash, and expire within a short TTL.
"""
import hashlib
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extensions" / "computer-use"))

import cu_confirm


def action_hash(action: str) -> str:
    return hashlib.sha256(action.encode("utf-8")).hexdigest()


class TestTokenCrypto(unittest.TestCase):
    def test_mint_verify_roundtrip(self):
        secret = cu_confirm.generate_secret()
        ah = action_hash("terminal:send-to:echo hello")
        tok = cu_confirm.mint_token(secret, ah, ttl_s=30)
        self.assertTrue(cu_confirm.verify_token(secret, tok, ah))

    def test_wrong_action_rejected(self):
        secret = cu_confirm.generate_secret()
        tok = cu_confirm.mint_token(secret, action_hash("cmd:a"), ttl_s=30)
        self.assertFalse(cu_confirm.verify_token(secret, tok, action_hash("cmd:b")))

    def test_expired_token_rejected(self):
        secret = cu_confirm.generate_secret()
        ah = action_hash("cmd:x")
        tok = cu_confirm.mint_token(secret, ah, ttl_s=-1)
        time.sleep(0.01)
        self.assertFalse(cu_confirm.verify_token(secret, tok, ah))

    def test_tampered_token_rejected(self):
        secret = cu_confirm.generate_secret()
        ah = action_hash("cmd:x")
        tok = cu_confirm.mint_token(secret, ah, ttl_s=30)
        tampered = tok[:-2] + ("aa" if not tok.endswith("aa") else "bb")
        self.assertFalse(cu_confirm.verify_token(secret, tampered, ah))

    def test_wrong_secret_rejected(self):
        tok = cu_confirm.mint_token(cu_confirm.generate_secret(), action_hash("cmd:x"), ttl_s=30)
        self.assertFalse(cu_confirm.verify_token(cu_confirm.generate_secret(), tok, action_hash("cmd:x")))

    def test_malformed_token_rejected(self):
        secret = cu_confirm.generate_secret()
        for bad in ("", "x", "not-a-token", None):
            self.assertFalse(cu_confirm.verify_token(secret, bad, action_hash("cmd:x")))


if __name__ == "__main__":
    unittest.main()
