"""Pinned code-graph category scorecard instance."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / ".devin" / "evals" / "codegraph" / "scorecard-20261209.json"


def test_codegraph_scorecard_defers_until_human_review():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    assert data["category"] == "code-graph"
    assert data["verdict"] == "defer"
    assert data["hard_constraints_first"] is True
    assert data["human_judgment"]["required"] is True
    assert data["human_judgment"]["user_decision"] is None
    assert len(data["dimensions"]) == 9
    latency = next(item for item in data["dimensions"] if item["id"] == "latency")
    assert isinstance(latency["incumbent"], (int, float))
    assert "query latency" in latency["evidence"]
    assert "unmeasured" not in latency["evidence"]
    assert "telemetry disabled" in data["human_judgment"]["notes"]
