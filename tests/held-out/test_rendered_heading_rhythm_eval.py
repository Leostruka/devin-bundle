"""Held-out probes for rendered heading-rhythm thresholds."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_rendered_heading_rhythm import (
    check,
    chip_eyebrow_fixture,
    class_chain_repeated_rows_fixture,
    contents_spacer_fixture,
    hidden_minimum_fixture,
    landmark_boundary_fixture,
    media_separator_fixture,
    mismatched_repeated_rows_fixture,
    repeated_rows_fixture,
    shadow_content_fixture,
    same_fill_spacer_fixture,
    simple_fixture,
    split_wrapper_eyebrow_fixture,
    styled_eyebrow_fixture,
    touching_subtitle_fixture,
)


def test_crowded_threshold_requires_three_quarters_and_twelve_px_deficit():
    assert len(check(simple_fixture(count=2, above=28, below=40))) == 2
    assert check(simple_fixture(count=2, above=30, below=40, prose=False)) == []
    assert check(simple_fixture(count=2, above=29, below=40, prose=False)) == []
    assert check(simple_fixture(count=2, above=28, below=39, prose=False)) == []


def test_below_bounds_are_exclusive_in_practice():
    assert len(check(simple_fixture(count=2, above=6, below=6, prose=True))) == 2
    assert check(simple_fixture(count=2, above=5, below=5, prose=True)) == []
    assert len(check(simple_fixture(count=2, above=8, below=160))) == 2
    assert check(simple_fixture(count=2, above=8, below=161)) == []


def test_dark_only_canvas_erases_matching_fill_but_light_dark_does_not():
    dark = same_fill_spacer_fixture()
    for item in dark["rhythm_blocks"]:
        if item["tag"] == "body":
            item["color_scheme"] = "dark"
            item["background_color"] = "rgba(0, 0, 0, 0)"
        if item["tag"] == "div" and not item["text"]:
            item["background_color"] = "rgb(18, 18, 18)"
    assert check(dark) == []

    light = same_fill_spacer_fixture()
    for item in light["rhythm_blocks"]:
        if item["tag"] == "body":
            item["color_scheme"] = "light dark"
            item["background_color"] = "rgba(0, 0, 0, 0)"
        if item["tag"] == "div" and not item["text"]:
            item["background_color"] = "rgb(18, 18, 18)"
    assert len(check(light)) == 2


def test_wrapper_eyebrow_and_media_width_boundaries():
    assert check(split_wrapper_eyebrow_fixture()) == []
    assert len(check(media_separator_fixture(20))) == 2
    assert check(media_separator_fixture(500)) == []


def test_repeated_rows_require_paint_even_when_fill_matches_canvas():
    assert check(repeated_rows_fixture(painted=True)) == []
    assert len(check(repeated_rows_fixture(painted=False))) == 2


def test_eyebrow_chip_and_set_apart_boundaries():
    assert check(chip_eyebrow_fixture()) == []
    assert check(styled_eyebrow_fixture(font_style="italic")) == []
    assert check(styled_eyebrow_fixture(font_weight=100)) == []
    assert check(styled_eyebrow_fixture(color="rgb(120, 40, 200)")) == []
    assert len(check(styled_eyebrow_fixture())) == 2


def test_contents_spacer_is_space_but_control_is_content():
    assert len(check(contents_spacer_fixture("div"))) == 2
    assert check(contents_spacer_fixture("input")) == []


def test_hidden_headings_do_not_meet_page_minimum():
    assert check(hidden_minimum_fixture()) == []


def test_landmarks_do_not_introduce_heading_content():
    assert len(check(landmark_boundary_fixture("div", False))) == 3
    assert len(check(landmark_boundary_fixture("footer", False))) == 2
    assert len(check(landmark_boundary_fixture("nav", False))) == 2
    assert len(check(landmark_boundary_fixture("div", True))) == 2


def test_bottom_rule_inside_frame_is_not_separator_eval():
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


def test_structural_repeats_and_touching_subtitle_boundaries_eval():
    assert len(check(mismatched_repeated_rows_fixture())) == 2
    assert check(touching_subtitle_fixture(gap=2)) == []
    assert len(check(touching_subtitle_fixture(gap=3))) == 2


def test_repeat_class_chain_fallback_eval():
    assert check(class_chain_repeated_rows_fixture()) == []
    assert len(check(class_chain_repeated_rows_fixture(mismatch=True))) == 2


def test_shadow_content_is_not_empty_space_eval():
    assert len(check(shadow_content_fixture(True))) == 2
    assert check(shadow_content_fixture(False)) == []


def test_raw_border_width_counts_as_paint_eval():
    repeated = repeated_rows_fixture(painted=False)
    for item in repeated["rhythm_blocks"]:
        if item["tag"] == "div" and item["parent_index"] == 1:
            item["border_top_width"] = 1
    assert check(repeated) == []

    top = shadow_content_fixture(False)
    for item in top["rhythm_blocks"]:
        if item["tag"] == "x-card":
            item["border_top_width"] = 1
    assert len(check(top)) == 2
