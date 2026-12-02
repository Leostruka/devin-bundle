import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "worktree-registry.py"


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
