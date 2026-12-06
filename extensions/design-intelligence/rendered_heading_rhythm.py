"""Pure rendered heading-rhythm check.

Conservative DOM-geometry port of the upstream browser rule. It implements
the central upstream oracle and its major suppression boundaries; ambiguous
paint/repeat cases stand down rather than guessing.
"""

MIN_VIOLATIONS = 2
CARD_EXEMPT_HEIGHT = 200.0
MAX_BELOW_PX = 160.0
MIN_DEFICIT_PX = 12.0
EVEN_SLACK_PX = 0.5
EYEBROW_FOLD_MAX_PX = 64.0
TOUCH_GAP_PX = 2.0
MEDIA_TAGS = {"img", "picture", "video", "canvas", "svg", "iframe"}
CONTROL_TAGS = {"input", "textarea", "select", "button", "meter", "progress"}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


def _parse_rgba(value):
    text = str(value or "").strip()
    if not (text.startswith("rgb(") or text.startswith("rgba(")):
        return None
    try:
        inside = text[text.index("(") + 1:text.rindex(")")]
        parts = [part.strip() for part in inside.replace("/", ",").split(",")]
        if len(parts) < 3:
            return None
        red, green, blue = (float(parts[i].rstrip("%")) for i in range(3))
        alpha = float(parts[3]) if len(parts) > 3 and parts[3] else 1.0
        return red, green, blue, alpha
    except (ValueError, IndexError):
        return None


def _canvas_color(item, by_index):
    scheme = ""
    current = item
    seen = set()
    while current is not None:
        scheme = str(current.get("color_scheme") or scheme)
        if scheme:
            break
        parent = current.get("parent_index")
        if parent is None or int(parent) not in by_index or int(parent) in seen:
            break
        seen.add(int(parent))
        current = by_index[int(parent)]
    words = set(scheme.lower().split())
    if "dark" in words and "light" not in words:
        return (18.0, 18.0, 18.0, 1.0)
    return (255.0, 255.0, 255.0, 1.0)


def _background_differs(item, by_index):
    color = _parse_rgba(item.get("background_color"))
    if color is None or color[3] <= 0.05:
        return False
    backdrop = _canvas_color(item, by_index)
    parent = item.get("parent_index")
    seen = set()
    while parent is not None and int(parent) in by_index and int(parent) not in seen:
        seen.add(int(parent))
        parent_item = by_index[int(parent)]
        if parent_item.get("edge_image_band"):
            return True
        paint = _parse_rgba(parent_item.get("background_color"))
        if paint is not None and paint[3] > 0.05:
            backdrop = paint
            break
        parent = parent_item.get("parent_index")
    differs = (abs(color[0] - backdrop[0]) > 2.0
               or abs(color[1] - backdrop[1]) > 2.0
               or abs(color[2] - backdrop[2]) > 2.0
               or abs(color[3] - backdrop[3]) > 0.02)
    if differs:
        return True
    return color[3] < 0.98 and backdrop[3] < 0.98


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _finding(path, evidence):
    return {"rule": "heading-rhythm", "file": path, "line": 1,
            "evidence": str(evidence)[:160]}


def _text(item):
    return " ".join(str(item.get("text") or "").split())


def _visible_flow(item):
    rect = item.get("rect") or {}
    return (item.get("display") != "none"
            and item.get("visibility") != "hidden"
            and _num(item.get("opacity"), 1.0) > 0.05
            and item.get("position") not in {"absolute", "fixed", "sticky"}
            and _num(rect.get("width")) >= 1.0
            and _num(rect.get("height")) >= 1.0)


def _overlaps_x(a, b):
    return min(_num(a.get("right")), _num(b.get("right"))) - max(
        _num(a.get("left")), _num(b.get("left"))) >= 8.0


