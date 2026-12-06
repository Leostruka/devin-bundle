"""Pure contracts for rendered heading-rhythm detection."""
import os
import sys

EXT = os.path.join(os.path.dirname(__file__), "..", "extensions",
                   "design-intelligence")
sys.path.insert(0, EXT)


def _block(index, tag, top, height, text="", **overrides):
    item = {
        "index": index, "parent_index": 1, "previous_index": None,
        "next_index": None, "tag": tag, "role": "", "display": "block",
        "position": "static", "visibility": "visible", "opacity": 1,
        "rendered": True,
        "rect": {"left": 0, "right": 800, "top": top, "bottom": top + height,
                 "width": 800, "height": height},
        "text": text, "text_len": len(text), "direct_text_len": len(text),
        "font_size": 24 if tag.startswith("h") else 16,
        "letter_spacing": 0, "text_transform": "none", "font_weight": 400,
        "line_count": 1, "one_line": True,
        "padding_top": 0, "padding_bottom": 0,
        "paints_top": False, "paints_bottom": False,
        "media_self": False, "has_media": False, "has_control": False,
    }
    item.update(overrides)
    return item


def _link(blocks):
    for item in blocks:
        if item["parent_index"] is None:
            continue
    by_parent = {}
    for item in blocks:
        by_parent.setdefault(item["parent_index"], []).append(item)
    for siblings in by_parent.values():
        siblings.sort(key=lambda item: item["index"])
        for pos, item in enumerate(siblings):
            item["previous_index"] = siblings[pos - 1]["index"] if pos else None
            item["next_index"] = siblings[pos + 1]["index"] if pos + 1 < len(siblings) else None
    return blocks


def simple_fixture(count=2, above=8, below=40, prose=True):
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    y = 0
    index = 2
    text = "Intro paragraph text that runs well past forty characters and continues for prose"
    for n in range(count):
        blocks.append(_block(index, "p", y, 20, text if prose else "Short", line_count=2 if prose else 1,
                             parent_index=1)); index += 1
        y += 20 + above
        blocks.append(_block(index, "h2", y, 30, f"Heading number {n}", parent_index=1)); index += 1
        y += 30 + below
        blocks.append(_block(index, "p", y, 20, "Body paragraph", parent_index=1)); index += 1
        y += 60
    return {"rhythm_blocks": _link(blocks)}




def inline_badge_fixture(following_text):
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters and continues for prose", line_count=2, parent_index=1)); index += 1
        h_top = y + 28
        blocks.append(_block(index, "h2", h_top, 30, f"Heading number {n}", display="inline", parent_index=1)); index += 1
        blocks.append(_block(index, "span", h_top + 4, 18, following_text, display="inline-block", parent_index=1)); index += 1
        blocks.append(_block(index, "p", h_top + 70, 20, "Body paragraph", parent_index=1)); index += 1
        y += 150
    return {"rhythm_blocks": _link(blocks)}


def check(snapshot):
    import rendered_heading_rhythm
    return rendered_heading_rhythm.check_heading_rhythm(snapshot, "index.html")


def test_heading_rhythm_flags_two_crowded_headings():
    findings = check(simple_fixture(count=2))
    assert len(findings) == 2
    assert findings[0]["rule"] == "heading-rhythm"
    assert "8px above vs 40px below" in findings[0]["evidence"]
    assert "2 headings on page" in findings[0]["evidence"]


def test_heading_rhythm_requires_two_violations():
    assert check(simple_fixture(count=1)) == []


def test_heading_rhythm_passes_balanced_or_reversed_gaps():
    assert check(simple_fixture(count=2, above=40, below=8)) == []
    assert len(check(simple_fixture(count=2, above=32, below=40, prose=True))) == 2
    assert check(simple_fixture(count=2, above=32, below=40, prose=False)) == []


def test_heading_rhythm_even_gap_counts_only_under_running_prose():
    assert len(check(simple_fixture(count=2, above=24, below=24, prose=True))) == 2
    assert check(simple_fixture(count=2, above=24, below=24, prose=False)) == []


def test_heading_rhythm_separator_media_and_small_card_suppress():
    snapshot = simple_fixture(count=2)
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "p" and item["text"].startswith("Intro"):
            item["has_media"] = True
    assert check(snapshot) == []

    snapshot = simple_fixture(count=2)
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "section":
            item["rect"]["height"] = 160
            item["rect"]["bottom"] = item["rect"]["top"] + 160
            item["paints_top"] = True
    assert check(snapshot) == []


