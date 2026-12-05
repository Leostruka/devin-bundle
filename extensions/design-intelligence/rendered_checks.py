#!/usr/bin/env python3
"""Pure checks over a rendered-page capture snapshot.

R1 intentionally implements only high-signal browser rules. The checks are
pure functions so their precision can be tested without launching a browser.
"""
import re
import unicodedata


def _finding(rule, path, line, evidence, severity=None):
    finding = {"rule": rule, "file": path, "line": int(line or 1),
               "evidence": str(evidence)[:160]}
    if severity:
        finding["severity"] = severity
        if severity == "advisory":
            finding["advisory"] = True
    return finding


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
    positioned = [item for item in snapshot.get("positioned_children") or []
                  if isinstance(item, dict)]
    flagged = []
    suppressed = set()

    def absolute_child_explains(item, excess):
        for child in positioned:
            if child.get("position") != "absolute":
                continue
            same_index = (isinstance(item.get("index"), int)
                          and child.get("clip_index") == item.get("index"))
            same_selector = (child.get("clip_selector")
                             and child.get("clip_selector") == item.get("selector"))
            if not same_index and not same_selector:
                continue
            rect = child.get("rect") or {}
            clip = child.get("clip_rect") or {}
            right_overhang = _number(rect.get("right")) - _number(clip.get("right"))
            left_overhang = _number(clip.get("left")) - _number(rect.get("left"))
            if max(right_overhang, left_overhang, 0) + 2 >= excess:
                return True
        return False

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
        if absolute_child_explains(item, excess):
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


def check_clipped_overflow_container(snapshot, path):
    """Visible absolutely-positioned content cut by a clipping ancestor."""
    findings = []
    seen_containers = set()
    for item in snapshot.get("positioned_children") or []:
        if not isinstance(item, dict):
            continue
        if item.get("hidden") or item.get("position") != "absolute":
            continue
        semantic = (str(item.get("text") or "").strip()
                    or bool(item.get("interactive"))
                    or str(item.get("role") or "").strip())
        if not semantic:
            continue
        rect = item.get("rect") or {}
        clip = item.get("clip_rect") or {}
        if not rect or not clip:
            continue
        sides = []
        if _number(rect.get("left")) < _number(clip.get("left")) - 1:
            sides.append("left")
        if _number(rect.get("right")) > _number(clip.get("right")) + 1:
            sides.append("right")
        if _number(rect.get("top")) < _number(clip.get("top")) - 1:
            sides.append("top")
        if _number(rect.get("bottom")) > _number(clip.get("bottom")) + 1:
            sides.append("bottom")
        if not sides:
            continue
        container_key = item.get("clip_index") or item.get("clip_selector") or "unknown"
        if container_key in seen_containers:
            continue
        seen_containers.add(container_key)
        selector = item.get("selector") or "positioned child"
        clip_selector = item.get("clip_selector") or "clipping container"
        findings.append(_finding(
            "clipped-overflow-container", path, 1,
            f"{selector}: absolutely-positioned content extends past the {'/'.join(sides)} edge of {clip_selector}"))
    return findings


def _compact_number(value):
    return f"{value:.2f}".rstrip("0").rstrip(".")


def check_buried_raster(snapshot, path):
    """Raster material hidden by near-zero opacity or an opaque wash.

    Exact zero opacity is deliberately ignored: it is often an intentional
    state machine or preload hook, while small non-zero values are the classic
    compliance-token pattern. Opacity animations are also suppressed because a
    load-time snapshot cannot tell a fade-in from a buried raster.
    """
    findings = []
    for item in snapshot.get("raster_candidates") or []:
        if not isinstance(item, dict):
            continue
        rect = item.get("rect") or {}
        width = _number(rect.get("width"), _number(rect.get("right")) - _number(rect.get("left")))
        height = _number(rect.get("height"), _number(rect.get("bottom")) - _number(rect.get("top")))
        if width <= 0 or height <= 0:
            continue
        selector = item.get("selector") or "raster"
        opacity = _number(item.get("effective_opacity"), 1.0)
        if (not item.get("opacity_animated")) and 0 < opacity <= 0.05:
            findings.append(_finding(
                "buried-raster", path, 1,
                f"{selector}: effective opacity {_compact_number(opacity)} makes the raster invisible"))
            continue

        layers = [layer for layer in item.get("background_layers") or []
                  if isinstance(layer, dict)]
        image_below = False
        wash_alpha = None
        for layer in layers:
            layer_type = layer.get("type")
            if layer_type == "gradient":
                alpha_min = _number(layer.get("alpha_min"), 0.0)
                if alpha_min >= 0.9 and wash_alpha is None:
                    wash_alpha = alpha_min
                continue
            if layer_type == "image" and wash_alpha is not None:
                image_below = True
        if image_below and wash_alpha is not None:
            findings.append(_finding(
                "buried-raster", path, 1,
                f"{selector}: gradient wash with minimum alpha {_compact_number(wash_alpha)} covers the background image"))
    return findings


