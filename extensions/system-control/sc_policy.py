"""Policy layer: deny-wins classification and one-shot confirmations.

Tokens are random 256-bit values stored as <token>.json containing only
{digest, created_at, expires_at} — never the raw request or its args.
Consumption is arbitrated by a canonical per-token claim file created with
O_CREAT|O_EXCL, then deletes the token file before validation returns,
including mismatch and expiry. Deny always wins; unknown capabilities deny.
"""

import hashlib
import hmac
import json
import math
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

import sc_contract as contract


STATE_DIR = (Path(tempfile.gettempdir())
             / "devin-system-control-confirmations")

DENY = {"file.delete", "disk.format", "security.disable",
        "credential.read"}
CONFIRM = {
    "process.exec", "process.cancel", "session.spawn", "session.send",
    "session.cancel", "daemon.stop", "service.restart", "file.copy",
    "file.copy_overwrite", "broker.dispatch",
}
ALLOW = {
    "capabilities", "process.observe", "process.wait", "service.observe",
    "file.inspect", "events.open", "events.drain", "events.close",
    "events.list",
    "session.status", "session.recv", "session.resize", "session.close",
    "daemon.start", "daemon.status", "broker.status",
}

TTL_MAX_S = 120
_CLAIM_STALE_S = TTL_MAX_S + 5.0
_TOKEN_RE = re.compile(r"[0-9a-f]{64}")


