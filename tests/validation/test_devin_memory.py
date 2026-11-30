"""Recall, crash-recovery and install-profile tests (split from test_devin_memory.py)."""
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


def test_recall_related_decision(tmp_path, cli):
    run, _ = cli
    target = _remember(run, tmp_path, "retention", "retention.md", "Keep recovery snapshots for a week.")
    seed = _remember(run, tmp_path, "journal", "journal.md", "Roll back the rollbackjournal atomically.")
    query = ("search", "rollbackjournal")
    assert [hit["key"] for hit in run(tmp_path, *query)] == ["journal"]
    remember = ("remember", "--scope", "global", "--key", "journal", "--file", "journal.md",
                "--base-version", seed["version"])
    private = _remember(run, tmp_path, "foreign", "foreign.md", "Project-only note.", "project")
    assert run(tmp_path, *remember, "--relate", "related_to:foreign@" + private["version"],
               ok=False) == "E_NOT_FOUND"
    relation = "depends_on:retention@" + target["version"]
    run(tmp_path, *remember, "--relate", relation)
    hit, adjacent = run(tmp_path, *query)
    assert hit["key"] == "journal" and adjacent["key"] == "retention"
    assert adjacent["reason"] == "relation:depends_on" and adjacent["source"] == "retention.md"

    receipt = run(tmp_path, "export", "--scope", "global", "--out", "graph.jsonl")
    assert receipt["counts"]["edge"] == 1
    dest = _profile_cli(tmp_path / "recipient")
    args = ("import", "graph.jsonl", "--map", "global=global")
    preview = dest(tmp_path, *args)
    dest(tmp_path, *args, "--apply", preview["plan_id"])
    assert dest(tmp_path, *query) == []
    for key, version in (("journal", seed["version"]), ("retention", target["version"])):
        dest(tmp_path, "review", key, "--scope", "global", "--approve", version)
    assert [hit["key"] for hit in dest(tmp_path, *query)] == ["journal"]
    dest(tmp_path, "export", "--scope", "global", "--out", "recipient.jsonl")
    edges = lambda name: [r for r in map(json.loads, (tmp_path / name).read_bytes().splitlines())
                          if r["type"] == "edge"]
    assert edges("graph.jsonl") == edges("recipient.jsonl")
    run(tmp_path, "archive", "retention", "--scope", "global")
    assert [hit["key"] for hit in run(tmp_path, *query)] == ["journal"]


def test_crash_recovery_no_partial_commit(tmp_path, cli):
    run, profile = cli
    source = _profile_cli(tmp_path / "sender")
    _remember(run, tmp_path, "local", "local.md", "Local baseline.")
    _remember(source, tmp_path, "remote", "remote.md", "Incoming content.")
    source(tmp_path, "export", "--scope", "global", "--out", "incoming.jsonl")
    args = ("import", "incoming.jsonl", "--map", "global=global")
    plan = run(tmp_path, *args)["plan_id"]
    run(tmp_path, "export", "--scope", "global", "--out", "before.jsonl")
    db_path = profile / "devin/memory-v1/memory.sqlite3"
    env = dict(os.environ, LOCALAPPDATA=str(profile), XDG_STATE_HOME=str(profile),
               TEMP=str(tmp_path), TMP=str(tmp_path), TMPDIR=str(tmp_path))
    child = """
from contextlib import contextmanager
import os
import sys

sys.path.insert(0, sys.argv[1])
import wrapper
from devin_memory import merge, store

connect = store._connect
@contextmanager
def small_cache(*args, **kwargs):
    with connect(*args, **kwargs) as db:
        db.execute("PRAGMA cache_size = 2")
        db.execute("PRAGMA cache_spill = ON")
        yield db

store._connect = small_cache
where = sys.argv[2]
original = getattr(merge, where)
def interrupt(*args, **kwargs):
    original(*args, **kwargs)
    os._exit(91)

setattr(merge, where, interrupt)
raise SystemExit(wrapper.main(sys.argv[3:]))
"""
    for stage in ("_commit", "run"):
        proc = subprocess.run(
            [sys.executable, "-c", child, str(WRAPPER.parent), stage, "--json", *args, "--apply", plan],
            cwd=tmp_path, env=env, timeout=15, capture_output=True, encoding="utf-8", errors="replace",
        )
        assert proc.returncode == 91, proc.stderr
        result = run(tmp_path, "doctor", "--recover")
        assert result["state"] == "ready"
        if stage == "_commit":
            run(tmp_path, "export", "--scope", "global", "--out", "recovered.jsonl")
            assert (tmp_path / "recovered.jsonl").read_bytes() == (tmp_path / "before.jsonl").read_bytes()
            assert run(tmp_path, *args)["plan_id"] == plan
        else:
            snapshot = db_path.read_bytes()
            assert run(tmp_path, *args, "--apply", plan)["replayed"]
            assert db_path.read_bytes() == snapshot
            assert run(tmp_path, "review", "remote")["versions"][0]["state"] == "pending"

    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("BEGIN EXCLUSIVE")
        assert run(tmp_path, "doctor", ok=False) == "E_BUSY"
        assert run(tmp_path, "doctor", "--recover", ok=False) == "E_BUSY"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("INSERT INTO fts_global(fts_global) VALUES ('delete-all')")
    corrupted = db_path.read_bytes()
    assert run(tmp_path, "doctor", ok=False) == "E_INDEX"
    assert db_path.read_bytes() == corrupted
    run(tmp_path, "export", "--scope", "global", "--out", "pre-rebuild.jsonl")
    revision = run(tmp_path, "status")["revision"]
    assert run(tmp_path, "doctor", "--rebuild-index")["revision"] == revision
    run(tmp_path, "export", "--scope", "global", "--out", "post-rebuild.jsonl")
    assert (tmp_path / "pre-rebuild.jsonl").read_bytes() == (tmp_path / "post-rebuild.jsonl").read_bytes()
    assert run(tmp_path, "search", "baseline")[0]["key"] == "local"


