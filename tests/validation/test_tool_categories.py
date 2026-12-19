"""data/tool-categories.json registry and validator contract."""
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "tool-categories.json"
SCRIPT = ROOT / "scripts" / "check-tool-categories.py"


def load_validator():
    spec = importlib.util.spec_from_file_location("check_tool_categories", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def registry():
    return json.loads(DATA.read_text(encoding="utf-8"))


def extension_dirs():
    return sorted(p.name for p in (ROOT / "extensions").iterdir() if p.is_dir())


def test_registry_covers_every_extension_exactly_once():
    module = load_validator()
    errors = module.validate(registry(), extension_dirs(), ROOT)
    assert errors == []


def test_code_graph_pilot_has_reproducible_benchmark():
    data = registry()["categories"]["code-graph"]
    assert data["status"] == "pilot"
    assert data["extensions"] == ["code-graph"]
    bench = data["benchmark"]
    for key in ("path", "harness", "latest_report"):
        assert (ROOT / bench[key]).is_file(), key
    assert "tests/test_codegraph_bench.py" in bench["tests"]
    assert "tests/test_codegraph_trail_eval.py" in bench["tests"]
    assert (ROOT / data["scorecard"]).is_file()
    assert data["review_cadence_days"] == 180
    assert data["verdict"] == "incumbent-pending-review"
    assert any(alt.get("id") == "trail-code" for alt in data["alternatives"])
    pending = data["human_arbitration"]["pending"]
    assert any("enlarged 20-task benchmark" in item for item in pending)
    details = data["human_arbitration"]["pending_details"]
    assert any(
        item["id"] == "trail-code-reference-or-reject-after-expanded-benchmark"
        for item in details)
    trail_decision = next(
        item for item in data["human_arbitration"]["decisions"]
        if item["id"] == "trail-code-reference-or-reject")
    assert trail_decision["decision"] == "approve_followup_benchmark"
    assert trail_decision["decided_by"] == "user"


def test_validator_detects_missing_extension_coverage():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["terminal-ui"]["extensions"] = []
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("missing category coverage" in error for error in errors)


def test_validator_detects_duplicate_extension_coverage():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["misc-pending"]["extensions"].append("code-graph")
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("duplicate category coverage" in error for error in errors)


def test_validator_detects_invalid_pilot_review_dates():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["code-graph"]["next_review_at"] = data["categories"]["code-graph"]["last_review_at"]
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("next_review_at must be after last_review_at" in error for error in errors)


def test_validator_detects_malformed_pilot_alternative():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["code-graph"]["alternatives"].append({"id": "incomplete"})
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("alternatives" in error and "source or path" in error for error in errors)


def test_validator_detects_missing_pilot_incumbent_path():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["code-graph"]["incumbents"] = ["extensions/not-a-real-extension"]
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("incumbents" in error and "missing on disk" in error for error in errors)


def test_validator_detects_invalid_gold_corpus_approval():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["code-graph"]["gold_corpus"][0]["approved"] = "yes"
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("gold_corpus" in error and "approved" in error for error in errors)


def test_validator_detects_empty_benchmark_oracle():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["code-graph"]["benchmark"]["oracle"] = ""
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("benchmark.oracle" in error for error in errors)


def test_validator_detects_missing_pilot_scorecard():
    module = load_validator()
    data = copy.deepcopy(registry())
    del data["categories"]["code-graph"]["scorecard"]
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("scorecard" in error for error in errors)


def test_validator_detects_unregistered_scorecard_alternative():
    module = load_validator()
    data = copy.deepcopy(registry())
    category = data["categories"]["code-graph"]
    category["alternatives"] = [
        item for item in category["alternatives"]
        if item.get("id") != "tree-sitter-precise-backend"
    ]
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("scorecard comparison alternative not registered" in error
               for error in errors)


def test_validator_handles_null_alternatives_without_crashing():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["code-graph"]["alternatives"] = None
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("alternatives must be a non-empty list" in error for error in errors)
    assert any("scorecard comparison alternative not registered" in error
               for error in errors)


def test_scorecard_document_validator_detects_wrong_category():
    module = load_validator()
    data = registry()
    category = data["categories"]["code-graph"]
    document = json.loads((ROOT / category["scorecard"]).read_text(encoding="utf-8"))
    document["category"] = "video-render"
    errors = module._scorecard_document_errors("code-graph", category, document)
    assert any("scorecard.category must be code-graph" in error for error in errors)


def test_cli_contract_green():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)], cwd=ROOT,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.startswith("OK tool-categories:")


