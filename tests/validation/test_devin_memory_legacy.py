"""Legacy markdown migration tests (split from test_devin_memory.py)."""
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


def _legacy_note(path, body, status="active"):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (
        '---\ntitle: "A fixture note"\ndate: "2026-11-20"\nsession: ""\n'
        "category: decision\ntags:\n  - decision\n"
        f"status: {status}\ncues:\n  - keyword: 'compass'\n  - path: \"src/map.py\"\n---\n{body}\n"
    )
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


def _legacy_hashes(root):
    return {p.relative_to(root): sha256(p.read_bytes()).hexdigest() for p in root.rglob("*.md")}


def test_legacy_migration_read_only(tmp_path, cli, monkeypatch):
    run, profile = cli
    project = tmp_path / "project"
    legacy = project / ".devin" / "memory"
    _legacy_note(legacy / "notes" / "caf\u00e9.md", "Decis\u00e3o: use a compass.")
    _legacy_note(legacy / "decisions" / "caf\u00e9.md", "Retired sextant.", "archived")
    (legacy / "MOC.md").write_text("This index is not a note.", encoding="utf-8")
    monkeypatch.setenv("DEVIN_MEMORY_DIR", str(tmp_path / "not selected"))
    before = _legacy_hashes(legacy)
    migrate = ("migrate", "--project", ".")
    preview = run(project, *migrate)
    assert not preview["applied"]
    assert preview["counts"] == {
        "additions": 2, "new_payloads": 2, "duplicates": 0, "origins": 2,
        "conflicts": 0, "suspended": 0, "pending": 2,
    }
    assert not profile.exists() and _legacy_hashes(legacy) == before
    assert "compass" not in json.dumps(preview)

    apply = (*migrate, "--apply", preview["plan_id"])
    receipt = run(project, *apply)
    assert receipt["applied"] and not receipt["replayed"]
    assert receipt["counts"] == preview["counts"]
    assert _legacy_hashes(legacy) == before
    assert run(project, "search", "compass sextant") == []
    review = ("review", "notes/cafe\u0301.md", "--legacy-path", "--scope", "project")
    note = run(project, *review)
    assert note["scope"].startswith("project:") and note["scope"] in receipt["mapping"].values()
    version = note["versions"][0]
    assert version["state"] == "pending" and version["body"] == "Decis\u00e3o: use a compass.\n"
    assert version["origins"] == [{
        "source": "notes/caf\u00e9.md",
        "legacy": {
            "title": "A fixture note", "category": "decision", "status": "active",
            "cues": [{"keyword": "compass"}, {"path": "src/map.py"}],
        },
    }]
    archived = run(project, "review", "decisions/caf\u00e9.md", "--legacy-path", "--scope", "project")
    assert archived["key"] != note["key"]
    assert archived["versions"][0]["state"] == "pending"
    assert archived["versions"][0]["origins"][0]["legacy"]["status"] == "archived"

    run(project, *review, "--approve", version["version"])
    assert run(project, "search", "compass")[0]["source"] == "notes/caf\u00e9.md"
    assert run(tmp_path, "search", "compass") == []
    db = profile / "devin" / "memory-v1" / "memory.sqlite3"
    ready = db.read_bytes()
    assert run(project, *apply)["replayed"]
    assert db.read_bytes() == ready and _legacy_hashes(legacy) == before