def test_devin_memory_installed_profile(tmp_path):
    repo = WRAPPER.parents[2]
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "skills").mkdir()
    (bundle / "AGENTS.md").write_text("# Test bundle\n", encoding="utf-8")
    shutil.copyfile(repo / "manifest.json", bundle / "manifest.json")
    shutil.copytree(WRAPPER.parent, bundle / "extensions/devin-memory",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    home, app, state, workspace = (tmp_path / name for name in ("home", "app", "state", "workspace"))
    for path in (home, app, workspace):
        path.mkdir()
    target = app / "devin"
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), APPDATA=str(app), DEVIN_HOME=str(target),
               LOCALAPPDATA=str(state), XDG_CONFIG_HOME=str(app), XDG_STATE_HOME=str(state))
    if os.name == "nt":
        name = "install.ps1"
        engine = shutil.which("pwsh") or shutil.which("powershell")
        command = [engine, "-NoProfile", "-NonInteractive", "-File", str(bundle / name)]
        dry, backup = "-DryRun", "-Backup"
    else:
        name = "install.sh"
        command = ["bash", str(bundle / name)]
        dry, backup = "--dry-run", "--backup"
    shutil.copyfile(repo / name, bundle / name)

    def install(*flags):
        proc = subprocess.run(
            [*command, *flags], cwd=workspace, env=env, capture_output=True, encoding="utf-8",
            errors="replace", timeout=60,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr

    install(dry)
    assert not target.exists() and not state.exists()
    install(backup)
    wrapper = target / "extensions/devin-memory/wrapper.py"

    def call(*args, profile=state):
        proc = subprocess.run(
            [sys.executable, str(wrapper), "--json", *args], cwd=workspace, capture_output=True,
            encoding="utf-8", errors="replace", timeout=15,
            env=dict(env, LOCALAPPDATA=str(profile), XDG_STATE_HOME=str(profile)),
        )
        envelope = json.loads(proc.stdout)
        assert proc.returncode == 0 and envelope["ok"]
        assert envelope["api_version"] == 2
        assert envelope["meta"]["answered_by"] == {"bundle": version, "wrapper": "devin-memory"}
        return envelope["result"]

    version = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))["version"]
    start = time.monotonic()
    assert call("status")["state"] == "uninitialized"
    assert not state.exists()
    (workspace / "sample.md").write_text("Use the synthetic artifact to resume.", encoding="utf-8")
    saved = call("remember", "--scope", "global", "--key", "test", "--file", "sample.md")
    assert call("search", "artifact")[0]["version"] == saved["version"]
    assert time.monotonic() - start < 60

    call("export", "--scope", "global", "--out", "package.jsonl")
    recipient = tmp_path / "recipient"
    ingest = ("import", "package.jsonl", "--map", "global=global")
    plan = call(*ingest, profile=recipient)["plan_id"]
    call(*ingest, "--apply", plan, profile=recipient)
    assert call(*ingest, "--apply", plan, profile=recipient)["replayed"]
    assert call("search", "artifact", profile=recipient) == []
    call("review", "test", "--scope", "global", "--approve", saved["version"], profile=recipient)
    assert call("search", "artifact", profile=recipient)[0]["version"] == saved["version"]
    db = state / "devin/memory-v1/memory.sqlite3"
    original = db.read_bytes()
    install(dry)
    install(backup)
    assert db.read_bytes() == original
    assert not list(target.rglob("memory.sqlite3")) and not list(bundle.rglob("memory.sqlite3"))
