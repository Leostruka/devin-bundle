"""Pure contracts for the rendered text-occlusion rule."""
import os
import sys

EXT = os.path.join(os.path.dirname(__file__), "..", "extensions",
                   "design-intelligence")
sys.path.insert(0, EXT)


def _probe(**overrides):
    item = {
        "victim_index": 10,
        "victim_selector": "h1.hero",
        "victim_text": "Readable hero copy",
        "occluder_index": 20,
        "occluder_selector": "div.card",
        "occluder_kind": "box",
        "sample_total": 20,
        "occluded_count": 7,
        "victim_layered": True,
        "occluder_layered": True,
        "same_svg": False,
    }
    item.update(overrides)
    return item


def check(snapshot):
    import rendered_checks
    return rendered_checks.check_text_occlusion(snapshot, "index.html")


def test_text_occlusion_flags_opaque_box_at_threshold():
    findings = check({"occlusion_probes": [_probe()]})
    assert len(findings) == 1
    assert findings[0]["rule"] == "text-occlusion"
    assert "35% covered" in findings[0]["evidence"]
    assert "div.card" in findings[0]["evidence"]


def test_text_occlusion_box_below_threshold_is_crowding_not_burial():
    assert check({"occlusion_probes": [_probe(occluded_count=5)]}) == []


def test_text_occlusion_text_requires_higher_threshold():
    probe = _probe(occluder_kind="text", occluder_selector="span.overlap",
                   occluded_count=8)
    assert check({"occlusion_probes": [probe]}) == []
    probe["occluded_count"] = 9
    findings = check({"occlusion_probes": [probe]})
    assert len(findings) == 1
    assert "overlapping text" in findings[0]["evidence"]


def test_text_occlusion_suppresses_plain_flow_line_box_bleed():
    probe = _probe(occluder_kind="text", occluded_count=12,
                   victim_layered=False, occluder_layered=False)
    assert check({"occlusion_probes": [probe]}) == []


def test_text_occlusion_suppresses_same_svg_decorative_unit():
    probe = _probe(occluder_kind="text", occluded_count=12, same_svg=True)
    assert check({"occlusion_probes": [probe]}) == []


def test_text_occlusion_ignores_malformed_or_zero_sample_probes():
    assert check({"occlusion_probes": [None, {}, _probe(sample_total=0)]}) == []


def test_text_occlusion_deduplicates_victim_probe_records():
    findings = check({"occlusion_probes": [_probe(), _probe(occluded_count=20)]})
    assert len(findings) == 1


def test_rendered_rule_registry_includes_text_occlusion():
    import rendered_checks
    assert rendered_checks.RENDERED_CHECKS["text-occlusion"] is rendered_checks.check_text_occlusion


def _structure(kind, **overrides):
    item = {
        "kind": kind,
        "victim_index": 30,
        "victim_selector": "h1.hero",
        "victim_text": "Display headline",
        "overlap_x": 20,
        "overlap_y": 30,
        "line_height": 48,
        "victim_width": 400,
        "center_inside_card": False,
        "card_selector": "div.card",
        "rendered_height": 80,
        "padding_vertical": 30,
        "overlap_selector": "p.next",
    }
    item.update(overrides)
    return item


def test_headline_card_collision_flags_edge_overhang():
    findings = check({"occlusion_structures": [_structure("headline-card")]})
    assert len(findings) == 1
    assert findings[0]["rule"] == "text-occlusion"
    assert "overhangs div.card by 20px" in findings[0]["evidence"]


def test_headline_card_collision_rejects_center_inside_or_minor_clip():
    inside = _structure("headline-card", center_inside_card=True)
    minor = _structure("headline-card", overlap_x=7)
    shallow = _structure("headline-card", overlap_y=20)
    assert check({"occlusion_structures": [inside, minor, shallow]}) == []


def test_inline_padding_leak_flags_multi_line_opaque_fill():
    findings = check({"occlusion_structures": [_structure("inline-leak", line_height=24)]})
    assert len(findings) == 1
    assert "opaque fill leaks 80px" in findings[0]["evidence"]
    assert "p.next" in findings[0]["evidence"]


def test_inline_padding_leak_rejects_normal_padded_highlight():
    probe = _structure("inline-leak", rendered_height=50, line_height=24)
    assert check({"occlusion_structures": [probe]}) == []


def test_structural_probe_does_not_repeat_direct_probe_victim():
    snapshot = {
        "occlusion_probes": [_probe(victim_index=30)],
        "occlusion_structures": [_structure("headline-card")],
    }
    assert len(check(snapshot)) == 1


def test_capture_snapshot_payload_preserves_occlusion_structures():
    import rendered_capture
    payload = rendered_capture._snapshot_payload(
        "file:///index.html", [], {"occlusion_structures": [{"kind": "inline-leak"}]})
    assert payload["occlusion_structures"] == [{"kind": "inline-leak"}]


def test_snapshot_script_injects_structural_occlusion_capture_once():
    import rendered_snapshot_js
    script = rendered_snapshot_js.RENDERED_SNAPSHOT_JS
    assert script.count("const occlusionStructures = []") == 1
    assert script.count("occlusion_structures: occlusionStructures") == 1


def test_capture_snapshot_payload_preserves_occlusion_probes():
    import rendered_capture
    payload = rendered_capture._snapshot_payload(
        "file:///index.html", [], {"occlusion_probes": [{"victim_index": 1}]})
    assert payload["occlusion_probes"] == [{"victim_index": 1}]


def test_snapshot_script_injects_occlusion_capture_once_before_return():
    import rendered_snapshot_js
    script = rendered_snapshot_js.RENDERED_SNAPSHOT_JS
    assert script.count("const occlusionProbes = []") == 1
    assert script.count("occlusion_probes: occlusionProbes") == 1
    assert script.count("document.elementFromPoint") == 1
    assert script.index("const occlusionProbes = []") < script.index("return {\n    viewport:")


def test_impeccable_skill_documents_text_occlusion_rendered():
    from pathlib import Path
    text = Path("skills/impeccable/SKILL.md").read_text(encoding="utf-8")
    assert "text-occlusion" in text