def test_heading_rhythm_skips_only_true_inline_run_in_and_bounded_cases():
    assert check(inline_badge_fixture(" continues as a long inline paragraph")) == []
    assert len(check(inline_badge_fixture("New"))) == 2
    assert check(simple_fixture(count=2, below=4)) == []
    assert check(simple_fixture(count=2, below=170)) == []


def test_heading_rhythm_skips_fully_clipped_offscreen_heading():
    snapshot = simple_fixture(count=2)
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "h2":
            item["clipped_out"] = True
    assert check(snapshot) == []


def test_heading_rhythm_uses_raw_inline_text_for_run_in():
    snapshot = simple_fixture(count=2)
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "h2":
            item["display"] = "inline"
            item["inline_following_text_len"] = 42
            item["inline_following_text_overlap"] = True
    assert check(snapshot) == []


def test_capture_snapshot_payload_preserves_rhythm_blocks():
    import rendered_capture
    payload = rendered_capture._snapshot_payload(
        "file:///index.html", [], {"rhythm_blocks": [{"index": 1, "tag": "h2"}]})
    assert payload["rhythm_blocks"] == [{"index": 1, "tag": "h2"}]


def test_snapshot_script_injects_rhythm_capture_once_before_return():
    import rendered_snapshot_js
    script = rendered_snapshot_js.RENDERED_SNAPSHOT_JS
    assert script.count("const rhythmBlocks = []") == 1
    assert script.count("rhythm_blocks: rhythmBlocks") == 1
    assert script.count("background_color: style.backgroundColor") == 1
    assert script.count("font_style: style.fontStyle") == 1
    assert script.count("color: style.color") == 1
    assert script.index("const rhythmBlocks = []") < script.index("return {\n    viewport:")


def same_fill_spacer_fixture():
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    blocks[0]["background_color"] = "rgb(255, 255, 255)"
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters and continues for prose", parent_index=1)); index += 1
        spacer = _block(index, "div", y + 20, 40, "", parent_index=1)
        spacer["background_color"] = "rgb(255, 255, 255)"
        spacer["paints_top"] = True
        spacer["paints_bottom"] = True
        blocks.append(spacer); index += 1
        h_top = y + 60
        blocks.append(_block(index, "h2", h_top, 30, f"Heading number {n}", parent_index=1)); index += 1
        blocks.append(_block(index, "p", h_top + 70, 20, "Body paragraph", parent_index=1)); index += 1
        y += 180
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_treats_same_fill_empty_box_as_space():
    assert check(same_fill_spacer_fixture()) == []


def eyebrow_fixture():
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters and continues for prose", parent_index=1)); index += 1
        group_top = y + 100
        group = _block(index, "div", group_top, 86, "", parent_index=1); group_index = index; index += 1
        label = _block(index, "p", group_top, 14, "SECTION LABEL", parent_index=group_index)
        label["font_size"] = 12
        label["text_transform"] = "uppercase"
        label["letter_spacing"] = 1
        blocks.append(label); index += 1
        blocks.append(_block(index, "h2", group_top + 16, 30, f"Heading number {n}", parent_index=group_index)); index += 1
        blocks.append(group)
        blocks.append(_block(index, "p", group_top + 86, 20, "Body paragraph", parent_index=1)); index += 1
        y += 220
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_folds_eyebrow_into_heading_cluster():
    assert check(eyebrow_fixture()) == []


def nested_prose_fixture():
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    y = 0
    long_text = "A long closing paragraph with enough words to wrap across at least two rendered lines in this narrow column, giving the heading above and below spacing that reads as one continuous run of prose."
    for n in range(2):
        wrapper = _block(index, "div", y, 40, long_text, direct_text_len=0, line_count=0, parent_index=1)
        wrapper_index = index
        index += 1
        prose = _block(index, "p", y, 40, long_text, line_count=2, parent_index=wrapper_index)
        index += 1
        h_top = y + 64
        heading = _block(index, "h2", h_top, 30, f"Heading number {n}", parent_index=1)
        index += 1
        below = _block(index, "p", h_top + 54, 20, "Body paragraph", parent_index=1)
        index += 1
        blocks.extend([wrapper, prose, heading, below])
        y += 160
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_even_prose_uses_direct_closing_text_in_wrappers():
    assert len(check(nested_prose_fixture())) == 2