def _paints_edge_raw(item, side):
    if item.get("display") == "contents":
        return False
    if item.get("paints_top" if side == "top" else "paints_bottom"):
        return True
    color = _parse_rgba(item.get("background_color"))
    if color is not None and color[3] > 0.05:
        return True
    if item.get("edge_image_band") or item.get("edge_shadow"):
        return True
    if _num(item.get("border_top_width" if side == "top" else "border_bottom_width")) > 0.0:
        return True
    return bool(item.get("edge_border_top" if side == "top" else "edge_border_bottom"))


def _draws_edge(item, side, by_index):
    if item.get("display") == "contents":
        return False
    border_width = _num(item.get(
        "border_top_width" if side == "top" else "border_bottom_width"))
    if side == "top" and (border_width > 0.0 or item.get("edge_border_top") or item.get("edge_image_band") or item.get("edge_shadow")):
        return True
    if side == "bottom" and (border_width > 0.0 or item.get("edge_border_bottom") or item.get("edge_shadow")):
        return True
    color = _parse_rgba(item.get("background_color"))
    if color is not None:
        return color[3] > 0.05 and _background_differs(item, by_index)
    return bool(item.get("paints_top" if side == "top" else "paints_bottom"))


def _paints_any(item, by_index):
    return (_draws_edge(item, "top", by_index) or _draws_edge(item, "bottom", by_index)
            or bool(item.get("edge_image_band")))


def _prepare(snapshot):
    blocks = [item for item in snapshot.get("rhythm_blocks") or []
              if isinstance(item, dict) and item.get("index") is not None]
    by_index = {int(item["index"]): item for item in blocks}
    children = {}
    for item in blocks:
        parent = item.get("parent_index")
        if parent is not None and int(parent) in by_index:
            children.setdefault(int(parent), []).append(int(item["index"]))
    for ids in children.values():
        ids.sort(key=lambda idx: (_num((by_index[idx].get("rect") or {}).get("top")), idx))
    return by_index, children


def _rendered_children(idx, by_index, children):
    return [child for child in children.get(idx, [])
            if _visible_flow(by_index[child])]


def _is_spacer(idx, by_index, children, depth=4, seeing=None):
    item = by_index[idx]
    tag = str(item.get("tag") or "").lower()
    if _text(item) or tag in MEDIA_TAGS or tag in CONTROL_TAGS:
        return False
    if item.get("media_self") or item.get("has_media") or item.get("has_control"):
        return False
    if item.get("shadow_content"):
        return False
    if tag == "hr" or _paints_any(item, by_index):
        return False
    seeing = set(seeing or ()) | {idx}
    kids = [child for child in _rendered_children(idx, by_index, children)
            if child not in seeing]
    return not kids or (depth > 0 and all(
        _is_spacer(child, by_index, children, depth - 1, seeing) for child in kids))


def _flow_box(idx, rect, from_end, pick, by_index, children, depth=0):
    if depth > 12:
        return None
    item = by_index.get(idx)
    if not item:
        return None
    if item.get("display") == "contents":
        kids = list(children.get(idx, []))
        if from_end:
            kids.reverse()
        for child in kids:
            found = _flow_box(child, rect, from_end, pick, by_index, children, depth + 1)
            if found is not None and not _is_spacer(found, by_index, children):
                return found
        return None
    if not _visible_flow(item):
        return None
    box = item.get("rect") or {}
    return idx if pick(box) and _overlaps_x(box, rect) else None


def _sibling(idx, key, by_index):
    value = by_index.get(idx, {}).get(key)
    return int(value) if value is not None else None


def _content_bottom(idx, by_index, children, depth=0):
    item = by_index[idx]
    rect = item.get("rect") or {}
    bottom = _num(rect.get("bottom"))
    tag = str(item.get("tag") or "").lower()
    if _paints_edge_raw(item, "bottom") or tag in MEDIA_TAGS or depth >= 8:
        return bottom
    kids = [child for child in _rendered_children(idx, by_index, children)
            if not _is_spacer(child, by_index, children)]
    if not kids:
        return bottom - max(0.0, _num(item.get("padding_bottom")))
    lowest = max(kids, key=lambda child: _num((by_index[child].get("rect") or {}).get("bottom")))
    return min(_content_bottom(lowest, by_index, children, depth + 1), bottom)


