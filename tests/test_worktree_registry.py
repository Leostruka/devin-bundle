import importlib.util
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "worktree-registry.py"


def _load_registry_module():
    spec = importlib.util.spec_from_file_location(
        "worktree_registry_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


registry_module = _load_registry_module()


def run_cli(args, cwd=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *[str(a) for a in args]],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(cwd) if cwd else None)


def git(repo, *args):
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init"], cwd=str(root), capture_output=True,
                   text=True, encoding="utf-8", errors="replace",
                   check=True)
    (root / "tracked.txt").write_text("base\n", encoding="utf-8")
    git(root, "add", "tracked.txt")
    git(root, "-c", "user.name=Test User", "-c",
        "user.email=test@example.invalid", "commit", "-m", "initial")
    return root


@pytest.fixture
def lane(repo, tmp_path):
    path = tmp_path / "lane-one"
    git(repo, "worktree", "add", str(path), "-b", "lane-one")
    return path


def payload(proc):
    assert proc.stdout.strip(), proc.stderr
    return json.loads(proc.stdout)


def record(root, lane_path, *extra, branch="lane-one"):
    args = [
        "record", "--root", root, "--path", lane_path,
        "--branch", branch, "--base", "master", "--owner", "implementer",
        "--contract", ".devin/handoffs/contract.md", "--json",
    ]
    args.extend(extra)
    proc = run_cli(args)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    return payload(proc)


def test_record_then_inspect_correlates_real_worktree(repo, lane):
    recorded = record(
        repo, lane,
        "--status", "in-progress", "--cleanup-protection",
        "--restore-ref", "snapshot/lane-one", "--actor", "factory",
        "--event", "dispatch")
    assert recorded["ok"] is True
    assert recorded["lane"]["status"] == "in-progress"
    assert recorded["lane"]["dirty"] is False

    proc = run_cli(["inspect", "--root", repo, "--json"])
    assert proc.returncode == 0, proc.stderr
    data = payload(proc)
    assert data["ok"] is True
    assert data["api_version"] == 2
    assert data["meta"]["answered_by"]["wrapper"] == "worktree-registry"
    lanes = [row for row in data["lanes"] if row["path"] == str(lane)]
    assert len(lanes) == 1
    row = lanes[0]
    assert row["branch"] == "lane-one"
    assert row["base"] == "master"
    assert row["owner"] == "implementer"
    assert row["contract"] == ".devin/handoffs/contract.md"
    assert row["status"] == "in-progress"
    assert row["cleanup_protection"] is True
    assert row["restore_ref"] == "snapshot/lane-one"
    assert row["actual"]["present"] is True
    assert row["actual"]["branch"] == "lane-one"
    assert row["actual"]["dirty"] is False
    assert row["correlation"] == "path"

    checked = run_cli(["--check", "--strict", "--json", "--root", repo])
    assert checked.returncode == 0, checked.stdout
    assert payload(checked)["ok"] is True


def test_relative_lane_path_correlates_to_real_worktree(repo, lane):
    relative = os.path.relpath(str(lane), str(repo))
    record(repo, relative, "--status", "in-progress", "--cleanup-protection")

    proc = run_cli(["inspect", "--root", repo, "--json"])
    assert proc.returncode == 0
    row = next(row for row in payload(proc)["lanes"]
               if row["record_index"] == 0)
    assert row["path"] == relative
    assert row["correlation"] == "path"
    assert row["actual"]["path"] == str(lane)


def test_record_appends_factory_orchestrator_transition_events(repo, lane):
    record(repo, lane, "--status", "in-progress", "--actor", "factory")
    updated = record(
        repo, lane, "--status", "handoff", "--handoff",
        ".devin/handoffs/out.md", "--actor", "orchestrator",
        "--event", "handoff-received")
    events = updated["lane"]["events"]
    assert [event["actor"] for event in events] == ["factory", "orchestrator"]
    assert [event["status"] for event in events] == ["in-progress", "handoff"]
    assert events[-1]["event"] == "handoff-received"


