#!/usr/bin/env python3
"""check-tool-categories.py - validate the tool-category registry.

ISSUE-07 pilot gate: the registry is data, not a tool adoption decision.
It proves every extension has exactly one explicit category and that the
code-graph pilot carries reproducible benchmark references. Stdlib only,
offline, read-only. Exit 0 when valid, 2 when invalid or unreadable.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "tool-categories.json"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
STATUSES = {"pilot", "provisional", "registered"}
VERDICTS = {
    "unreviewed", "incumbent-pending-review", "maintain", "complement",
    "substitute", "retire", "defer",
}
CATEGORY_REQUIRED = ("purpose", "status", "extensions", "verdict")
PILOT_REQUIRED = (
    "incumbents", "alternatives", "food_sources", "gold_corpus", "benchmark",
    "review_cadence_days", "last_review_at", "next_review_at", "human_arbitration",
)


def _strings(value):
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def _category_errors(cid, category):
    errors = []
    if not SLUG.fullmatch(cid):
        errors.append(f"invalid category id: {cid}")
    if not isinstance(category, dict):
        return [f"{cid}: category must be an object"]
    for field in CATEGORY_REQUIRED:
        if field not in category:
            errors.append(f"{cid}: missing required field {field}")
    if not isinstance(category.get("purpose"), str) or not category.get("purpose"):
        errors.append(f"{cid}: purpose must be non-empty text")
    if category.get("status") not in STATUSES:
        errors.append(f"{cid}: invalid status {category.get('status')}")
    if category.get("verdict") not in VERDICTS:
        errors.append(f"{cid}: invalid verdict {category.get('verdict')}")
    if not _strings(category.get("extensions")):
        errors.append(f"{cid}: extensions must be a list of non-empty strings")
    return errors


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _reference_target_errors(label, item, root):
    errors = []
    source = item.get("source")
    path = item.get("path")
    if source is None and path is None:
        errors.append(f"{label} must declare source or path")
    for key, value in (("source", source), ("path", path)):
        if value is not None and not _text(value):
            errors.append(f"{label}.{key} must be non-empty text")
    if _text(path) and not (root / path).exists():
        errors.append(f"{label} missing on disk: {path}")
    if path is None and _text(source) and "://" not in source and not (root / source).exists():
        errors.append(f"{label} missing on disk: {source}")
    return errors


def _reference_list_errors(field, items, root):
    label = f"code-graph: {field}"
    if not isinstance(items, list) or not items:
        return [f"{label} must be a non-empty list"]
    errors = []
    for index, item in enumerate(items):
        item_label = f"{label}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_label} must be an object")
            continue
        if not _text(item.get("id")):
            errors.append(f"{item_label}.id must be non-empty text")
        if not _text(item.get("notes")):
            errors.append(f"{item_label}.notes must be non-empty text")
        errors.extend(_reference_target_errors(item_label, item, root))
    return errors


def _gold_corpus_errors(items, root):
    label = "code-graph: gold_corpus"
    if not isinstance(items, list) or not items:
        return [f"{label} must be a non-empty list"]
    errors = []
    for index, item in enumerate(items):
        item_label = f"{label}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_label} must be an object")
            continue
        if not _text(item.get("why_exemplary")):
            errors.append(f"{item_label}.why_exemplary must be non-empty text")
        if not isinstance(item.get("approved"), bool):
            errors.append(f"{item_label}.approved must be a boolean")
        errors.extend(_reference_target_errors(item_label, item, root))
    return errors


def _pilot_errors(category, root):
    errors = []
    for field in PILOT_REQUIRED:
        if field not in category:
            errors.append(f"code-graph: missing pilot field {field}")
    if category.get("extensions") != ["code-graph"]:
        errors.append("code-graph: pilot must cover exactly the code-graph extension")
    if category.get("review_cadence_days") != 180:
        errors.append("code-graph: review_cadence_days must be 180 for the pilot")
    incumbents = category.get("incumbents")
    if not _strings(incumbents) or not incumbents:
        errors.append("code-graph: incumbents must be a non-empty list of paths")
    else:
        for incumbent in incumbents:
            if not (root / incumbent).exists():
                errors.append(f"code-graph: incumbents missing on disk: {incumbent}")
    errors.extend(_reference_list_errors("alternatives", category.get("alternatives"), root))
    errors.extend(_reference_list_errors("food_sources", category.get("food_sources"), root))
    errors.extend(_gold_corpus_errors(category.get("gold_corpus"), root))
    bench = category.get("benchmark")
    if not isinstance(bench, dict):
        errors.append("code-graph: benchmark must be an object")
        return errors
    for key in ("path", "harness", "latest_report"):
        value = bench.get(key)
        if not isinstance(value, str) or not value:
            errors.append(f"code-graph: benchmark.{key} must be a path string")
        elif not (root / value).is_file():
            errors.append(f"code-graph: benchmark.{key} missing on disk: {value}")
    tests = bench.get("tests")
    if not _strings(tests) or not tests:
        errors.append("code-graph: benchmark.tests must list test files")
    else:
        for test in tests:
            if not (root / test).is_file():
                errors.append(f"code-graph: benchmark test missing on disk: {test}")
    if not _text(bench.get("oracle")):
        errors.append("code-graph: benchmark.oracle must be non-empty text")
    parsed_dates = {}
    for key in ("last_review_at", "next_review_at"):
        value = category.get(key)
        try:
            parsed = date.fromisoformat(value) if isinstance(value, str) else None
        except ValueError:
            parsed = None
        parsed_dates[key] = parsed
        if parsed is None:
            errors.append(f"code-graph: {key} must be an ISO date")
    last = parsed_dates["last_review_at"]
    following = parsed_dates["next_review_at"]
    if last is not None and following is not None and following <= last:
        errors.append("code-graph: next_review_at must be after last_review_at")
    arbitration = category.get("human_arbitration")
    if not isinstance(arbitration, dict):
        errors.append("code-graph: human_arbitration must be an object")
    else:
        for key in ("pending", "criterion_lessons", "decisions"):
            if not isinstance(arbitration.get(key), list):
                errors.append(f"code-graph: human_arbitration.{key} must be a list")
    return errors


def validate(data, extension_dirs, root):
    """Return validation errors for parsed registry data."""
    errors = []
    if not isinstance(data, dict):
        return ["registry root must be a JSON object"]
    if data.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    categories = data.get("categories")
    if not isinstance(categories, dict) or not categories:
        errors.append("categories must be a non-empty object")
        return errors

    seen = {}
    for cid, category in categories.items():
        errors.extend(_category_errors(cid, category))
        if not isinstance(category, dict) or not _strings(category.get("extensions")):
            continue
        for extension in category["extensions"]:
            if extension in seen:
                errors.append(
                    f"duplicate category coverage: {extension} in {seen[extension]} and {cid}"
                )
            seen.setdefault(extension, cid)

    known = set(extension_dirs)
    for extension, cid in sorted(seen.items()):
        if extension not in known:
            errors.append(f"unknown extension in category {cid}: {extension}")
    missing = sorted(known - set(seen))
    if missing:
        errors.append("missing category coverage: " + ", ".join(missing))

    pilot = categories.get("code-graph")
    if not isinstance(pilot, dict):
        errors.append("missing code-graph pilot category")
    elif pilot.get("status") == "pilot":
        errors.extend(_pilot_errors(pilot, Path(root)))
    else:
        errors.append("code-graph: status must be pilot")
    return errors


def main():
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"FAIL tool-categories unreadable: {exc}")
        return 2
    extensions = sorted(path.name for path in (ROOT / "extensions").iterdir() if path.is_dir())
    errors = validate(data, extensions, ROOT)
    if errors:
        print("FAIL tool-categories")
        for error in errors:
            print("  " + error)
        return 2
    print(f"OK tool-categories: {len(extensions)} extension(s), {len(data['categories'])} categories")
    return 0


if __name__ == "__main__":
    sys.exit(main())
