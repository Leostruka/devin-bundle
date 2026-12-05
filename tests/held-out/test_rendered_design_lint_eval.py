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


def test_clipped_overflow_accepts_semantic_tooltip_and_rejects_decoration():
    import rendered_checks
    child = {
        "index": 8, "selector": "div.help-popover", "text": "Held-out help copy",
        "position": "absolute", "interactive": False, "role": "tooltip",
        "rect": {"left": 80, "right": 260, "top": 12, "bottom": 44},
        "clip_rect": {"left": 20, "right": 200, "top": 0, "bottom": 100},
        "clip_selector": "div.panel", "clip_index": 3, "hidden": False,
    }
    snapshot = {"positioned_children": [child]}
    findings = rendered_checks.check_clipped_overflow_container(snapshot, "eval.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "clipped-overflow-container"

    child["text"] = ""
    child["role"] = ""
    assert rendered_checks.check_clipped_overflow_container(snapshot, "eval.html") == []


def test_text_overflow_suppression_requires_matching_absolute_geometry():
    import rendered_checks
    card = {
        "index": 3, "parent_index": 0, "depth": 1, "selector": "div.panel",
        "text": "held out", "scroll_width": 250, "client_width": 180,
        "rect": {"left": 20, "right": 200, "width": 180},
        "self_clip_x": True, "ancestor_clip_x": False,
        "self_scroll_x": False, "ancestor_scroll_x": False,
        "text_overflow": "clip",
    }
    child = {
        "index": 8, "selector": "div.help-popover", "text": "Held-out help copy",
        "position": "absolute", "interactive": False, "role": "tooltip",
        "rect": {"left": 80, "right": 270, "top": 12, "bottom": 44},
        "clip_rect": {"left": 20, "right": 200, "top": 0, "bottom": 100},
        "clip_selector": "div.panel", "clip_index": 3, "hidden": False,
    }
    snapshot = {"viewport": {"width": 800},
                "overflow_candidates": [card], "positioned_children": [child]}
    assert rendered_checks.check_text_overflow(snapshot, "eval.html") == []

    child["rect"]["right"] = 220
    assert rendered_checks.check_text_overflow(snapshot, "eval.html")


def test_buried_raster_opacity_boundary_and_exact_zero():
    import rendered_checks
    raster = {
        "index": 12, "selector": "img.texture", "kind": "img", "source": "texture.jpg",
        "rect": {"left": 0, "right": 120, "top": 0, "bottom": 80,
                 "width": 120, "height": 80},
        "effective_opacity": 0.05, "opacity_animated": False,
        "background_layers": [],
    }
    snapshot = {"raster_candidates": [raster]}
    findings = rendered_checks.check_buried_raster(snapshot, "eval.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "buried-raster"

    raster["effective_opacity"] = 0.051
    assert rendered_checks.check_buried_raster(snapshot, "eval.html") == []
    raster["effective_opacity"] = 0.0
    assert rendered_checks.check_buried_raster(snapshot, "eval.html") == []


def test_buried_raster_layer_order_requires_image_below_opaque_wash():
    import rendered_checks
    raster = {
        "index": 13, "selector": "div.hero-media", "kind": "background",
        "source": "texture.jpg",
        "rect": {"left": 0, "right": 320, "top": 0, "bottom": 180,
                 "width": 320, "height": 180},
        "effective_opacity": 1.0, "opacity_animated": False,
        "background_layers": [
            {"type": "image", "source": "foreground.png"},
            {"type": "gradient", "alpha_min": 0.94},
            {"type": "image", "source": "texture.jpg"},
        ],
    }
    snapshot = {"raster_candidates": [raster]}
    findings = rendered_checks.check_buried_raster(snapshot, "eval.html")
    assert len(findings) == 1
    assert "alpha 0.94" in findings[0]["evidence"]

    raster["background_layers"] = [
        {"type": "image", "source": "texture.jpg"},
        {"type": "gradient", "alpha_min": 1.0},
    ]
    assert rendered_checks.check_buried_raster(snapshot, "eval.html") == []


def test_unbalanced_heading_is_advisory_and_never_a_primary_failure():
    import rendered_checks
    heading = {
        "index": 20, "selector": "h1.head", "tag": "h1",
        "text": "Design that holds up under real content",
        "line_rects": [
            {"left": 40, "right": 560, "top": 20, "bottom": 50, "width": 520, "height": 30},
            {"left": 40, "right": 160, "top": 50, "bottom": 80, "width": 120, "height": 30},
        ],
        "white_space": "normal", "text_wrap": "wrap", "text_wrap_style": "auto",
        "has_break": False, "has_non_phrasing": False, "has_atomic_inline": False,
        "mixed_face": False, "hidden": False, "clipped": False,
    }
    findings = rendered_checks.check_unbalanced_heading(
        {"line_blocks": [heading]}, "eval.html")
    assert len(findings) == 1
    assert findings[0]["severity"] == "advisory"
    assert findings[0]["advisory"] is True

    import design_lint
    primary, advisory = design_lint.partition_advisory(findings)
    assert primary == [] and len(advisory) == 1


def test_unbalanced_heading_respects_balance_and_authored_stacked_structure():
    import rendered_checks
    base = {
        "index": 21, "selector": "h2.head", "tag": "h2",
        "text": "Release notes people actually read",
        "line_rects": [
            {"left": 40, "right": 500, "top": 20, "bottom": 50, "width": 460, "height": 30},
            {"left": 40, "right": 140, "top": 50, "bottom": 80, "width": 100, "height": 30},
        ],
        "white_space": "normal", "text_wrap": "wrap", "text_wrap_style": "balance",
        "has_break": False, "has_non_phrasing": False, "has_atomic_inline": False,
        "mixed_face": False, "hidden": False, "clipped": False,
    }
    assert rendered_checks.check_unbalanced_heading({"line_blocks": [base]}, "eval.html") == []
    base["text_wrap_style"] = "auto"
    base["has_non_phrasing"] = True
    assert rendered_checks.check_unbalanced_heading({"line_blocks": [base]}, "eval.html") == []


def _straggler_block(**overrides):
    item = {
        "index": 30, "selector": "p.copy", "tag": "p",
        "text": "Line breaks decide how a block of text sits on the page and one word alone leaves a hole under the text.",
        "line_rects": [
            {"left": 40, "right": 440, "top": 20, "bottom": 44, "width": 400, "height": 24},
            {"left": 40, "right": 440, "top": 44, "bottom": 68, "width": 400, "height": 24},
            {"left": 40, "right": 110, "top": 68, "bottom": 92, "width": 70, "height": 24},
        ],
        "last_word_rects": [
            {"left": 360, "right": 420, "top": 44, "bottom": 68, "width": 60, "height": 24},
            {"left": 40, "right": 110, "top": 68, "bottom": 92, "width": 70, "height": 24},
        ],
        "white_space": "normal", "text_wrap": "wrap", "text_wrap_style": "auto",
        "has_break": False, "has_non_phrasing": False, "has_atomic_inline": False,
        "mixed_face": False, "hidden": False, "clipped": False,
    }
    item.update(overrides)
    return item


def test_straggler_is_advisory_and_never_a_primary_failure():
    import rendered_checks
    findings = rendered_checks.check_straggler(
        {"line_blocks": [_straggler_block()]}, "eval.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "straggler"
    assert findings[0]["severity"] == "advisory"
    assert findings[0]["advisory"] is True

    import design_lint
    primary, advisory = design_lint.partition_advisory(findings)
    assert primary == [] and len(advisory) == 1


def test_straggler_rejects_pretty_cjk_atomic_and_shared_tail_row():
    import rendered_checks
    pretty = _straggler_block(index=30, text_wrap_style="pretty")
    cjk = _straggler_block(index=31, text="alpha beta \u6f22\u5b57")
    atomic = _straggler_block(index=32, has_atomic_inline=True)
    shared = _straggler_block(index=33)
    shared["last_word_rects"][0].update({"top": 68, "bottom": 92})
    snapshot = {"line_blocks": [pretty, cjk, atomic, shared]}
    assert rendered_checks.check_straggler(snapshot, "eval.html") == []


def _fvp_column(selector, left, right, top, height, content_height, **overrides):
    item = {
        "selector": selector, "tag": "div", "role": "", "position": "static", "display": "block",
        "rect": {"left": left, "right": right, "top": top, "bottom": top + height,
                 "width": right - left, "height": height},
        "content_height": content_height, "link_list_rail": False, "wrapped_rail": False,
    }
    item.update(overrides)
    return item


def _fvp_snapshot(columns):
    return {
        "viewport": {"width": 1280, "height": 800, "scroll_y": 0},
        "layout_columns": [{
            "selector": "section.opening", "display": "grid",
            "rect": {"left": 0, "right": 1280, "top": 0, "bottom": 1700,
                     "width": 1280, "height": 1700},
            "columns": columns,
        }],
    }


def test_first_viewport_column_overflow_is_primary_when_unbalanced():
    import rendered_checks
    short = _fvp_column("div.short", 40, 700, 40, 180, 180)
    tall = _fvp_column("aside.tall", 740, 1240, 40, 1600, 1665)
    findings = rendered_checks.check_first_viewport_column_overflow(
        _fvp_snapshot([short, tall]), "eval.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "first-viewport-column-overflow"
    assert "severity" not in findings[0]

    import design_lint
    primary, advisory = design_lint.partition_advisory(findings)
    assert len(primary) == 1 and advisory == []


def test_first_viewport_column_overflow_rejects_rails_and_stacked_tracks():
    import rendered_checks
    tall = _fvp_column("div.article", 40, 700, 40, 1600, 1665)
    rail = _fvp_column("div.menu", 740, 1240, 40, 180, 180, link_list_rail=True)
    assert rendered_checks.check_first_viewport_column_overflow(
        _fvp_snapshot([tall, rail]), "eval.html") == []

    intro = _fvp_column("div.intro", 40, 700, 40, 60, 60)
    long_list = _fvp_column("div.list", 40, 1100, 132, 1600, 1665)
    assert rendered_checks.check_first_viewport_column_overflow(
        _fvp_snapshot([intro, long_list]), "eval.html") == []