def test_strict_check_detects_dirty_mismatch(repo, lane):
    record(repo, lane, "--status", "in-progress", "--cleanup-protection")
    (lane / "tracked.txt").write_text("changed\n", encoding="utf-8")

    proc = run_cli(["--check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    data = payload(proc)
    assert data["ok"] is False
    violations = data["violations"]
    assert any(row["code"] == "dirty-mismatch" for row in violations)


def test_strict_check_detects_duplicate_branch_occupancy(repo, lane, tmp_path):
    other = tmp_path / "lane-two"
    git(repo, "worktree", "add", str(other), "-b", "lane-two")
    record(repo, lane, "--status", "in-progress", "--cleanup-protection")
    record(repo, other, "--status", "in-progress", "--cleanup-protection",
           branch="lane-two")

    registry_path = repo / ".devin" / "scratch" / "worktree-registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry["lanes"][1]["branch"] = "lane-one"
    registry_path.write_text(
        json.dumps(registry, ensure_ascii=False), encoding="utf-8")

    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    data = payload(proc)
    assert any(row["code"] == "duplicate-branch"
               for row in data["violations"])


def test_strict_check_detects_actual_duplicate_branch_checkout(repo, tmp_path):
    first = tmp_path / "dup-one"
    second = tmp_path / "dup-two"
    git(repo, "worktree", "add", str(first), "-b", "duplicate")
    git(repo, "worktree", "add", "--force", str(second), "duplicate")

    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    rows = payload(proc)["violations"]
    assert any(row["code"] == "duplicate-branch" and
               "actual worktrees" in row["message"] for row in rows)


def test_strict_check_detects_branch_mismatch(repo, lane):
    record(repo, lane, "--status", "in-progress", "--cleanup-protection")
    registry_path = repo / ".devin" / "scratch" / "worktree-registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry["lanes"][0]["branch"] = "different-branch"
    registry_path.write_text(
        json.dumps(registry, ensure_ascii=False), encoding="utf-8")

    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    assert any(row["code"] == "branch-mismatch"
               for row in payload(proc)["violations"])


def test_branch_correlation_reports_path_drift_without_false_occupancy(
        repo, lane, tmp_path):
    record(repo, lane, "--status", "in-progress", "--cleanup-protection")
    registry_path = repo / ".devin" / "scratch" / "worktree-registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry["lanes"][0]["path"] = str(tmp_path / "moved-elsewhere")
    registry_path.write_text(
        json.dumps(registry, ensure_ascii=False), encoding="utf-8")

    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    rows = payload(proc)["violations"]
    assert proc.returncode != 0
    assert any(row["code"] == "path-mismatch" for row in rows)
    assert not any(row["code"] == "duplicate-branch" for row in rows)


def test_strict_check_enforces_lifecycle_contract(repo, lane):
    record(repo, lane, "--status", "in-progress",
           "--no-cleanup-protection")
    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    assert any(row["code"] == "cleanup-protection-missing"
               for row in payload(proc)["violations"])

    record(repo, lane, "--status", "handoff", "--cleanup-protection")
    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    assert any(row["code"] == "handoff-missing"
               for row in payload(proc)["violations"])


def test_inspect_reports_unregistered_linked_worktree(repo, lane):
    proc = run_cli(["inspect", "--root", repo, "--json"])
    assert proc.returncode == 0
    data = payload(proc)
    row = next(row for row in data["lanes"] if row["path"] == str(lane))
    assert row["correlation"] == "unregistered"
    assert row["branch"] == "lane-one"
    assert row["registry_present"] is False
    assert row["actual"]["present"] is True


def test_strict_check_fails_unregistered_lane_warning(repo, lane):
    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    assert any(row["code"] == "unregistered-worktree"
               for row in payload(proc)["violations"])

    proc = run_cli(["check", "--json", "--root", repo])
    assert proc.returncode == 0
    assert payload(proc)["ok"] is True


def test_strict_check_flags_missing_active_lane_metadata(repo, lane):
    record(repo, lane, "--status", "active", "--base", "")
    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    rows = payload(proc)["violations"]
    assert any(row["code"] == "lifecycle-metadata-missing" and
               "base" in row["message"] for row in rows)


def test_retired_lane_requires_removal_and_restore_reference(repo, lane):
    record(repo, lane, "--status", "in-progress", "--cleanup-protection")
    record(repo, lane, "--status", "retired")

    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    assert any(row["code"] == "retired-worktree-present"
               for row in payload(proc)["violations"])

    git(repo, "worktree", "remove", str(lane))
    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    rows = payload(proc)["violations"]
    assert any(row["code"] == "restore-ref-missing" for row in rows)
    assert not any(row["code"] == "retired-worktree-present" for row in rows)


def test_missing_active_worktree_is_strict_error(repo, tmp_path):
    missing = tmp_path / "not-created"
    record(repo, missing, "--status", "active")
    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    assert any(row["code"] == "missing-worktree"
               for row in payload(proc)["violations"])


def test_invalid_root_emits_stamped_error_and_nonzero(tmp_path):
    missing = tmp_path / "missing-root"
    proc = run_cli(["inspect", "--root", missing, "--json"])
    assert proc.returncode != 0
    data = payload(proc)
    assert data["ok"] is False
    assert data["status"] == "error"
    assert data["api_version"] == 2
    assert data["meta"]["answered_by"]["wrapper"] == "worktree-registry"


def test_incomplete_registry_record_is_validation_error(repo):
    registry_path = repo / ".devin" / "scratch" / "worktree-registry.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_text(json.dumps({
        "version": 1,
        "lanes": [{"path": "x", "branch": "x", "status": "active"}],
    }), encoding="utf-8")

    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode != 0
    assert any(row["code"] == "record-invalid"
               for row in payload(proc)["violations"])


