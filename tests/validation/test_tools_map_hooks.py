"""TOOLS-MAP.md hooks table must name every inner module of each consolidated
entry point, and every entry point must appear as a table row.

Companion to test_hooks_pipeline_doc.py — TOOLS-MAP drifted behind the
pipeline doc (git-diff-stat, token-saver, rl-resume-detect, permission-gate
were missing from its rows).
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOC = os.path.join(ROOT, ".devin", "docs", "TOOLS-MAP.md")

AGGREGATORS = (
    "pre-exec-guard.py", "pre-write-guard.py", "post-exec.py",
    "user-prompt.py", "session-start.py", "stop-guard.py",
)


def _inner_modules(entry):
    src = open(os.path.join(ROOT, "scripts", entry), encoding="utf-8").read()
    return {m[:-3] for m in re.findall(r"'([a-z0-9_\-]+\.py)'", src)
            if m != "_hookrun.py"}


def _doc():
    return open(DOC, encoding="utf-8").read()


def test_every_aggregator_inner_module_named():
    doc = _doc()
    for ep in AGGREGATORS:
        missing = {m for m in _inner_modules(ep) if m not in doc}
        assert not missing, f"{ep}: inner modules absent from TOOLS-MAP: {sorted(missing)}"


def test_every_entry_point_is_a_row():
    doc = _doc()
    hooks_src = open(os.path.join(ROOT, "hooks.v1.json"), encoding="utf-8").read()
    entry_points = set(re.findall(r'scripts/([A-Za-z0-9_\-]+\.py)', hooks_src))
    missing = {ep for ep in entry_points if ep not in doc}
    assert not missing, f"entry points absent from TOOLS-MAP: {sorted(missing)}"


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
    doc = _doc()
    failures = []
    for (event, entry), matcher in sorted(_hook_matchers().items()):
        row = next((line for line in doc.splitlines()
                    if line.startswith("| ") and f"`{entry}`" in line), "")
        escaped = matcher.replace("|", r"\|")
        if event not in row or f"`{escaped}`" not in row:
            failures.append(f"{entry}: expected {event} matcher {matcher}")
    assert not failures, "TOOLS-MAP matcher drift: " + "; ".join(failures)


def test_inner_modules_are_not_rows_for_consolidated_matchers():
    for line in _doc().splitlines():
        assert not line.startswith("| PostToolUse | `^exec$` | `dep-audit-gate.py`"), \
            "dep-audit-gate is routed inside post-exec-guard, not a direct hook row"


if __name__ == "__main__":
    sys.exit(__import__("pytest").main([__file__, "-q"]))