def _edge_below(hidx, by_index, children, body_index):
    hrect = by_index[hidx].get("rect") or {}
    pick = lambda rect: _num(rect.get("top")) >= _num(hrect.get("bottom")) - 2.0
    node = hidx
    for _ in range(64):
        nearest = None
        sib = _sibling(node, "next_index", by_index)
        while sib is not None:
            found = _flow_box(sib, hrect, False, pick, by_index, children)
            if found is not None and not _is_spacer(found, by_index, children):
                top = _num((by_index[found].get("rect") or {}).get("top"))
                if nearest is None or top < nearest[0]:
                    nearest = (top, found)
            sib = _sibling(sib, "next_index", by_index)
        if nearest:
            if node != hidx and _side_landmark(by_index[nearest[1]]):
                return None
            return nearest
        parent = by_index[node].get("parent_index")
        if parent is None or int(parent) not in by_index or int(parent) == body_index:
            return None
        parent = int(parent)
        pitem = by_index[parent]
        if (pitem.get("display") != "contents"
                and (_draws_edge(pitem, "bottom", by_index) or _repeats(parent, hidx, by_index, children))):
            return None
        if _main_landmark(pitem):
            return None
        node = parent
    return None


def _edge_above(hidx, start_idx, top, by_index, children, body_index):
    hrect = by_index[hidx].get("rect") or {}
    pick = lambda rect: _num(rect.get("bottom")) <= top + 2.0
    node = start_idx
    inset = 0.0 if _paints_edge_raw(by_index[start_idx], "top") else max(
        0.0, _num(by_index[start_idx].get("padding_top")))
    for _ in range(64):
        nearest = None
        sib = _sibling(node, "previous_index", by_index)
        while sib is not None:
            found = _flow_box(sib, hrect, True, pick, by_index, children)
            if found is not None and not _is_spacer(found, by_index, children):
                bottom = _content_bottom(found, by_index, children)
                if nearest is None or bottom > nearest[0]:
                    nearest = (bottom, found)
            sib = _sibling(sib, "previous_index", by_index)
        if nearest:
            return nearest[0] - inset, nearest[1]
        parent = by_index[node].get("parent_index")
        if parent is None or int(parent) not in by_index or int(parent) == body_index:
            return None
        parent = int(parent)
        pitem = by_index[parent]
        if (_draws_edge(pitem, "top", by_index)
                or (_paints_edge_raw(pitem, "top") and _repeats(parent, hidx, by_index, children))):
            return None
        node = parent
    return None


def _main_landmark(item):
    role = str(item.get("role") or "").lower().split()
    return item.get("tag") == "main" or "main" in role


def _side_landmark(item):
    role = str(item.get("role") or "").lower().split()
    return (item.get("tag") in {"footer", "nav", "aside", "header"}
            or bool(set(role) & {"contentinfo", "navigation", "complementary", "banner"}))


def _class_name(item):
    return str(item.get("class_name") or item.get("class") or "")


def _dom_children(idx, children):
    return sorted(children.get(idx, []))


def _shape_children(idx, by_index, children):
    out = []
    for child in _dom_children(idx, children):
        item = by_index[child]
        rect = item.get("rect") or {}
        if (item.get("display") != "none"
                and item.get("position") not in {"absolute", "fixed"}
                and _num(rect.get("width")) >= 1.0
                and _num(rect.get("height")) >= 1.0):
            out.append(child)
    return out


def _shape_tokens(idx, by_index, children):
    tokens = []
    budget = 24

    def walk(current, depth):
        nonlocal budget
        tokens.append(str(by_index[current].get("tag") or "").lower())
        if depth == 0:
            return
        kids = _shape_children(current, by_index, children)
        if not kids:
            return
        for child in kids:
            if budget == 0:
                tokens.append("+")
                break
            budget -= 1
            walk(child, depth - 1)

    walk(idx, 3)
    return tokens


