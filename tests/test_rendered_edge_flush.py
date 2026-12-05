"""Pure contracts for the rendered edge-flush-cards rule."""
import os
import sys

EXT = os.path.join(os.path.dirname(__file__), "..", "extensions",
                   "design-intelligence")
sys.path.insert(0, EXT)


def _card(selector, left, right, top=110, height=50, **overrides):
    item = {
        "index": 10, "selector": selector, "tag": "article", "display": "block",
        "rect": {"left": left, "right": right, "top": top, "bottom": top + height,
                 "width": right - left, "height": height},
        "rendered": True, "nearest_scroller_owner": True,
        "background_alpha": 1.0, "border_sides": 0,
    }
    item.update(overrides)
    return item


def _scroller(cards, **overrides):
    item = {
        "index": 2, "selector": "div.rail", "tag": "div", "overflow_x": "auto",
        "rect": {"left": 0, "right": 600, "top": 100, "bottom": 220,
                 "width": 600, "height": 120},
        "scroll_width": 1220, "client_width": 600, "scroll_left": 0, "client_left": 0,
        "paints_surface": True, "border_left": False, "border_right": False,
        "panel_ancestors": [], "cards": cards,
    }
    item.update(overrides)
    return item


def _snapshot(scroller, width=600):
    return {"viewport": {"width": width, "height": 800, "scroll_y": 0},
            "edge_scrollers": [scroller]}


def _right_cut_row():
    return [
        _card("article.first", 24, 604),
        _card("article.second", 24, 604, top=170),
        _card("article.next", 630, 1204),
    ]


def test_edge_flush_flags_cards_cut_at_right_clip_edge():
    import rendered_checks
    findings = rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(_right_cut_row())), "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "edge-flush-cards"
    assert "2 cards flush against the right edge" in findings[0]["evidence"]
    assert "-4px gap" in findings[0]["evidence"]
    assert "article.first" in findings[0]["evidence"] or "article.second" in findings[0]["evidence"]
    assert "severity" not in findings[0]


def test_edge_flush_rejects_symmetric_insets_and_deep_peek():
    import rendered_checks
    even = [
        _card("article.first", 24, 576),
        _card("article.next", 624, 1176),
    ]
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(_right_cut_row()[:0] + even)), "index.html") == []

    peek = [
        _card("article.first", 24, 284),
        _card("article.second", 296, 556),
        _card("article.peek", 568, 828),
    ]
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(peek)), "index.html") == []


def test_edge_flush_rejects_plain_content_lone_box_and_table_parts():
    import rendered_checks
    plain = [
        _card("div.first", 24, 604, background_alpha=0.0),
        _card("div.next", 630, 1204, background_alpha=0.0),
    ]
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(plain)), "index.html") == []

    lone = [_card("article.only", 24, 604)]
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(lone)), "index.html") == []

    table = [
        _card("th.first", 0, 200, tag="th"),
        _card("th.next", 200, 400, tag="th"),
    ]
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(table)), "index.html") == []


def test_edge_flush_unpainted_page_gutter_suppresses_only_uncut_edges():
    import rendered_checks
    scroller = _scroller([
        _card("article.first", 20, 260),
        _card("article.next", 272, 512),
    ], rect={"left": 16, "right": 374, "top": 100, "bottom": 220,
             "width": 358, "height": 120},
        client_width=358, scroll_width=900, paints_surface=False)
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(scroller, width=390), "index.html") == []

    scroller["paints_surface"] = True
    assert len(rendered_checks.check_edge_flush_cards(
        _snapshot(scroller, width=390), "index.html")) == 1

    scroller["paints_surface"] = False
    scroller["cards"][0]["rect"].update({"left": 6, "width": 254})
    findings = rendered_checks.check_edge_flush_cards(
        _snapshot(scroller, width=390), "index.html")
    assert len(findings) == 1
    assert "left edge" in findings[0]["evidence"]


def test_edge_flush_panel_edge_counts_as_painted_edge():
    import rendered_checks
    scroller = _scroller([
        _card("article.first", 20, 260),
        _card("article.next", 272, 512),
    ], rect={"left": 16, "right": 374, "top": 100, "bottom": 220,
             "width": 358, "height": 120},
        client_width=358, scroll_width=900, paints_surface=False,
        panel_ancestors=[{"delta_left": 0, "delta_right": 0,
                          "painted": False, "border_left": True, "border_right": True}])
    findings = rendered_checks.check_edge_flush_cards(
        _snapshot(scroller, width=390), "index.html")
    assert len(findings) == 1


def test_edge_flush_requires_scroller_geometry_owned_cards_and_row():
    import rendered_checks
    cards = _right_cut_row()
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(cards, scroll_left=5)), "index.html") == []
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(cards, scroll_width=607)), "index.html") == []
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(cards, rect={"left": 0, "right": 100, "top": 100,
                                         "bottom": 220, "width": 100, "height": 120},
                            client_width=100)), "index.html") == []

    nested = [dict(card, nearest_scroller_owner=False) for card in cards]
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(nested)), "index.html") == []

    stacked = [_card("article.first", 24, 604),
               _card("article.second", 24, 604, top=170)]
    assert rendered_checks.check_edge_flush_cards(
        _snapshot(_scroller(stacked)), "index.html") == []


def test_edge_flush_registered_in_rendered_checks():
    import rendered_checks
    assert "edge-flush-cards" in rendered_checks.RENDERED_CHECKS


def test_capture_snapshot_payload_preserves_edge_scrollers():
    import rendered_capture
    payload = rendered_capture._snapshot_payload(
        "file:///index.html", [], {"edge_scrollers": [{"selector": "div.rail"}]})
    assert payload["edge_scrollers"] == [{"selector": "div.rail"}]