def test_heading_rhythm_translucent_same_fill_spacer_draws_a_block():
    snapshot = same_fill_spacer_fixture()
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "body" or (item["tag"] == "div" and not item["text"]):
            item["background_color"] = "rgba(0, 0, 0, 0.5)"
    assert len(check(snapshot)) == 2


def test_heading_rhythm_image_band_makes_matching_spacer_visible():
    snapshot = same_fill_spacer_fixture()
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "section":
            item["edge_image_band"] = True
    assert len(check(snapshot)) == 2


def test_heading_rhythm_measures_spacer_against_dark_canvas():
    snapshot = same_fill_spacer_fixture()
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "body":
            item["color_scheme"] = "dark"
            item["background_color"] = "rgba(0, 0, 0, 0)"
        if item["tag"] == "div" and not item["text"]:
            item["background_color"] = "rgb(18, 18, 18)"
    assert check(snapshot) == []

    snapshot = same_fill_spacer_fixture()
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "body":
            item["color_scheme"] = "light dark"
            item["background_color"] = "rgba(0, 0, 0, 0)"
        if item["tag"] == "div" and not item["text"]:
            item["background_color"] = "rgb(18, 18, 18)"
    assert len(check(snapshot)) == 2


def split_wrapper_eyebrow_fixture():
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters and continues for prose", parent_index=1)); index += 1
        label_wrap_top = y + 100
        label_wrap = _block(index, "div", label_wrap_top, 14, "SECTION LABEL", direct_text_len=0, parent_index=1)
        label_wrap_index = index; index += 1
        label = _block(index, "p", label_wrap_top, 14, "SECTION LABEL", parent_index=label_wrap_index)
        label["font_size"] = 12
        label["text_transform"] = "uppercase"
        label["letter_spacing"] = 1
        index += 1
        h_wrap_top = label_wrap_top + 16
        h_wrap = _block(index, "div", h_wrap_top, 30, f"Heading number {n}", direct_text_len=0, parent_index=1)
        h_wrap_index = index; index += 1
        heading = _block(index, "h2", h_wrap_top, 30, f"Heading number {n}", parent_index=h_wrap_index); index += 1
        below = _block(index, "p", h_wrap_top + 70, 20, "Body paragraph", parent_index=1); index += 1
        blocks.extend([label_wrap, label, h_wrap, heading, below])
        y += 220
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_folds_eyebrow_in_sibling_wrapper():
    assert check(split_wrapper_eyebrow_fixture()) == []


def media_separator_fixture(media_width):
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        wrap = _block(index, "div", y, 40, "Intro paragraph text that runs well past forty characters", direct_text_len=0, has_media=True, parent_index=1)
        wrap_index = index; index += 1
        prose = _block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters", parent_index=wrap_index); index += 1
        img = _block(index, "img", y + 20, 20, "", parent_index=wrap_index)
        img["rect"]["width"] = media_width
        img["rect"]["right"] = img["rect"]["left"] + media_width
        img["media_self"] = True
        index += 1
        h_top = y + 48
        heading = _block(index, "h2", h_top, 30, f"Heading number {n}", parent_index=1); index += 1
        below = _block(index, "p", h_top + 70, 20, "Body paragraph", parent_index=1); index += 1
        blocks.extend([wrap, prose, img, heading, below])
        y += 160
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_media_separator_requires_substantial_width():
    assert len(check(media_separator_fixture(20))) == 2
    assert check(media_separator_fixture(500)) == []


def repeated_rows_fixture(painted):
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    for n in range(3):
        row_top = n * 100
        row = _block(index, "div", row_top, 90, f"Heading number {n} Body paragraph", direct_text_len=0, parent_index=1)
        row_index = index; index += 1
        if painted:
            row["background_color"] = "rgb(255, 255, 255)"
            row["paints_top"] = True
            row["paints_bottom"] = True
        heading = _block(index, "h2", row_top, 30, f"Heading number {n}", parent_index=row_index); index += 1
        body = _block(index, "p", row_top + 70, 20, "Body paragraph", parent_index=row_index); index += 1
        blocks.extend([row, heading, body])
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_repeats_require_a_painted_row_boundary():
    assert check(repeated_rows_fixture(painted=True)) == []
    assert len(check(repeated_rows_fixture(painted=False))) == 2