def _shape_similarity(a, b):
    if not a and not b:
        return 1.0
    remaining = list(b)
    shared = 0
    for token in a:
        try:
            remaining.remove(token)
            shared += 1
        except ValueError:
            pass
    total = len(a) + len(b)
    return 2.0 * shared / total if total else 0.0


def _heading_path(row_idx, hidx, by_index, children):
    path = []
    current = hidx
    for _ in range(24):
        if current == row_idx:
            break
        parent = by_index[current].get("parent_index")
        if parent is None or int(parent) not in by_index:
            break
        parent = int(parent)
        siblings = _dom_children(parent, children)
        try:
            child_index = siblings.index(current)
        except ValueError:
            child_index = 0
        item = by_index[current]
        path.append((str(item.get("tag") or "").lower(), _class_name(item), child_index))
        current = parent
    return path


def _holds_heading_alike(row_idx, path, by_index, children):
    if not path:
        return False
    current = row_idx
    for tag, _class, child_index in reversed(path):
        siblings = _dom_children(current, children)
        if child_index >= len(siblings):
            current = None
            break
        candidate = siblings[child_index]
        if str(by_index[candidate].get("tag") or "").lower() != tag:
            current = None
            break
        current = candidate
    if current is not None:
        return True
    heading_tag = path[0][0]
    expected = [(tag, class_name) for tag, class_name, _ in path]
    for item in _subtree(row_idx, by_index, children, limit=400):
        candidate = int(item.get("index"))
        if candidate == row_idx or str(item.get("tag") or "").lower() != heading_tag:
            continue
        candidate_path = _heading_path(row_idx, candidate, by_index, children)
        if [(tag, class_name) for tag, class_name, _ in candidate_path] == expected:
            return True
    return False


def _repeats(idx, hidx, by_index, children):
    item = by_index.get(idx, {})
    tag = str(item.get("tag") or "").lower()
    if not tag:
        return False
    shape_cache = {}

    def shape(index):
        if index not in shape_cache:
            shape_cache[index] = _shape_tokens(index, by_index, children)
        return shape_cache[index]

    path = _heading_path(idx, hidx, by_index, children)
    row_shape = shape(idx)

    def lays_out(sib):
        other = by_index[sib]
        rect = other.get("rect") or {}
        return (other.get("display") != "none"
                and other.get("position") not in {"absolute", "fixed"}
                and _num(rect.get("width")) >= 1.0
                and _num(rect.get("height")) >= 1.0
                and not _is_spacer(sib, by_index, children))

    def alike(sib):
        other = by_index.get(sib)
        return bool(other
                    and str(other.get("tag") or "").lower() == tag
                    and _holds_heading_alike(sib, path, by_index, children)
                    and _shape_similarity(row_shape, shape(sib)) >= 0.7)

    sib = _sibling(idx, "previous_index", by_index)
    while sib is not None:
        if lays_out(sib):
            if alike(sib):
                return True
            break
        sib = _sibling(sib, "previous_index", by_index)
    sib = _sibling(idx, "next_index", by_index)
    while sib is not None:
        if lays_out(sib):
            return alike(sib)
        sib = _sibling(sib, "next_index", by_index)
    return False


def _has_words(item):
    if "direct_text_len" in item:
        return _num(item.get("direct_text_len")) >= 2
    return len(_text(item)) >= 2


def _closing_text(idx, by_index, children, depth=0):
    item = by_index[idx]
    tag = str(item.get("tag") or "").lower()
    if tag in MEDIA_TAGS or _draws_edge(item, "bottom", by_index) or depth >= 12:
        return None
    if _has_words(item):
        return idx
    kids = [child for child in _rendered_children(idx, by_index, children)
            if not _is_spacer(child, by_index, children)]
    if not kids:
        return None
    lowest = max(kids, key=lambda child: _num((by_index[child].get("rect") or {}).get("bottom")))
    return _closing_text(lowest, by_index, children, depth + 1)