def request_digest(request: dict) -> str:
    """Canonical SHA-256 over the validated request.

    policy.confirmation_id is stripped so an issued token does not
    change the digest; every other field is bound.
    """
    req = contract.validate_request(request)
    if "policy" in req:
        pol = dict(req["policy"])
        pol.pop("confirmation_id", None)
        req["policy"] = pol
    canonical = json.dumps(req, sort_keys=True,
                           separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def classify(request: dict) -> dict:
    """Classify capability: DENY → CONFIRM → ALLOW → unknown deny."""
    req = contract.validate_request(request)
    cap = req["capability"]
    if cap in DENY:
        return {"decision": "deny", "reason": "capability_denied"}
    if cap in CONFIRM:
        return {"decision": "confirm", "reason": "confirmation_required"}
    if cap in ALLOW:
        return {"decision": "allow", "reason": "capability_allowed"}
    return {"decision": "deny", "reason": "unknown_capability"}


def _ensure_state_dir():
    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    try:
        os.chmod(STATE_DIR, 0o700)
    except OSError:
        pass  # best-effort on Windows


def _write_metadata(path, meta):
    """Atomic write: random sibling temp file (0o600), fsync, replace."""
    fd, tmpname = tempfile.mkstemp(dir=str(STATE_DIR), prefix=".tok-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(meta, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmpname, path)
    except BaseException:
        try:
            os.unlink(tmpname)
        except OSError:
            pass
        raise


def issue_confirmation(request: dict, ttl_s: int = 120) -> dict:
    """Issue a one-shot token bound to the request digest.

    Only capabilities classified "confirm" may be issued a token —
    deny wins over confirmation.
    """
    if classify(request)["decision"] != "confirm":
        raise contract.InvalidRequest(
            "capability does not require confirmation")
    if (isinstance(ttl_s, bool) or not isinstance(ttl_s, int)
            or not 1 <= ttl_s <= TTL_MAX_S):
        raise contract.InvalidRequest(
            f"ttl_s must be an integer in [1, {TTL_MAX_S}]")
    digest = request_digest(request)
    token = secrets.token_hex(32)
    _ensure_state_dir()
    now = time.time()
    expires_at = now + ttl_s
    _write_metadata(STATE_DIR / f"{token}.json",
                    {"digest": digest, "created_at": now,
                     "expires_at": expires_at})
    return {"confirmation_id": token, "expires_at": expires_at}


def _read_claimed(path, attempts=5):
    """Read an already-claimed token file, retrying transient OSError
    (e.g. Windows AV/indexer locks). Only reached after the atomic
    claim; the claim itself is never retried."""
    for attempt in range(attempts):
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            if attempt + 1 == attempts:
                raise
            time.sleep(0.01)


def _unlink_retry(path, attempts=4):
    """Unlink with bounded backoff for transient Windows locks. Returns
    True when the path is gone, False after the final failure."""
    for attempt in range(attempts):
        try:
            path.unlink()
            return True
        except FileNotFoundError:
            return True
        except OSError:
            if attempt + 1 == attempts:
                return False
            time.sleep(0.05 * (2 ** attempt))
    return False


def _claimed_path(token_path):
    """Deterministic claimed name for a token path. Deterministic naming
    is safe because only the exclusive claim creator ever renames the
    token, and it enables crash recovery of orphaned claimed files."""
    return token_path.with_name(f".consume-{token_path.stem}.claimed")


def _valid_time(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v))


def _metadata_shape_valid(meta) -> bool:
    if (not isinstance(meta, dict)
            or set(meta) != {"digest", "created_at", "expires_at"}):
        return False
    created = meta["created_at"]
    expires = meta["expires_at"]
    return (isinstance(meta["digest"], str) and _valid_time(created)
            and _valid_time(expires) and expires >= created
            and 0 < expires - created <= TTL_MAX_S)


def _token_may_authorize(path) -> bool:
    """Conservative check used only before breaking an abandoned claim."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return False
    except (OSError, UnicodeError):
        return True  # unreadable is not proof that the token is dead
    try:
        meta = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    return _metadata_shape_valid(meta) and time.time() < meta["expires_at"]


def _clear_dead_claim(claim, token_path) -> None:
    """Remove a claim only when it cannot cover a successful validation.

    A young claim is left untouched without reading the token: even a
    transient read can block Windows rename semantics. A claim older than
    the maximum token lifetime plus timestamp slack may be stale. Even then,
    a live unexpired token file means the original claimant may not have
    consumed it yet, so the claim is left alone. Once the token is missing,
    malformed, or expired, consume any remaining token file before breaking
    the claim; then even a delayed original claimant cannot authorize it.
    """
    try:
        age = time.time() - claim.stat().st_mtime
    except OSError:
        return
    if age < _CLAIM_STALE_S:
        return
    if _token_may_authorize(token_path):
        return
    try:
        token_path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        return
    _unlink_retry(_claimed_path(token_path), attempts=1)
    try:
        claim.unlink()
    except OSError:
        pass


def _create_claim(path) -> bool:
    """Atomically create the canonical claim; existence means arbitration lost."""
    try:
        fd = os.open(str(path),
                     os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                     0o600)
    except OSError:
        return False
    try:
        os.close(fd)
    except OSError:
        pass
    return True


def consume_confirmation(request: dict, confirmation_id: str) -> dict:
    """Consume a token: exclusive claim, rename, delete, then validate."""
    digest = request_digest(request)
    if (not isinstance(confirmation_id, str)
            or not _TOKEN_RE.fullmatch(confirmation_id)):
        return {"ok": False, "reason": "unknown_confirmation"}
    path = STATE_DIR / f"{confirmation_id}.json"
    claim = STATE_DIR / f".consume-{confirmation_id}.claim"
    if not _create_claim(claim):
        _clear_dead_claim(claim, path)
        return {"ok": False, "reason": "unknown_confirmation"}
    claimed = _claimed_path(path)
    try:
        # A leftover claimed file can only come from a crashed or failed
        # consumption of this same single-use token; holding the exclusive
        # claim makes its removal safe before the rename.
        _unlink_retry(claimed, attempts=1)
        try:
            os.replace(path, claimed)
        except OSError:
            return {"ok": False, "reason": "unknown_confirmation"}
        try:
            raw = _read_claimed(claimed)
        except (OSError, UnicodeError):
            _unlink_retry(claimed)
            return {"ok": False, "reason": "unknown_confirmation"}
        if not _unlink_retry(claimed):
            return {"ok": False, "reason": "unknown_confirmation"}
        try:
            meta = json.loads(raw)
        except (ValueError, RecursionError):
            return {"ok": False, "reason": "unknown_confirmation"}
        if not _metadata_shape_valid(meta):
            return {"ok": False, "reason": "unknown_confirmation"}
        stored = meta["digest"]
        expires = meta["expires_at"]
        if time.time() >= expires:
            return {"ok": False, "reason": "expired"}
        if not hmac.compare_digest(stored, digest):
            return {"ok": False, "reason": "request_mismatch"}
        return {"ok": True, "reason": "confirmed"}
    finally:
        try:
            claim.unlink()
        except OSError:
            pass
