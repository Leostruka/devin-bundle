import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_sculta_probe_evidence_is_repo_only_and_conservative():
    path = ROOT / ".devin/evals/media3d/sculta-probe-20261209.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["tool"]["version"] == "0.4.6"
    assert data["tool"]["license"] == "GPL-3.0-or-later"
    assert data["tool"]["dependencies"] == 0
    assert data["tool"]["install_scripts"] is False
    assert len(data["probes"]) == 3
    bracket = next(row for row in data["probes"] if row["id"] == "bracket")
    assert bracket["watertight"] is True
    assert bracket["outputs"]["bracket.glb"]["nodes"] == ["bracket"]
    default = next(row for row in data["probes"] if row["id"] == "assembly-default")
    assert "only the last part" in default["stderr_warning"]
    assert default["outputs"]["assembly-default.glb"]["nodes"] == ["pin"]
    scene = next(row for row in data["probes"] if row["id"] == "assembly-scene")
    assert scene["outputs"]["assembly-scene.glb"]["nodes"] == ["base", "pin"]
    assert data["human_judgment"]["required"] is True
    assert data["human_judgment"]["user_decision"] is None
    assert "not a comparative quality benchmark" in data["facts"][-1]
    assert "D:/" not in path.read_text(encoding="utf-8")
    assert "ai_workspace" not in path.read_text(encoding="utf-8")


def test_media3d_registry_records_sculta_as_non_adopted_probe():
    data = json.loads((ROOT / "data/tool-categories.json").read_text(encoding="utf-8"))
    category = data["categories"]["media-3d"]
    sculta = next(item for item in category["alternatives"] if item["id"] == "sculta")
    assert sculta["license"] == "GPL-3.0-or-later"
    assert "Not adopted or integrated" in sculta["notes"]
    assert "watertight" in sculta["notes"]
    decisions = category["human_arbitration"]["decisions"]
    sculta_decision = next(
        item for item in decisions if item["id"] == "sculta-reference-or-blender-benchmark")
    assert sculta_decision["decision"] == "approve_blender_comparison_benchmark"
    assert sculta_decision["decided_by"] == "user"
    assert "benchmark against blender-operator" in sculta_decision["pending_text"]