def test_heading_rhythm_raw_painted_heading_is_its_own_boundary():
    snapshot = simple_fixture(count=2)
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "h2":
            item["background_color"] = "rgb(255, 255, 255)"
            item["paints_top"] = True
    assert check(snapshot) == []


def contents_spacer_fixture(spacer_tag="div"):
    blocks = [_block(0, "body", 0, 2000, parent_index=None),
              _block(1, "section", 0, 2000, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters", parent_index=1)); index += 1
        y += 28
        blocks.append(_block(index, "h2", y, 30, f"Heading number {n}", parent_index=1)); index += 1
        y += 30
        wrap = _block(index, "div", y, 0, "", display="contents", parent_index=1)
        wrap_index = index; index += 1
        spacer = _block(index, spacer_tag, y, 16, "", parent_index=wrap_index); index += 1
        y += 40
        below = _block(index, "p", y, 20, "Body paragraph", parent_index=wrap_index); index += 1
        blocks.extend([wrap, spacer, below])
        y += 400
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_reads_past_spacer_in_contents_wrapper():
    assert len(check(contents_spacer_fixture("div"))) == 2
    assert check(contents_spacer_fixture("input")) == []


def chip_eyebrow_fixture():
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters and continues for prose", parent_index=1)); index += 1
        label_top = y + 100
        label = _block(index, "span", label_top, 14, "Section label", parent_index=1)
        label["rect"]["width"] = 100
        label["rect"]["right"] = 100
        label["paints_bottom"] = True
        blocks.append(label); index += 1
        h_top = label_top + 16
        blocks.append(_block(index, "h2", h_top, 30, f"Heading number {n}", parent_index=1)); index += 1
        blocks.append(_block(index, "p", h_top + 70, 20, "Body paragraph", parent_index=1)); index += 1
        y += 220
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_folds_small_painted_chip_eyebrow():
    assert check(chip_eyebrow_fixture()) == []


def styled_eyebrow_fixture(**label_style):
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    blocks[1]["color"] = "rgb(20, 20, 20)"
    blocks[1]["font_style"] = "normal"
    blocks[1]["font_weight"] = 400
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters and continues for prose", parent_index=1)); index += 1
        label_top = y + 100
        group = _block(index, "div", label_top, 48, "", direct_text_len=0, parent_index=1)
        group["color"] = "rgb(20, 20, 20)"
        group["font_style"] = "normal"
        group["font_weight"] = 400
        group_index = index; index += 1
        label = _block(index, "span", label_top, 14, "Section label", parent_index=group_index)
        label["font_size"] = 16
        label["color"] = label_style.get("color", "rgb(20, 20, 20)")
        label["font_style"] = label_style.get("font_style", "normal")
        label["font_weight"] = label_style.get("font_weight", 400)
        index += 1
        h_top = label_top + 18
        heading = _block(index, "h2", h_top, 30, f"Heading number {n}", parent_index=group_index)
        heading["color"] = "rgb(20, 20, 20)"
        heading["font_style"] = "normal"
        heading["font_weight"] = 700
        index += 1
        blocks.extend([group, label, heading])
        blocks.append(_block(index, "p", h_top + 70, 20, "Body paragraph", parent_index=1)); index += 1
        y += 220
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_folds_set_apart_opening_eyebrows():
    assert check(styled_eyebrow_fixture(font_style="italic")) == []
    assert check(styled_eyebrow_fixture(font_weight=100)) == []
    assert check(styled_eyebrow_fixture(color="rgb(120, 40, 200)")) == []
    assert len(check(styled_eyebrow_fixture())) == 2


def hidden_minimum_fixture():
    snapshot = simple_fixture(count=1)
    blocks = list(snapshot["rhythm_blocks"])
    index = max(block["index"] for block in blocks) + 1
    y = 300
    for mode in ("clipped", "faded"):
        prose = _block(index, "p", y, 20, "Intro paragraph text that runs well past forty characters and continues for prose", line_count=2, parent_index=1); index += 1
        heading = _block(index, "h2", y + 28, 30, "Hidden crowded heading", parent_index=1); index += 1
        below = _block(index, "p", y + 98, 20, "Body paragraph", parent_index=1); index += 1
        if mode == "clipped":
            heading["clipped_out"] = True
        else:
            heading["rendered"] = False
        blocks.extend([prose, heading, below])
        y += 160
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_counts_only_headings_on_screen_toward_minimum():
    assert check(hidden_minimum_fixture()) == []


def landmark_boundary_fixture(below_tag="div", inside_main=False):
    main_tag = "main" if inside_main else "div"
    blocks = [_block(0, "body", 0, 800, parent_index=None),
              _block(1, main_tag, 0, 420, "", direct_text_len=0, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20, "The paragraph that closes the block above this heading", parent_index=1)); index += 1
        blocks.append(_block(index, "h2", y + 28, 30, f"Section title {n}", parent_index=1)); index += 1
        blocks.append(_block(index, "p", y + 98, 20, "What the heading introduces, at some length", parent_index=1)); index += 1
        y += 150
    last = _block(index, "div", y, 58, "", direct_text_len=0, parent_index=1)
    last_index = index; index += 1
    lead = _block(index, "p", y, 20, "The paragraph that closes the block above this heading", parent_index=last_index); index += 1
    closing = _block(index, "h2", y + 28, 30, "Closing title", parent_index=last_index); index += 1
    blocks.extend([last, lead, closing])
    after_parent = 0 if inside_main else 1
    blocks.append(_block(index, below_tag, y + 98, 60, "Copyright and links", parent_index=after_parent))
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_does_not_measure_to_another_landmark():
    assert len(check(landmark_boundary_fixture("div", False))) == 3
    assert len(check(landmark_boundary_fixture("footer", False))) == 2
    assert len(check(landmark_boundary_fixture("nav", False))) == 2
    assert len(check(landmark_boundary_fixture("div", True))) == 2


def test_heading_rhythm_bottom_rule_inside_frame_is_not_separator():
    unframed = simple_fixture(count=2)
    for item in unframed["rhythm_blocks"]:
        if item["tag"] == "p" and item["text"].startswith("Intro"):
            item["border_bottom_width"] = 1
    assert check(unframed) == []

    framed = simple_fixture(count=2)
    for item in framed["rhythm_blocks"]:
        if item["tag"] == "p" and item["text"].startswith("Intro"):
            item["border_top_width"] = 1
            item["border_left_width"] = 1
            item["border_right_width"] = 1
            item["border_bottom_width"] = 1
    assert len(check(framed)) == 2


def touching_subtitle_fixture(gap=2):
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20,
                             "Intro paragraph text that runs well past forty characters and continues for prose",
                             line_count=2, parent_index=1))
        index += 1
        group_top = y + 80
        heading_top = group_top + 14 + gap
        group_height = 14 + gap + 30
        group = _block(index, "div", group_top, group_height, "",
                       direct_text_len=0, parent_index=1)
        group_index = index
        index += 1
        subtitle = _block(index, "p", group_top, 14, "Small subtitle",
                          font_size=16, line_count=1, one_line=True,
                          parent_index=group_index)
        index += 1
        heading = _block(index, "h2", heading_top, 30, f"Heading number {n}",
                         parent_index=group_index)
        index += 1
        body_top = heading_top + 30 + 40
        body = _block(index, "p", body_top, 20, "Body paragraph", parent_index=1)
        index += 1
        blocks.extend([group, subtitle, heading, body])
        y = body_top + 100
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_folds_touching_subtitle_only_at_touch_gap():
    assert check(touching_subtitle_fixture(gap=2)) == []
    assert len(check(touching_subtitle_fixture(gap=3))) == 2


