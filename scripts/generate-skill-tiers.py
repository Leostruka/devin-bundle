#!/usr/bin/env python3
"""Generate the compact uncurated-skill escape hatch in SKILL-TIERS.md.

The curated fast path remains hand-maintained. This script owns only the
marked generated index and mechanical count/token references, so coverage no
longer depends on remembering to update a hand-written skill count.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("generate-skill-tiers")

START = "<!-- GENERATED-SKILL-ESCAPE-HATCH:START -->"
END = "<!-- GENERATED-SKILL-ESCAPE-HATCH:END -->"
DOC_PATH = Path(".devin") / "docs" / "SKILL-TIERS.md"
NAME_RE = re.compile(r"`([a-z0-9][a-z0-9._-]{0,63})`")
COUNT_RE = re.compile(r"(o índice completo das)\s+\d+(\s+é)")
TOKEN_RE = re.compile(r"(Use isto \(~)\d+( tok\))")

DOMAIN_RULES = (
    ("Devin / bundle operations", (
        "devin", "managed", "cli", "skill", "hook", "memory", "context",
        "mcp", "agent", "bundle", "afk", "autonomous", "gates", "execution",
        "planning", "implement", "project", "intake", "triage", "issue",
        "handoff", "wayfinder", "playbook", "laya",
    )),
    ("Design / frontend / media creation", (
        "design", "frontend", "animation", "impeccable", "unslop", "brag",
        "camera", "media", "video", "image", "ascii", "hyperframes", "shorts",
        "reels", "remotion", "ui", "ux", "a11y", "vercel", "web-perf",
        "3d", "hud", "art",
    )),
    ("Research / evidence / osint", (
        "research", "osint", "fact", "scrape", "reach", "youtube", "context7",
        "dictionary", "scan", "probe", "forensic", "distill",
    )),
    ("Programming / quality / infrastructure", (
        "code", "tdd", "test", "debug", "review", "architecture", "refactor",
        "lean", "edge", "wire", "typescript", "api", "database", "docker",
        "performance", "benchmark", "security", "ghidra", "binary", "rust",
        "legacy", "correct", "de-slop", "observability", "github-actions",
        "powershell", "shell", "prune", "mutation",
    )),
    ("Automation / integration surfaces", (
        "computer", "browser", "system-control", "webhook", "github", "git",
        "deploy", "jira", "obsidian", "blender", "godot", "mobile", "firmware",
        "wireless", "net", "device", "gcal", "career", "social", "upload",
    )),
)
FALLBACK_GROUP = "Miscellaneous / uncategorized"


def _load_inputs(root):
    manifest_path = root / "manifest.json"
    doc_path = root / DOC_PATH
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        doc = doc_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(str(exc)) from exc
    skills = manifest.get("skills")
    if not isinstance(skills, list):
        raise ValueError("manifest skills must be a list")
    names = []
    for entry in skills:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str):
            names.append(entry["name"])
    return names, doc, doc_path


def _generated_span(text):
    start = text.find(START)
    end = text.find(END)
    if start == -1 and end == -1:
        return None
    if start == -1 or end == -1 or end < start:
        raise ValueError("generated escape-hatch markers are malformed")
    return start, end + len(END)


def _curated_text(text):
    span = _generated_span(text)
    if span is None:
        return text
    return text[:span[0]] + text[span[1]:]


def _classify(name):
    for label, needles in DOMAIN_RULES:
        if any(needle in name for needle in needles):
            return label
    return FALLBACK_GROUP


def _generated_block(missing, total):
    lines = [
        START,
        "",
        "## Escape hatch: complete generated index",
        "",
        f"Generated from `manifest.json` by `scripts/generate-skill-tiers.py`; do not hand-edit inside the markers. These are the {len(missing)} of {total} skills not already named in the curated fast path above. Invoke exact names or use skill search when the curated sections miss a domain.",
        "",
    ]
    grouped = {}
    for name in missing:
        grouped.setdefault(_classify(name), []).append(name)
    order = [label for label, _needles in DOMAIN_RULES] + [FALLBACK_GROUP]
    for label in order:
        names = sorted(grouped.get(label, []))
        if not names:
            continue
        lines.extend([
            f"### {label} ({len(names)})",
            "",
            " ".join(f"`{name}`" for name in names),
            "",
        ])
    lines.append(END)
    return "\n".join(lines)


def _replace_generated(text, block):
    span = _generated_span(text)
    if span is None:
        return text.rstrip() + "\n\n" + block + "\n"
    prefix = text[:span[0]].rstrip()
    suffix = text[span[1]:].lstrip()
    out = prefix + "\n\n" + block + "\n"
    if suffix:
        out += "\n" + suffix
    return out


def render(names, text):
    curated = _curated_text(text)
    mentioned = set(NAME_RE.findall(curated))
    missing = sorted(set(names) - mentioned)
    text = COUNT_RE.sub(lambda m: f"{m.group(1)} {len(names)}{m.group(2)}", text)
    text = _replace_generated(text, _generated_block(missing, len(names)))
    estimate = int(round(len(text.encode("utf-8")) / 400.0) * 100)
    text = TOKEN_RE.sub(lambda m: f"{m.group(1)}{estimate}{m.group(2)}", text)
    if not text.endswith("\n"):
        text += "\n"
    return text, missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="exit 1 when the doc differs")
    mode.add_argument("--write", action="store_true", help="write the deterministic rendering")
    args = parser.parse_args(argv)
    root = Path.cwd()
    try:
        names, current, doc_path = _load_inputs(root)
        rendered, missing = render(names, current)
    except ValueError as exc:
        print(_dumps({"ok": False, "error": "E_FORMAT", "message": str(exc)}))
        return 2
    changed = rendered != current
    if args.check:
        print(_dumps({
            "ok": not changed,
            "changed": changed,
            "missing_uncurated_count": len(missing),
            "path": str(doc_path),
        }))
        return 1 if changed else 0
    if changed:
        # newline="" is supported by open() on the 3.11 floor; Path.write_text
        # only gained its newline parameter in 3.13.
        with open(doc_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(rendered)
    print(_dumps({
        "ok": True,
        "changed": changed,
        "missing_uncurated_count": len(missing),
        "path": str(doc_path),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
