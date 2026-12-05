#!/usr/bin/env python3
"""Pure checks over a rendered-page capture snapshot.

R1 intentionally implements only high-signal browser rules. The checks are
pure functions so their precision can be tested without launching a browser.
"""
import re


def _finding(rule, path, line, evidence):
    return {"rule": rule, "file": path, "line": int(line or 1),
            "evidence": str(evidence)[:160]}


def check_script_error(snapshot, path):
    """Uncaught exceptions / script parse failures captured during load."""
    out = []
    seen = set()
    for err in snapshot.get("errors") or []:
        if not isinstance(err, dict):
            continue
        key = (err.get("kind"), err.get("message"), err.get("url"),
               err.get("line"), err.get("column"))
        if key in seen:
            continue
        seen.add(key)
        loc = err.get("url") or path
        line = int(err.get("line") or 0) + 1
        message = str(err.get("message") or "uncaught script error")
        out.append(_finding("script-error", loc, line, message))
    return out


def _polygon_points(value):
    match = re.match(r"polygon\((.*)\)\s*$", value.strip(), re.I | re.S)
    if not match:
        return []
    points = []
    for part in match.group(1).split(","):
        nums = re.findall(r"[-+]?\d*\.?\d+(?:e[-+]?\d+)?", part, re.I)
        if len(nums) >= 2:
            points.append((float(nums[0]), float(nums[1])))
    return points


def _clip_evidence(value):
    clip = " ".join(str(value or "").split())
    lower = clip.lower()
    if lower.startswith("path("):
        inner = clip[clip.find("(") + 1:clip.rfind(")")]
        if re.search(r"[cqsat]", inner, re.I):
            return "curved clip-path path() approximates an organic contour"
        return None
    if lower.startswith("polygon("):
        points = _polygon_points(clip)
        # Conservative R1: 8-point cut-corner geometry stays silent; ten or
        # more arbitrary vertices are unlikely to be deliberate simple geometry.
        if len(points) >= 10:
            return f"polygon clip-path has {len(points)} vertices"
    return None


def check_organic_clip_path(snapshot, path):
    out = []
    for item in snapshot.get("clip_paths") or []:
        if not isinstance(item, dict):
            continue
        evidence = _clip_evidence(item.get("clip_path"))
        if not evidence:
            continue
        selector = item.get("selector") or "element"
        out.append(_finding("organic-clip-path", path, 1,
                            f"{selector}: {evidence}"))
    return out


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _ancestor_chain(item, by_index):
    """Ancestor indexes, preferring the capture's complete DOM chain."""
    explicit = item.get("ancestor_indices")
    if isinstance(explicit, list):
        return [index for index in explicit
                if isinstance(index, int) and index >= 0]
    chain = []
    seen = set()
    parent = item.get("parent_index")
    while isinstance(parent, int) and parent >= 0 and parent not in seen:
        seen.add(parent)
        chain.append(parent)
        parent_item = by_index.get(parent)
        if not parent_item:
            break
        parent = parent_item.get("parent_index")
    return chain


