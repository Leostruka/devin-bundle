"""Pinned code-graph category scorecard instance."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / ".devin" / "evals" / "codegraph" / "scorecard-20261210.json"


def test_codegraph_scorecard_defers_until_human_review():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    assert data["category"] == "code-graph"
    assert data["verdict"] == "defer"
    assert data["hard_constraints_first"] is True
    assert data["human_judgment"]["required"] is True
    assert data["human_judgment"]["user_decision"] is None
    assert len(data["dimensions"]) == 9
    comparison = data["comparison"]
    assert comparison["incumbent_id"] == "regex-fts-baseline"
    assert comparison["alternative_id"] == "tree-sitter-precise-backend"
    assert comparison["alternative_evaluation"] == "measured"
    assert comparison["unevaluated_alternatives"] == []
    evaluations = data["alternative_evaluations"]
    assert evaluations["tree-sitter-precise-backend"]["status"] == "measured"
    assert evaluations["tree-sitter-precise-backend"]["evidence"].endswith("report-20261210.json")
    assert evaluations["trail-code"]["status"] == "measured"
    assert evaluations["trail-code"]["evidence"].endswith("trail-report-20261210.json")
    assert evaluations["trail-code"]["supplemental_evidence"] == [
        ".devin/evals/codegraph/trail-lsp-report-20261210.json",
        ".devin/evals/codegraph/latency-repeats-20261210.json"]
    latency = next(item for item in data["dimensions"] if item["id"] == "latency")
    assert isinstance(latency["incumbent"], (int, float))
    assert isinstance(latency["alternative"], (int, float))
    assert latency["alternative"] > latency["incumbent"]
    outcome = next(item for item in data["dimensions"] if item["id"] == "target_outcome")
    assert outcome["alternative"]["macro_recall"] > outcome["incumbent"]["macro_recall"]
    assert "query latency" in latency["evidence"]
    assert "unmeasured" not in latency["evidence"]
    assert "telemetry disabled" in data["human_judgment"]["notes"]
    assert "not a substitute" in data["human_judgment"]["notes"]
    assert "LSP" in data["human_judgment"]["notes"]
