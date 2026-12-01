"""Transfer/export/merge workflow tests (split from test_devin_memory.py)."""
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


def test_transfer_export_atomic(tmp_path, cli):
    run, profile = cli
    (tmp_path / "first.md").write_bytes("Cafe\u0301\r\nold".encode("utf-8"))
    (tmp_path / "second.md").write_text("Revis\u00e3o atual.", encoding="utf-8")
    (tmp_path / "private.md").write_text("Project-only marker.", encoding="utf-8")
    save = ("remember", "--key", "decision", "--scope", "global", "--file")
    base = run(tmp_path, *save, "first.md")["version"]
    run(tmp_path, *save, "second.md", "--base-version", base)
    run(tmp_path, "archive", "decision", "--scope", "global")
    project = run(
        tmp_path, "remember", "--key", "decision", "--scope", "project", "--file", "private.md",
    )["scope"]
    db = profile / "devin" / "memory-v1" / "memory.sqlite3"
    before = db.read_bytes()

    args = ("export", "--scope", "global", "--out")
    target = tmp_path / "exporta\u00e7\u00e3o 1.jsonl"
    receipt = run(tmp_path, *args, target.name)
    run(tmp_path, *args, "second export.jsonl")
    data = target.read_bytes()
    assert data == (tmp_path / "second export.jsonl").read_bytes()
    assert db.read_bytes() == before
    assert b"Project-only marker" not in data and b"\r" not in data
    assert data.endswith(b"\n") and not data.startswith(b"\xef\xbb\xbf")
    lines = data.splitlines(keepends=True)
    header, *records, footer = map(json.loads, lines)
    assert header == {
        "type": "header", "format": "devin-memory", "schema_version": 1, "scopes": ["global"],
    }
    assert [record["type"] for record in records] == ["memory", "memory", "origin", "origin"]
    assert all(record["scope"] == "global" for record in records)
    digest = sha256(b"".join(lines[:-1])).hexdigest()
    assert footer == {"type": "footer", "sha256": digest}
    assert receipt["sha256"] == digest and "plaintext" in receipt["warning"]
    assert receipt["counts"] == {"memory": 2, "origin": 2, "edge": 0}
    assert {r["state"]: r["payload"]["body"] for r in records[:2]} == {
        "superseded": "Caf\u00e9\nold", "archived": "Revis\u00e3o atual.",
    }
    for memory in records[:2]:
        canonical = json.dumps(memory["payload"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        assert memory["sha256"] == sha256(canonical.encode("utf-8")).hexdigest()
    assert {r["sha256"] for r in records[:2]} == {r["sha256"] for r in records[2:]}
    assert {r["source"] for r in records[2:]} == {"first.md", "second.md"}

    before_files = sorted(p.name for p in tmp_path.iterdir())
    assert run(tmp_path, *args, target.name, ok=False) == "E_EXISTS"
    assert target.read_bytes() == data
    assert sorted(p.name for p in tmp_path.iterdir()) == before_files

    result = run(tmp_path, "export", "--scope", "project", "--out", "project.jsonl")
    assert result["scopes"] == [project] and result["counts"]["memory"] == 1
    exported = (tmp_path / "project.jsonl").read_bytes()
    assert b"Project-only marker" in exported and b"old" not in exported
    assert str(tmp_path).encode("utf-8") not in exported


def test_transfer_limit_never_publishes_partial_package(tmp_path, cli):
    run, _ = cli
    note = tmp_path / "large.md"
    # The stored body fits, but JSON escaping makes its record too large.
    note.write_bytes(b"body" + b"\x01" * (8192 - 4))
    run(tmp_path, "remember", "--scope", "global", "--key", "large", "--file", note.name)
    files = sorted(p.name for p in tmp_path.iterdir())
    assert run(tmp_path, "export", "--scope", "global", "--out", "limited.jsonl", ok=False) == "E_LIMIT"
    assert sorted(p.name for p in tmp_path.iterdir()) == files


def test_merge_preview_conflict_and_replay(tmp_path, cli):
    dest, profile = cli
    source = _profile_cli(tmp_path / "source state")
    body = "Use fennel locally."
    local = _remember(dest, tmp_path, "recipe", "local.md", body)
    _remember(dest, tmp_path, "shared", "local-shared.md", "Same observation.")
    _remember(dest, tmp_path, "retired", "retired.md", "Use cinnamon.")
    dest(tmp_path, "archive", "retired", "--scope", "global")
    _remember(source, tmp_path, "recipe", "other.md", "Use thyme remotely.")
    _remember(source, tmp_path, "shared", "other-shared.md", "Same observation.")
    _remember(source, tmp_path, "retired", "retired.md", "Use cinnamon.")
    _remember(source, tmp_path, "fresh", "new.md", "Use oregano.")
    source(tmp_path, "export", "--scope", "global", "--out", "from.jsonl")

    db = profile / "devin" / "memory-v1" / "memory.sqlite3"
    args = ("import", "from.jsonl", "--map", "global=global")
    before = db.read_bytes()
    preview = dest(tmp_path, *args)
    assert db.read_bytes() == before
    assert preview["counts"] == {
        "additions": 2, "new_payloads": 2, "duplicates": 2, "origins": 3,
        "conflicts": 1, "suspended": 1, "pending": 3,
    }
    first_plan = preview["plan_id"]
    assert dest(tmp_path, "search", "fennel")[0]["version"] == local["version"]
    _remember(source, tmp_path, "another", "another.md", "Use mint.")
    source(tmp_path, "export", "--scope", "global", "--out", "changed.jsonl")
    assert dest(
        tmp_path, "import", "changed.jsonl", "--map", "global=global",
        "--apply", first_plan, ok=False,
    ) == "E_PLAN_STALE"
    assert db.read_bytes() == before
    _remember(dest, tmp_path, "independent", "independent.md", "Use chives.")
    before = db.read_bytes()
    assert dest(tmp_path, *args, "--apply", first_plan, ok=False) == "E_PLAN_STALE"
    assert db.read_bytes() == before

    preview = dest(tmp_path, *args)
    command = (*args, "--apply", preview["plan_id"])
    receipt = dest(tmp_path, *command)
    assert not receipt["replayed"] and receipt["counts"] == preview["counts"]
    history = dest(tmp_path, "review", "recipe")
    assert history["conflict"]
    assert {(v["body"], v["state"]) for v in history["versions"]} == {
        (body, "pending"), ("Use thyme remotely.", "pending"),
    }
    assert dest(tmp_path, "search", "fennel thyme cinnamon oregano") == []
    assert dest(tmp_path, "review", "retired")["versions"][0]["state"] == "archived"
    assert dest(tmp_path, "review", "fresh")["versions"][0]["state"] == "pending"
    assert dest(tmp_path, "search", "observation")[0]["source"] == "local-shared.md"

    dest(tmp_path, "review", "recipe", "--scope", "global", "--approve", local["version"])
    assert dest(tmp_path, "search", "fennel")[0]["version"] == local["version"]
    assert not dest(tmp_path, "review", "recipe")["conflict"]
    dest(tmp_path, "archive", "recipe", "--scope", "global")
    before = db.read_bytes()
    assert dest(tmp_path, *command)["replayed"]
    assert db.read_bytes() == before
    assert dest(tmp_path, "search", "fennel thyme") == []
    dest(tmp_path, "export", "--scope", "global", "--out", "merged.jsonl")
    records = [json.loads(line) for line in (tmp_path / "merged.jsonl").read_bytes().splitlines()]
    assert {r["source"] for r in records if r["type"] == "origin" and r["key"] == "shared"} == {
        "local-shared.md", "other-shared.md",
    }


@pytest.mark.parametrize("case", ["checksum", "duplicate_key", "dangling", "invalid_utf8", "bad_map"])
def test_merge_refuses_invalid_package_without_initializing(tmp_path, cli, case):
    dest, profile = cli
    source = _profile_cli(tmp_path / "source state")
    _remember(source, tmp_path, "sample", "source.md", "Synthetic content.")
    source(tmp_path, "export", "--scope", "global", "--out", "from.jsonl")
    path = tmp_path / "from.jsonl"
    lines = path.read_bytes().splitlines(keepends=True)
    mapping, code = "global=global", "E_FORMAT"
    if case == "checksum":
        lines[0] = b" " + lines[0]
    elif case == "duplicate_key":
        lines[0] = lines[0].replace(b'"schema_version":1', b'"schema_version":1,"schema_version":1')
    elif case == "dangling":
        lines[2] = lines[2].replace(b'"key":"sample"', b'"key":"missing"')
    elif case == "invalid_utf8":
        lines[1] = lines[1].replace(b"Synthetic", b"\xff")
    else:
        mapping, code = "global=project:" + "a" * 32, "E_SCOPE"
    if case != "checksum":
        digest = sha256(b"".join(lines[:-1])).hexdigest()
        lines[-1] = (json.dumps({"type": "footer", "sha256": digest}) + "\n").encode("utf-8")
    path.write_bytes(b"".join(lines))
    assert dest(tmp_path, "import", "from.jsonl", "--map", mapping, ok=False) == code
    assert not profile.exists()


def test_merge_round_trip_is_order_independent(tmp_path):
    source = _profile_cli(tmp_path / "source state")
    _remember(source, tmp_path, "left", "one.md", "Same content.")
    source(tmp_path, "export", "--scope", "global", "--out", "left.jsonl")
    other = _profile_cli(tmp_path / "other state")
    _remember(other, tmp_path, "right", "two.md", "Same content.")
    other(tmp_path, "export", "--scope", "global", "--out", "right.jsonl")

    results = []
    for label, package_names in (("forward", ("left", "right")), ("reverse", ("right", "left"))):
        profile = tmp_path / label
        run = _profile_cli(profile)
        for index, name in enumerate(package_names):
            command = ("import", name + ".jsonl", "--map", "global=global")
            preview = run(tmp_path, *command)
            assert preview["counts"]["new_payloads"] == (1 if index == 0 else 0)
            assert preview["counts"]["additions"] == 1
            if index == 0:
                assert not profile.exists()
            run(tmp_path, *command, "--apply", preview["plan_id"])
        assert run(tmp_path, "search", "content") == []
        run(tmp_path, "export", "--scope", "global", "--out", label + ".jsonl")
        data = (tmp_path / (label + ".jsonl")).read_bytes()
        records = [json.loads(line) for line in data.splitlines()]
        assert {r["key"] for r in records if r["type"] == "memory"} == {"left", "right"}
        results.append(data)
    assert results[0] == results[1]


def test_merge_project_mapping_must_target_current_scope(tmp_path, cli):
    dest, _ = cli
    source = _profile_cli(tmp_path / "source state")
    src_id = _remember(source, tmp_path, "incoming", "source.md", "Project data.", "project")["scope"]
    _remember(source, tmp_path, "private", "global.md", "Unselected global data.")
    source(tmp_path, "export", "--scope", "global", "--scope", "project", "--out", "from.jsonl")
    dest_id = _remember(dest, tmp_path, "local", "target.md", "Local data.", "project")["scope"]
    prefix = ("import", "from.jsonl", "--map")
    assert dest(tmp_path, *prefix, f"{src_id}=global", ok=False) == "E_SCOPE"
    assert dest(tmp_path, *prefix, f"{src_id}={src_id}", ok=False) == "E_SCOPE"
    args = (*prefix, f"{src_id}={dest_id}")
    preview = dest(tmp_path, *args)
    assert preview["mapping"] == {src_id: dest_id} and preview["counts"]["additions"] == 1
    dest(tmp_path, *args, "--apply", preview["plan_id"])
    assert dest(tmp_path, "review", "private", "--scope", "global", ok=False) == "E_NOT_FOUND"
    history = dest(tmp_path, "review", "incoming", "--scope", "project")
    assert history["scope"] == dest_id and history["versions"][0]["state"] == "pending"