def _line_widths(item):
    rects = [rect for rect in item.get("line_rects") or []
             if isinstance(rect, dict) and _number(rect.get("width")) > 0
             and _number(rect.get("height")) > 0]
    if not rects:
        return None
    rects.sort(key=lambda rect: (_number(rect.get("top")), _number(rect.get("left"))))
    widest = max(rects, key=lambda rect: _number(rect.get("width")))
    wide_left = _number(widest.get("left"))
    wide_right = _number(widest.get("right"), wide_left + _number(widest.get("width")))
    for rect in rects:
        left = _number(rect.get("left"))
        right = _number(rect.get("right"), left + _number(rect.get("width")))
        if right <= wide_left or left >= wide_right:
            return None
    return [_number(rect.get("width"), _number(rect.get("right")) - _number(rect.get("left")))
            for rect in rects]


def _rendered_text_len(text):
    return sum(
        1 for ch in str(text or "").strip()
        if not unicodedata.combining(ch) and unicodedata.category(ch) != "Cf")


def _words(text):
    cleaned = str(text or "").replace("\u00ad", "").replace("\u200b", "")
    return [word for word in cleaned.split() if word]


def _authored_line_breaks(item):
    white_space = str(item.get("white_space") or "").lower()
    return (white_space.startswith("pre") or white_space == "nowrap"
            or bool(item.get("has_break")) or bool(item.get("has_non_phrasing")))


def _wraps_with(item, value):
    for key in ("text_wrap_style", "text_wrap"):
        tokens = str(item.get(key) or "").lower().split()
        if value in tokens:
            return True
    return False


def _share_a_row(first, second):
    if not isinstance(first, dict) or not isinstance(second, dict):
        return False
    overlap = min(_number(first.get("bottom")), _number(second.get("bottom"))) - max(
        _number(first.get("top")), _number(second.get("top")))
    shorter = min(_number(first.get("height")), _number(second.get("height")))
    return shorter > 0 and overlap > shorter / 2


def _is_cjk(text):
    return any("\u3040" <= ch <= "\u30ff" or "\u3400" <= ch <= "\u9fff" or
               "\uf900" <= ch <= "\ufaff" for ch in str(text or ""))


def check_straggler(snapshot, path):
    """Advisory note when one rendered word is alone on the final line."""
    findings = []
    tags = {"p", "li", "dd", "blockquote", "figcaption"}
    for item in snapshot.get("line_blocks") or []:
        if not isinstance(item, dict) or str(item.get("tag") or "").lower() not in tags:
            continue
        if item.get("hidden") or item.get("clipped") or _authored_line_breaks(item):
            continue
        if _wraps_with(item, "pretty"):
            continue
        widths = _line_widths(item)
        if not widths or len(widths) < 2:
            continue
        if len(widths) <= 3 and _wraps_with(item, "balance"):
            continue
        widest = max(widths)
        last = widths[-1]
        if widest <= 0 or last > widest * 0.4:
            continue
        words = _words(item.get("text"))
        if len(words) < 3 or _is_cjk(" ".join(words)):
            continue
        if item.get("mixed_face") or item.get("has_atomic_inline"):
            continue
        text_len = _rendered_text_len(item.get("text"))
        chars_per_px = text_len / sum(widths) if sum(widths) > 0 else 0
        if widest * chars_per_px < 30:
            continue
        rects = item.get("last_word_rects") or []
        if len(rects) != 2 or _share_a_row(rects[0], rects[1]):
            continue
        percent = round(last / widest * 100)
        selector = item.get("selector") or item.get("tag") or "text block"
        word = words[-1].replace('"', "'")
        findings.append(_finding(
            "straggler", path, 1,
            f'{selector}: "{word}" alone on the last of {len(widths)} lines ({percent}% of the measure)',
            severity="advisory"))
    return findings


def _rect_parts(rect):
    rect = rect if isinstance(rect, dict) else {}
    left = _number(rect.get("left"))
    top = _number(rect.get("top"))
    width = _number(rect.get("width"), _number(rect.get("right")) - left)
    height = _number(rect.get("height"), _number(rect.get("bottom")) - top)
    right = _number(rect.get("right"), left + width)
    bottom = _number(rect.get("bottom"), top + height)
    return left, top, right, bottom, width, height


def _round_half_up(value):
    return int(value + 0.5)