def test_legacy_override_binds_input_and_preserves_provenance(tmp_path, cli):
    run, profile = cli
    project = tmp_path / "project"
    project.mkdir()
    source = tmp_path / "legacy elsewhere"
    note = source / "sample.md"
    _legacy_note(note, "Shared body.")
    local = _remember(run, project, "local", "local.md", "Shared body.\n", "project")
    migrate = ("migrate", "--project", ".", "--source", str(source))
    db = profile / "devin" / "memory-v1" / "memory.sqlite3"
    before = db.read_bytes()
    assert run(project, "migrate", "--project", ".", ok=False) == "E_IO"
    preview = run(project, *migrate)
    assert db.read_bytes() == before
    assert preview["counts"]["duplicates"] == 1 and preview["counts"]["new_payloads"] == 0
    assert run(
        project, "migrate", "--project", str(tmp_path), "--source", str(source),
        "--apply", preview["plan_id"], ok=False,
    ) == "E_PLAN_STALE"
    _legacy_note(note, "Shared body.", "archived")
    hashes = _legacy_hashes(source)
    assert run(project, *migrate, "--apply", preview["plan_id"], ok=False) == "E_PLAN_STALE"
    assert db.read_bytes() == before and _legacy_hashes(source) == hashes
    preview = run(project, *migrate)
    run(project, *migrate, "--apply", preview["plan_id"])
    assert _legacy_hashes(source) == hashes
    migrated = run(project, "review", "sample.md", "--legacy-path", "--scope", "project")
    assert migrated["scope"] == local["scope"]
    assert migrated["versions"][0]["version"] == local["version"]
    _legacy_note(note, "Shared body.", "active")
    preview = run(project, *migrate)
    assert preview["counts"]["additions"] == 0 and preview["counts"]["origins"] == 1
    run(project, *migrate, "--apply", preview["plan_id"])
    migrated = run(project, "review", migrated["key"], "--scope", "project")
    assert len(migrated["versions"]) == 1 and migrated["versions"][0]["state"] == "pending"
    assert {o["legacy"]["status"] for o in migrated["versions"][0]["origins"]} == {"active", "archived"}

    package = project / "project.jsonl"
    run(project, "export", "--scope", "project", "--out", package.name)
    other = _profile_cli(tmp_path / "other state")
    dest_id = _remember(other, project, "dest", "dest.md", "Own note.", "project")["scope"]
    args = ("import", package.name, "--map", f"{local['scope']}={dest_id}")
    other(project, *args, "--apply", other(project, *args)["plan_id"])
    history = other(project, "review", migrated["key"], "--scope", "project")
    assert history["versions"][0]["origins"] == migrated["versions"][0]["origins"]
    assert not other(project, "search", "Shared")


@pytest.mark.parametrize("case", ["duplicate", "bad_utf8", "outside_link"])
def test_legacy_refuses_invalid_source_without_writing(tmp_path, cli, case):
    run, profile = cli
    root = tmp_path / "project"
    legacy = root / ".devin" / "memory"
    _legacy_note(legacy / "valid.md", "Synthetic decision.")
    if case == "outside_link":
        outside = tmp_path / "outside"
        _legacy_note(outside / "private.md", "Outside note.")
        link = legacy / "linked"
        if os.name == "nt":
            subprocess.run(
                ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
                capture_output=True, encoding="utf-8", errors="replace", timeout=10, check=True,
            )
        else:
            link.symlink_to(outside, target_is_directory=True)
        paths = [legacy / "valid.md", outside / "private.md"]
        code = "E_IO"
    else:
        bad = legacy / "invalid.md"
        bad.write_bytes(
            b"---\ncategory: decision\nstatus: active\nstatus: archived\n---\nContent."
            if case == "duplicate" else b"\xff"
        )
        paths = [legacy / "valid.md", bad]
        code = "E_FORMAT"
    before = [p.read_bytes() for p in paths]
    assert run(root, "migrate", "--project", ".", ok=False) == code
    assert not profile.exists() and [p.read_bytes() for p in paths] == before


def test_legacy_preserves_v2_origins_and_replay(tmp_path, cli):
    run, profile = cli
    source = _profile_cli(tmp_path / "source state")
    _remember(run, tmp_path, "local", "local.md", "Local content.")
    _remember(source, tmp_path, "remote", "remote.md", "Remote content.")
    source(tmp_path, "export", "--scope", "global", "--out", "package.jsonl")
    args = ("import", "package.jsonl", "--map", "global=global")
    apply = (*args, "--apply", run(tmp_path, *args)["plan_id"])
    run(tmp_path, *apply)
    db_path = profile / "devin" / "memory-v1" / "memory.sqlite3"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.executescript(
            "ALTER TABLE origins RENAME TO fixture_current_origins;"
            "CREATE TABLE origins (entry_id INTEGER NOT NULL REFERENCES entries(id),"
            "source TEXT NOT NULL, PRIMARY KEY(entry_id, source)) WITHOUT ROWID;"
            "INSERT INTO origins SELECT entry_id, source FROM fixture_current_origins;"
            "DROP TABLE relations; DROP TABLE cues;"
            "ALTER TABLE entries DROP COLUMN approved_cues;"
            "PRAGMA user_version = 2;"
        )

    _legacy_note(tmp_path / ".devin" / "memory" / "legacy.md", "Migrated content.")
    before = db_path.read_bytes()
    migrate = ("migrate", "--project", ".")
    preview = run(tmp_path, *migrate)
    assert db_path.read_bytes() == before
    assert run(tmp_path, *apply)["replayed"]
    assert db_path.read_bytes() == before
    run(tmp_path, *migrate, "--apply", preview["plan_id"])
    assert run(tmp_path, "search", "Local")[0]["source"] == "local.md"
    assert run(tmp_path, "review", "remote")["versions"][0]["origins"] == [{"source": "remote.md"}]