def _ends_in_prose(block_idx, hidx, text_size, by_index, children):
    text_idx = _closing_text(block_idx, by_index, children)
    if text_idx is None:
        return False
    item = by_index[text_idx]
    if item.get("tag") in HEADING_TAGS:
        return False
    size = _num(item.get("font_size"), 16.0)
    heading_size = _num(by_index[hidx].get("font_size"), 16.0)
    if size >= heading_size or size > text_size * 1.25:
        return False
    if len(_text(item)) < 80:
        return False
    heading_width = _num((by_index[hidx].get("rect") or {}).get("width"))
    if _num((item.get("rect") or {}).get("width")) < heading_width * 0.5:
        return False
    return _num(item.get("line_count"), 0) >= 2


def _block_separates(idx, by_index, children):
    item = by_index[idx]
    tag = str(item.get("tag") or "").lower()
    rect = item.get("rect") or {}
    if tag == "hr" or _num(rect.get("height")) <= 4.0:
        return True
    parts = _subtree(idx, by_index, children)
    media_parts = [part for part in parts
                   if str(part.get("tag") or "").lower() in MEDIA_TAGS or part.get("media_self")]
    if not _text(item) and media_parts:
        return True
    if item.get("has_media") and not media_parts:
        return True
    current = idx
    framed = False
    for _ in range(8):
        part = by_index.get(current)
        if part is None:
            break
        prect = part.get("rect") or {}
        ptag = str(part.get("tag") or "").lower()
        width = _num(prect.get("width"))
        root_width = _num(rect.get("width"))
        framed = framed or any(_num(part.get(f"border_{side}_width")) > 0.0
                               for side in ("top", "left", "right"))
        if (not framed and _num(part.get("border_bottom_width")) > 0.0
                and width >= root_width * 0.9):
            return True
        if (ptag in MEDIA_TAGS or part.get("media_self")) and width >= root_width * 0.5:
            return True
        if ptag in HEADING_TAGS:
            return True
        bottom = _num(rect.get("bottom"))
        next_current = None
        for child in reversed(children.get(current, [])):
            citem = by_index[child]
            crect = citem.get("rect") or {}
            if (citem.get("display") != "none"
                    and _num(crect.get("width")) >= 1.0
                    and _num(crect.get("height")) >= 1.0
                    and _num(crect.get("bottom")) >= bottom - 2.0):
                next_current = child
                break
        if next_current is None:
            break
        current = next_current
    return False


def _text_size(idx, by_index, children, depth=0):
    item = by_index[idx]
    if _has_words(item) or depth >= 8:
        return _num(item.get("font_size"), 16.0)
    for child in children.get(idx, []):
        if _has_words(by_index[child]):
            return _num(by_index[child].get("font_size"), 16.0)
        size = _text_size(child, by_index, children, depth + 1)
        if size:
            return size
    return _num(item.get("font_size"), 16.0)


def _last_contents_box(idx, by_index, children, depth=0):
    if depth > 6:
        return None
    for child in reversed(children.get(idx, [])):
        item = by_index[child]
        rect = item.get("rect") or {}
        if item.get("display") == "contents":
            found = _last_contents_box(child, by_index, children, depth + 1)
            if found is not None:
                return found
        elif _num(rect.get("width")) >= 1 and _num(rect.get("height")) >= 1:
            return child
    return None


def _previous_box(idx, by_index, children):
    sib = _sibling(idx, "previous_index", by_index)
    while sib is not None:
        item = by_index[sib]
        rect = item.get("rect") or {}
        if item.get("display") == "contents":
            found = _last_contents_box(sib, by_index, children)
            if found is not None:
                return found
        elif (item.get("display") != "none"
              and _num(rect.get("width")) >= 1 and _num(rect.get("height")) >= 1):
            return sib
        sib = _sibling(sib, "previous_index", by_index)
    return None


def _subtree(idx, by_index, children, limit=40):
    out = []
    stack = [idx]
    while stack and len(out) < limit:
        current = stack.pop()
        out.append(current)
        stack.extend(reversed(children.get(current, [])))
    return [by_index[item] for item in out if item in by_index]


