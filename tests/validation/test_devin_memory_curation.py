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
