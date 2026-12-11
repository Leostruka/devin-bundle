"""Activation provenance schema and normalization."""

from datetime import datetime, timezone
import re

from .errors import MemoryFailure


ACTORS = ("user", "agent", "unknown")
ACTIVATION_COMMANDS = {
    "cli-remember": "devin-memory remember",
    "cli-review-approve": "devin-memory review --approve",
    "retroactive-grandfather": "devin-memory grandfather (retroactive user declaration)",
}
SESSION_ID_LIMIT = 128
SESSION_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")


def schema(db, layout):
    db.execute(
        "CREATE TABLE IF NOT EXISTS activations (id INTEGER PRIMARY KEY, "
        "entry_id INTEGER NOT NULL REFERENCES entries(id), activated_at TEXT NOT NULL, "
        "actor TEXT NOT NULL CHECK(actor IN ('user', 'agent', 'unknown')), "
        "mechanism TEXT NOT NULL, command TEXT NOT NULL, "
        "session_id TEXT NOT NULL DEFAULT '' CHECK(length(session_id) <= 128))"
    )
    db.execute("CREATE INDEX IF NOT EXISTS activations_by_entry ON activations(entry_id, id DESC)")
    db.execute(f"PRAGMA user_version = {layout}")


def context(provenance, mechanism):
    """Normalize declared activation metadata without inferring facts."""
    if mechanism not in ACTIVATION_COMMANDS:
        raise MemoryFailure("E_STORE", "Unsupported activation mechanism.")
    provenance = provenance or {}
    actor = provenance.get("actor") or "unknown"
    if actor not in ACTORS:
        raise MemoryFailure("E_FORMAT", "Use --actor user, agent, or unknown.")
    session_id = provenance.get("session_id") or ""
    if (not isinstance(session_id, str) or len(session_id) > SESSION_ID_LIMIT
            or (session_id and not SESSION_ID.fullmatch(session_id))):
        raise MemoryFailure("E_FORMAT", "Use an ASCII alphanumeric session id (also ._-) of at most 128 characters.")
    return {
        "actor": actor,
        "mechanism": mechanism,
        "command": ACTIVATION_COMMANDS[mechanism],
        "session_id": session_id,
    }


def record(db, target, activation):
    activated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    db.execute(
        "INSERT INTO activations (entry_id, activated_at, actor, mechanism, command, session_id) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            target["id"], activated_at, activation["actor"], activation["mechanism"],
            activation["command"], activation["session_id"],
        ),
    )
