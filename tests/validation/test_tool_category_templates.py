"""ISSUE-07 tool-category template contracts."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / ".devin" / "templates"


def load(name):
    return json.loads((TEMPLATES / name).read_text(encoding="utf-8"))


def test_gold_artifact_template_contract():
    data = load("tool-category-gold-artifact.json")
    assert data["schema_version"] == 1
    assert data["template_type"] == "gold_artifact"
    for key in (
        "source", "why_exemplary", "target_outcome", "techniques", "subgoals",
        "agent_rank", "agent_notes", "user_rank", "user_notes", "approved",
        "approval", "negative_constraints",
    ):
        assert key in data
    assert data["approved"] is False
    assert data["user_rank"] is None
    assert data["approval"] == {
        "status": "pending_user",
        "approved_by": None,
        "approved_at": None,
        "evidence": "",
    }


def test_scorecard_template_contract():
    data = load("tool-category-scorecard.json")
    assert data["schema_version"] == 1
    assert data["template_type"] == "category_scorecard"
    assert data["hard_constraints_first"] is True
    assert set(data["comparison"]) == {
        "incumbent_id", "alternative_id", "alternative_evaluation", "unevaluated_alternatives"}
    assert data["comparison"]["alternative_evaluation"] == "pending_local_evaluation"
    assert data["alternative_evaluations"] == {}
    assert data["verdict"] == "defer"
    assert data["human_judgment"]["required"] is True
    assert data["human_judgment"]["user_decision"] is None
    ids = [item["id"] for item in data["dimensions"]]
    assert ids == [
        "target_outcome", "technical_quality", "compute_cost", "financial_cost",
        "latency", "local_operability", "security_privacy", "bundle_integration",
        "upstream_maintenance",
    ]
    for item in data["dimensions"]:
        assert set(item) == {"id", "incumbent", "alternative", "gold_target", "evidence"}
