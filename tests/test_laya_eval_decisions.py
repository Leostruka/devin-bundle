"""Tests for extensions/laya-tools/eval_decisions.py lane (ticket 09, F8).

The evaluation lane consumes frozen captures only, reports calibration
error, compares against a baseline, and never self-validates adoption.
Gold fixtures are authored harness-verification bytes (provenance in
make_decision_gold.py), so every number here is an exact reproducible
pin, not a statistical estimate.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "extensions" / "laya-tools" / "eval_decisions.py"
REF = ROOT / "extensions" / "laya-tools" / "fixtures" / "decision-gold-reference.json"
BASE = ROOT / "extensions" / "laya-tools" / "fixtures" / "decision-gold-baseline.json"


def run_cli(argv, expect_rc=None):
    proc = subprocess.run(
        [sys.executable, str(CLI), *argv],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=30, cwd=ROOT)
    if expect_rc is not None:
        assert proc.returncode == expect_rc, (
            "rc %d\nstdout: %s\nstderr: %s"
            % (proc.returncode, proc.stdout[:400], proc.stderr[:400]))
    return proc


def evaluate(fixture, tmp_path, extra=None):
    out = tmp_path / "report.json"
    argv = ["--manifest", str(fixture), "--mode", "evaluate",
            "--out", str(out)]
    if extra:
        argv.extend(extra)
    run_cli(argv, expect_rc=0)
    return json.loads(out.read_text(encoding="utf-8"))


def test_help_exits_zero():
    proc = subprocess.run(
        [sys.executable, str(CLI), "--help"],
        capture_output=True, timeout=15)
    assert proc.returncode == 0


def test_fixtures_exist_and_frozen():
    for path in (REF, BASE):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["frozen"] is True
        assert data["split"] == "heldout"
        assert len(data["cases"]) == 12
        assert "NOT model outputs" in data["provenance"]


def test_evaluate_exact_gold_numbers(tmp_path):
    """Every figure hand-computed from the authored fixture bytes."""
    report = evaluate(REF, tmp_path)
    assert report["total"] == 12
    assert report["correct"] == 6
    assert report["wrong"] == 2
    assert report["correct_abstain"] == 2
    assert report["abstained"] == 1
    assert report["shortlist_miss"] == 1
    assert report["decided"] == 8
    assert report["accuracy"] == 0.75
    assert abs(report["coverage"] - (8 / 11)) < 1e-9
    assert report["abstain_precision"] == pytest.approx(2 / 3)


def test_calibration_error_exact(tmp_path):
    """ECE hand-computed over the 8 decided reference cases:
    bin .5 {0.5:c} dev .5 x1; bin .6 {0.6:c,0.65:w} dev .125 x2;
    bin .7 {0.7:w} dev .7 x1; bin .8 {0.8:c,0.85:c} dev .175 x2;
    bin .9 {0.9:c,0.95:c} dev .075 x2.
    ECE = (0.5 + 2*.125 + 0.7 + 2*.175 + 2*.075)/8 = 0.24375."""
    report = evaluate(REF, tmp_path)
    assert report["calibration_error"] == pytest.approx(0.24375)
    assert report["confidence_cases"] == 8
    assert report["confidence_missing"] == 0
    assert len(report["calibration_bins"]) == 5
    assert report["mean_confidence"] == pytest.approx(
        (0.9 + 0.85 + 0.6 + 0.7 + 0.95 + 0.8 + 0.65 + 0.5) / 8)


def test_baseline_numbers(tmp_path):
    """Mechanical baseline: first candidate at 0.55, never abstains."""
    report = evaluate(BASE, tmp_path)
    assert report["correct"] == 4
    assert report["wrong"] == 7
    assert report["abstained"] == 0
    assert report["coverage"] == 1.0
    assert report["accuracy"] == pytest.approx(4 / 11)


def test_compare_mode_delta_and_verdict(tmp_path):
    out = tmp_path / "compare.json"
    proc = run_cli([
        "--manifest", str(REF), "--mode", "compare",
        "--baseline", str(BASE), "--out", str(out)], expect_rc=0)
    env = json.loads(proc.stdout)
    assert env["ok"] is True
    assert env["verdict"] == "inconclusive"
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["verdict"] == "inconclusive"
    assert report["adoption"] == "pending-evidence"
    assert "validated" in report["verdict_taxonomy"]
    # the lane NEVER emits validated on its own
    assert report["verdict"] != "validated"
    assert report["delta"]["accuracy_delta"] == pytest.approx(
        0.75 - 4 / 11)
    assert report["baseline"]["accuracy"] == pytest.approx(4 / 11)
    assert report["candidate"]["accuracy"] == 0.75


def test_compare_requires_baseline(tmp_path):
    out = tmp_path / "x.json"
    proc = run_cli(["--manifest", str(REF), "--mode", "compare",
                    "--out", str(out)])
    assert proc.returncode != 0
    assert json.loads(proc.stdout)["ok"] is False


def test_non_frozen_manifest_rejected(tmp_path):
    evil = tmp_path / "live.json"
    evil.write_text(json.dumps({"version": 1, "frozen": False,
                                "cases": []}), encoding="utf-8")
    proc = run_cli(["--manifest", str(evil), "--mode", "evaluate",
                    "--out", str(tmp_path / "o.json")])
    assert proc.returncode != 0
    assert json.loads(proc.stdout)["ok"] is False


def test_out_overwrite_refused(tmp_path):
    out = tmp_path / "exists.json"
    out.write_text("prior", encoding="utf-8")
    proc = run_cli(["--manifest", str(REF), "--mode", "evaluate",
                    "--out", str(out)])
    assert proc.returncode != 0
    assert out.read_text(encoding="utf-8") == "prior"


def test_envelope_v2_stamped(tmp_path):
    out = tmp_path / "r.json"
    proc = run_cli(["--manifest", str(REF), "--mode", "evaluate",
                    "--out", str(out)], expect_rc=0)
    env = json.loads(proc.stdout)
    assert env["api_version"] == 2
    assert "answered_by" in env["meta"]


def test_out_of_range_confidence_excluded_not_misbinned(tmp_path):
    """raw_confidence outside [0, 1] is malformed model output. Silent
    binning would corrupt ECE (negative or overflowing bin keys) with no
    signal; honest exclusion matches the missing-confidence contract."""
    fixture = json.loads(REF.read_text(encoding="utf-8"))
    cases = fixture["cases"]
    cases[0]["reply"]["raw_confidence"] = 1.7
    cases[1]["reply"]["raw_confidence"] = -0.3
    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps(fixture), encoding="utf-8")
    out = tmp_path / "r3.json"
    run_cli(["--manifest", str(broken), "--mode", "evaluate",
             "--out", str(out)], expect_rc=0)
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["confidence_cases"] == 6
    assert report["confidence_missing"] == 2
    for b in report["calibration_bins"]:
        assert 0 <= b["bin"] <= 9


def test_evaluate_missing_confidence_counted_honestly(tmp_path):
    """A case without raw_confidence must not fabricate calibration data."""
    fixture = json.loads(REF.read_text(encoding="utf-8"))
    for case in fixture["cases"]:
        case["reply"].pop("raw_confidence", None)
    stripped = tmp_path / "stripped.json"
    stripped.write_text(json.dumps(fixture), encoding="utf-8")
    out = tmp_path / "r2.json"
    run_cli(["--manifest", str(stripped), "--mode", "evaluate",
             "--out", str(out)], expect_rc=0)
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["calibration_error"] is None
    assert report["confidence_cases"] == 0
    assert report["confidence_missing"] == 8
    # non-calibration metrics unaffected
    assert report["accuracy"] == 0.75