def _colors_differ(a, b):
    ca = _parse_rgba(a.get("color"))
    cb = _parse_rgba(b.get("color"))
    if ca is None or cb is None:
        return False
    return (abs(ca[0] - cb[0]) >= 32.0 or abs(ca[1] - cb[1]) >= 32.0
            or abs(ca[2] - cb[2]) >= 32.0 or abs(ca[3] - cb[3]) >= 0.25)


def _is_italic(item):
    style = str(item.get("font_style") or "").lower()
    return style.startswith("italic") or style.startswith("oblique")


def _set_apart(line, heading, words, by_index):
    parent = line.get("parent_index")
    if parent is None or int(parent) not in by_index:
        return False
    container = by_index[int(parent)]
    if len(_text(line)) > 40 or not words.get("one_line"):
        return False
    if _colors_differ(words, container) and _colors_differ(words, heading):
        return True
    if _is_italic(words) and not _is_italic(container) and not _is_italic(heading):
        return True
    weight = _num(words.get("font_weight"))
    around = _num(container.get("font_weight"))
    return bool(weight and around and weight <= around - 300.0)


def _reads_as_eyebrow(item, heading, text_size, opens_group, by_index, children):
    idx = int(item.get("index"))
    heading_width = _num((heading.get("rect") or {}).get("width"))
    line_width = _num((item.get("rect") or {}).get("width"))
    span = max(heading_width, line_width)
    for part in _subtree(idx, by_index, children):
        prect = part.get("rect") or {}
        part_width = _num(prect.get("width"))
        if (_paints_edge_raw(part, "bottom") and part_width >= 1.0
                and part_width < span * 0.6 and _text(part)):
            return True
        if not _has_words(part):
            continue
        size = _num(part.get("font_size"), 16.0)
        if size > _num(heading.get("font_size"), 16.0):
            continue
        if size < text_size * 0.92 or part.get("text_transform") == "uppercase":
            return True
        if _num(part.get("letter_spacing")) >= 0.5:
            return True
        letters = [c for c in str(part.get("direct_text") or _text(part)) if c.isalpha()]
        if len(letters) >= 3 and all(c.isupper() for c in letters):
            return True
        if opens_group and _set_apart(item, heading, part, by_index):
            return True
    return False


def _cluster_top(hidx, below, text_size, by_index, children):
    heading = by_index[hidx]
    rect = heading.get("rect") or {}
    top_el = hidx
    top = _num(rect.get("top"))
    cursor = hidx
    folded = 0
    while folded < 3:
        sib = _previous_box(cursor, by_index, children)
        if sib is None:
            parent = by_index[cursor].get("parent_index")
            if parent is None or int(parent) not in by_index:
                break
            parent = int(parent)
            pitem = by_index[parent]
            if pitem.get("tag") == "body":
                break
            prect = pitem.get("rect") or {}
            starts_with_cluster = (pitem.get("display") == "contents"
                                   or (abs(_num(prect.get("top")) - top) <= 1.0
                                       and not _paints_edge_raw(pitem, "top")))
            if not starts_with_cluster:
                break
            cursor = parent
            continue
        if _is_spacer(sib, by_index, children):
            cursor = sib
            continue
        item = by_index[sib]
        if not _visible_flow(item) or not _overlaps_x(item.get("rect") or {}, rect):
            break
        sr = item.get("rect") or {}
        gap = top - _num(sr.get("bottom"))
        text_len = len(_text(item))
        if gap < 0 or _num(sr.get("height")) > 60 or not text_len or text_len > 80:
            break
        if item.get("tag") in HEADING_TAGS:
            break
        opens_group = _previous_box(sib, by_index, children) is None
        wide = gap >= 28.0
        if wide and not (opens_group and gap < below and gap <= EYEBROW_FOLD_MAX_PX):
            break
        subtitle = (not wide and opens_group and gap <= TOUCH_GAP_PX
                    and _num(item.get("font_size"), 16.0) <= _num(heading.get("font_size"), 16.0)
                    and bool(item.get("one_line")))
        if not subtitle and not _reads_as_eyebrow(item, heading, text_size, opens_group, by_index, children):
            break
        top_el = sib
        top = _num(sr.get("top"))
        cursor = sib
        folded += 1
    return top_el, top


