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
    assert "complement candidate" in sculta["notes"]
    assert "not a substitute" in sculta["notes"]
    assert ".devin/evals/media3d/sculta-vs-blender-theoretical-20261210.md" in sculta["evidence"]
    pending = category["human_arbitration"]["pending_details"]
    assert any(
        item["id"] == "sculta-reference-or-complement-spike-after-theoretical-benchmark"
        for item in pending)
    decisions = category["human_arbitration"]["decisions"]
    sculta_decision = next(
        item for item in decisions if item["id"] == "sculta-reference-or-blender-benchmark")
    assert sculta_decision["decision"] == "approve_blender_comparison_benchmark"
    assert sculta_decision["decided_by"] == "user"
    assert "benchmark against blender-operator" in sculta_decision["pending_text"]


def test_sculta_blender_theoretical_benchmark_is_explicit_and_conservative():
    path = ROOT / ".devin/evals/media3d/sculta-vs-blender-theoretical-20261210.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Sculta vs blender-operator theoretical benchmark\n")
    assert "validated_by: tests/validation/test_media3d_sculta_probe.py" in text.splitlines()[:4]
    for token in (
        "Blender executable absent on this host",
        "not a substitute",
        "complement candidate",
        "GPL-3.0-or-later",
        "vendor-reported",
        "1537 bytes",
        "full bpy access",
        "No adoption",
    ):
        assert token in text
    assert "D:/" not in text
    assert "ai_workspace" not in text


def test_sculta_local_supplement_repeats_are_counted():
    path = ROOT / ".devin/evals/media3d/sculta-local-supplement-20261210.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["tool"]["version"] == "0.4.6"
    assert data["host_context"]["blender_executable_found"] is False
    probes = data["probes"]
    for name in ("version", "spec", "eval_bracket_strict", "lint_bracket"):
        assert probes[name]["runs"] == 5
        assert probes[name]["errors"] == 0
        assert probes[name]["median_ms"] > 0
    assert probes["eval_bracket_strict"]["median_ms"] < 250
    assert "WT=ok NM=0 B=0" in probes["eval_bracket_strict_sample"]["stdout_head"]
    assert probes["lint_bracket_sample"]["stdout_head"].startswith("OK lint: 0 findings")
    assert probes["spec_output"]["bytes"] == 1537
    assert "D:/" not in path.read_text(encoding="utf-8")
    assert "ai_workspace" not in path.read_text(encoding="utf-8")