def check_first_viewport_column_overflow(snapshot, path):
    """One opening-section column runs far past the fold beside a short sibling."""
    findings = []
    viewport = snapshot.get("viewport") if isinstance(snapshot.get("viewport"), dict) else {}
    vw = _number(viewport.get("width")) or 1280.0
    vh = _number(viewport.get("height")) or 800.0
    scroll_y = _number(viewport.get("scroll_y"))
    for container in snapshot.get("layout_columns") or []:
        if not isinstance(container, dict):
            continue
        display = str(container.get("display") or "").lower()
        if not re.search(r"(^|inline-)(grid|flex)$", display):
            continue
        rect = container.get("rect")
        left, top, _right, bottom, width, height = _rect_parts(rect)
        if width < 0.5 * vw:
            continue
        page_top = top + scroll_y
        page_bottom = page_top + height
        if page_top >= vh * 0.9 or page_bottom <= vh:
            continue

        columns = []
        for child in container.get("columns") or []:
            if not isinstance(child, dict):
                continue
            child_display = str(child.get("display") or "").lower()
            if child_display == "none":
                continue
            position = str(child.get("position") or "").lower()
            if position in {"absolute", "fixed"}:
                continue
            role_tokens = str(child.get("role") or "").lower().split()
            if (position == "sticky" or str(child.get("tag") or "").lower() == "nav"
                    or "navigation" in role_tokens or "tablist" in role_tokens
                    or child.get("link_list_rail") or child.get("wrapped_rail")):
                continue
            cleft, ctop, cright, _cbottom, cwidth, cheight = _rect_parts(child.get("rect"))
            width_share = cwidth / width if width > 0 else 0
            if width_share < 0.25 or width_share > 0.9 or cheight < 40:
                continue
            content_height = _number(child.get("content_height"))
            if content_height < 1:
                continue
            columns.append({
                "top": ctop, "left": cleft, "right": cright,
                "content_height": content_height,
            })
        if len(columns) < 2:
            continue
        columns.sort(key=lambda col: col["content_height"], reverse=True)
        tall = columns[0]
        siblings = [
            col for col in columns[1:]
            if not (tall["left"] < col["right"] - 1.0 and col["left"] < tall["right"] - 1.0)
            and abs(tall["top"] - col["top"]) <= 0.25 * vh
        ]
        if not siblings:
            continue
        shortest = min(siblings, key=lambda col: col["content_height"])
        if tall["content_height"] <= vh * 1.4 or shortest["content_height"] > vh:
            continue
        selector = container.get("selector") or "opening section"
        tall_percent = _round_half_up(tall["content_height"] / vh * 100)
        short_percent = _round_half_up(shortest["content_height"] / vh * 100)
        findings.append(_finding(
            "first-viewport-column-overflow", path, 1,
            f"{selector}: one column running {tall_percent}% of the viewport tall while a sibling fits in {short_percent}%"))
    return findings


def check_unbalanced_heading(snapshot, path):
    """Advisory note for a short heading tail line.

    Mirrors the upstream oracle conservatively: two or three rendered lines,
    tail below 35 percent of the line above, at least three words, no authored
    breaks, no clipping, and no narrow-column false positive unless mixed or
    atomic content makes character estimates unreliable.
    """
    findings = []
    for item in snapshot.get("line_blocks") or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("tag") or "").lower() not in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            continue
        if item.get("hidden") or item.get("clipped") or _authored_line_breaks(item):
            continue
        if _wraps_with(item, "balance"):
            continue
        widths = _line_widths(item)
        if not widths or len(widths) < 2 or len(widths) > 3:
            continue
        tail = widths[-1]
        above = widths[-2]
        if above <= 0 or tail >= above * 0.35:
            continue
        words = _words(item.get("text"))
        if len(words) < 3:
            continue
        if not item.get("mixed_face") and not item.get("has_atomic_inline"):
            widest = max(widths)
            text_len = _rendered_text_len(item.get("text"))
            chars_per_px = text_len / sum(widths) if sum(widths) > 0 else 0
            if widest * chars_per_px < 20:
                continue
        percent = round(tail / above * 100)
        selector = item.get("selector") or item.get("tag") or "heading"
        findings.append(_finding(
            "unbalanced-heading", path, 1,
            f"{selector}: last of {len(widths)} lines is {percent}% as wide as the line above",
            severity="advisory"))
    return findings


RENDERED_CHECKS = {
    "script-error": check_script_error,
    "organic-clip-path": check_organic_clip_path,
    "buried-raster": check_buried_raster,
    "text-overflow": check_text_overflow,
    "body-text-viewport-edge": check_body_text_viewport_edge,
    "clipped-overflow-container": check_clipped_overflow_container,
    "unbalanced-heading": check_unbalanced_heading,
    "straggler": check_straggler,
    "first-viewport-column-overflow": check_first_viewport_column_overflow,
}
