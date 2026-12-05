"""Held-out acceptance probes for rendered edge-flush-cards."""
from pathlib import Path
import sys

EXT = Path(__file__).resolve().parents[2] / "extensions" / "design-intelligence"
if str(EXT) not in sys.path:
    sys.path.insert(0, str(EXT))


def _card(left, right, **overrides):
    item = {
        "selector": "article.card", "tag": "article", "display": "block",
        "rect": {"left": left, "right": right, "top": 20, "bottom": 90,
                 "width": right - left, "height": 70},
        "rendered": True, "nearest_scroller_owner": True,
        "background_alpha": 1.0, "border_sides": 0,
    }
    item.update(overrides)
    return item


def _scroller(cards, **overrides):
    item = {
        "selector": "div.rail", "tag": "div", "overflow_x": "auto",
        "rect": {"left": 0, "right": 500, "top": 0, "bottom": 100,
                 "width": 500, "height": 100},
        "scroll_width": 900, "client_width": 500, "scroll_left": 0, "client_left": 0,
        "paints_surface": True, "border_left": False, "border_right": False,
        "panel_ancestors": [], "cards": cards,
    }
    item.update(overrides)
    return item


def _check(scroller, width=500):
    import rendered_checks
    return rendered_checks.check_edge_flush_cards(
        {"viewport": {"width": width, "height": 800, "scroll_y": 0},
         "edge_scrollers": [scroller]}, "eval.html")


def test_edge_flush_right_gap_boundaries_are_conservative():
    row = [_card(24, 508), _card(530, 1000)]
    assert len(_check(_scroller(row))) == 1
    row[0]["rect"].update({"right": 492, "width": 468})
    assert _check(_scroller(row)) == []
    row[0]["rect"].update({"right": 524, "width": 500})
    assert _check(_scroller(row)) == []
    row[0]["rect"].update({"right": 523, "width": 499})
    assert len(_check(_scroller(row))) == 1


def test_edge_flush_gutter_suppression_uses_12_to_48px_range():
    def row_at(left):
        return [_card(left + 4, left + 244), _card(left + 256, left + 510)]

    def scroller_at(left, cards):
        return _scroller(cards, client_width=350, scroll_width=800,
                         paints_surface=False,
                         rect={"left": left, "right": left + 350, "top": 0,
                               "bottom": 100, "width": 350, "height": 100})

    assert _check(scroller_at(16, row_at(16)), width=390) == []
    assert len(_check(scroller_at(8, row_at(8)), width=390)) == 1


def test_edge_flush_card_painting_can_use_two_border_sides():
    row = [_card(24, 508, background_alpha=0.0, border_sides=2),
           _card(530, 1000, background_alpha=0.0, border_sides=2)]
    assert len(_check(_scroller(row))) == 1
    row[0]["border_sides"] = 1
    assert _check(_scroller(row)) == []


def test_edge_flush_negative_cut_is_primary_even_inside_page_gutter():
    cards = [_card(6, 260), _card(272, 510)]
    scroller = _scroller(cards, client_width=350, scroll_width=800,
                         paints_surface=False,
                         rect={"left": 16, "right": 366, "top": 0, "bottom": 100,
                               "width": 350, "height": 100})
    findings = _check(scroller, width=390)
    assert len(findings) == 1
    assert "severity" not in findings[0]