def check_text_overflow(snapshot, path):
    """Horizontal content spill only when it plausibly causes user harm.

    Conservative R1b harm gates: a clipping container cuts the spill off, or
    the spilled content reaches outside the viewport. Deliberate scroll
    affordances and explicit ellipsis truncation explain the overflow and
    suppress duplicate ancestor reports.
    """
    candidates = [item for item in snapshot.get("overflow_candidates") or []
                  if isinstance(item, dict)]
    by_index = {item.get("index"): item for item in candidates
                if isinstance(item.get("index"), int)}
    viewport = snapshot.get("viewport") or {}
    viewport_width = _number(viewport.get("width"), 10**9)
    flagged = []
    suppressed = set()

    def suppress_ancestors(item):
        for ancestor in _ancestor_chain(item, by_index):
            suppressed.add(ancestor)

    ordered = sorted(candidates,
                     key=lambda i: (_number(i.get("depth")), _number(i.get("index"))),
                     reverse=True)
    for item in ordered:
        index = item.get("index")
        if isinstance(index, int) and index in suppressed:
            continue
        scroll_width = _number(item.get("scroll_width"))
        client_width = _number(item.get("client_width"))
        excess = scroll_width - client_width
        if scroll_width <= 0 or client_width <= 0 or excess < 4:
            continue
        deliberate = (bool(item.get("self_scroll_x"))
                      or bool(item.get("ancestor_scroll_x"))
                      or str(item.get("text_overflow") or "").lower() == "ellipsis")
        if deliberate:
            suppress_ancestors(item)
            continue
        clipped = bool(item.get("self_clip_x")) or bool(item.get("ancestor_clip_x"))
        rect = item.get("rect") or {}
        left = _number(rect.get("left"))
        content_right = left + scroll_width
        viewport_edge = content_right > viewport_width + 1 or left < -1
        if not clipped and not viewport_edge:
            continue
        harm = []
        if clipped:
            harm.append("clipped by overflow container")
        if viewport_edge:
            harm.append("reaches the viewport edge")
        excess_text = f"{excess:.0f}px" if excess == int(excess) else f"{excess:.1f}px"
        selector = item.get("selector") or "element"
        flagged.append(_finding(
            "text-overflow", path, 1,
            f"{selector}: horizontal content exceeds its container by {excess_text} and {' and '.join(harm)}"))
        suppress_ancestors(item)
    return flagged


def check_body_text_viewport_edge(snapshot, path):
    """Body copy closer to the viewport edge than the approved gutter.

    The check is deliberately geometrical and conservative: text-bearing
    blocks only, browser chrome/overlay contexts excluded, nested duplicates
    collapsed, and one aggregate finding per page.
    """
    blocks = [item for item in snapshot.get("text_blocks") or []
              if isinstance(item, dict)]
    by_index = {item.get("index"): item for item in blocks
                if isinstance(item.get("index"), int)}
    viewport = snapshot.get("viewport") or {}
    viewport_width = _number(viewport.get("width"))
    if viewport_width <= 0:
        return []
    threshold = 12 if viewport_width <= 480 else 16
    violations = []
    suppressed = set()

    ordered = sorted(blocks,
                     key=lambda i: (_number(i.get("depth")), _number(i.get("index"))),
                     reverse=True)
    for item in ordered:
        index = item.get("index")
        if isinstance(index, int) and index in suppressed:
            continue
        text = " ".join(str(item.get("text") or "").split())
        rect = item.get("rect") or {}
        width = _number(rect.get("width"))
        if (len(text) < 24 or _number(item.get("font_size")) < 12
                or width < 80 or item.get("excluded") or item.get("positioned")):
            continue
        left_gap = _number(rect.get("left"))
        right_gap = viewport_width - _number(rect.get("right"))
        sides = []
        if left_gap < threshold:
            sides.append("left")
        if right_gap < threshold:
            sides.append("right")
        if not sides:
            continue
        item = dict(item)
        item["_sides"] = sides
        item["_gap"] = min(left_gap, right_gap) if len(sides) == 2 else (
            left_gap if sides[0] == "left" else right_gap)
        violations.append(item)
        for ancestor in _ancestor_chain(item, by_index):
            suppressed.add(ancestor)

    if not violations:
        return []
    worst = min(violations, key=lambda item: (_number(item.get("_gap")),
                                              -_number(item.get("depth"))))
    count = len(violations)
    noun = "block" if count == 1 else "blocks"
    gap = _number(worst.get("_gap"))
    gap_text = f"{gap:.0f}px" if gap == int(gap) else f"{gap:.1f}px"
    sides = "/".join(worst.get("_sides") or [])
    selector = worst.get("selector") or "text block"
    return [_finding(
        "body-text-viewport-edge", path, 1,
        f"{count} body text {noun} within {gap_text} of the viewport edge; worst {selector} at the {sides} edge")]


RENDERED_CHECKS = {
    "script-error": check_script_error,
    "organic-clip-path": check_organic_clip_path,
    "text-overflow": check_text_overflow,
    "body-text-viewport-edge": check_body_text_viewport_edge,
}