def mismatched_repeated_rows_fixture():
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    for n, kind in enumerate(("simple", "complex", "simple")):
        row_top = n * 100
        row = _block(index, "div", row_top, 90,
                     f"Heading number {n} Body paragraph",
                     direct_text_len=0, parent_index=1)
        row["background_color"] = "rgb(255, 255, 255)"
        row_index = index
        index += 1
        if kind == "simple":
            heading = _block(index, "h2", row_top, 30, f"Heading number {n}",
                             parent_index=row_index)
            index += 1
            prose = _block(index, "p", row_top + 70, 20, "Body paragraph",
                           parent_index=row_index)
            index += 1
            blocks.extend([row, heading, prose])
            continue
        wrapper = _block(index, "div", row_top, 30, "", direct_text_len=0,
                         parent_index=row_index)
        wrapper_index = index
        index += 1
        heading = _block(index, "h2", row_top, 30, f"Heading number {n}",
                         parent_index=wrapper_index)
        index += 1
        content = _block(index, "div", row_top + 70, 20, "", direct_text_len=0,
                         parent_index=row_index)
        content_index = index
        index += 1
        label = _block(index, "span", row_top + 70, 8, "Meta", font_size=10,
                       parent_index=content_index)
        index += 1
        prose = _block(index, "p", row_top + 70, 20, "Body paragraph",
                       parent_index=content_index)
        index += 1
        blocks.extend([row, wrapper, heading, content, label, prose])
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_repeats_require_similar_shape_and_heading_path():
    assert len(check(mismatched_repeated_rows_fixture())) == 2


