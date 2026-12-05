"""Held-out probes for rendered text-overflow precision gates."""
from pathlib import Path
import sys

EXT = Path(__file__).resolve().parents[2] / "extensions" / "design-intelligence"
if str(EXT) not in sys.path:
    sys.path.insert(0, str(EXT))


def _item(**overrides):
    item = {
        "index": 1, "parent_index": 0, "ancestor_indices": [0], "depth": 1,
        "selector": "div.copy", "tag": "div", "text": "held-out unwrapped copy",
        "scroll_width": 240, "client_width": 100,
        "rect": {"left": 0, "right": 100, "width": 100},
        "self_clip_x": True, "ancestor_clip_x": False,
        "self_scroll_x": False, "ancestor_scroll_x": False,
        "text_overflow": "clip", "text_indent": 0,
        "line_clamp": "none", "resize_animated": False,
    }
    item.update(overrides)
    return item


def _check(item):
    import rendered_checks
    return rendered_checks.check_text_overflow(
        {"viewport": {"width": 500}, "overflow_candidates": [item]}, "eval.html")


def test_image_replacement_indent_must_reach_past_the_box():
    assert _check(_item(text_indent=-100)) == []
    assert len(_check(_item(text_indent=-99))) == 1


def test_line_clamp_requires_positive_clamp_not_none_or_zero():
    assert _check(_item(line_clamp="3")) == []
    assert len(_check(_item(line_clamp="0"))) == 1
    assert len(_check(_item(line_clamp="none"))) == 1


def test_one_pixel_screen_reader_gate_does_not_hide_normal_boxes():
    assert _check(_item(client_width=1, rect={"left": 0, "right": 1, "width": 1})) == []
    assert len(_check(_item(client_width=2, rect={"left": 0, "right": 2, "width": 2}))) == 1


def test_author_clipped_code_gate_is_tag_scoped():
    assert _check(_item(tag="code", selector="code.sample")) == []
    assert len(_check(_item(tag="div", selector="div.sample"))) == 1



def test_collision_gate_requires_direct_text_and_real_overlap():
    item = _item(self_clip_x=False, ancestor_clip_x=False,
                 scroll_width=115, client_width=92,
                 rect={"left": 24, "right": 116, "top": 0, "bottom": 40, "width": 92},
                 direct_text_length=6,
                 text_rect={"left": 24, "right": 139, "top": 0, "bottom": 40},
                 next_sibling_rect={"left": 124, "right": 216, "top": 0, "bottom": 40})
    assert len(_check(item)) == 1
    item["direct_text_length"] = 0
    assert _check(item) == []



def test_painted_box_gate_requires_content_and_border_crossing():
    base = dict(self_clip_x=False, ancestor_clip_x=False,
                scroll_width=119, client_width=112,
                rect={"left": 24, "right": 136, "top": 0, "bottom": 32, "width": 112},
                direct_text_length=16,
                padding_left=14, padding_right=14, font_size=12,
                painted_edge=True)
    inside_border = _item(**base, text_rect={"left": 37, "right": 135, "top": 8, "bottom": 22})
    assert _check(inside_border) == []
    past_border = _item(**base, text_rect={"left": 37, "right": 140, "top": 8, "bottom": 22})
    assert len(_check(past_border)) == 1
