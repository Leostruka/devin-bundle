"""HOOKS-PIPELINE.md must match hooks.v1.json + the entry points' inner lists.

Drift guard: entry points have been added before without updating the doc
(file-size-guard, memory-post-edit) and the README arithmetic went stale.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _entry_points():
    s = open(os.path.join(ROOT, "hooks.v1.json"), encoding="utf-8").read()
    return set(re.findall(r'scripts/([A-Za-z0-9_\-]+\.py)', s))


def _doc_rows():
    doc = open(os.path.join(ROOT, ".devin", "docs", "HOOKS-PIPELINE.md"),
               encoding="utf-8").read()
    return set(re.findall(r'^\|\s*`([a-z0-9_\-]+\.py)`', doc, re.M))


def _inner_lists(entry):
    src = open(os.path.join(ROOT, "scripts", entry), encoding="utf-8").read()
    return set(re.findall(r"'([a-z0-9_\-]+\.py)'", src))


def test_doc_covers_every_entry_point():
    missing = _entry_points() - _doc_rows()
    assert not missing, f"entry points absent from HOOKS-PIPELINE table: {sorted(missing)}"


def test_inner_modules_exist_on_disk():
    for ep in _entry_points():
        for mod in _inner_lists(ep):
            if mod in ("_hookrun.py",):
                continue
            path = os.path.join(ROOT, "scripts", mod)
            assert os.path.exists(path), f"{ep} references missing inner module {mod}"


def _hook_matchers():
    data = json.load(open(os.path.join(ROOT, "hooks.v1.json"), encoding="utf-8"))
    rows = {}
    for event, groups in data.items():
        for group in groups:
            matcher = group.get("matcher")
            if not matcher:
                continue
            for hook in group.get("hooks", []):
                command = hook.get("command", "")
                match = re.search(r"scripts/([A-Za-z0-9_\-]+\.py)", command)
                if match:
                    rows[(event, match.group(1))] = matcher
    return rows


def test_doc_matcher_cells_match_hooks_json():
    doc = open(os.path.join(ROOT, ".devin", "docs", "HOOKS-PIPELINE.md"),
               encoding="utf-8").read()
    failures = []
    for (event, entry), matcher in sorted(_hook_matchers().items()):
        row = next((line for line in doc.splitlines()
                    if line.startswith("| `") and f"`{entry}`" in line), "")
        escaped = matcher.replace("|", r"\|")
        if event not in row or f"`{escaped}`" not in row:
            failures.append(f"{entry}: expected {event} matcher {matcher}")
    assert not failures, "HOOKS-PIPELINE matcher drift: " + "; ".join(failures)


if __name__ == "__main__":
    sys.exit(__import__("pytest").main([__file__, "-q"]))
