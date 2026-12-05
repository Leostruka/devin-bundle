"""Precision contracts for rendered text-overflow suppressions."""
import os
import sys

EXT = os.path.join(os.path.dirname(__file__), "..", "extensions",
                   "design-intelligence")
sys.path.insert(0, EXT)


def _item(**overrides):
    item = {
        "index": 1, "parent_index": 0, "ancestor_indices": [0], "depth": 1,
        "selector": "div.copy", "tag": "div", "text": "long unwrapped copy",
        "scroll_width": 240, "client_width": 100,
        "rect": {"left": 0, "right": 100, "width": 100},
        "self_clip_x": True, "ancestor_clip_x": False,
        "self_scroll_x": False, "ancestor_scroll_x": False,
        "text_overflow": "clip", "text_indent": 0,
        "line_clamp": "none", "resize_animated": False,
    }
    item.update(overrides)
    return item


def _check(items):
    import rendered_checks
    return rendered_checks.check_text_overflow(
        {"viewport": {"width": 500}, "overflow_candidates": items}, "index.html")


def test_text_overflow_precision_suppressions_leave_ordinary_spill_flagged():
    ordinary = _item(index=1)
    findings = _check([ordinary])
    assert len(findings) == 1
    assert findings[0]["rule"] == "text-overflow"


def test_text_overflow_suppresses_screen_reader_only_one_pixel_box():
    item = _item(selector="span.sr-only", client_width=1,
                 rect={"left": 20, "right": 21, "width": 1})
    assert _check([item]) == []


def test_text_overflow_suppresses_line_clamp_and_image_replacement():
    clamp = _item(index=1, selector="div.clamp", line_clamp="2")
    replaced = _item(index=2, selector="a.image-replacement", text_indent=-9999)
    assert _check([clamp, replaced]) == []


def test_text_overflow_suppresses_author_clipped_code_but_not_viewport_edge_code():
    clipped = _item(index=1, selector="pre.excerpt", tag="pre")
    assert _check([clipped]) == []

    edge = _item(index=2, selector="pre.sample", tag="pre",
                 self_clip_x=False, ancestor_clip_x=False,
                 rect={"left": 430, "right": 500, "width": 70})
    findings = _check([edge])
    assert len(findings) == 1
    assert "viewport edge" in findings[0]["evidence"]


def test_text_overflow_suppresses_width_animation_mid_opening():
    item = _item(selector="div.typing", resize_animated=True)
    assert _check([item]) == []



def test_text_overflow_suppresses_text_pushed_below_vertical_clip():
    hidden = _item(self_clip_y=True, overflow_clip_margin=0,
                   rect={"left": 0, "right": 100, "top": 0, "bottom": 30, "width": 100},
                   text_rect={"left": 0, "right": 180, "top": 34, "bottom": 50})
    assert _check([hidden]) == []

    visible = _item(self_clip_y=True, overflow_clip_margin=0,
                    rect={"left": 0, "right": 100, "top": 0, "bottom": 30, "width": 100},
                    text_rect={"left": 0, "right": 180, "top": 20, "bottom": 36})
    assert len(_check([visible])) == 1


def test_text_overflow_flags_spill_running_into_next_box():
    item = _item(self_clip_x=False, ancestor_clip_x=False,
                 scroll_width=115, client_width=92,
                 rect={"left": 24, "right": 116, "top": 0, "bottom": 40, "width": 92},
                 direct_text_length=6,
                 text_rect={"left": 24, "right": 139, "top": 0, "bottom": 40},
                 next_sibling_rect={"left": 124, "right": 216, "top": 0, "bottom": 40})
    findings = _check([item])
    assert len(findings) == 1
    assert "next box" in findings[0]["evidence"]

    item["next_sibling_rect"]["left"] = 140
    assert _check([item]) == []



def test_collision_uses_direct_text_rect_not_absolute_child_scrollwidth():
    item = _item(self_clip_x=False, ancestor_clip_x=False,
                 scroll_width=184, client_width=24,
                 rect={"left": 384, "right": 408, "top": 0, "bottom": 21, "width": 24},
                 absolute_extent_right=568,
                 direct_text_length=3,
                 text_rect={"left": 384, "right": 408, "top": 0, "bottom": 21},
                 next_sibling_rect={"left": 412, "right": 470, "top": 0, "bottom": 21})
    assert _check([item]) == []


def test_fully_clipped_clip_path_text_does_not_collide():
    item = _item(self_clip_x=False, ancestor_clip_x=False,
                 scroll_width=625, client_width=160,
                 rect={"left": 384, "right": 544, "top": 0, "bottom": 20, "width": 160},
                 direct_text_length=89, clip_path="inset(50%)",
                 text_rect={"left": 384, "right": 1009, "top": 0, "bottom": 21},
                 next_sibling_rect={"left": 384, "right": 1225, "top": 0, "bottom": 21})
    assert _check([item]) == []



def test_text_overflow_flags_label_running_out_of_painted_button():
    item = _item(self_clip_x=False, ancestor_clip_x=False,
                 scroll_width=119, client_width=112,
                 rect={"left": 24, "right": 136, "top": 0, "bottom": 32, "width": 112},
                 direct_text_length=16,
                 text_rect={"left": 37, "right": 143, "top": 8, "bottom": 22},
                 padding_left=14, padding_right=14, font_size=12,
                 painted_edge=True)
    findings = _check([item])
    assert len(findings) == 1
    assert "painted box" in findings[0]["evidence"]

    item["text_rect"]["right"] = 132
    assert _check([item]) == []
    item["text_rect"]["right"] = 143
    item["painted_edge"] = False
    assert _check([item]) == []



def test_painted_box_harm_excludes_code_and_scroll_measured_free_space():
    base = dict(self_clip_x=False, ancestor_clip_x=False,
                scroll_width=119, client_width=112,
                rect={"left": 24, "right": 136, "top": 0, "bottom": 32, "width": 112},
                direct_text_length=16,
                text_rect={"left": 37, "right": 143, "top": 8, "bottom": 22},
                padding_left=14, padding_right=14, font_size=12,
                painted_edge=True)
    assert _check([_item(**base, tag="pre", code_context=True)]) == []
    wide = dict(base, scroll_width=271, client_width=140,
                rect={"left": 24, "right": 166, "top": 0, "bottom": 26, "width": 142},
                text_rect={"left": 35, "right": 272, "top": 4, "bottom": 20})
    assert _check([_item(**wide)]) == []



def test_absolute_child_does_not_hide_equally_overflowing_direct_text():
    item = _item(absolute_extent_right=240,
                 text_rect={"left": 0, "right": 240, "top": 0, "bottom": 20},
                 direct_text_length=20)
    assert len(_check([item])) == 1
