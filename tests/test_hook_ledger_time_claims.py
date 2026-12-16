"""ledger-time-claims.py - PreToolUse hook: blocks narrative time-of-day
claims carrying claim-words without method citation in ledger files,
at write time rather than audit time (C148 third recurrence conversion).

Scoping: only .devin/ledgers/**.md paths. edit tool scans new_string only;
write tool scans added lines (diff against existing file) so pre-existing
grandfathered content never blocks legitimate updates.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "ledger-time-claims.py")


def _run(payload, cwd=None):
    return subprocess.run(
        [sys.executable, SCRIPT],
        input=json.dumps(payload),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=cwd or ROOT, timeout=20)


def _write(file_path, content):
    return {"hook_event_name": "PreToolUse", "tool_name": "write",
            "tool_input": {"file_path": str(file_path), "content": content}}


def _edit(file_path, new_string):
    return {"hook_event_name": "PreToolUse", "tool_name": "edit",
            "tool_input": {"file_path": str(file_path),
                           "new_string": new_string, "old_string": "x"}}


def _ledger(tmp_path, name="session.md"):
    d = tmp_path / ".devin" / "ledgers"
    d.mkdir(parents=True)
    return d / name


def test_blocks_bare_measured_claim_in_new_ledger(tmp_path):
    target = _ledger(tmp_path)
    p = _run(_write(target, "## done at 14:32 measured\n"), cwd=str(tmp_path))
    assert p.returncode == 2
    assert "14:32" in p.stdout + p.stderr or "time" in (p.stdout + p.stderr).lower()


def test_allows_claim_with_method_citation(tmp_path):
    target = _ledger(tmp_path)
    p = _run(_write(target, "## done at 14:32 measured by date output\n"),
             cwd=str(tmp_path))
    assert p.returncode == 0


def test_allows_time_without_claim_word(tmp_path):
    target = _ledger(tmp_path)
    p = _run(_write(target, "deadline 18:00 sharp, hard stop\n"), cwd=str(tmp_path))
    assert p.returncode == 0


def test_non_ledger_paths_untouched(tmp_path):
    target = tmp_path / "src" / "notes.md"
    target.parent.mkdir(parents=True)
    p = _run(_write(target, "## done at 14:32 measured\n"), cwd=str(tmp_path))
    assert p.returncode == 0


def test_edit_scans_only_new_string(tmp_path):
    target = _ledger(tmp_path)
    target.write_text("legacy line 09:99 measured bare\n", encoding="utf-8")
    p = _run(_edit(target, "new clean line with no times\n"), cwd=str(tmp_path))
    assert p.returncode == 0


def test_edit_blocks_violation_in_new_string(tmp_path):
    target = _ledger(tmp_path)
    target.write_text("clean\n", encoding="utf-8")
    p = _run(_edit(target, "finished 15:05 measured\n"), cwd=str(tmp_path))
    assert p.returncode == 2


def test_write_scans_only_added_lines(tmp_path):
    target = _ledger(tmp_path)
    existing = "grandfathered 08:15 measured bare claim\n"
    target.write_text(existing, encoding="utf-8")
    p = _run(_write(target, existing + "new clean line\n"), cwd=str(tmp_path))
    assert p.returncode == 0


def test_write_blocks_violation_in_added_line(tmp_path):
    target = _ledger(tmp_path)
    existing = "clean header\n"
    target.write_text(existing, encoding="utf-8")
    p = _run(_write(target, existing + "wrapped up 16:40 measured\n"),
             cwd=str(tmp_path))
    assert p.returncode == 2


def test_other_tools_pass_through(tmp_path):
    payload = {"hook_event_name": "PreToolUse", "tool_name": "exec",
               "tool_input": {"command": "echo measured 12:12"}}
    p = _run(payload, cwd=str(tmp_path))
    assert p.returncode == 0


def test_fail_open_on_garbage_payload(tmp_path):
    p = subprocess.run(
        [sys.executable, SCRIPT], input="not json",
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT, timeout=20)
    assert p.returncode == 0


def test_allows_duration_after_in(tmp_path):
    # FP captured live 2026-11-30: "in 3:52" is an MM:SS duration, not a
    # time-of-day claim. Corpus scan: every "in M:SS" in ledgers is a duration.
    # Content must carry a claim-word and no method token, or the test is vacuous.
    ledger = tmp_path / ".devin" / "ledgers" / "x.md"
    payload = {"hook_event_name": "PreToolUse", "tool_name": "write",
               "tool_input": {"file_path": str(ledger),
                              "content": "VERIFIED: full xdist 3770 passed in 3:52. Pushed abc1234.\n"}}
    assert _run(payload).returncode == 0


def test_still_blocks_real_claim_after_fix(tmp_path):
    ledger = tmp_path / ".devin" / "ledgers" / "x.md"
    payload = {"hook_event_name": "PreToolUse", "tool_name": "write",
               "tool_input": {"file_path": str(ledger),
                              "content": "finished at 14:30 measured\n"}}
    assert _run(payload).returncode == 2


def test_relative_ledger_path_not_bypassed(tmp_path):
    # review minor 2026-11-30: "/.devin/ledgers/" substring matching missed
    # relative paths - the same edit written as .devin/ledgers/x.md (no
    # leading slash) escaped the enforcement entirely
    _ledger(tmp_path, "x.md")
    p = _run(_write(".devin/ledgers/x.md", "finished 16:55 measured"),
             cwd=str(tmp_path))
    assert p.returncode == 2


def test_allows_heading_when_written_section_body_cites_method(tmp_path):
    """The write hook must not block a complete measured section merely
    because the method citation is in the body rather than the heading."""
    target = _ledger(tmp_path)
    content = (
        "## 09:45 measured hook-cost baseline\n"
        "\n"
        "Baseline measured with python and pytest output.\n")
    p = _run(_write(target, content), cwd=str(tmp_path))
    assert p.returncode == 0


def test_allows_commit_pinned_measured_time(tmp_path):
    target = _ledger(tmp_path)
    p = _run(_write(target, "resolved 16:00 measured in 70b02c9\n"),
             cwd=str(tmp_path))
    assert p.returncode == 0


def test_allows_xdist_measured_time(tmp_path):
    target = _ledger(tmp_path)
    p = _run(_write(target, "measured 09:15 local xdist 3797 passed\n"),
             cwd=str(tmp_path))
    assert p.returncode == 0


def test_allows_distant_claim_word_before_schedule_time(tmp_path):
    target = _ledger(tmp_path)
    filler = "verification detail " * 8
    content = (
        "VERIFIED NUMBERS: suite green; " + filler +
        "final validation 16:30, report 17:30.\n")
    p = _run(_write(target, content), cwd=str(tmp_path))
    assert p.returncode == 0


def test_allows_sentence_boundary_before_schedule_time(tmp_path):
    target = _ledger(tmp_path)
    content = "Decision support vendor-primary verified. HARD STOP 18:00 will be met.\n"
    p = _run(_write(target, content), cwd=str(tmp_path))
    assert p.returncode == 0


def test_allows_clock_sourced_verified_time(tmp_path):
    target = _ledger(tmp_path)
    content = "## FINAL CLOSEOUT v2 (17:26 clock-verified)\n"
    p = _run(_write(target, content), cwd=str(tmp_path))
    assert p.returncode == 0


def test_allows_deadline_schedule_with_nearby_claim_word(tmp_path):
    target = _ledger(tmp_path)
    content = "verified queue state: U1 in_progress until 18:00.\n"
    p = _run(_write(target, content), cwd=str(tmp_path))
    assert p.returncode == 0


def test_unrelated_clock_mention_still_blocks_bare_claim(tmp_path):
    target = _ledger(tmp_path)
    content = "clock battery died; finished 16:55 measured\n"
    p = _run(_write(target, content), cwd=str(tmp_path))
    assert p.returncode == 2
