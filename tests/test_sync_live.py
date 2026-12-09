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


def test_rejects_traversal_paths(tmp_path):
    # adversarial review finding 2026-11-30: ../outside/evil.py produced a
    # live target outside the live root - path containment vulnerability.
    # Non-vacuous: the target file must EXIST so the copy path is exercised.
    live = tmp_path / "live"
    live.mkdir()
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    victim = tmp_path / "outside.py"
    victim.write_text("original\n", encoding="utf-8")
    proc = _run(["../outside.py", "--live", str(live), "--repo", str(repo),
                 "--no-record"])
    assert proc.returncode != 0, "traversal accepted"
    assert victim.read_text(encoding="utf-8") == "original\n"


def test_traversal_in_docs_form_also_rejected(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    repo = tmp_path / "repo"
    (repo / ".devin" / "docs").mkdir(parents=True)
    proc = _run([".devin/docs/../../escape.md", "--live", str(live),
                 "--repo", str(repo), "--no-record"])
    assert proc.returncode != 0, "remapped traversal accepted"


def test_rejects_absolute_paths(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    proc = _run(["/etc/passwd", "--live", str(live), "--dry-run"])
    assert proc.returncode != 0


def test_legitimate_paths_still_accepted(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    proc = _run(["scripts/destructive-gate.py", "--live", str(live), "--dry-run"])
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_custom_live_propagates_to_ledger(tmp_path):
    # spec finding 2026-11-30: with --live the ledger subprocess still resolved
    # its root from DEVIN_HOME/defaults - record hashed the wrong file or
    # failed outright. Fixture runs the REAL install-ledger with cwd pointed
    # at the fixture repo so the ledger write lands there, not the bundle.
    live = tmp_path / "custom-live"
    (live / "scripts").mkdir(parents=True)
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "scripts" / "x.py").write_text("print('v1')\n", encoding="utf-8")
    proc = _run(["scripts/x.py", "--live", str(live), "--repo", str(repo)],
                cwd=str(repo))
    payload = json.loads(proc.stdout)
    assert payload["ok"], payload
    assert (live / "scripts" / "x.py").read_text(encoding="utf-8") == "print('v1')\n"
    # recording must have succeeded - a failure surfaces as an error entry
    assert payload["result"]["errors"] == []


def test_result_reports_post_sync_reconcile(tmp_path):
    # spec finding 2026-11-30: docstring promises post-sync reconcile state
    # but the result carried only synced/errors - operators could not see
    # whether other managed files remained stale after the sync
    live = tmp_path / "live"
    (live / "scripts").mkdir(parents=True)
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "scripts" / "x.py").write_text("print('v1')", encoding="utf-8")
    proc = _run(["scripts/x.py", "--live", str(live), "--repo", str(repo)],
                cwd=str(repo))
    payload = json.loads(proc.stdout)
    assert "reconcile" in payload["result"], payload


def test_ledger_stdout_error_is_included_in_sync_errors(tmp_path):
    """install-ledger reports top-level failures as JSON on stdout.

    Measured 2026-12-07 when the drive filled during reconcile: sync-live
    surfaced a blank `ledger record failed:` because it read stderr only.
    """
    live = tmp_path / "live"
    (live / "scripts").mkdir(parents=True)
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "scripts" / "x.py").write_text("print('v1')", encoding="utf-8")
    (repo / ".devin" / "install-ledger" / "installs.json").mkdir(parents=True)
    proc = _run(["scripts/x.py", "--live", str(live), "--repo", str(repo)],
                cwd=str(repo))
    payload = json.loads(proc.stdout)
    assert not payload["ok"]
    message = payload["result"]["errors"][0]
    assert "ledger record failed" in message
    assert '"error"' in message


def test_repo_only_evals_are_rejected(tmp_path):
    live = tmp_path / "live"
    live.mkdir()
    proc = _run([".devin/evals/codegraph/scorecard-20261209.json",
                 "--live", str(live), "--dry-run"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert "repo-only" in json.dumps(payload)
    assert not (live / ".devin" / "evals" / "codegraph" / "scorecard-20261209.json").exists()
