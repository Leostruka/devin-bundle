"""Tests for the C148 evidence-timestamp lint (audit check 47).

Invariant (ADR-01 conversion of C148): time-of-day claims (HH:MM) in
evidence fields must coexist with measurement context in the same field.
ISO-8601 timestamps and H:MM:SS durations/video positions are not
time-of-day claims. Entries older than the lint baseline are grandfathered
(append-only logs cannot be retro-fixed; warnings on them are permanent
noise).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audit_checks.m_evidence import scan_text_for_narrative_times, scan_jsonl_entries, BASELINE_DATE


def test_bare_time_without_measurement_flagged():
    findings = scan_text_for_narrative_times("audit limpo as 16:50, fim 16:55")
    times = [f[0] for f in findings]
    assert "16:50" in times and "16:55" in times


def test_time_with_measurement_keyword_passes():
    # claim-words are NOT measurement methods (adversarial review 2026-11-30:
    # "finished 16:55 measured" passed because 'measured' was its own evidence)
    assert scan_text_for_narrative_times("verified 15:34 by pytest output") == []
    assert scan_text_for_narrative_times("exec: git log shows commits 13:51-14:23") == []
    assert scan_text_for_narrative_times("(measured 08:52 by date)") == []


def test_bare_claim_word_is_not_method_evidence():
    # the exact fabrication shape C148 targets: claim-word self-citation
    findings = scan_text_for_narrative_times("finished 16:55 measured")
    assert len(findings) == 1
    findings = scan_text_for_narrative_times("done 16:55 verified")
    assert len(findings) == 1


def test_method_token_lists_in_sync():
    # the hook duplicates the regex because audit_checks is not exported to
    # live installs; this test is the drift guard for the duplication
    import importlib.util
    from pathlib import Path
    hook_path = Path(__file__).resolve().parents[1] / "scripts" / "ledger-time-claims.py"
    spec = importlib.util.spec_from_file_location("ledger_time_claims", hook_path)
    hook_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook_mod)
    from audit_checks.m_evidence import (
        _MEASUREMENT, _CLAIM_PROXIMITY_CHARS, _SCHEDULE_TIME,
        _CLOCK_SOURCED_TIME)
    assert hook_mod._METHOD_TOKEN.pattern == _MEASUREMENT.pattern
    assert hook_mod._SCHEDULE_TIME.pattern == _SCHEDULE_TIME.pattern
    assert hook_mod._CLOCK_SOURCED_TIME.pattern == _CLOCK_SOURCED_TIME.pattern
    assert hook_mod._CLAIM_PROXIMITY_CHARS == _CLAIM_PROXIMITY_CHARS


def test_iso_timestamps_are_not_time_of_day_claims():
    assert scan_text_for_narrative_times("logged 2026-11-27T14:16:12 by writer") == []
    assert scan_text_for_narrative_times("at 2026-11-27 16:50 the run finished") == []


def test_hms_durations_and_video_positions_stripped():
    assert scan_text_for_narrative_times("video 00:53:15.839-01:02:20.240 covers it") == []
    assert scan_text_for_narrative_times("suite ran in 0:11:40") == []


def test_jsonl_entry_scan_respects_baseline():
    old = {"id": "X1", "timestamp": "2020-01-01T00:00:00",
           "evidence": "sweeps 10:45 BRT bare claim"}
    new = {"id": "X2", "timestamp": BASELINE_DATE + "T00:00:01",
           "evidence": "sweeps 10:45 BRT bare claim"}
    findings = scan_jsonl_entries([old, new])
    ids = [f["id"] for f in findings]
    assert "X1" not in ids, "pre-baseline entries are grandfathered"
    assert "X2" in ids, "post-baseline bare time claim must be flagged"


def test_jsonl_measurement_keyword_passes():
    entry = {"id": "X3", "timestamp": BASELINE_DATE + "T01:00:00",
             "evidence": "exec: date measured 09:06 at push",
             "vf": "git log reproducible"}
    assert scan_jsonl_entries([entry]) == []


def test_range_claims_flag_each_time_once():
    findings = scan_text_for_narrative_times("window 13:51-14:23 no command cited")
    assert len(findings) == 2


def test_keywords_must_be_in_same_field_not_somewhere_else():
    # measurement keyword in vf must not excuse a bare claim in evidence
    entry = {"id": "X4", "timestamp": BASELINE_DATE + "T02:00:00",
             "evidence": "finished 16:55 sharp",
             "vf": "exec: git log reproducible"}
    findings = scan_jsonl_entries([entry])
    assert any(f["id"] == "X4" and f["field"] == "evidence" for f in findings)


def test_real_log_has_no_post_baseline_violations():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        ".devin", "refinements.log.jsonl")
    if not os.path.exists(path):
        return  # log absent until first use; nothing to check
    entries = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                entries.append(json.loads(line))
    findings = scan_jsonl_entries(entries)
    assert findings == [], "real log violations: " + json.dumps(findings[:5], ensure_ascii=False)


def test_prose_mentioning_evidence_is_not_an_evidence_line(tmp_path):
    """Regression (audit FP 2026-11-30): prose discussing evidence lines,
    e.g. meta-commentary in a CORRECTION section, must not be scanned."""
    from audit_checks.m_evidence import scan_ledger_evidence_lines
    ledger = tmp_path / "l.md"
    ledger.write_text(
        'Blind spot: check scans only EVIDENCE-prefixed lines ("Deadline: 18:00").\n'
        "EVIDENCE: verified 15:34 with git log output\n",
        encoding="utf-8")
    assert scan_ledger_evidence_lines(str(ledger)) == []


def test_real_evidence_line_still_scanned(tmp_path):
    from audit_checks.m_evidence import scan_ledger_evidence_lines
    ledger = tmp_path / "l.md"
    ledger.write_text("- EVIDENCE: finished 16:55 sharp\n", encoding="utf-8")
    findings = scan_ledger_evidence_lines(str(ledger))
    assert len(findings) == 1 and findings[0][1] == "16:55"


def test_measured_claim_without_method_flagged_in_prose(tmp_path):
    """Blind-spot regression (C148 recurrence 2026-11-30): a section header
    reading 'logged 10:05 measured' with no method citation is the exact
    fabrication pattern observed live. Deadline mentions carry no measured
    claim and must stay silent."""
    from audit_checks.m_evidence import scan_ledger_prose_claims
    ledger = tmp_path / "l.md"
    ledger.write_text(
        "## ITERATION outcome, logged 10:05 measured\n"
        "some prose without times\n",
        encoding="utf-8")
    findings = scan_ledger_prose_claims(str(ledger))
    assert len(findings) == 1 and findings[0][1] == "10:05"


def test_measured_claim_with_method_passes(tmp_path):
    from audit_checks.m_evidence import scan_ledger_prose_claims
    ledger = tmp_path / "l.md"
    ledger.write_text(
        "## outcome, logged 09:55 measured by git log\n"
        "logged 10:12 measured (git log f97e8b6 timestamp)\n",
        encoding="utf-8")
    assert scan_ledger_prose_claims(str(ledger)) == []


def test_deadline_without_measured_claim_not_flagged(tmp_path):
    from audit_checks.m_evidence import scan_ledger_prose_claims
    ledger = tmp_path / "l.md"
    ledger.write_text("Deadline: 18:00 sharp.\nhard stop 18:00\n", encoding="utf-8")
    assert scan_ledger_prose_claims(str(ledger)) == []


def test_portuguese_medido_claim_flagged(tmp_path):
    from audit_checks.m_evidence import scan_ledger_prose_claims
    ledger = tmp_path / "l.md"
    ledger.write_text("registrado 14:22 medido\n", encoding="utf-8")
    findings = scan_ledger_prose_claims(str(ledger))
    assert len(findings) == 1


def test_in_duration_not_flagged():
    # regression for the live FP captured 2026-11-30: MM:SS durations after
    # "in" are runtimes, not time-of-day claims
    from audit_checks.m_evidence import scan_text_for_narrative_times
    assert scan_text_for_narrative_times("full xdist 3770 passed in 3:52") == []


def test_within_word_boundary_not_stripped():
    from audit_checks.m_evidence import scan_text_for_narrative_times
    assert len(scan_text_for_narrative_times("within 3:52 cited")) == 1


def test_prebaseline_ledgers_exempt_from_both_scans(tmp_path, monkeypatch):
    # ordering bug found 2026-11-30: the evidence-lines scan ran before the
    # filename-date baseline check, so immutable pre-baseline ledgers produced
    # permanent-noise warnings after the method-token tightening
    import audit_checks.m_evidence as mev
    ledgers = tmp_path / ".devin" / "ledgers"
    ledgers.mkdir(parents=True)
    old = ledgers / "self-improvement-2026-11-27.md"
    old.write_text("EVIDENCE: done (verified 15:20, exit=0)\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    class Ctx:
        warnings = []
    ctx = Ctx()
    ctx.warnings = []
    mev.c47(ctx)
    assert not any("15:20" in w for w in ctx.warnings), ctx.warnings


def test_heading_claim_uses_section_body_for_method_context(tmp_path):
    """A measured heading is not isolated prose: the section body is the
    evidence field. Requiring the method token on the heading itself flags
    real measured sections as permanent noise."""
    from audit_checks.m_evidence import scan_ledger_prose_claims
    ledger = tmp_path / "l.md"
    ledger.write_text(
        "## 09:45 measured hook-cost baseline\n"
        "\n"
        "Hook-cost baseline measured from real metrics.jsonl with python; "
        "pytest output confirmed the regression.\n",
        encoding="utf-8")
    assert scan_ledger_prose_claims(str(ledger)) == []


def test_commit_pinned_time_counts_as_reproducible_method():
    """A claim like 'RESOLVED 16:00 in 70b02c9' is independently checkable
    with git show; the commit pin is stronger evidence than a bare claim-word."""
    assert scan_text_for_narrative_times(
        "RESOLVED 16:00 in 70b02c9 - docs verified") == []


def test_xdist_counts_as_measurement_method():
    assert scan_text_for_narrative_times(
        "measured 09:15 local xdist 3797 passed / 0 failed") == []


def test_audit_prose_and_text_method_patterns_do_not_drift():
    """The audit had two copies of the method regex; updating one left prose
    warnings behind even when the shared hook/text pattern accepted the evidence."""
    from audit_checks.m_evidence import _MEASUREMENT, _METHOD_TOKEN
    assert _METHOD_TOKEN.pattern == _MEASUREMENT.pattern


def test_distant_claim_word_does_not_flag_schedule_time(tmp_path):
    """A verification word about unrelated evidence must not turn every later
    schedule time in a long ledger line into a narrative-time claim."""
    from audit_checks.m_evidence import scan_ledger_prose_claims
    ledger = tmp_path / "l.md"
    filler = "verification detail " * 8
    ledger.write_text(
        "VERIFIED NUMBERS: suite green; " + filler +
        "final validation 16:30, report 17:30.\n",
        encoding="utf-8")
    assert scan_ledger_prose_claims(str(ledger)) == []


def test_sentence_boundary_separates_claim_from_schedule_time(tmp_path):
    from audit_checks.m_evidence import scan_ledger_prose_claims
    ledger = tmp_path / "l.md"
    ledger.write_text(
        "Decision support vendor-primary verified. HARD STOP 18:00 will be met.\n",
        encoding="utf-8")
    assert scan_ledger_prose_claims(str(ledger)) == []


def test_schedule_deadline_times_are_not_measurement_claims():
    """Deadline/schedule uses are not clock readings merely because they use
    HH:MM syntax. These exact shapes produced permanent audit-warning noise."""
    assert scan_text_for_narrative_times(
        "EVIDENCE: PASS - queue: U1 in_progress until 18:00") == []
    assert scan_text_for_narrative_times(
        "EVIDENCE: validation must complete before 18:00") == []
    assert scan_text_for_narrative_times(
        "EVIDENCE: deadline 18:00 for the closeout") == []
    assert scan_text_for_narrative_times(
        "HARD STOP 18:00 - remaining: final numbers refresh") == []


def test_clock_sourced_time_counts_as_method_evidence():
    """`17:26 clock-verified` explicitly names the measurement source. The
    lint should still reject bare claim-words, not this sourced form."""
    assert scan_text_for_narrative_times(
        "## FINAL CLOSEOUT v2 (17:26 clock-verified)") == []


def test_clockless_measured_time_still_flagged():
    findings = scan_text_for_narrative_times(
        "completed 18:00 clockless measured")
    assert len(findings) == 1 and findings[0][0] == "18:00"


def test_unrelated_clock_mention_does_not_excuse_bare_claim():
    findings = scan_text_for_narrative_times(
        "clock battery died; finished 16:55 measured")
    assert len(findings) == 1 and findings[0][0] == "16:55"


def test_queue_deadline_evidence_line_not_flagged(tmp_path):
    from audit_checks.m_evidence import scan_ledger_evidence_lines
    ledger = tmp_path / "l.md"
    ledger.write_text(
        "EVIDENCE: PASS - queue: U1 in_progress until 18:00; "
        "H2 implementation validation in progress.\n",
        encoding="utf-8")
    assert scan_ledger_evidence_lines(str(ledger)) == []


def test_real_clock_verified_prose_shapes_not_flagged(tmp_path):
    from audit_checks.m_evidence import scan_ledger_prose_claims
    ledger = tmp_path / "l.md"
    ledger.write_text(
        "Final validation running for 38-commit state. HARD STOP 18:00 "
        "clock-verified - remaining: final numbers refresh.\n"
        "## FINAL CLOSEOUT v2 (17:26 clock-verified)\n",
        encoding="utf-8")
    assert scan_ledger_prose_claims(str(ledger)) == []