def test_malformed_registry_is_operational_error(repo):
    registry_path = repo / ".devin" / "scratch" / "worktree-registry.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_text("{not json", encoding="utf-8")
    proc = run_cli(["check", "--strict", "--json", "--root", repo])
    assert proc.returncode == 2
    data = payload(proc)
    assert data["ok"] is False
    assert data["status"] == "error"


def test_record_rejects_invalid_status(repo, lane):
    proc = run_cli([
        "record", "--root", repo, "--path", lane, "--branch", "lane-one",
        "--status", "bogus", "--json"])
    assert proc.returncode != 0
    data = payload(proc)
    assert data["ok"] is False


def test_record_rejects_blank_branch(repo, lane):
    proc = run_cli([
        "record", "--root", repo, "--path", lane, "--branch", " ",
        "--json"])
    assert proc.returncode != 0
    assert payload(proc)["ok"] is False


def test_porcelain_z_parser_preserves_newline_paths_without_git():
    raw = (
        "worktree /repo/main\0"
        "HEAD 1111111111111111111111111111111111111111\0"
        "branch refs/heads/main\0"
        "\0"
        "worktree /repo/lane\nwith-newline\0"
        "HEAD 2222222222222222222222222222222222222222\0"
        "branch refs/heads/lane-two\0"
        "locked reason line one\nreason line two\0"
        "\0"
    ).encode("utf-8")

    entries = registry_module._parse_worktree_porcelain_z(raw)

    assert len(entries) == 2
    assert entries[1]["path"] == os.path.normpath("/repo/lane\nwith-newline")
    assert entries[1]["branch"] == "lane-two"
    assert entries[1]["locked"] is True
    assert entries[1]["locked_reason"] == "reason line one\nreason line two"


def _record_args(root, registry, lane_path, branch):
    return SimpleNamespace(
        root=str(root), registry=str(registry), path=str(lane_path),
        branch=branch, base="main", owner="test", contract="contract",
        status="in-progress", handoff="", cleanup_protection=True,
        dirty=False, restore_ref="", actor="orchestrator", event="",
        note="", json=False)


def test_concurrent_record_updates_both_survive(tmp_path):
    registry = tmp_path / "registry.json"
    errors = []

    def worker(lane_name, branch):
        try:
            code = registry_module._cmd_record(_record_args(
                tmp_path, registry, tmp_path / lane_name, branch))
            if code != 0:
                errors.append("{} exited {}".format(lane_name, code))
        except Exception as exc:
            errors.append("{} raised {!r}".format(lane_name, exc))

    threads = [
        threading.Thread(target=worker, args=("lane-a", "branch-a")),
        threading.Thread(target=worker, args=("lane-b", "branch-b")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert errors == []
    assert not any(thread.is_alive() for thread in threads)
    data = json.loads(registry.read_text(encoding="utf-8"))
    assert sorted(lane["branch"] for lane in data["lanes"]) == [
        "branch-a", "branch-b"]
    assert sorted(lane["path"] for lane in data["lanes"]) == [
        str(tmp_path / "lane-a"), str(tmp_path / "lane-b")]


def test_lock_acquire_retries_transient_permission_error(tmp_path, monkeypatch):
    """Windows reports EACCES instead of FileExistsError when a lockfile is
    delete-pending or briefly held without share-delete. Observed live:
    pytest-xdist CI run 51874802399 job 160380202662 failed with
    'registry lock failed: [Errno 13] Permission denied', and a six-worker
    acquire/release hammer reproduced EACCES in 1 of 1800 iterations."""
    registry = tmp_path / "registry.json"
    real_open = os.open
    state = {"fails": 3}

    def flaky_open(path, flags, *args, **kwargs):
        if str(path).endswith(".lock") and state["fails"] > 0:
            state["fails"] -= 1
            raise PermissionError(13, "Permission denied", str(path))
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(registry_module.os, "open", flaky_open)
    lock = registry_module._RegistryLock(registry)
    lock.acquire()
    assert state["fails"] == 0
    lock.release()
    assert not lock.lock_path.exists()


def test_lock_acquire_raises_persistent_permission_error(tmp_path, monkeypatch):
    monkeypatch.setattr(registry_module, "LOCK_PERMISSION_TIMEOUT", 0.1)

    def always_denied(path, flags, *args, **kwargs):
        if str(path).endswith(".lock"):
            raise PermissionError(13, "Permission denied", str(path))
        return 0

    monkeypatch.setattr(registry_module.os, "open", always_denied)
    lock = registry_module._RegistryLock(tmp_path / "registry.json")
    with pytest.raises(PermissionError):
        lock.acquire()


def test_lock_contention_stress_no_permission_escape(tmp_path):
    registry = tmp_path / "registry.json"
    failures = []

    def worker():
        try:
            for _ in range(150):
                lock = registry_module._RegistryLock(registry)
                lock.acquire()
                lock.release()
        except Exception as exc:  # noqa: BLE001 - any escape is the bug
            failures.append(repr(exc))

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert not any(thread.is_alive() for thread in threads)
    assert failures == []
    assert not (tmp_path / "registry.json.lock").exists()
