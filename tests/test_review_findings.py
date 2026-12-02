"""Subprocess contract tests for scripts/review-findings.py."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "review-findings.py"
VALID_FIXTURE = ROOT / "tests" / "fixtures" / "review-ledger.md"
INVALID_FIXTURE = ROOT / "tests" / "fixtures" / "review-ledger-invalid.md"

FIELD_ORDER = [
    "id",
    "severity",
    "disposition",
    "judgment_actor",
    "rationale",
    "diff_ref",
    "fix_commit",
    "revalidation_evidence",
]

DEFAULT_FIELDS = {
    "id": "RF-TEST",
    "severity": "important",
    "disposition": "fixed",
    "judgment_actor": "reviewer/test",
    "rationale": "The review judgment is explicit and auditable.",
    "diff_ref": "reviews/change.diff#hunk-1",
    "fix_commit": "abc1234",
    "revalidation_evidence": "python -m pytest tests/test_x.py -q (pass)",
}


def run_validator(path, *extra):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(path), *extra],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20)


def payload(proc):
    assert proc.stdout, proc.stderr
    return json.loads(proc.stdout)


def finding_block(values):
    lines = ["```review-finding"]
    for key in FIELD_ORDER:
        if key in values:
            lines.append("{}: {}".format(key, values[key]))
    lines.append("```")
    return "\n".join(lines) + "\n"


def write_ledger(tmp_path, body):
    path = tmp_path / "ledger.md"
    path.write_text("# Test ledger\n\n" + body, encoding="utf-8")
    return path


def write_single_finding(tmp_path, **overrides):
    values = dict(DEFAULT_FIELDS)
    for key, value in overrides.items():
        if value is None:
            values.pop(key, None)
        else:
            values[key] = value
    return write_ledger(tmp_path, finding_block(values))


def problem_kinds(out):
    return {item["kind"] for item in out["problems"]}


def test_valid_fixture_passes_strict_human_mode():
    proc = run_validator(VALID_FIXTURE, "--strict")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "4 finding(s), 4 valid, 0 invalid" in proc.stdout
    assert proc.stderr == ""


def test_valid_fixture_json_has_schema_summary_and_envelope_v2():
    proc = run_validator(VALID_FIXTURE, "--strict", "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = payload(proc)
    assert out["ok"] is True
    assert out["status"] == "pass"
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "review-findings"
    assert out["summary"]["findings"] == 4
    assert out["summary"]["valid"] == 4
    assert out["summary"]["invalid"] == 0
    assert out["summary"]["unresolved"] == 2
    assert out["summary"]["by_disposition"] == {
        "accepted": 1,
        "deferred": 1,
        "fixed": 1,
        "rejected": 1,
    }
    assert out["schema"]["required_fields"] == [
        "severity",
        "disposition",
        "judgment_actor",
        "rationale",
        "diff_ref",
        "fix_commit",
        "revalidation_evidence",
    ]


def test_invalid_fixture_fails_strict_and_reports_schema_kinds():
    proc = run_validator(INVALID_FIXTURE, "--strict", "--json")
    assert proc.returncode == 1
    out = payload(proc)
    assert out["ok"] is False
    assert out["summary"]["invalid"] == 1
    kinds = problem_kinds(out)
    assert "invalid_severity" in kinds
    assert "unknown_disposition" in kinds
    assert "empty_field" in kinds
    assert "unknown_field" in kinds
    assert all(item["severity"] == "error" for item in out["problems"])


def test_invalid_fixture_nonstrict_warns_but_exits_zero():
    proc = run_validator(INVALID_FIXTURE, "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = payload(proc)
    assert out["ok"] is True
    assert out["summary"]["invalid"] == 1
    assert out["problems"]
    assert all(item["severity"] == "warning" for item in out["problems"])


def test_nonstrict_human_mode_emits_warnings_to_stderr():
    proc = run_validator(INVALID_FIXTURE)
    assert proc.returncode == 0
    assert "1 finding(s), 0 valid, 1 invalid" in proc.stdout
    assert "warning:" in proc.stderr


def test_missing_required_fields_fail_strict(tmp_path):
    path = write_single_finding(
        tmp_path, rationale=None, diff_ref=None, fix_commit=None)
    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 1
    out = payload(proc)
    missing = [p for p in out["problems"] if p["kind"] == "missing_field"]
    assert {p["detail"].split()[2] for p in missing} == {
        "rationale", "diff_ref", "fix_commit"}


def test_unknown_disposition_fails_strict(tmp_path):
    path = write_single_finding(tmp_path, disposition="noise")
    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 1
    assert "unknown_disposition" in problem_kinds(payload(proc))


def test_empty_ledger_is_valid_even_in_strict_mode(tmp_path):
    path = write_ledger(tmp_path, "Only prose; trivial findings are not forced into schema.\n")
    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = payload(proc)
    assert out["ok"] is True
    assert out["summary"]["findings"] == 0
    assert out["summary"]["valid"] == 0


def test_fixed_requires_commit_and_revalidation_evidence(tmp_path):
    path = write_single_finding(
        tmp_path, fix_commit="none", revalidation_evidence="none")
    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 1
    kinds = problem_kinds(payload(proc))
    assert "missing_fix_commit" in kinds
    assert "missing_revalidation_evidence" in kinds


def test_non_fixed_disposition_rejects_fix_evidence(tmp_path):
    path = write_single_finding(
        tmp_path, disposition="rejected", fix_commit="abc1234",
        revalidation_evidence="pytest passed")
    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 1
    assert "inconsistent_disposition" in problem_kinds(payload(proc))


def test_invalid_fix_commit_shape_fails(tmp_path):
    path = write_single_finding(tmp_path, fix_commit="not-a-commit")
    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 1
    assert "invalid_fix_commit" in problem_kinds(payload(proc))


def test_malformed_line_and_unclosed_block_are_schema_errors(tmp_path):
    path = write_ledger(
        tmp_path,
        "```review-finding\n"
        "id: RF-BROKEN\n"
        "severity important\n"
        "disposition: rejected\n")
    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 1
    kinds = problem_kinds(payload(proc))
    assert "malformed_line" in kinds
    assert "unclosed_block" in kinds


def test_duplicate_ids_fail_strict(tmp_path):
    first = dict(DEFAULT_FIELDS)
    second = dict(DEFAULT_FIELDS, disposition="rejected", fix_commit="none",
                  revalidation_evidence="none")
    path = write_ledger(
        tmp_path, finding_block(first) + "\n" + finding_block(second))
    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 1
    assert "duplicate_id" in problem_kinds(payload(proc))


def test_finding_inside_outer_markdown_fence_is_literal_example(tmp_path):
    nested = "````markdown\n" + finding_block(DEFAULT_FIELDS) + "````\n"
    path = write_ledger(tmp_path, nested)

    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = payload(proc)
    assert out["summary"]["findings"] == 0
    assert out["problems"] == []


def test_longer_closing_fence_validly_closes_finding(tmp_path):
    block = finding_block(DEFAULT_FIELDS)
    assert block.endswith("```\n")
    block = block[:-4] + "````\n"
    path = write_ledger(tmp_path, block)

    proc = run_validator(path, "--strict", "--json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = payload(proc)
    assert out["summary"]["findings"] == 1
    assert out["summary"]["valid"] == 1
    assert out["problems"] == []


def test_missing_input_exits_2_with_stamped_json(tmp_path):
    proc = run_validator(tmp_path / "missing.md", "--json")
    assert proc.returncode == 2
    out = payload(proc)
    assert out["ok"] is False
    assert out["status"] == "error"
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "review-findings"


def test_help_exits_zero():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20)
    assert proc.returncode == 0
    assert "--strict" in proc.stdout
    assert "review-finding" in proc.stdout
