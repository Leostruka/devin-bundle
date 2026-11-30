"""sync-live.py - one-step repo-to-live sync for managed files.

Closes the wiring-cascade friction measured 3x on 2026-11-30: edit then
manual cp then install-ledger record then reconcile verify, with failures
surfacing downstream in egm validation when any step is forgotten.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "sync-live.py")


def _run(args, env_extra=None, cwd=ROOT):
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, SCRIPT] + args, capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, cwd=cwd, timeout=30)


def test_envelope_and_dry_run(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    proc = _run(["scripts/destructive-gate.py", "--dry-run", "--live", str(live)])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload.get("api_version") == 2


def test_copies_file_and_records(tmp_path):
    live = tmp_path / "live"
    (live / "scripts").mkdir(parents=True)
    src = tmp_path / "repo" / "scripts"
    src.mkdir(parents=True)
    (src / "x.py").write_text("print('v1')\n", encoding="utf-8")
    proc = _run(["scripts/x.py", "--live", str(live), "--repo", str(tmp_path / "repo"), "--no-record"])
    assert proc.returncode == 0, proc.stderr
    assert (live / "scripts" / "x.py").read_text(encoding="utf-8") == "print('v1')\n"
    payload = json.loads(proc.stdout)
    assert payload["result"]["synced"] == ["scripts/x.py"]


def test_docs_remap(tmp_path):
    live = tmp_path / "live"
    (live / "docs").mkdir(parents=True)
    repo = tmp_path / "repo"
    (repo / ".devin" / "docs").mkdir(parents=True)
    (repo / ".devin" / "docs" / "T.md").write_text("x\n", encoding="utf-8")
    proc = _run([".devin/docs/T.md", "--live", str(live), "--repo", str(repo), "--no-record"])
    assert proc.returncode == 0, proc.stderr
    assert (live / "docs" / "T.md").is_file()


def test_refuses_nonexistent_repo_file(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    repo = tmp_path / "repo"
    repo.mkdir()
    proc = _run(["scripts/absent.py", "--live", str(live), "--repo", str(repo)])
    assert proc.returncode != 0
