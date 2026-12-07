"""Pure rendered text-occlusion check."""


def _finding(rule, path, line, evidence):
    return {"rule": rule, "file": path, "line": int(line or 1),
            "evidence": str(evidence)[:160]}


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def check_text_occlusion(snapshot, path):
    """Text painted under an unrelated opaque box or overlapping text run.

    The browser capture performs the viewport-bound elementFromPoint probe;
    this pure check applies conservative coverage thresholds and upstream
    suppressions for line-box bleed and same-SVG decorative units.
    """
    findings = []
    seen_victims = set()
    for probe in snapshot.get("occlusion_probes") or []:
        if not isinstance(probe, dict):
            continue
        total = _number(probe.get("sample_total"))
        occluded = _number(probe.get("occluded_count"))
        if total <= 0 or occluded <= 0:
            continue
        victim_key = probe.get("victim_index")
        if victim_key is None:
            victim_key = probe.get("victim_selector")
        if victim_key in seen_victims:
            continue
        kind = str(probe.get("occluder_kind") or "box").lower()
        if kind == "text":
            if probe.get("same_svg"):
                continue
            if not probe.get("victim_layered") and not probe.get("occluder_layered"):
                continue
        threshold = 0.45 if kind == "text" else 0.30
        fraction = occluded / total
        if fraction < threshold:
            continue
        seen_victims.add(victim_key)
        percent = int(fraction * 100 + 0.5)
        victim = probe.get("victim_selector") or "text"
        text = " ".join(str(probe.get("victim_text") or "").split())[:24]
        occluder = probe.get("occluder_selector") or "overlapping element"
        cover = "overlapping text" if kind == "text" else "an opaque element"
        label = f'{victim} "{text}"' if text else victim
        findings.append(_finding(
            "text-occlusion", path, 1,
            f"{label} is {percent}% covered by {cover} ({occluder})"))

    for probe in snapshot.get("occlusion_structures") or []:
        if not isinstance(probe, dict):
            continue
        victim_key = probe.get("victim_index")
        if victim_key is None:
            victim_key = probe.get("victim_selector")
        if victim_key in seen_victims:
            continue
        kind = str(probe.get("kind") or "").lower()
        victim = probe.get("victim_selector") or "text"
        text = " ".join(str(probe.get("victim_text") or "").split())[:24]
        label = f'{victim} "{text}"' if text else victim
        if kind == "headline-card":
            overlap_x = _number(probe.get("overlap_x"))
            overlap_y = _number(probe.get("overlap_y"))
            line_height = _number(probe.get("line_height"))
            victim_width = _number(probe.get("victim_width"))
            if (overlap_x < 8 or line_height <= 0
                    or overlap_y < 0.5 * line_height
                    or probe.get("center_inside_card")
                    or victim_width <= 0 or overlap_x > 0.5 * victim_width):
                continue
            card = probe.get("card_selector") or "opaque card"
            seen_victims.add(victim_key)
            findings.append(_finding(
                "text-occlusion", path, 1,
                f"{label} overhangs {card} by {int(overlap_x + 0.5)}px - the headline and the card collide"))
        elif kind == "inline-leak":
            height = _number(probe.get("rendered_height"))
            line_height = _number(probe.get("line_height"))
            padding = _number(probe.get("padding_vertical"))
            width = _number(probe.get("rendered_width"), 12.0)
            if (padding < 24 or width < 12 or height < 24
                    or line_height <= 0 or height < 2.2 * line_height):
                continue
            overlap = probe.get("overlap_selector")
            suffix = f" onto {overlap}" if overlap else ""
            seen_victims.add(victim_key)
            findings.append(_finding(
                "text-occlusion", path, 1,
                f"{victim} is an inline element whose opaque fill leaks {int(height + 0.5)}px past its line{suffix}"))
    return findings