def class_chain_repeated_rows_fixture(mismatch=False):
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    for n in range(3):
        row_top = n * 100
        row = _block(index, "div", row_top, 90,
                     f"Heading number {n} Body paragraph",
                     direct_text_len=0, parent_index=1)
        row["background_color"] = "rgb(255, 255, 255)"
        row_index = index
        index += 1
        shifted = n == 1
        pieces = [row]
        if shifted:
            hidden = _block(index, "div", row_top, 0, "", direct_text_len=0,
                            parent_index=row_index)
            hidden["rect"]["width"] = 0
            index += 1
            pieces.append(hidden)
        wrapper = _block(index, "div", row_top, 30, "", direct_text_len=0,
                         parent_index=row_index)
        wrapper["class_name"] = ("other-wrap" if mismatch and shifted
                                 else "heading-wrap")
        wrapper_index = index
        index += 1
        heading = _block(index, "h2", row_top, 30, f"Heading number {n}",
                         parent_index=wrapper_index)
        heading["class_name"] = "card-heading"
        index += 1
        prose = _block(index, "p", row_top + 70, 20, "Body paragraph",
                       parent_index=row_index)
        index += 1
        pieces.extend([wrapper, heading, prose])
        blocks.extend(pieces)
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_repeat_fallback_uses_tag_and_class_chain():
    assert check(class_chain_repeated_rows_fixture()) == []
    assert len(check(class_chain_repeated_rows_fixture(mismatch=True))) == 2


def shadow_content_fixture(shadow_content=True):
    blocks = [_block(0, "body", 0, 1200, parent_index=None),
              _block(1, "section", 0, 1200, parent_index=0)]
    index = 2
    y = 0
    for n in range(2):
        blocks.append(_block(index, "p", y, 20,
                             "Intro paragraph text that runs well past forty characters and continues for prose",
                             line_count=2, parent_index=1))
        index += 1
        host_top = y + 50
        host = _block(index, "x-card", host_top, 30, "", direct_text_len=0,
                      parent_index=1)
        if shadow_content:
            host["shadow_content"] = True
        index += 1
        blocks.append(host)
        heading_top = host_top + 38
        blocks.append(_block(index, "h2", heading_top, 30, f"Heading number {n}",
                             parent_index=1))
        index += 1
        blocks.append(_block(index, "p", heading_top + 70, 20, "Body paragraph",
                             parent_index=1))
        index += 1
        y += 180
    return {"rhythm_blocks": _link(blocks)}


def test_heading_rhythm_shadow_content_is_not_empty_space():
    assert len(check(shadow_content_fixture(True))) == 2
    assert check(shadow_content_fixture(False)) == []


def test_heading_rhythm_raw_border_width_counts_as_repeat_paint():
    snapshot = repeated_rows_fixture(painted=False)
    for item in snapshot["rhythm_blocks"]:
        if item["tag"] == "div" and item["parent_index"] == 1:
            item["border_top_width"] = 1
    assert check(snapshot) == []


def test_heading_rhythm_empty_box_raw_border_width_is_not_spacer():
    top = shadow_content_fixture(False)
    for item in top["rhythm_blocks"]:
        if item["tag"] == "x-card":
            item["border_top_width"] = 1
    assert len(check(top)) == 2

    import rendered_heading_rhythm
    bottom = shadow_content_fixture(False)
    by_index, children = rendered_heading_rhythm._prepare(bottom)
    host = next(idx for idx, item in by_index.items() if item["tag"] == "x-card")
    assert rendered_heading_rhythm._is_spacer(host, by_index, children)
    by_index[host]["border_bottom_width"] = 1
    assert not rendered_heading_rhythm._is_spacer(host, by_index, children)