def test_pilot_gold_corpus_is_user_approved_since_20261209():
    """User arbitration 2026-12-09 approved the pilot gold corpus; the approval
    object must propagate the recorded decision instead of staying pending."""
    entry = registry()["categories"]["code-graph"]["gold_corpus"][0]
    assert entry["approved"] is True
    assert entry["approval"]["status"] == "approved"
    assert entry["approval"]["approved_by"] == "user"
    assert entry["approval"]["approved_at"] == "2026-12-09"
    assert "codegraph-gold-corpus-approval" in entry["approval"]["evidence"]
    decisions = registry()["categories"]["code-graph"]["human_arbitration"]["decisions"]
    assert any(
        item["id"] == "codegraph-gold-corpus-approval"
        and item["decision"] == "approve_gold_corpus"
        for item in decisions
    )


def test_validator_detects_missing_gold_approval_object():
    module = load_validator()
    data = copy.deepcopy(registry())
    entry = data["categories"]["code-graph"]["gold_corpus"][0]
    entry.pop("approval", None)
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("gold_corpus" in error and "approval" in error for error in errors)


def test_validator_detects_agent_self_approval_of_gold_corpus():
    module = load_validator()
    data = copy.deepcopy(registry())
    entry = data["categories"]["code-graph"]["gold_corpus"][0]
    entry["approved"] = True
    entry["approval"] = {
        "status": "approved",
        "approved_by": "agent",
        "approved_at": "2026-12-09",
        "evidence": "self-declared",
    }
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("approved_by must be user" in error for error in errors)


def test_pilot_gold_artifact_has_evaluable_contract():
    entry = registry()["categories"]["code-graph"]["gold_corpus"][0]
    for key in (
        "target_outcome", "techniques", "subgoals", "agent_rank",
        "agent_notes", "user_rank", "user_notes", "negative_constraints",
    ):
        assert key in entry
    assert entry["target_outcome"]
    assert entry["techniques"]
    assert entry["subgoals"]
    assert entry["agent_notes"]
    assert entry["user_rank"] is None


def test_validator_detects_missing_gold_artifact_contract_fields():
    module = load_validator()
    data = copy.deepcopy(registry())
    entry = data["categories"]["code-graph"]["gold_corpus"][0]
    for key in ("target_outcome", "techniques", "subgoals"):
        entry.pop(key, None)
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("target_outcome" in error for error in errors)
    assert any("techniques" in error for error in errors)
    assert any("subgoals" in error for error in errors)


def test_video_render_second_pilot_has_reproducible_structural_benchmark():
    data = registry()["categories"]["video-render"]
    assert data["status"] == "pilot"
    assert data["extensions"] == ["remotion-render"]
    bench = data["benchmark"]
    for key in ("path", "harness", "latest_report"):
        assert (ROOT / bench[key]).is_file(), key
    assert "tests/validation/test_video_render_bench.py" in bench["tests"]
    assert (ROOT / data["scorecard"]).is_file()
    assert data["review_cadence_days"] == 180
    assert data["verdict"] == "incumbent-pending-review"
    assert any(alt.get("id") == "raea" for alt in data["alternatives"])
    # user rejected raea 2026-12-19 after the local probe (footprint ~992MB,
    # init cost, license/visual-equivalence unresolved): the arbitration is
    # no longer pending - the write-once rejection decision is the pin now.
    raea_reject = next(
        item for item in data["human_arbitration"]["decisions"]
        if item["id"] == "raea-reference-or-optional-backend-after-local-probe")
    assert raea_reject["decision"] == "reject"
    assert raea_reject["decided_by"] == "user"
    raea_decision = next(
        item for item in data["human_arbitration"]["decisions"]
        if item["id"] == "raea-constraint-pinning-before-probe")
    assert raea_decision["decision"] == "pin_constraints_then_local_probe"
    assert raea_decision["decided_by"] == "user"


