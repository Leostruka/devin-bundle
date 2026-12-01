"""Contract tests for scripts/review-provenance.py."""
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "review-provenance.py"


def run_validator(path, *extra):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(path), *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc, json.loads(proc.stdout)


def make_workspace(tmp_path):
    root = tmp_path
    plan = root / ".devin" / "sdd" / "plan"
    plan.mkdir(parents=True)
    (plan / "review.diff").write_text("diff --git a/x b/x\n", encoding="utf-8")
    (plan / "evidence.md").write_text("# gates\npass\n", encoding="utf-8")
    return root, plan


def provenance(**overrides):
    fields = {
        "implementer_id": "impl-1",
        "implementer_profile": "implementer/swe-2-flash-high",
        "reviewer_id": "rev-1",
        "reviewer_profile": "reviewer/swe-2-1-max",
        "diff": ".devin/sdd/plan/review.diff",
        "evidence": ".devin/sdd/plan/evidence.md",
        "verdict": "pass",
    }
    fields.update(overrides)
    return "; ".join(k + "=" + v for k, v in fields.items())


def write_progress(plan, prov_line):
    path = plan / "progress.md"
    path.write_text(
        "# SDD ledger - plan: x\n\n"
        "## Detail Log\n"
        "Task 1: complete (commits aaa..bbb, review clean)\n"
        "  Provenance: " + prov_line + "\n",
        encoding="utf-8")
    return path


def test_complete_fixture_passes_strict(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = write_progress(plan, provenance(qa_ci_id="qa-1"))
    proc, out = run_validator(path, "--strict")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out["ok"] is True
    assert out["summary"]["valid"] == 1
    assert out["summary"]["invalid"] == 0
    record = out["files"][0]["records"][0]
    assert record["fields"]["qa_ci_id"] == "qa-1"


def test_same_implementer_and_reviewer_fails_strict(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = write_progress(plan, provenance(reviewer_id="impl-1"))
    proc, out = run_validator(path, "--strict")
    assert proc.returncode != 0
    assert out["ok"] is False
    kinds = {f["kind"] for f in out["findings"]}
    assert "self_review" in kinds


def test_missing_reviewer_fails_strict(tmp_path):
    _, plan = make_workspace(tmp_path)
    prov = provenance()
    prov = prov.replace("reviewer_id=rev-1; ", "")
    path = write_progress(plan, prov)
    proc, out = run_validator(path, "--strict")
    assert proc.returncode != 0
    kinds = {f["kind"] for f in out["findings"]}
    assert "missing_reviewer" in kinds


def test_missing_diff_or_evidence_artifact_fails_strict(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = write_progress(
        plan, provenance(diff=".devin/sdd/plan/missing.diff"))
    proc, out = run_validator(path, "--strict")
    assert proc.returncode != 0
    kinds = {f["kind"] for f in out["findings"]}
    assert "diff_artifact_not_found" in kinds

    path = write_progress(
        plan, provenance(evidence=".devin/sdd/plan/missing.md"))
    proc, out = run_validator(path, "--strict")
    assert proc.returncode != 0
    kinds = {f["kind"] for f in out["findings"]}
    assert "evidence_artifact_not_found" in kinds


def test_trivial_escape_hatch_passes(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = write_progress(plan, "trivial: true")
    proc, out = run_validator(path, "--strict")
    assert proc.returncode == 0
    assert out["summary"]["exempt_trivial"] == 1


def test_inline_escape_hatch_passes(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = write_progress(plan, "mode=inline; author_id=controller")
    proc, out = run_validator(path, "--strict")
    assert proc.returncode == 0
    assert out["summary"]["exempt_inline"] == 1


def test_unannotated_legacy_completion_is_reported_not_rejected(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = plan / "progress.md"
    path.write_text(
        "# SDD ledger - plan: x\n"
        "Task 1: complete (commits aaa..bbb, review clean)\n",
        encoding="utf-8")
    proc, out = run_validator(path, "--strict")
    assert proc.returncode == 0
    assert out["summary"]["legacy_exempt"] == 1
    assert out["files"][0]["records"][0]["status"] == "legacy_exempt"


def test_unindented_provenance_next_line_is_associated(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = plan / "progress.md"
    path.write_text(
        "# SDD ledger - plan: x\n"
        "Task 1: complete (commits aaa..bbb, review clean)\n"
        "Provenance: " + provenance() + "\n",
        encoding="utf-8")
    proc, out = run_validator(path, "--strict")
    assert proc.returncode == 0
    assert out["summary"]["records"] == 1
    assert out["summary"]["valid"] == 1


def test_index_summary_lines_are_not_completion_records(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = plan / "progress.md"
    path.write_text(
        "# SDD ledger - plan: x\n\n"
        "## Index\n"
        "- Task 1: complete (commits aaa..bbb, review clean)\n\n"
        "## Detail Log\n"
        "Task 1: complete (commits aaa..bbb, review clean)\n"
        "  Provenance: " + provenance() + "\n",
        encoding="utf-8")
    proc, out = run_validator(path, "--strict")
    assert proc.returncode == 0
    assert out["summary"]["records"] == 1
    assert out["summary"]["valid"] == 1
    assert out["summary"]["legacy_exempt"] == 0


def test_no_legacy_exemptions_rejects_unannotated_completion(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = plan / "progress.md"
    path.write_text(
        "# SDD ledger - plan: x\n"
        "Task 1: complete (commits aaa..bbb, review clean)\n",
        encoding="utf-8")
    proc, out = run_validator(path, "--strict", "--no-legacy-exemptions")
    assert proc.returncode != 0
    kinds = {f["kind"] for f in out["findings"]}
    assert "missing_provenance" in kinds


def test_report_mode_is_nonblocking_for_invalid_records(tmp_path):
    _, plan = make_workspace(tmp_path)
    path = write_progress(plan, provenance(reviewer_id="impl-1"))
    proc, out = run_validator(path)
    assert proc.returncode == 0
    assert out["ok"] is True
    assert out["summary"]["invalid"] == 1
    assert {f["severity"] for f in out["findings"]} == {"warning"}


def test_factory_board_row_reads_provenance_column(tmp_path):
    root, _ = make_workspace(tmp_path)
    ledger = root / ".devin" / "ledgers"
    ledger.mkdir(parents=True)
    board = ledger / "feature-factory.md"
    board.write_text(
        "| issue | lane | risk | status | pr | sha | provenance | notes |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| 01 | w1 | low | resolved | none | abc123 | "
        + provenance().replace(".devin/sdd/plan/", ".devin/sdd/plan/")
        + " | ok |\n",
        encoding="utf-8")
    proc, out = run_validator(board, "--strict")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert out["summary"]["valid"] == 1
    assert out["files"][0]["records"][0]["kind"] == "factory_row"


def test_missing_input_exits_2_with_stamped_error(tmp_path):
    proc, out = run_validator(tmp_path / "missing.md")
    assert proc.returncode == 2
    assert out["ok"] is False
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "review-provenance"


def test_help_exits_zero():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert proc.returncode == 0
    assert "--strict" in proc.stdout
