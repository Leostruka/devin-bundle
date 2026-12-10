import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_mirage_probe_evidence_is_repo_only_and_conservative():
    path = ROOT / ".devin/evals/vision-perception/mirage-probe-20261209.json"
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    assert data["tool"]["package_version"] == "4.3.1"
    assert data["tool"]["package_license"] == "Apache-2.0"
    assert data["tool"]["model_sha256"].startswith("4249a0f7515272ff")
    assert data["latency"]["warm_complex_screen_median_ms"] == 2574.92
    assert min(data["latency"]["warm_complex_screen_ms"]) > 2500
    socks = next(row for row in data["task_results"] if row["id"] == "socks-caption")
    assert any("misclassified as trophies" in item for item in socks["negative_findings"])
    blank = next(row for row in data["task_results"] if row["id"] == "blank-mutant")
    assert any("hallucinated" in item for item in blank["negative_findings"])
    assert data["human_judgment"]["required"] is True
    assert data["human_judgment"]["user_decision"] is None
    assert "Do not integrate Mirage" in data["human_judgment"]["notes"]
    assert "D:/" not in text
    assert "ai_workspace" not in text


def test_vision_perception_registry_records_mirage_as_non_adopted_probe():
    data = json.loads((ROOT / "data/tool-categories.json").read_text(encoding="utf-8"))
    category = data["categories"]["vision-perception"]
    assert category["status"] == "provisional"
    assert category["extensions"] == []
    mirage = next(item for item in category["alternatives"] if item["id"] == "mirage")
    assert mirage["license"] == "Apache-2.0"
    assert "Not adopted or integrated" in mirage["notes"]
    assert "2.57s" in mirage["notes"]
    decisions = category["human_arbitration"]["decisions"]
    mirage_decision = next(
        item for item in decisions if item["id"] == "mirage-reference-or-gold-benchmark")
    assert mirage_decision["decision"] == "approve_user_gold_benchmark"
    assert mirage_decision["decided_by"] == "user"
    assert "computer-use integration" in mirage_decision["pending_text"]