def test_validator_applies_pilot_contract_to_every_pilot_category():
    module = load_validator()
    data = copy.deepcopy(registry())
    video = data["categories"]["video-render"]
    video.pop("benchmark", None)
    video.pop("scorecard", None)
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("video-render: missing pilot field benchmark" in error
               for error in errors)
    assert any("video-render: missing pilot field scorecard" in error
               for error in errors)


def _installed_shape_root(tmp_path, data):
    for category in data["categories"].values():
        for incumbent in category.get("incumbents", []):
            (tmp_path / incumbent).mkdir(parents=True, exist_ok=True)
        for item in category.get("alternatives", []):
            path = item.get("path") if isinstance(item, dict) else None
            if path:
                target = tmp_path / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("# test fixture\n", encoding="utf-8")
    return tmp_path


def _registered_extension_names(data):
    return sorted(
        extension
        for category in data["categories"].values()
        for extension in category["extensions"])


def test_installed_mode_skips_repo_only_evidence_paths(tmp_path):
    module = load_validator()
    data = registry()
    root = _installed_shape_root(tmp_path, data)
    errors = module.validate(
        data, _registered_extension_names(data), root, strict_evidence=False)
    assert errors == []


def test_repo_mode_still_requires_reproducible_evidence_paths(tmp_path):
    module = load_validator()
    data = registry()
    root = _installed_shape_root(tmp_path, data)
    errors = module.validate(
        data, _registered_extension_names(data), root, strict_evidence=True)
    assert any("benchmark.path missing on disk" in error for error in errors)
    assert any("scorecard missing on disk" in error for error in errors)


def test_installed_mode_still_enforces_registry_structure(tmp_path):
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["video-render"].pop("human_arbitration")
    root = _installed_shape_root(tmp_path, data)
    errors = module.validate(
        data, _registered_extension_names(data), root, strict_evidence=False)
    assert any("video-render: missing pilot field human_arbitration" in error
               for error in errors)


def test_validation_mode_detection_distinguishes_repo_and_install(tmp_path):
    module = load_validator()
    assert module.validation_mode(tmp_path) == "installed"
    (tmp_path / ".git").mkdir()
    assert module.validation_mode(tmp_path) == "repo"


def test_installed_mode_still_requires_local_alternative_runtime_path(tmp_path):
    module = load_validator()
    data = registry()
    root = _installed_shape_root(tmp_path, data)
    (root / "extensions/code-graph/precise.py").unlink()
    errors = module.validate(
        data, _registered_extension_names(data), root, strict_evidence=False)
    assert any("code-graph: alternatives" in error and "precise.py" in error
               for error in errors)