def _heading_runs_in(hidx, by_index):
    heading = by_index[hidx]
    if heading.get("display") != "inline":
        return False
    if (_num(heading.get("inline_following_text_len")) >= 20
            and heading.get("inline_following_text_overlap")):
        return True
    sib = _sibling(hidx, "next_index", by_index)
    while sib is not None:
        item = by_index[sib]
        if item.get("display") != "none" and _text(item):
            rect = item.get("rect") or {}
            hrect = heading.get("rect") or {}
            return (str(item.get("display") or "").startswith("inline")
                    and _num(rect.get("top")) < _num(hrect.get("bottom"))
                    and len(_text(item)) >= 20)
        sib = _sibling(sib, "next_index", by_index)
    return False


def _inside_small_card(hidx, by_index, body_index):
    parent = by_index[hidx].get("parent_index")
    while parent is not None and int(parent) in by_index and int(parent) != body_index:
        item = by_index[int(parent)]
        rect = item.get("rect") or {}
        if _paints_any(item, by_index) and _num(rect.get("height")) < CARD_EXEMPT_HEIGHT:
            return True
        parent = item.get("parent_index")
    return False


def check_heading_rhythm(snapshot, path):
    """Crowded rendered headings, reported only when a page repeats the pattern."""
    by_index, children = _prepare(snapshot)
    if not by_index:
        return []
    body_index = next((idx for idx, item in by_index.items() if item.get("tag") == "body"), None)
    if body_index is None:
        body_index = next((idx for idx, item in by_index.items()
                           if item.get("parent_index") is None), None)
    body_size = _num((by_index.get(body_index) or {}).get("font_size"), 16.0)
    candidates = []
    for hidx, heading in by_index.items():
        tag = str(heading.get("tag") or "").lower()
        if tag not in {"h2", "h3", "h4"}:
            continue
        if not _visible_flow(heading) or not heading.get("rendered", True):
            continue
        if heading.get("clipped_out"):
            continue
        if _heading_runs_in(hidx, by_index):
            continue
        parent = heading.get("parent_index")
        quoted = False
        while parent is not None and int(parent) in by_index:
            if by_index[int(parent)].get("tag") in {"blockquote", "q"}:
                quoted = True
                break
            parent = by_index[int(parent)].get("parent_index")
        if quoted or len(_text(heading)) < 3 or _paints_edge_raw(heading, "top"):
            continue
        rect = heading.get("rect") or {}
        below_edge = _edge_below(hidx, by_index, children, body_index)
        if not below_edge:
            continue
        below_top, below_idx = below_edge
        text_size = max(body_size, _text_size(below_idx, by_index, children))
        raw_below = _num(below_top) - _num(rect.get("bottom"))
        start_idx, top = _cluster_top(hidx, raw_below, text_size, by_index, children)
        above_edge = _edge_above(hidx, start_idx, top, by_index, children, body_index)
        if not above_edge or _inside_small_card(hidx, by_index, body_index):
            continue
        above_bottom, above_idx = above_edge
        above = max(0.0, top - above_bottom)
        below = max(0.0, raw_below)
        if below < 6.0 or below > MAX_BELOW_PX:
            continue
        crowded = above < below * 0.75 and below - above >= MIN_DEFICIT_PX
        even_under_prose = (not crowded and above <= below + EVEN_SLACK_PX
                            and _ends_in_prose(above_idx, hidx, text_size, by_index, children))
        if (crowded or even_under_prose) and not _block_separates(above_idx, by_index, children):
            candidates.append((hidx, tag, _text(heading)[:60], above, below))
    if len(candidates) < MIN_VIOLATIONS:
        return []
    count = len(candidates)
    return [_finding(
        path,
        f'{tag} "{text}" has {round(above)}px above vs {round(below)}px below — it reads as bound to the block above ({count} headings on page)')
        for _hidx, tag, text, above, below in candidates]
