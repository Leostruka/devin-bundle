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


RENDERED_CHECKS = {
    "script-error": check_script_error,
    "organic-clip-path": check_organic_clip_path,
}
