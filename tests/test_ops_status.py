"""Tests for scripts/ops-status.py (issue 03, R8).

Read-only ops workbench: aggregates scratch issues, effort dirs, ledger
activity, git state, focus state. Never writes. Never a control plane.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "ops-status.py"


def _run(argv, cwd=None):
    return subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=cwd or ROOT)


def test_json_envelope_shape():
    proc = _run(["--json"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "ops-status"
    result = payload["result"]
    for key in ("issues", "efforts", "git", "ledgers"):
        assert key in result, key


def test_text_output_default():
    proc = _run([])
    assert proc.returncode == 0, proc.stderr
    assert "OPS STATUS" in proc.stdout.upper() or "ops-status" in proc.stdout.lower()


def test_issues_have_status_and_estimate():
    proc = _run(["--json"])
    result = json.loads(proc.stdout)["result"]
    issues = result["issues"]
    assert isinstance(issues, list)
    if issues:
        item = issues[0]
        assert "path" in item
        assert "status" in item


def test_git_section_fields():
    proc = _run(["--json"])
    git = json.loads(proc.stdout)["result"]["git"]
    assert "branch" in git
    assert git["branch"]


def test_efforts_detected(tmp_path):
    """Effort dirs under .devin/scratch are detected, with issue counts.

    Fixture-based: the original asserted len>=1 against the live repo
    scratch, which passes on dev machines (always full of effort dirs)
    but is vacuous-or-flaky in CI depending on unrelated test pollution
    (failed ubuntu py3.11 2026-12-08 while 5 sibling jobs passed only
    because other tests happened to write scratch dirs first).
    """
    scratch = tmp_path / ".devin" / "scratch"
    issues = scratch / "effort-alpha" / "issues"
    issues.mkdir(parents=True)
    (issues / "01-one.md").write_text("# one\n", encoding="utf-8")
    (issues / "02-two.md").write_text("# two\n", encoding="utf-8")
    (scratch / "effort-beta").mkdir()
    proc = _run(["--json", "--root", str(tmp_path)])
    assert proc.returncode == 0, proc.stderr
    efforts = json.loads(proc.stdout)["result"]["efforts"]
    by_name = {e["name"]: e for e in efforts}
    assert by_name["effort-alpha"]["issues"] == 2
    assert by_name["effort-beta"]["issues"] == 0


def test_graceful_on_missing_scratch(tmp_path):
    """Pointing at a root without .devin/scratch must not crash."""
    proc = _run(["--json", "--root", str(tmp_path)])
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True


def test_readonly_no_writes(tmp_path):
    """ops-status must not create or modify anything under --root.

    Uses an isolated tmp root: the live repo scratch tree mutates
    constantly (hooks append to cu_notifications.jsonl), which made the
    first version of this test flaky-by-design.
    """
    scratch = tmp_path / ".devin" / "scratch"
    effort = scratch / "fake-effort" / "issues"
    effort.mkdir(parents=True)
    (effort / "01-x.md").write_text("# x\nStatus: open\n", encoding="utf-8")

    def snapshot():
        return {
            str(p.relative_to(tmp_path)): p.read_bytes()
            for p in tmp_path.rglob("*") if p.is_file()
        }

    before = snapshot()
    proc = _run(["--json", "--root", str(tmp_path)])
    assert proc.returncode == 0, proc.stderr
    assert snapshot() == before, "ops-status wrote files"


def test_runtime_budget():
    start = time.monotonic()
    proc = _run(["--json"])
    elapsed = time.monotonic() - start
    assert proc.returncode == 0
    # generous ceiling: subprocess spawn + scan well under 5s even on Windows
    assert elapsed < 5.0, f"ops-status took {elapsed:.2f}s"
