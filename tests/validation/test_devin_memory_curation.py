"""Scope, curation and propose-lane workflow tests (split from test_devin_memory.py)."""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

import pytest


WRAPPER = Path(__file__).resolve().parents[2] / "extensions/devin-memory/wrapper.py"
from validation.conftest import _profile_cli, _remember  # noqa: F401


def test_scope_manual_resume(tmp_path, cli):
    run, profile = cli
    first = tmp_path / "a" / "same-name"
    second = tmp_path / "b" / "same-name"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    assert run(first, "status") == {"state": "uninitialized", "revision": 0, "pending": 0, "pending_keys": []}
    assert run(first, "search", "pytest") == []
    assert not profile.exists()

    (first / "decisao.md").write_text("Run pytest -q for integration.", encoding="utf-8")
    run(first, "remember", "--scope", "project", "--key", "tests", "--file", "decisao.md")
    subdirectory = first / "src"
    subdirectory.mkdir()
    hit, = run(subdirectory, "search", "pytest")
    assert hit["key"] == "tests"
    assert hit["source"] == "decisao.md"
    assert "pytest -q" in hit["excerpt"]

    (second / "outra.md").write_text("Use tox for integration.", encoding="utf-8")
    run(second, "remember", "--scope", "project", "--key", "tests", "--file", "outra.md")
    assert run(second, "search", "pytest") == []
    assert run(first, "search", "tox") == []

    (first / "global.md").write_text("Prefer revis\u00e3o before shipping.", encoding="utf-8")
    run(first, "remember", "--scope", "global", "--key", "review", "--file", "global.md")
    for cwd in (first, second, tmp_path):
        hit, = run(cwd, "search", "revisao")
        assert hit["scope"] == "global"
        assert hit["source"] == "global.md"
    assert run(tmp_path, "search", "pytest") == []


def test_invalid_or_duplicate_note_preserves_store(tmp_path, cli):
    run, profile = cli
    source = tmp_path / "note.md"
    args = ("remember", "--scope", "project", "--key", "decision", "--file", "note.md")
    for invalid in (b"  ", b"x" * 8193, b"\xff"):
        source.write_bytes(invalid)
        assert run(tmp_path, *args, ok=False) == "E_FORMAT"
    assert not profile.exists()

    source.write_text("Use pytest.", encoding="utf-8")
    run(tmp_path, *args)
    before = run(tmp_path, "status")
    source.write_text("Use tox.", encoding="utf-8")
    assert run(tmp_path, *args, ok=False) == "E_EXISTS"
    assert run(tmp_path, "status") == before
    assert run(tmp_path, "search", 'pytest" NOT "never')[0]["key"] == "decision"
    assert run(tmp_path, "search", 'tox" OR "("') == []


def test_curation_edit_archive_review(tmp_path, cli):
    run, _ = cli
    args = ("remember", "--scope", "project", "--key", "runner", "--file")
    (tmp_path / "first.md").write_text("Use pytest.", encoding="utf-8")
    (tmp_path / "second.md").write_text("Use tox.", encoding="utf-8")
    first = run(tmp_path, *args, "first.md")["version"]
    second = run(tmp_path, *args, "second.md", "--base-version", first)["version"]
    assert first != second
    assert run(tmp_path, "search", "pytest") == []
    hit, = run(tmp_path, "search", "tox")
    assert (hit["version"], hit["source"]) == (second, "second.md")

    before = run(tmp_path, "status")
    assert run(tmp_path, *args, "first.md", "--base-version", first, ok=False) == "E_PLAN_STALE"
    assert run(tmp_path, "status") == before
    assert run(tmp_path, "search", "tox")[0]["version"] == second

    run(tmp_path, "archive", "runner", "--scope", "project")
    assert run(tmp_path, "search", "tox") == []
    history = run(tmp_path, "review", "runner")["versions"]
    assert [(v["version"], v["state"], v["source"], v["body"]) for v in history] == [
        (second, "archived", "second.md", "Use tox."),
        (first, "superseded", "first.md", "Use pytest."),
    ]
    before = run(tmp_path, "status")
    run(tmp_path, "archive", "runner", "--scope", "project")
    assert run(tmp_path, *args, "second.md", "--base-version", second, ok=False) == "E_PLAN_STALE"
    assert run(tmp_path, "status") == before

    run(tmp_path, "review", "runner", "--scope", "project", "--approve", first)
    assert run(tmp_path, "search", "pytest")[0]["version"] == first
    assert run(tmp_path, "search", "tox") == []
    assert len(run(tmp_path, "review", "runner")["versions"]) == 2