def test_validation_mode_uses_repo_markers_not_tests_dir(tmp_path):
    module = load_validator()
    (tmp_path / "tests").mkdir()
    assert module.validation_mode(tmp_path) == "installed"
    (tmp_path / "audit.py").write_text("# marker\n", encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    assert module.validation_mode(tmp_path) == "repo"


def test_validator_requires_alternative_evaluation_status():
    module = load_validator()
    data = copy.deepcopy(registry())
    scorecard_path = ROOT / data["categories"]["code-graph"]["scorecard"]
    document = json.loads(scorecard_path.read_text(encoding="utf-8"))
    document["comparison"].pop("alternative_evaluation", None)
    errors = module._scorecard_document_errors(
        "code-graph", data["categories"]["code-graph"], document)
    assert any("alternative_evaluation" in error for error in errors)


def test_validator_rejects_pairwise_alternative_in_unevaluated_list():
    module = load_validator()
    data = copy.deepcopy(registry())
    scorecard_path = ROOT / data["categories"]["code-graph"]["scorecard"]
    document = json.loads(scorecard_path.read_text(encoding="utf-8"))
    document["comparison"]["unevaluated_alternatives"].append(
        document["comparison"]["alternative_id"])
    errors = module._scorecard_document_errors(
        "code-graph", data["categories"]["code-graph"], document)
    assert any("must not also be unevaluated" in error for error in errors)


def test_video_scorecard_marks_raea_measured_but_deferred():
    data = registry()["categories"]["video-render"]
    document = json.loads((ROOT / data["scorecard"]).read_text(encoding="utf-8"))
    comparison = document["comparison"]
    assert comparison["alternative_id"] == "raea"
    assert comparison["alternative_evaluation"] == "measured"
    assert comparison["unevaluated_alternatives"] == []
    evaluation = document["alternative_evaluations"]["raea"]
    assert evaluation["status"] == "measured"
    assert evaluation["evidence"].endswith("raea-probe-20261210.json")
    assert "not visual-quality equivalence" in evaluation["scope"]
    assert document["verdict"] == "defer"
    assert document["human_judgment"]["user_decision"] is None


def test_extension_discovery_ignores_empty_directory_husks(tmp_path):
    module = load_validator()
    extensions = tmp_path / "extensions"
    (extensions / "empty-husk").mkdir(parents=True)
    real = extensions / "real-extension"
    real.mkdir()
    (real / "wrapper.py").write_text("# fixture\n", encoding="utf-8")
    assert module.extension_dirs(tmp_path) == ["real-extension"]


def test_validator_rejects_unregistered_measured_alternative_evidence():
    module = load_validator()
    data = copy.deepcopy(registry())
    scorecard_path = ROOT / data["categories"]["code-graph"]["scorecard"]
    document = json.loads(scorecard_path.read_text(encoding="utf-8"))
    document["alternative_evaluations"] = {
        "not-registered": {"status": "measured", "evidence": "report.json"}
    }
    errors = module._scorecard_document_errors(
        "code-graph", data["categories"]["code-graph"], document)
    assert any("measured alternative not registered" in error for error in errors)


def test_validator_rejects_measured_alternative_still_listed_unevaluated():
    module = load_validator()
    data = copy.deepcopy(registry())
    scorecard_path = ROOT / data["categories"]["code-graph"]["scorecard"]
    document = json.loads(scorecard_path.read_text(encoding="utf-8"))
    document["comparison"]["unevaluated_alternatives"] = ["trail-code"]
    document["alternative_evaluations"] = {
        "trail-code": {
            "status": "measured",
            "evidence": ".devin/evals/codegraph/trail-report-20261209.json",
        }
    }
    errors = module._scorecard_document_errors(
        "code-graph", data["categories"]["code-graph"], document)
    assert any("measured alternative must not also be unevaluated" in error
               for error in errors)


def test_validator_requires_measured_alternative_evidence():
    module = load_validator()
    data = copy.deepcopy(registry())
    scorecard_path = ROOT / data["categories"]["code-graph"]["scorecard"]
    document = json.loads(scorecard_path.read_text(encoding="utf-8"))
    document["comparison"]["unevaluated_alternatives"] = []
    document["alternative_evaluations"] = {
        "trail-code": {"status": "measured", "evidence": ""}
    }
    errors = module._scorecard_document_errors(
        "code-graph", data["categories"]["code-graph"], document)
    assert any("alternative_evaluations.trail-code.evidence" in error
               for error in errors)


def test_validator_detects_missing_measured_alternative_evidence_path():
    module = load_validator()
    data = copy.deepcopy(registry())
    scorecard_path = ROOT / data["categories"]["code-graph"]["scorecard"]
    document = json.loads(scorecard_path.read_text(encoding="utf-8"))
    document["alternative_evaluations"]["trail-code"]["evidence"] = (
        ".devin/evals/codegraph/not-a-real-trail-report.json")
    errors = module._scorecard_document_errors(
        "code-graph", data["categories"]["code-graph"], document, root=ROOT)
    assert any("alternative_evaluations.trail-code.evidence missing on disk" in error
               for error in errors)


def test_installed_mode_ignores_legacy_repo_only_scorecard_copy(tmp_path):
    module = load_validator()
    data = registry()
    root = _installed_shape_root(tmp_path, data)
    scorecard = root / data["categories"]["code-graph"]["scorecard"]
    scorecard.parent.mkdir(parents=True, exist_ok=True)
    scorecard.write_text('{"schema_version": 0, "stale": true}\n', encoding="utf-8")
    errors = module.validate(
        data, _registered_extension_names(data), root, strict_evidence=False)
    assert errors == []


def test_validator_detects_missing_supplemental_alternative_evidence_path():
    module = load_validator()
    data = copy.deepcopy(registry())
    scorecard_path = ROOT / data["categories"]["code-graph"]["scorecard"]
    document = json.loads(scorecard_path.read_text(encoding="utf-8"))
    document["alternative_evaluations"]["trail-code"]["supplemental_evidence"] = [
        ".devin/evals/codegraph/not-a-real-lsp-report.json"]
    errors = module._scorecard_document_errors(
        "code-graph", data["categories"]["code-graph"], document, root=ROOT)
    assert any("supplemental_evidence missing on disk" in error for error in errors)


def test_validator_checks_alternatives_in_provisional_categories():
    module = load_validator()
    data = copy.deepcopy(registry())
    data["categories"]["media-3d"]["alternatives"] = [{"id": "bad-provisional"}]
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("media-3d: alternatives[0] must declare source or path" in error
               for error in errors)
    assert any("media-3d: alternatives[0].notes must be non-empty text" in error
               for error in errors)


def test_measured_external_alternatives_link_existing_evidence():
    cats = registry()["categories"]
    expected = {
        ("code-graph", "trail-code"): ".devin/evals/codegraph/trail-report-20261209.json",
        ("media-3d", "sculta"): ".devin/evals/media3d/sculta-probe-20261209.json",
        ("vision-perception", "mirage"): ".devin/evals/vision-perception/mirage-probe-20261209.json",
    }
    for (cid, aid), first_evidence in expected.items():
        alt = next(item for item in cats[cid]["alternatives"] if item["id"] == aid)
        evidence = alt.get("evidence")
        assert isinstance(evidence, list) and evidence, (cid, aid)
        assert first_evidence in evidence
        for path in evidence:
            assert (ROOT / path).is_file(), path


def test_mirage_notes_do_not_overgeneralize_cpu_probe():
    alt = registry()["categories"]["vision-perception"]["alternatives"][0]
    notes = alt["notes"]
    assert "Windows CPU host" not in notes
    assert "CPU execution path" in notes
    assert "GPU acceleration support was not established" in notes


def test_validator_detects_missing_alternative_evidence_file():
    module = load_validator()
    data = copy.deepcopy(registry())
    alt = data["categories"]["vision-perception"]["alternatives"][0]
    alt["evidence"] = [".devin/evals/vision-perception/missing.json"]
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("alternatives" in error and "evidence missing on disk" in error
               for error in errors)


def test_validator_detects_malformed_alternative_evidence_list():
    module = load_validator()
    data = copy.deepcopy(registry())
    alt = data["categories"]["vision-perception"]["alternatives"][0]
    alt["evidence"] = ".devin/evals/vision-perception/mirage-probe-20261209.json"
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("alternatives" in error and "evidence must be a list" in error
               for error in errors)


def test_pending_details_cover_every_human_arbitration_item():
    data = registry()
    for cid, category in data["categories"].items():
        arbitration = category.get("human_arbitration") or {}
        pending = arbitration.get("pending") or []
        details = arbitration.get("pending_details") or []
        assert len(details) == len(pending), cid
        assert sorted(item["pending_index"] for item in details) == list(range(len(pending))), cid
        for item in details:
            assert item["id"]
            assert item["decision_options"]
            assert item["blocks"]
            assert item["evidence"]


def _inject_synthetic_pending(data, count=1):
    """Synthetic arbitration fixtures so validator tests stay independent of
    live arbitration state. The real registry's pendings were arbitrated by
    the user on 2026-12-09; depending on them made these tests order-dependent
    on human decisions."""
    arbitration = data["categories"]["code-graph"]["human_arbitration"]
    evidence = ".devin/evals/codegraph/trail-report-20261209.json"
    for index in range(count):
        arbitration["pending"].append(f"synthetic pending probe {index}")
        arbitration["pending_details"].append({
            "id": f"synthetic-probe-{index}",
            "pending_index": len(arbitration["pending"]) - 1,
            "decision_options": ["reject", "keep_non_adopted_reference"],
            "blocks": ["adoption"],
            "evidence": [evidence],
        })
    return arbitration


def test_validator_detects_missing_pending_details():
    module = load_validator()
    data = copy.deepcopy(registry())
    arbitration = _inject_synthetic_pending(data)
    arbitration.pop("pending_details", None)
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("pending_details" in error for error in errors)


def test_validator_detects_uncovered_pending_index():
    module = load_validator()
    data = copy.deepcopy(registry())
    arbitration = _inject_synthetic_pending(data, count=2)
    arbitration["pending_details"] = arbitration["pending_details"][:1]
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("pending_details must cover each pending index exactly once" in error for error in errors)


def test_validator_detects_missing_pending_detail_evidence():
    module = load_validator()
    data = copy.deepcopy(registry())
    arbitration = _inject_synthetic_pending(data)
    detail = arbitration["pending_details"][0]
    detail["evidence"] = [".devin/evals/codegraph/missing.json"]
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("pending_details[0].evidence missing on disk" in error for error in errors)


def test_validator_detects_invalid_arbitration_decision_choice():
    module = load_validator()
    data = copy.deepcopy(registry())
    decision = {
        "id": "trail-code-reference-or-reject",
        "pending_index_at_decision": 0,
        "pending_text": "Trail-Code arbitration text",
        "decision": "adopt_now",
        "decision_options": ["reject", "keep_non_adopted_reference"],
        "blocks": ["adoption"],
        "supporting_evidence": [".devin/evals/codegraph/trail-report-20261209.json"],
        "decided_by": "user",
        "decided_at": "2026-12-09",
        "decision_evidence": "user decision in conversation",
        "user_notes": "human decision notes",
    }
    arbitration = data["categories"]["code-graph"]["human_arbitration"]
    arbitration["decisions"].append(decision)
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("decision must be one of decision_options" in error for error in errors)


def test_validator_detects_arbitration_decision_overlapping_pending_id():
    module = load_validator()
    data = copy.deepcopy(registry())
    arbitration = _inject_synthetic_pending(data)
    detail = arbitration["pending_details"][0]
    decision = {
        "id": detail["id"],
        "pending_index_at_decision": detail["pending_index"],
        "pending_text": "Trail-Code arbitration text",
        "decision": detail["decision_options"][0],
        "decision_options": detail["decision_options"],
        "blocks": detail["blocks"],
        "supporting_evidence": detail["evidence"],
        "decided_by": "user",
        "decided_at": "2026-12-09",
        "decision_evidence": "user decision in conversation",
        "user_notes": "human decision notes",
    }
    data["categories"]["code-graph"]["human_arbitration"]["decisions"].append(decision)
    errors = module.validate(data, extension_dirs(), ROOT)
    assert any("duplicates pending detail id" in error for error in errors)
