"""Tests for scripts/check-export-regression.py - export direction guard.

Incident provenance: 2026-11-27 export run while live was stale silently
regressed a morning of committed skill edits in the repo working tree.
The guard blocks export when reconcile reports Outdated (bundle ahead,
install not refreshed) or when export-target files carry uncommitted
changes.
"""
import json
import os
import subprocess
import sys

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "scripts", "check-export-regression.py")


def _run(env_extra=None, cwd=None):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, SCRIPT], capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, cwd=cwd, timeout=30)


def _make_pair(tmp_path, live_behind=False):
    """Build minimal bundle root + live home with one managed file."""
    root = tmp_path / "repo"
    live = tmp_path / "live"
    for d in (root / "skills" / "s1", live / "skills" / "s1"):
        d.mkdir(parents=True)
    (root / ".devin" / "install-ledger").mkdir(parents=True)
    (root / "manifest.json").write_text(
        json.dumps({"name": "devin-bundle", "version": "0.0.0"}), encoding="utf-8")
    if live_behind:
        (live / "skills" / "s1" / "SKILL.md").write_text("old", encoding="utf-8")
        (root / "skills" / "s1" / "SKILL.md").write_text("new", encoding="utf-8")
    else:
        (live / "skills" / "s1" / "SKILL.md").write_text("same", encoding="utf-8")
        (root / "skills" / "s1" / "SKILL.md").write_text("same", encoding="utf-8")
    return root, live


def test_clean_state_passes(tmp_path):
    root, live = _make_pair(tmp_path)
    proc = _run({"DEVIN_PROJECT_DIR": str(root), "DEVIN_HOME": str(live)})
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["result"]["outdated"] == []


def test_outdated_live_blocks_export(tmp_path):
    root, live = _make_pair(tmp_path, live_behind=True)
    import hashlib
    rendered = hashlib.sha256((live / "skills" / "s1" / "SKILL.md").read_bytes()).hexdigest()
    ledger = {"files": {"skills/s1/SKILL.md": {
        "rendered_hash": rendered, "source_hash": "stale-source"}}}
    (root / ".devin" / "install-ledger" / "installs.json").write_text(
        json.dumps(ledger), encoding="utf-8")
    proc = _run({"DEVIN_PROJECT_DIR": str(root), "DEVIN_HOME": str(live)})
    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert "skills/s1/SKILL.md" in payload["result"]["outdated"]


def test_dirty_git_tree_blocks_export(tmp_path):
    root, live = _make_pair(tmp_path)
    subprocess.run(["git", "init"], cwd=root, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=root, capture_output=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-m", "init"], cwd=root, capture_output=True)
    (root / "skills" / "s1" / "SKILL.md").write_text("dirty", encoding="utf-8")
    proc = _run({"DEVIN_PROJECT_DIR": str(root), "DEVIN_HOME": str(live)})
    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert any("SKILL.md" in p for p in payload["result"]["dirty"])


def test_committed_clean_tree_not_dirty(tmp_path):
    root, live = _make_pair(tmp_path)
    subprocess.run(["git", "init"], cwd=root, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=root, capture_output=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-m", "init"], cwd=root, capture_output=True)
    proc = _run({"DEVIN_PROJECT_DIR": str(root), "DEVIN_HOME": str(live)})
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["result"]["dirty"] == []


def test_envelope_v2_shape(tmp_path):
    root, live = _make_pair(tmp_path)
    proc = _run({"DEVIN_PROJECT_DIR": str(root), "DEVIN_HOME": str(live)})
    payload = json.loads(proc.stdout)
    assert payload.get("api_version") == 2
    assert "meta" in payload and "answered_by" in payload["meta"]


def test_dirty_devin_docs_detected(tmp_path):
    # spec finding 2026-11-30: exporters dissolve live docs/ into .devin/docs
    # but the guard only watched the docs/ pathspec - dirty .devin/docs work
    # passed ok:true, leaving the exact overwrite hazard unguarded
    root = tmp_path / "repo"
    (root / ".devin" / "docs").mkdir(parents=True)
    (root / ".devin" / "install-ledger").mkdir(parents=True)
    (root / "manifest.json").write_text(
        json.dumps({"name": "devin-bundle", "version": "0.0.0"}), encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=root, capture_output=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "init"], cwd=root, capture_output=True)
    (root / ".devin" / "docs" / "T.md").write_text("dirty\n", encoding="utf-8")
    proc = _run(cwd=str(root))
    payload = json.loads(proc.stdout)
    assert any(".devin/docs" in d.replace("\\", "/") for d in payload["result"]["dirty"]), payload


def test_clean_devin_docs_passes(tmp_path):
    root = tmp_path / "repo"
    (root / ".devin" / "docs").mkdir(parents=True)
    (root / ".devin" / "install-ledger").mkdir(parents=True)
    (root / "manifest.json").write_text(
        json.dumps({"name": "devin-bundle", "version": "0.0.0"}), encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=root, capture_output=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "init"], cwd=root, capture_output=True)
    proc = _run(cwd=str(root))
    payload = json.loads(proc.stdout)
    assert payload["result"]["dirty"] == []