def test_activation_provenance_remember_review_and_reactivation(tmp_path, cli):
    """Activation provenance is factual and immutable per activation event.

    Existing history must not be rewritten. A version that is superseded keeps
    its original activation record; reactivation adds a second event rather
    than overwriting the first.
    """
    run, _ = cli
    args = ("remember", "--scope", "project", "--key", "runner", "--file")
    (tmp_path / "first.md").write_text("Use pytest.", encoding="utf-8")
    (tmp_path / "second.md").write_text("Use tox.", encoding="utf-8")
    first = run(
        tmp_path, *args, "first.md", "--actor", "user", "--session-id", "session-one",
    )["version"]
    second = run(
        tmp_path, *args, "second.md", "--base-version", first,
        "--actor", "agent", "--session-id", "session-two",
    )["version"]

    history = {v["version"]: v for v in run(tmp_path, "review", "runner")["versions"]}
    assert history[first]["state"] == "superseded"
    assert history[first]["activation_count"] == 1
    assert history[first]["activation"]["actor"] == "user"
    assert history[first]["activation"]["mechanism"] == "cli-remember"
    assert history[first]["activation"]["command"] == "devin-memory remember"
    assert history[first]["activation"]["session_id"] == "session-one"
    assert history[first]["activation"]["activated_at"].endswith("Z")
    assert history[second]["activation_count"] == 1
    assert history[second]["activation"]["actor"] == "agent"
    assert history[second]["activation"]["session_id"] == "session-two"

    run(
        tmp_path, "review", "runner", "--scope", "project", "--approve", first,
        "--actor", "user", "--session-id", "session-three",
    )
    history = {v["version"]: v for v in run(tmp_path, "review", "runner")["versions"]}
    assert history[first]["state"] == "active"
    assert history[first]["activation_count"] == 2
    assert history[first]["activation"]["actor"] == "user"
    assert history[first]["activation"]["mechanism"] == "cli-review-approve"
    assert history[first]["activation"]["command"] == "devin-memory review --approve"
    assert history[first]["activation"]["session_id"] == "session-three"
    assert history[second]["state"] == "superseded"
    assert history[second]["activation_count"] == 1


def test_activation_provenance_reaffirmation_records_event(tmp_path, cli):
    """Explicit approval of an already-active version is still provenance."""
    run, _ = cli
    (tmp_path / "note.md").write_text("Use pytest.", encoding="utf-8")
    version = run(
        tmp_path, "remember", "--scope", "project", "--key", "runner", "--file", "note.md",
    )["version"]
    run(
        tmp_path, "review", "runner", "--scope", "project", "--approve", version,
        "--actor", "user", "--session-id", "reaffirm",
    )
    entry, = run(tmp_path, "review", "runner")["versions"]
    assert entry["activation_count"] == 2
    assert entry["activation"]["actor"] == "user"
    assert entry["activation"]["mechanism"] == "cli-review-approve"
    assert entry["activation"]["session_id"] == "reaffirm"


def test_activation_provenance_defaults_to_unknown(tmp_path, cli):
    """No actor or session is ever inferred. Missing provenance stays unknown."""
    run, _ = cli
    (tmp_path / "note.md").write_text("Use pytest.", encoding="utf-8")
    version = run(
        tmp_path, "remember", "--scope", "project", "--key", "runner", "--file", "note.md",
    )["version"]
    entry, = run(tmp_path, "review", "runner")["versions"]
    assert entry["version"] == version
    assert entry["activation_count"] == 1
    assert entry["activation"]["actor"] == "unknown"
    assert entry["activation"]["mechanism"] == "cli-remember"
    assert entry["activation"]["command"] == "devin-memory remember"
    assert entry["activation"]["session_id"] == ""


