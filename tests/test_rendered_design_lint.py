"""Rendered design_lint browser-snapshot contracts."""
import os
import sys

EXT = os.path.join(os.path.dirname(__file__), "..", "extensions",
                   "design-intelligence")
sys.path.insert(0, EXT)


def test_rendered_script_error_reports_uncaught_exception():
    import rendered_checks
    snapshot = {"errors": [{
        "kind": "exception", "message": "ReferenceError: x is not defined",
        "url": "http://127.0.0.1/app.js", "line": 4, "column": 2}],
        "clip_paths": []}
    findings = rendered_checks.check_script_error(snapshot, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "script-error"
    assert "ReferenceError" in findings[0]["evidence"]


def test_rendered_script_error_ignores_empty_snapshot():
    import rendered_checks
    assert rendered_checks.check_script_error(
        {"errors": [], "clip_paths": []}, "index.html") == []


def test_organic_clip_path_flags_many_arbitrary_polygon_vertices():
    import rendered_checks
    polygon = "polygon(3% 8%, 19% 2%, 34% 13%, 48% 4%, 63% 17%, 77% 6%, 91% 20%, 84% 43%, 95% 66%, 72% 91%, 41% 82%, 18% 96%)"
    findings = rendered_checks.check_organic_clip_path({
        "clip_paths": [{"selector": ".blob", "clip_path": polygon}]}, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "organic-clip-path"
    assert "12 vertices" in findings[0]["evidence"]


def test_organic_clip_path_ignores_common_geometry():
    import rendered_checks
    hexagon = "polygon(25% 0%, 75% 0%, 100% 50%, 75% 100%, 25% 100%, 0% 50%)"
    cut_corners = "polygon(20% 0%, 80% 0%, 100% 20%, 100% 80%, 80% 100%, 20% 100%, 0% 80%, 0% 20%)"
    snapshot = {"clip_paths": [
        {"selector": ".hex", "clip_path": hexagon},
        {"selector": ".cut", "clip_path": cut_corners}]}
    assert rendered_checks.check_organic_clip_path(snapshot, "index.html") == []


def test_organic_clip_path_flags_curved_path_but_not_straight_path():
    import rendered_checks
    curved = {"clip_paths": [{"selector": ".tear", "clip_path": "path('M0 0 C 20 10 30 40 50 50 L 0 50 Z')"}]}
    straight = {"clip_paths": [{"selector": ".angle", "clip_path": "path('M0 0 L100 0 L100 100 Z')"}]}
    assert rendered_checks.check_organic_clip_path(curved, "index.html")
    assert rendered_checks.check_organic_clip_path(straight, "index.html") == []


def test_design_lint_rendered_pipeline_uses_snapshot_and_ignores(monkeypatch, tmp_path):
    import design_lint
    import rendered_capture
    target = tmp_path / "index.html"
    target.write_text("<html><body>x</body></html>", encoding="utf-8")
    monkeypatch.setattr(rendered_capture, "capture", lambda url, timeout=10.0: {
        "url": url,
        "errors": [{"kind": "exception", "message": "boom", "url": url, "line": 1, "column": 1}],
        "clip_paths": [],
    })
    findings, meta = design_lint.run_rendered(str(target))
    assert [f["rule"] for f in findings] == ["script-error"]
    assert meta["rendered"] is True
    ignore = tmp_path / ".designlintignore"
    ignore.write_text('{"files": [], "rules": ["script-error"]}', encoding="utf-8")
    findings, _meta = design_lint.run_rendered(str(target), str(ignore))
    assert findings == []


def test_design_lint_rendered_advisory_only_exits_zero(monkeypatch, tmp_path, capsys):
    import design_lint
    import rendered_capture
    target = tmp_path / "index.html"
    target.write_text("<html><body><h1>x</h1></body></html>", encoding="utf-8")
    heading = {
        "index": 20, "selector": "h1", "tag": "h1",
        "text": "Design that holds up under real content",
        "line_rects": [
            {"left": 40, "right": 560, "top": 20, "bottom": 50, "width": 520, "height": 30},
            {"left": 40, "right": 160, "top": 50, "bottom": 80, "width": 120, "height": 30},
        ],
        "white_space": "normal", "text_wrap": "wrap", "text_wrap_style": "auto",
        "has_break": False, "has_non_phrasing": False, "has_atomic_inline": False,
        "mixed_face": False, "hidden": False, "clipped": False,
    }
    monkeypatch.setattr(rendered_capture, "capture", lambda url, timeout=10.0: {
        "url": url, "errors": [], "clip_paths": [], "line_blocks": [heading],
    })
    rc = design_lint.main(["design_lint.py", str(target), "--rendered", "--json"])
    assert rc == 0
    import json
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 0
    assert payload["advisory_count"] == 1
    assert payload["findings"] == []
    assert payload["advisory"][0]["rule"] == "unbalanced-heading"

    rc = design_lint.main(["design_lint.py", str(target), "--rendered", "--json", "--no-advisory"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert "advisory" not in payload


def test_rendered_capture_rejects_remote_url():
    import rendered_capture
    try:
        rendered_capture.validate_local_target("https://example.com")
    except ValueError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("remote URL accepted")


def test_rendered_capture_finds_extension_venv_websocket(monkeypatch, tmp_path):
    """A clean system Python must still see websocket-client installed in
    the extension's isolated .venv; installer-created dependencies otherwise
    remain unreachable to `python design_lint.py --rendered`."""
    import rendered_capture
    site = tmp_path / ".venv" / "Lib" / "site-packages"
    site.mkdir(parents=True)
    (site / "websocket.py").write_text("MARKER = 'venv-websocket'\n", encoding="utf-8")
    monkeypatch.setitem(__import__("sys").modules, "websocket", None)
    module = rendered_capture._import_websocket(tmp_path)
    assert module.MARKER == "venv-websocket"


def test_rendered_capture_venv_candidates_cover_posix_layout(tmp_path):
    import rendered_capture
    site = tmp_path / ".venv" / "lib" / "python3.11" / "site-packages"
    site.mkdir(parents=True)
    candidates = rendered_capture._venv_site_packages(tmp_path)
    assert site in candidates


def _overflow_item(**overrides):
    item = {
        "index": 1,
        "parent_index": 0,
        "depth": 1,
        "selector": "div.copy",
        "text": "long unwrapped copy",
        "scroll_width": 240,
        "client_width": 100,
        "rect": {"left": 0, "right": 100, "width": 100},
        "self_clip_x": True,
        "ancestor_clip_x": False,
        "self_scroll_x": False,
        "ancestor_scroll_x": False,
        "text_overflow": "clip",
    }
    item.update(overrides)
    return item


def test_text_overflow_flags_clipped_horizontal_spill():
    import rendered_checks
    snapshot = {"viewport": {"width": 500},
                "overflow_candidates": [_overflow_item()]}
    findings = rendered_checks.check_text_overflow(snapshot, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "text-overflow"
    assert "140px" in findings[0]["evidence"]
    assert "clipped" in findings[0]["evidence"]


def test_text_overflow_flags_spill_reaching_viewport_edge():
    import rendered_checks
    item = _overflow_item(self_clip_x=False,
                          rect={"left": 430, "right": 500, "width": 70})
    snapshot = {"viewport": {"width": 500}, "overflow_candidates": [item]}
    findings = rendered_checks.check_text_overflow(snapshot, "index.html")
    assert len(findings) == 1
    assert "viewport edge" in findings[0]["evidence"]


def test_text_overflow_passes_deliberate_scroll_and_ellipsis():
    import rendered_checks
    scrolling = _overflow_item(index=1, selector="pre.code",
                               self_clip_x=False, self_scroll_x=True)
    ellipsized = _overflow_item(index=2, selector="span.truncated",
                                text_overflow="ellipsis")
    snapshot = {"viewport": {"width": 500},
                "overflow_candidates": [scrolling, ellipsized]}
    assert rendered_checks.check_text_overflow(snapshot, "index.html") == []


def test_text_overflow_ignores_subpixel_noise():
    import rendered_checks
    item = _overflow_item(scroll_width=102, client_width=100)
    snapshot = {"viewport": {"width": 500}, "overflow_candidates": [item]}
    assert rendered_checks.check_text_overflow(snapshot, "index.html") == []


def test_text_overflow_reports_deepest_nested_spill_once():
    import rendered_checks
    parent = _overflow_item(index=1, parent_index=0, depth=1, selector="div.outer")
    child = _overflow_item(index=2, parent_index=1, depth=2, selector="div.inner")
    snapshot = {"viewport": {"width": 500},
                "overflow_candidates": [parent, child]}
    findings = rendered_checks.check_text_overflow(snapshot, "index.html")
    assert len(findings) == 1
    assert "div.inner" in findings[0]["evidence"]


def test_text_overflow_deliberate_child_scroll_explains_ancestor_spill():
    import rendered_checks
    parent = _overflow_item(index=1, parent_index=0, depth=1, selector="div.outer")
    child = _overflow_item(index=2, parent_index=1, depth=2, selector="pre.inner",
                           self_clip_x=False, self_scroll_x=True)
    snapshot = {"viewport": {"width": 500},
                "overflow_candidates": [parent, child]}
    assert rendered_checks.check_text_overflow(snapshot, "index.html") == []


def test_text_overflow_registered_in_rendered_checks():
    import rendered_checks
    assert "text-overflow" in rendered_checks.RENDERED_CHECKS


def test_text_overflow_skips_spill_explained_by_absolute_child_geometry():
    import rendered_checks
    card = _overflow_item(index=2, selector="div.card", scroll_width=202,
                          client_width=150,
                          rect={"left": 32, "right": 182, "width": 150})
    child = _positioned_child(index=5, clip_index=2, clip_selector="div.card",
                              rect={"left": 132, "right": 234, "top": 10, "bottom": 50},
                              clip_rect={"left": 32, "right": 182, "top": 0, "bottom": 100})
    snapshot = {"viewport": {"width": 500},
                "overflow_candidates": [card],
                "positioned_children": [child]}
    assert rendered_checks.check_text_overflow(snapshot, "index.html") == []


def test_text_overflow_keeps_unexplained_spill_when_overhang_is_smaller():
    import rendered_checks
    card = _overflow_item(index=2, selector="div.card", scroll_width=240,
                          client_width=150,
                          rect={"left": 32, "right": 182, "width": 150})
    child = _positioned_child(index=5, clip_index=2, clip_selector="div.card",
                              rect={"left": 132, "right": 200, "top": 10, "bottom": 50},
                              clip_rect={"left": 32, "right": 182, "top": 0, "bottom": 100})
    snapshot = {"viewport": {"width": 500},
                "overflow_candidates": [card],
                "positioned_children": [child]}
    assert rendered_checks.check_text_overflow(snapshot, "index.html")


def test_text_overflow_uses_full_ancestor_indices_when_middle_parent_absent():
    import rendered_checks
    outer = _overflow_item(index=1, parent_index=0, depth=1, selector="div.outer")
    child = _overflow_item(index=3, parent_index=2, depth=3, selector="pre.inner",
                           self_clip_x=False, self_scroll_x=True,
                           ancestor_indices=[2, 1, 0])
    snapshot = {"viewport": {"width": 500},
                "overflow_candidates": [outer, child]}
    assert rendered_checks.check_text_overflow(snapshot, "index.html") == []


def _text_block(**overrides):
    item = {
        "index": 2,
        "parent_index": 1,
        "ancestor_indices": [1, 0],
        "depth": 2,
        "selector": "p.copy",
        "text": "Body copy long enough to behave like a paragraph, not a label.",
        "rect": {"left": 0, "right": 480, "width": 480},
        "font_size": 16,
        "excluded": False,
        "positioned": False,
    }
    item.update(overrides)
    return item


def test_body_text_edge_flags_desktop_text_within_16px():
    import rendered_checks
    snapshot = {"viewport": {"width": 500}, "text_blocks": [_text_block()]}
    findings = rendered_checks.check_body_text_viewport_edge(snapshot, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "body-text-viewport-edge"
    assert "1 body text block" in findings[0]["evidence"]
    assert "p.copy" in findings[0]["evidence"]


def test_body_text_edge_passes_comfortable_desktop_gutter():
    import rendered_checks
    item = _text_block(rect={"left": 24, "right": 440, "width": 416})
    snapshot = {"viewport": {"width": 500}, "text_blocks": [item]}
    assert rendered_checks.check_body_text_viewport_edge(snapshot, "index.html") == []


def test_body_text_edge_uses_12px_mobile_threshold():
    import rendered_checks
    comfortable = _text_block(rect={"left": 13, "right": 360, "width": 347})
    tight = _text_block(rect={"left": 10, "right": 360, "width": 350})
    base = {"viewport": {"width": 400}}
    assert rendered_checks.check_body_text_viewport_edge(
        {**base, "text_blocks": [comfortable]}, "index.html") == []
    assert rendered_checks.check_body_text_viewport_edge(
        {**base, "text_blocks": [tight]}, "index.html")


def test_body_text_edge_flags_right_viewport_edge():
    import rendered_checks
    item = _text_block(rect={"left": 80, "right": 500, "width": 420})
    snapshot = {"viewport": {"width": 500}, "text_blocks": [item]}
    findings = rendered_checks.check_body_text_viewport_edge(snapshot, "index.html")
    assert len(findings) == 1
    assert "right" in findings[0]["evidence"]


def test_body_text_edge_excludes_chrome_positioned_and_non_body_contexts():
    import rendered_checks
    excluded = _text_block(index=2, selector="nav p", excluded=True)
    positioned = _text_block(index=3, selector="div.overlay p", positioned=True)
    snapshot = {"viewport": {"width": 500},
                "text_blocks": [excluded, positioned]}
    assert rendered_checks.check_body_text_viewport_edge(snapshot, "index.html") == []


def test_body_text_edge_ignores_short_labels_and_tiny_text():
    import rendered_checks
    short = _text_block(index=2, text="Save changes")
    tiny = _text_block(index=3, font_size=10)
    snapshot = {"viewport": {"width": 500}, "text_blocks": [short, tiny]}
    assert rendered_checks.check_body_text_viewport_edge(snapshot, "index.html") == []


def test_body_text_edge_aggregates_and_prefers_deepest_nested_block():
    import rendered_checks
    outer = _text_block(index=1, parent_index=0, ancestor_indices=[0], depth=1,
                        selector="div.prose")
    inner = _text_block(index=2, parent_index=1, ancestor_indices=[1, 0], depth=2,
                        selector="p.copy")
    other = _text_block(index=3, parent_index=0, ancestor_indices=[0], depth=1,
                        selector="p.footer-copy")
    snapshot = {"viewport": {"width": 500},
                "text_blocks": [outer, inner, other]}
    findings = rendered_checks.check_body_text_viewport_edge(snapshot, "index.html")
    assert len(findings) == 1
    assert "2 body text blocks" in findings[0]["evidence"]
    assert "p.copy" in findings[0]["evidence"]
    assert "div.prose" not in findings[0]["evidence"]


def test_body_text_edge_registered_in_rendered_checks():
    import rendered_checks
    assert "body-text-viewport-edge" in rendered_checks.RENDERED_CHECKS


def _positioned_child(**overrides):
    item = {
        "index": 5,
        "selector": "div.tooltip",
        "text": "Helpful tooltip copy",
        "position": "absolute",
        "interactive": False,
        "role": "tooltip",
        "rect": {"left": 90, "right": 240, "top": 10, "bottom": 50},
        "clip_rect": {"left": 0, "right": 200, "top": 0, "bottom": 100},
        "clip_selector": "div.card",
        "clip_index": 2,
        "hidden": False,
    }
    item.update(overrides)
    return item


def test_clipped_overflow_flags_absolute_tooltip_cut_by_container():
    import rendered_checks
    snapshot = {"positioned_children": [_positioned_child()]}
    findings = rendered_checks.check_clipped_overflow_container(snapshot, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "clipped-overflow-container"
    assert "div.tooltip" in findings[0]["evidence"]
    assert "div.card" in findings[0]["evidence"]
    assert "right" in findings[0]["evidence"]


def test_clipped_overflow_passes_child_inside_clip_box():
    import rendered_checks
    item = _positioned_child(rect={"left": 10, "right": 180, "top": 10, "bottom": 50})
    assert rendered_checks.check_clipped_overflow_container(
        {"positioned_children": [item]}, "index.html") == []


def test_clipped_overflow_passes_decorative_absolute_shape():
    import rendered_checks
    item = _positioned_child(text="", role="", interactive=False)
    assert rendered_checks.check_clipped_overflow_container(
        {"positioned_children": [item]}, "index.html") == []


def test_clipped_overflow_passes_hidden_fixed_and_subpixel_cases():
    import rendered_checks
    hidden = _positioned_child(index=5, hidden=True)
    fixed = _positioned_child(index=6, position="fixed")
    slight = _positioned_child(index=7, rect={"left": 90, "right": 201, "top": 10, "bottom": 50})
    snapshot = {"positioned_children": [hidden, fixed, slight]}
    assert rendered_checks.check_clipped_overflow_container(snapshot, "index.html") == []


def test_clipped_overflow_reports_one_finding_per_clip_container():
    import rendered_checks
    first = _positioned_child(index=5, selector="div.tooltip-one")
    second = _positioned_child(index=6, selector="div.tooltip-two")
    other = _positioned_child(index=7, selector="div.other-tooltip", clip_index=8,
                              clip_selector="div.other-card")
    snapshot = {"positioned_children": [first, second, other]}
    findings = rendered_checks.check_clipped_overflow_container(snapshot, "index.html")
    assert len(findings) == 2
    evidence = "\n".join(f["evidence"] for f in findings)
    assert "tooltip-one" in evidence or "tooltip-two" in evidence
    assert "other-tooltip" in evidence


def test_clipped_overflow_registered_in_rendered_checks():
    import rendered_checks
    assert "clipped-overflow-container" in rendered_checks.RENDERED_CHECKS


def _raster(**overrides):
    item = {
        "index": 7,
        "selector": "img.hero",
        "kind": "img",
        "source": "hero.jpg",
        "rect": {"left": 10, "right": 210, "top": 10, "bottom": 110,
                 "width": 200, "height": 100},
        "effective_opacity": 1.0,
        "opacity_animated": False,
        "background_layers": [],
    }
    item.update(overrides)
    return item


def test_buried_raster_flags_near_zero_effective_opacity():
    import rendered_checks
    item = _raster(effective_opacity=0.03)
    findings = rendered_checks.check_buried_raster(
        {"raster_candidates": [item]}, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "buried-raster"
    assert "opacity 0.03" in findings[0]["evidence"]


def test_buried_raster_passes_visible_or_opacity_animated_raster():
    import rendered_checks
    visible = _raster(index=7, effective_opacity=0.2)
    animated = _raster(index=8, effective_opacity=0.0, opacity_animated=True)
    exact_zero = _raster(index=9, effective_opacity=0.0)
    snapshot = {"raster_candidates": [visible, animated, exact_zero]}
    assert rendered_checks.check_buried_raster(snapshot, "index.html") == []


def test_buried_raster_flags_opaque_gradient_wash_over_background_image():
    import rendered_checks
    item = _raster(kind="background", selector="div.hero", source="hero.jpg",
                   background_layers=[
                       {"type": "gradient", "alpha_min": 0.92},
                       {"type": "image", "source": "hero.jpg"},
                   ])
    findings = rendered_checks.check_buried_raster(
        {"raster_candidates": [item]}, "index.html")
    assert len(findings) == 1
    assert "alpha 0.92" in findings[0]["evidence"]


def test_buried_raster_flags_lower_image_even_when_upper_image_is_visible():
    import rendered_checks
    item = _raster(kind="background", selector="div.collage", source="texture.jpg",
                   background_layers=[
                       {"type": "image", "source": "foreground.png"},
                       {"type": "gradient", "alpha_min": 1.0},
                       {"type": "image", "source": "texture.jpg"},
                   ])
    findings = rendered_checks.check_buried_raster(
        {"raster_candidates": [item]}, "index.html")
    assert len(findings) == 1
    assert "div.collage" in findings[0]["evidence"]


def test_buried_raster_passes_translucent_or_non_covering_wash():
    import rendered_checks
    translucent = _raster(index=7, kind="background", source="hero.jpg",
                          background_layers=[
                              {"type": "gradient", "alpha_min": 0.89},
                              {"type": "image", "source": "hero.jpg"},
                          ])
    transparent_stop = _raster(index=8, kind="background", source="hero.jpg",
                               background_layers=[
                                   {"type": "gradient", "alpha_min": 0.0},
                                   {"type": "image", "source": "hero.jpg"},
                               ])
    gradient_below = _raster(index=9, kind="background", source="hero.jpg",
                             background_layers=[
                                 {"type": "image", "source": "hero.jpg"},
                                 {"type": "gradient", "alpha_min": 1.0},
                             ])
    no_image = _raster(index=10, kind="background", source="hero.jpg",
                       background_layers=[{"type": "gradient", "alpha_min": 1.0}])
    snapshot = {"raster_candidates": [translucent, transparent_stop,
                                      gradient_below, no_image]}
    assert rendered_checks.check_buried_raster(snapshot, "index.html") == []


def test_buried_raster_ignores_malformed_zero_size_and_unknown_layers():
    import rendered_checks
    zero = _raster(index=7, rect={"left": 0, "right": 0, "top": 0, "bottom": 0,
                                  "width": 0, "height": 0},
                   effective_opacity=0.01)
    unknown = _raster(index=8, kind="background", source="hero.jpg",
                      background_layers=[
                          {"type": "other", "alpha_min": 1.0},
                          {"type": "image", "source": "hero.jpg"},
                      ])
    snapshot = {"raster_candidates": [zero, unknown, "bad"]}
    assert rendered_checks.check_buried_raster(snapshot, "index.html") == []


def test_buried_raster_registered_in_rendered_checks():
    import rendered_checks
    assert "buried-raster" in rendered_checks.RENDERED_CHECKS


def _line_block(**overrides):
    item = {
        "index": 20,
        "selector": "h2.title",
        "tag": "h2",
        "text": "A heading long enough to wrap across lines",
        "line_rects": [
            {"left": 20, "right": 420, "top": 20, "bottom": 50, "width": 400, "height": 30},
            {"left": 20, "right": 120, "top": 50, "bottom": 80, "width": 100, "height": 30},
        ],
        "white_space": "normal",
        "text_wrap": "wrap",
        "text_wrap_style": "auto",
        "has_break": False,
        "has_non_phrasing": False,
        "has_atomic_inline": False,
        "mixed_face": False,
        "hidden": False,
        "clipped": False,
    }
    item.update(overrides)
    return item


def test_unbalanced_heading_flags_short_tail_line_as_advisory():
    import rendered_checks
    findings = rendered_checks.check_unbalanced_heading(
        {"line_blocks": [_line_block()]}, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "unbalanced-heading"
    assert findings[0]["severity"] == "advisory"
    assert findings[0]["advisory"] is True
    assert "25% as wide" in findings[0]["evidence"]


def test_unbalanced_heading_passes_even_single_long_and_short_text_cases():
    import rendered_checks
    even = _line_block(index=20, line_rects=[
        {"left": 20, "right": 420, "top": 20, "bottom": 50, "width": 400, "height": 30},
        {"left": 20, "right": 240, "top": 50, "bottom": 80, "width": 220, "height": 30},
    ])
    single = _line_block(index=21, line_rects=[
        {"left": 20, "right": 420, "top": 20, "bottom": 50, "width": 400, "height": 30},
    ])
    long_statement = _line_block(index=22, line_rects=[
        {"left": 20, "right": 420, "top": y, "bottom": y + 30, "width": 400 if y < 110 else 100, "height": 30}
        for y in (20, 50, 80, 110)
    ])
    two_words = _line_block(index=23, text="Two words")
    snapshot = {"line_blocks": [even, single, long_statement, two_words]}
    assert rendered_checks.check_unbalanced_heading(snapshot, "index.html") == []


def test_unbalanced_heading_passes_authored_balance_breaks_and_hidden_text():
    import rendered_checks
    balanced = _line_block(index=20, text_wrap_style="balance")
    br = _line_block(index=21, has_break=True)
    pre = _line_block(index=22, white_space="pre-wrap")
    hidden = _line_block(index=23, hidden=True)
    clipped = _line_block(index=24, clipped=True)
    non_phrasing = _line_block(index=25, has_non_phrasing=True)
    snapshot = {"line_blocks": [balanced, br, pre, hidden, clipped, non_phrasing]}
    assert rendered_checks.check_unbalanced_heading(snapshot, "index.html") == []


def test_unbalanced_heading_passes_narrow_columns_and_multicolumn_geometry():
    import rendered_checks
    narrow = _line_block(index=20, text="Tiny small words", line_rects=[
        {"left": 20, "right": 100, "top": 20, "bottom": 40, "width": 80, "height": 20},
        {"left": 20, "right": 40, "top": 40, "bottom": 60, "width": 20, "height": 20},
    ])
    multicolumn = _line_block(index=21, line_rects=[
        {"left": 20, "right": 420, "top": 20, "bottom": 50, "width": 400, "height": 30},
        {"left": 500, "right": 590, "top": 50, "bottom": 80, "width": 90, "height": 30},
    ])
    snapshot = {"line_blocks": [narrow, multicolumn]}
    assert rendered_checks.check_unbalanced_heading(snapshot, "index.html") == []


def test_unbalanced_heading_mixed_face_and_atomic_inline_skip_narrow_gate():
    import rendered_checks
    mixed = _line_block(index=20, mixed_face=True, text="Tiny narrow heading words", line_rects=[
        {"left": 20, "right": 100, "top": 20, "bottom": 40, "width": 80, "height": 20},
        {"left": 20, "right": 40, "top": 40, "bottom": 60, "width": 20, "height": 20},
    ])
    atomic = _line_block(index=21, has_atomic_inline=True)
    snapshot = {"line_blocks": [mixed, atomic]}
    findings = rendered_checks.check_unbalanced_heading(snapshot, "index.html")
    assert len(findings) == 2
    assert all(f["rule"] == "unbalanced-heading" for f in findings)


def test_unbalanced_heading_registered_in_rendered_checks():
    import rendered_checks
    assert "unbalanced-heading" in rendered_checks.RENDERED_CHECKS


def test_design_lint_partitions_advisory_findings():
    import design_lint
    findings = [
        {"rule": "script-error", "evidence": "primary"},
        {"rule": "unbalanced-heading", "severity": "advisory", "evidence": "note"},
    ]
    primary, advisory = design_lint.partition_advisory(findings)
    assert [f["rule"] for f in primary] == ["script-error"]
    assert [f["rule"] for f in advisory] == ["unbalanced-heading"]


def _prose_block(**overrides):
    item = _line_block(tag="p", selector="p.copy", text="Line breaks decide how text sits on the page and one word alone leaves a hole under the text", index=30)
    item["line_rects"] = [
        {"left": 20, "right": 420, "top": 20, "bottom": 44, "width": 400, "height": 24},
        {"left": 20, "right": 420, "top": 44, "bottom": 68, "width": 400, "height": 24},
        {"left": 20, "right": 90, "top": 68, "bottom": 92, "width": 70, "height": 24},
    ]
    item["last_word_rects"] = [
        {"left": 20, "right": 90, "top": 68, "bottom": 92, "width": 70, "height": 24},
        {"left": 20, "right": 90, "top": 68, "bottom": 92, "width": 70, "height": 24},
    ]
    item["last_word_rects"][0].update({"right": 390, "top": 44, "bottom": 68, "width": 70})
    item["last_word_rects"][1].update({"right": 90, "top": 68, "bottom": 92, "width": 70})
    item.update(overrides)
    return item


def test_straggler_flags_single_word_last_line_as_advisory():
    import rendered_checks
    findings = rendered_checks.check_straggler({"line_blocks": [_prose_block()]}, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "straggler"
    assert findings[0]["severity"] == "advisory"
    assert "alone on the last of 3 lines" in findings[0]["evidence"]


def test_straggler_rejects_pretty_balance_authored_hidden_and_clipped():
    import rendered_checks
    cases = [
        _prose_block(index=30, text_wrap_style="pretty"),
        _prose_block(index=31, text_wrap_style="balance"),
        _prose_block(index=32, has_break=True),
        _prose_block(index=33, hidden=True),
        _prose_block(index=34, clipped=True),
    ]
    assert rendered_checks.check_straggler({"line_blocks": cases}, "index.html") == []


def test_straggler_rejects_two_word_tail_narrow_columns_and_inline_atomic():
    import rendered_checks
    two_word = _prose_block(index=30)
    two_word["last_word_rects"][0].update({"top": 68, "bottom": 92})
    narrow = _prose_block(index=31, text="one two three four", line_rects=[
        {"left": 20, "right": 140, "top": 20, "bottom": 44, "width": 120, "height": 24},
        {"left": 20, "right": 60, "top": 44, "bottom": 68, "width": 40, "height": 24},
    ], last_word_rects=[
        {"left": 90, "right": 130, "top": 20, "bottom": 44, "width": 40, "height": 24},
        {"left": 20, "right": 60, "top": 44, "bottom": 68, "width": 40, "height": 24},
    ])
    atomic = _prose_block(index=32, has_atomic_inline=True)
    mixed = _prose_block(index=33, mixed_face=True)
    snapshot = {"line_blocks": [two_word, narrow, atomic, mixed]}
    assert rendered_checks.check_straggler(snapshot, "index.html") == []


def test_straggler_registered_in_rendered_checks():
    import rendered_checks
    assert "straggler" in rendered_checks.RENDERED_CHECKS


def _column_item(selector, left, right, top, height, content_height, **overrides):
    item = {
        "selector": selector,
        "tag": "div",
        "role": "",
        "position": "static",
        "display": "block",
        "rect": {"left": left, "right": right, "top": top, "bottom": top + height,
                 "width": right - left, "height": height},
        "content_height": content_height,
        "link_list_rail": False,
        "wrapped_rail": False,
    }
    item.update(overrides)
    return item


def _column_snapshot(columns, **container_overrides):
    container = {
        "selector": "section.opening",
        "display": "grid",
        "rect": {"left": 0, "right": 1000, "top": 0, "bottom": 1700,
                 "width": 1000, "height": 1700},
        "columns": columns,
    }
    container.update(container_overrides)
    return {"viewport": {"width": 1000, "height": 800, "scroll_y": 0},
            "layout_columns": [container]}


def test_first_viewport_column_overflow_flags_tall_column_beside_short():
    import rendered_checks
    short = _column_item("div.short", 40, 560, 40, 180, 180)
    tall = _column_item("aside.tall", 600, 960, 40, 1600, 1640)
    findings = rendered_checks.check_first_viewport_column_overflow(
        _column_snapshot([short, tall]), "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "first-viewport-column-overflow"
    assert "205% of the viewport" in findings[0]["evidence"]
    assert "23%" in findings[0]["evidence"]


def test_first_viewport_column_overflow_passes_balanced_columns_and_single_column():
    import rendered_checks
    short = _column_item("div.short", 40, 560, 40, 180, 180)
    medium = _column_item("div.medium", 600, 960, 40, 700, 700)
    assert rendered_checks.check_first_viewport_column_overflow(
        _column_snapshot([short, medium]), "index.html") == []
    lone = _column_item("div.lone", 40, 960, 40, 1600, 1640)
    assert rendered_checks.check_first_viewport_column_overflow(
        _column_snapshot([lone]), "index.html") == []


def test_first_viewport_column_overflow_passes_stacked_x_overlap():
    import rendered_checks
    intro = _column_item("div.intro", 40, 640, 40, 60, 60)
    long_list = _column_item("div.list", 40, 840, 132, 4100, 4140)
    findings = rendered_checks.check_first_viewport_column_overflow(
        _column_snapshot([intro, long_list], display="flex"), "index.html")
    assert findings == []


def test_first_viewport_column_overflow_skips_navigation_and_rails():
    import rendered_checks
    tall = _column_item("div.article", 40, 600, 40, 1600, 1640)
    nav = _column_item("nav.menu", 640, 960, 40, 180, 180, tag="nav")
    tablist = _column_item("div.tabs", 640, 960, 40, 180, 180, role="tablist")
    links = _column_item("div.menu-links", 640, 960, 40, 180, 180, link_list_rail=True)
    wrapped = _column_item("div.wrapped-nav", 640, 960, 40, 180, 180, wrapped_rail=True)
    for rail in (nav, tablist, links, wrapped):
        snapshot = _column_snapshot([tall, rail])
        assert rendered_checks.check_first_viewport_column_overflow(snapshot, "index.html") == []


def test_first_viewport_column_overflow_skips_positioned_hidden_and_narrow_children():
    import rendered_checks
    tall = _column_item("div.article", 40, 600, 40, 1600, 1640)
    fixed = _column_item("div.fixed", 640, 960, 40, 180, 180, position="fixed")
    hidden = _column_item("div.hidden", 640, 960, 40, 180, 180, display="none")
    narrow = _column_item("div.narrow", 640, 740, 40, 180, 180)
    empty = _column_item("div.empty", 640, 960, 40, 180, 0)
    for child in (fixed, hidden, narrow, empty):
        snapshot = _column_snapshot([tall, child])
        assert rendered_checks.check_first_viewport_column_overflow(snapshot, "index.html") == []


def test_first_viewport_column_overflow_requires_opening_viewport_geometry():
    import rendered_checks
    short = _column_item("div.short", 40, 560, 40, 180, 180)
    tall = _column_item("aside.tall", 600, 960, 40, 1600, 1640)
    narrow_container = _column_snapshot([short, tall])
    narrow_container["layout_columns"][0]["rect"].update({"right": 400, "width": 400})
    assert rendered_checks.check_first_viewport_column_overflow(narrow_container, "index.html") == []

    late_container = _column_snapshot([short, tall])
    late_container["layout_columns"][0]["rect"].update({"top": 800, "bottom": 2500})
    assert rendered_checks.check_first_viewport_column_overflow(late_container, "index.html") == []

    short_container = _column_snapshot([short, tall])
    short_container["layout_columns"][0]["rect"].update({"bottom": 760, "height": 760})
    assert rendered_checks.check_first_viewport_column_overflow(short_container, "index.html") == []


def test_first_viewport_column_overflow_registered_in_rendered_checks():
    import rendered_checks
    assert "first-viewport-column-overflow" in rendered_checks.RENDERED_CHECKS
