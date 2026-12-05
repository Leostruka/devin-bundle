"""Held-out acceptance probes for conservative rendered-browser lint rules."""
from pathlib import Path
import sys

EXT = Path(__file__).resolve().parents[2] / "extensions" / "design-intelligence"
if str(EXT) not in sys.path:
    sys.path.insert(0, str(EXT))


def test_text_overflow_accepts_clipped_spill_and_rejects_scroller():
    import rendered_checks
    clipped = {
        "index": 4, "parent_index": 2, "ancestor_indices": [2, 0], "depth": 2,
        "selector": "span.metric", "text": "unusually long metric value",
        "scroll_width": 310, "client_width": 180,
        "rect": {"left": 20, "right": 200, "width": 180},
        "self_clip_x": True, "ancestor_clip_x": False,
        "self_scroll_x": False, "ancestor_scroll_x": False,
        "text_overflow": "clip",
    }
    snapshot = {"viewport": {"width": 900}, "overflow_candidates": [clipped]}
    findings = rendered_checks.check_text_overflow(snapshot, "eval.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "text-overflow"

    clipped["self_clip_x"] = False
    clipped["self_scroll_x"] = True
    assert rendered_checks.check_text_overflow(snapshot, "eval.html") == []


def test_body_edge_mobile_right_gap_and_overlay_exclusion():
    import rendered_checks
    body = {
        "index": 5, "parent_index": 1, "ancestor_indices": [1, 0], "depth": 2,
        "selector": "p.mobile-copy",
        "text": "A held-out mobile paragraph with enough body copy to be evaluated.",
        "rect": {"left": 20, "right": 392, "width": 372},
        "font_size": 16, "excluded": False, "positioned": False,
    }
    snapshot = {"viewport": {"width": 400}, "text_blocks": [body]}
    findings = rendered_checks.check_body_text_viewport_edge(snapshot, "eval.html")
    assert len(findings) == 1
    assert "right" in findings[0]["evidence"]

    body["positioned"] = True
    assert rendered_checks.check_body_text_viewport_edge(snapshot, "eval.html") == []