def test_activation_provenance_migrated_rows_stay_unattributed(tmp_path, cli):
    """Rows activated before the provenance schema must not gain fake metadata."""
    run, profile = cli
    db_path = profile / "devin" / "memory-v1" / "memory.sqlite3"
    db_path.parent.mkdir(parents=True)
    body = "Use unittest."
    version = sha256(body.encode("utf-8")).hexdigest()
    with closing(sqlite3.connect(db_path)) as db, db:
        db.executescript(
            "CREATE TABLE state (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL);"
            "INSERT INTO state VALUES (1, 1);"
            "CREATE TABLE scopes (id TEXT PRIMARY KEY, root TEXT UNIQUE);"
            "INSERT INTO scopes VALUES ('global', NULL);"
            "CREATE TABLE notes (id INTEGER PRIMARY KEY, scope TEXT NOT NULL REFERENCES scopes(id),"
            " key TEXT NOT NULL, version TEXT NOT NULL, body TEXT NOT NULL, source TEXT NOT NULL,"
            " UNIQUE(scope, key));"
            "CREATE VIRTUAL TABLE fts_global USING fts5(body, content='', tokenize='unicode61');"
        )
        db.execute("INSERT INTO notes VALUES (7, 'global', 'runner', ?, ?, 'old.md')", (version, body))
        db.execute("INSERT INTO fts_global(rowid, body) VALUES (7, ?)", (body,))

    (tmp_path / "new.md").write_text("Use pytest.", encoding="utf-8")
    new_version = run(
        tmp_path, "remember", "--scope", "global", "--key", "runner",
        "--file", "new.md", "--base-version", version, "--actor", "agent",
    )["version"]
    history = {v["version"]: v for v in run(tmp_path, "review", "runner")["versions"]}
    assert history[version]["activation_count"] == 0
    assert history[version]["activation"] is None
    assert history[new_version]["activation_count"] == 1
    assert history[new_version]["activation"]["actor"] == "agent"
    with closing(sqlite3.connect(db_path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 5
        assert db.execute("SELECT COUNT(*) FROM activations").fetchone()[0] == 1


def test_activation_provenance_layout4_upgrade(tmp_path, cli):
    """Existing layout-4 stores upgrade without re-running the layout-4 migration."""
    run, profile = cli
    (tmp_path / "first.md").write_text("Use pytest.", encoding="utf-8")
    (tmp_path / "second.md").write_text("Use tox.", encoding="utf-8")
    first = run(
        tmp_path, "remember", "--scope", "project", "--key", "runner", "--file", "first.md",
    )["version"]
    db_path = profile / "devin" / "memory-v1" / "memory.sqlite3"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("DROP TABLE activations")
        db.execute("PRAGMA user_version = 4")

    second = run(
        tmp_path, "remember", "--scope", "project", "--key", "runner", "--file", "second.md",
        "--base-version", first, "--actor", "agent",
    )["version"]
    history = {v["version"]: v for v in run(tmp_path, "review", "runner")["versions"]}
    assert history[first]["activation_count"] == 0
    assert history[second]["activation_count"] == 1
    with closing(sqlite3.connect(db_path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 5


def test_activation_provenance_rejects_untrusted_metadata(tmp_path, cli):
    run, _ = cli
    (tmp_path / "note.md").write_text("Use pytest.", encoding="utf-8")
    base = ("remember", "--scope", "project", "--key", "runner", "--file", "note.md")
    assert run(tmp_path, *base, "--session-id", "bad\nsession", ok=False) == "E_FORMAT"
    assert run(tmp_path, *base, "--session-id", "bad session", ok=False) == "E_FORMAT"
    assert run(tmp_path, *base, "--session-id", "x" * 129, ok=False) == "E_FORMAT"
    assert run(tmp_path, "review", "runner", "--actor", "user", ok=False) == "E_FORMAT"


def test_activation_provenance_plain_review_output(tmp_path, cli):
    run, profile = cli
    (tmp_path / "note.md").write_text("Use pytest.", encoding="utf-8")
    run(
        tmp_path, "remember", "--scope", "project", "--key", "runner", "--file", "note.md",
        "--actor", "agent", "--session-id", "plain-session",
    )
    env = dict(os.environ, LOCALAPPDATA=str(profile), XDG_STATE_HOME=str(profile))
    proc = subprocess.run(
        [sys.executable, str(WRAPPER), "review", "runner", "--scope", "project"],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=30,
    )
    assert proc.returncode == 0
    assert "Activation:" in proc.stdout
    assert "declared actor agent via cli-remember" in proc.stdout
    assert "plain-session" in proc.stdout
    assert "1 event(s)" in proc.stdout


def test_propose_pending_never_searchable_until_approved(tmp_path, cli):
    """ADR-02 (ig8yt1): agent-generated candidates enter pending and never
    self-activate. Search ignores them; review shows them; approve activates."""
    run, _ = cli
    (tmp_path / "candidate.md").write_text("Session distilled: use pytest -x for failures.", encoding="utf-8")
    proposed = run(tmp_path, "propose", "--scope", "project", "--key", "distilled", "--file", "candidate.md")
    assert proposed["state"] == "pending"
    assert proposed["key"] == "distilled"

    assert run(tmp_path, "search", "distilled") == []
    assert run(tmp_path, "search", "pytest") == []
    status = run(tmp_path, "status")
    assert status["pending"] == 1

    history = run(tmp_path, "review", "distilled")["versions"]
    assert [(v["version"], v["state"]) for v in history] == [(proposed["version"], "pending")]

    run(tmp_path, "propose", "--scope", "project", "--key", "distilled", "--file", "candidate.md", ok=False)

    run(tmp_path, "review", "distilled", "--scope", "project", "--approve", proposed["version"])
    hit, = run(tmp_path, "search", "distilled")
    assert hit["version"] == proposed["version"]
    assert "pytest -x" in hit["excerpt"]
    assert run(tmp_path, "status")["pending"] == 0


def test_propose_sanitization_matches_remember(tmp_path, cli):
    """Proposals pass through the same boundary validation as remember:
    credential files refused, private keys refused, body limit enforced."""
    run, _ = cli
    (tmp_path / ".env").write_text("TOKEN=abc", encoding="utf-8")
    assert run(tmp_path, "propose", "--key", "creds", "--file", ".env", ok=False) == "E_FORMAT"
    (tmp_path / "key.md").write_text("-----BEGIN PRIVATE KEY-----\nabc", encoding="utf-8")
    assert run(tmp_path, "propose", "--key", "pk", "--file", "key.md", ok=False) == "E_FORMAT"
    assert run(tmp_path, "status")["pending"] == 0


def test_status_lists_pending_keys_for_review(tmp_path, cli):
    """Governance loop closure: SessionEnd reports the pending count, and
    status must expose WHICH keys await review - a count without keys is
    not actionable."""
    run, _ = cli
    (tmp_path / "a.md").write_text("candidate alpha body", encoding="utf-8")
    (tmp_path / "b.md").write_text("candidate beta body", encoding="utf-8")
    run(tmp_path, "propose", "--scope", "project", "--key", "alpha", "--file", "a.md")
    run(tmp_path, "propose", "--scope", "global", "--key", "beta", "--file", "b.md")
    status = run(tmp_path, "status")
    assert status["pending"] == 2
    by_key = {entry["key"]: entry["scope"] for entry in status["pending_keys"]}
    assert set(by_key) == {"alpha", "beta"}
    assert by_key["alpha"].startswith("project:")
    assert by_key["beta"] == "global"
    # after approval the key leaves the pending list
    versions = run(tmp_path, "review", "alpha")["versions"]
    run(tmp_path, "review", "alpha", "--scope", "project", "--approve", versions[0]["version"])
    status = run(tmp_path, "status")
    assert status["pending"] == 1
    assert [entry["key"] for entry in status["pending_keys"]] == ["beta"]


def test_curation_requires_explicit_mutation_scope(tmp_path, cli):
    run, profile = cli
    archive = ("archive", "runner", "--scope", "project")
    assert "--approve" in run(tmp_path, "review", "--help")["help"]
    assert run(tmp_path, *archive, ok=False) == "E_NOT_FOUND"
    assert not profile.exists()
    (tmp_path / "project.md").write_text("Use pytest.", encoding="utf-8")
    (tmp_path / "global.md").write_text("Use tox.", encoding="utf-8")
    remember = ("remember", "--key", "runner", "--file")
    project = run(tmp_path, *remember, "project.md", "--scope", "project")["version"]
    global_note = run(tmp_path, *remember, "global.md", "--scope", "global")["version"]
    before = run(tmp_path, "status")
    assert run(tmp_path, "review", "runner", ok=False) == "E_SCOPE"
    assert run(tmp_path, "archive", "runner", ok=False) == "E_FORMAT"
    assert run(tmp_path, "review", "runner", "--approve", project, ok=False) == "E_FORMAT"
    assert run(tmp_path, *remember, "global.md", "--base-version", project, ok=False) == "E_FORMAT"
    assert run(
        tmp_path, "review", "runner", "--scope", "project", "--approve", global_note, ok=False
    ) == "E_NOT_FOUND"
    assert run(tmp_path, "status") == before

    run(tmp_path, *archive)
    assert run(tmp_path, "search", "pytest") == []
    assert run(tmp_path, "search", "tox")[0]["version"] == global_note


def test_curation_preserves_t01_store(tmp_path, cli):
    run, profile = cli
    db_path = profile / "devin" / "memory-v1" / "memory.sqlite3"
    db_path.parent.mkdir(parents=True)
    body = "Use unittest."
    version = sha256(body.encode("utf-8")).hexdigest()
    with closing(sqlite3.connect(db_path)) as db, db:
        db.executescript(
            "CREATE TABLE state (id INTEGER PRIMARY KEY, revision INTEGER NOT NULL);"
            "INSERT INTO state VALUES (1, 1);"
            "CREATE TABLE scopes (id TEXT PRIMARY KEY, root TEXT UNIQUE);"
            "INSERT INTO scopes VALUES ('global', NULL);"
            "CREATE TABLE notes (id INTEGER PRIMARY KEY, scope TEXT NOT NULL REFERENCES scopes(id),"
            " key TEXT NOT NULL, version TEXT NOT NULL, body TEXT NOT NULL, source TEXT NOT NULL,"
            " UNIQUE(scope, key));"
            "CREATE VIRTUAL TABLE fts_global USING fts5(body, content='', tokenize='unicode61');"
        )
        db.execute("INSERT INTO notes VALUES (7, 'global', 'runner', ?, ?, 'old.md')", (version, body))
        db.execute("INSERT INTO fts_global(rowid, body) VALUES (7, ?)", (body,))

    original = db_path.read_bytes()
    assert run(tmp_path, "review", "runner")["versions"][0]["version"] == version
    assert run(tmp_path, "search", "unittest")[0]["source"] == "old.md"
    assert db_path.read_bytes() == original

    (tmp_path / "new.md").write_text("Use pytest.", encoding="utf-8")
    run(
        tmp_path, "remember", "--scope", "global", "--key", "runner",
        "--file", "new.md", "--base-version", version,
    )
    assert run(tmp_path, "status") == {"state": "ready", "revision": 2, "pending": 0, "pending_keys": []}
    assert run(tmp_path, "search", "unittest") == []
    assert run(tmp_path, "search", "pytest")[0]["source"] == "new.md"
    old = run(tmp_path, "review", "runner")["versions"][1]
    assert (old["version"], old["source"], old["body"]) == (version, "old.md", body)


def test_grandfather_records_retroactive_activation_for_unrecorded_active(tmp_path, cli):
    """User decision 2026-12-09: active versions whose activation predates
    provenance recording may be marked with a retroactive grandfather event
    declared by the user. The event never rewrites history: versions that
    already carry activation records are untouched, the mechanism is honestly
    labeled retroactive-grandfather, and preview does not write."""
    run, _ = cli
    (tmp_path / "note.md").write_text("Use pytest.", encoding="utf-8")
    version = run(
        tmp_path, "remember", "--scope", "project", "--key", "runner", "--file", "note.md",
    )["version"]

    # Strip the recorded activation to simulate a pre-provenance entry.
    import sqlite3 as _sqlite3
    db_path = None
    for base in (tmp_path / "local state",):
        candidate = base / "devin" / "memory-v1" / "memory.sqlite3"
        if candidate.is_file():
            db_path = candidate
    assert db_path is not None, "memory store not created in test profile"
    with closing(_sqlite3.connect(str(db_path))) as db:
        db.execute("DELETE FROM activations")
        db.commit()

    history = run(tmp_path, "review", "runner")["versions"]
    assert history[0]["activation_count"] == 0

    # Preview writes nothing.
    preview = run(tmp_path, "grandfather", "--actor", "user", "--session-id", "grandfather-20261209")
    assert preview["apply"] is False
    assert preview["count"] >= 1
    assert any(row["key"] == "runner" for row in preview["entries"])
    history = run(tmp_path, "review", "runner")["versions"]
    assert history[0]["activation_count"] == 0

    # Apply records exactly one honest retroactive event.
    applied = run(tmp_path, "grandfather", "--actor", "user",
                  "--session-id", "grandfather-20261209", "--apply")
    assert applied["apply"] is True
    assert applied["count"] >= 1
    history = {v["version"]: v for v in run(tmp_path, "review", "runner")["versions"]}
    assert history[version]["activation_count"] == 1
    activation = history[version]["activation"]
    assert activation["actor"] == "user"
    assert activation["mechanism"] == "retroactive-grandfather"
    assert activation["session_id"] == "grandfather-20261209"
    assert activation["activated_at"].endswith("Z")

    # Second run is a no-op: recorded versions are never double-marked.
    second = run(tmp_path, "grandfather", "--actor", "user",
                 "--session-id", "grandfather-20261209", "--apply")
    assert second["count"] == 0
    history = {v["version"]: v for v in run(tmp_path, "review", "runner")["versions"]}
    assert history[version]["activation_count"] == 1
