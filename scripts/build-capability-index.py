#!/usr/bin/env python3
"""build-capability-index - machine-readable capability index (issue 05, R3).

Progressive capability activation (mcpfs/programmatic-tool-calling
pattern, media-osint R3) needs an index of what the bundle CAN do before
it can decide what to load. This scans skills/ (SKILL.md frontmatter +
description), extensions/ (Python CLI wrappers), and scripts/ (module
docstrings) and emits a deterministic capability index: name, kind,
summary, cost_bytes (file size = context cost proxy), plus permission
hints parsed from content markers (network, subprocess, writes).

Input layer only: no activation logic, no FUSE, no runtime behavior.
Stdlib only, offline, read-only scan. --out refuses to overwrite.
"""
import argparse
import ast
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("build-capability-index")

DESC_RE = re.compile(r"^description:\s*(.+?)\s*$", re.M)
PERMISSION_MARKERS = {
    "network": re.compile(r"\b(requests|urllib|http\.client|socket|webfetch)\b"),
    "subprocess": re.compile(r"\bsubprocess\b"),
    "writes-files": re.compile(r"\b(open\([^)]*['\"]w|write_text|os\.makedirs|os\.rename)\b"),
}


def _read(path, limit=65536):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def _docstring(path):
    try:
        tree = ast.parse(_read(path))
    except (SyntaxError, ValueError):
        return ""
    doc = ast.get_docstring(tree) or ""
    return doc.split("\n\n")[0].replace("\n", " ").strip()


def _permission_hints(text):
    return sorted(name for name, rx in PERMISSION_MARKERS.items()
                  if rx.search(text))


def scan_skills(root):
    caps = []
    base = os.path.join(root, "skills")
    try:
        entries = sorted(os.listdir(base))
    except OSError:
        return caps
    for name in entries:
        skill_md = os.path.join(base, name, "SKILL.md")
        if not (os.path.isdir(os.path.join(base, name))
                and os.path.isfile(skill_md)):
            continue
        text = _read(skill_md)
        summary = ""
        m = DESC_RE.search(text)
        if m:
            summary = m.group(1).strip().strip('"').strip("'")
        if not summary:
            for line in text.splitlines():
                line = line.strip()
                if line and not line.startswith(("#", "---", "name:", "description:")):
                    summary = line
                    break
        try:
            cost = os.path.getsize(skill_md)
        except OSError:
            cost = 0
        caps.append({
            "name": name,
            "kind": "skill",
            "summary": summary[:300],
            "cost_bytes": cost,
            "permissions": _permission_hints(text),
            "path": "skills/%s/SKILL.md" % name,
        })
    return caps


def scan_scripts(root):
    caps = []
    base = os.path.join(root, "scripts")
    try:
        entries = sorted(os.listdir(base))
    except OSError:
        return caps
    for name in entries:
        if not name.endswith(".py") or name.startswith("_"):
            continue
        path = os.path.join(base, name)
        text = _read(path)
        try:
            cost = os.path.getsize(path)
        except OSError:
            cost = 0
        caps.append({
            "name": name[:-3],
            "kind": "script",
            "summary": _docstring(path)[:300],
            "cost_bytes": cost,
            "permissions": _permission_hints(text),
            "path": "scripts/" + name,
        })
    return caps


def scan_extensions(root):
    caps = []
    base = os.path.join(root, "extensions")
    try:
        entries = sorted(os.listdir(base))
    except OSError:
        return caps
    for ext in entries:
        edir = os.path.join(base, ext)
        if not os.path.isdir(edir):
            continue
        try:
            files = sorted(os.listdir(edir))
        except OSError:
            continue
        for fname in files:
            if not fname.endswith(".py") or fname.startswith("_"):
                continue
                # only index top-level CLI-style modules per extension
            path = os.path.join(edir, fname)
            doc = _docstring(path)
            if not doc:
                continue
            text = _read(path)
            try:
                cost = os.path.getsize(path)
            except OSError:
                cost = 0
            caps.append({
                "name": "%s/%s" % (ext, fname[:-3]),
                "kind": "extension",
                "summary": doc[:300],
                "cost_bytes": cost,
                "permissions": _permission_hints(text),
                "path": "extensions/%s/%s" % (ext, fname),
            })
    return caps


def build_index(root):
    caps = scan_skills(root) + scan_scripts(root) + scan_extensions(root)
    caps.sort(key=lambda c: (c["kind"], c["name"]))
    return caps


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="build deterministic capability index over the bundle")
    parser.add_argument("--json", action="store_true",
                        help="emit Envelope v2 JSON on stdout")
    parser.add_argument("--out", help="write index JSON here (refuses overwrite)")
    parser.add_argument("--root", default=".",
                        help="repository root (default: cwd)")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)

    caps = build_index(root)
    counts = {}
    for c in caps:
        counts[c["kind"]] = counts.get(c["kind"], 0) + 1
    index = {"capabilities": caps,
             "counts": counts,
             "schema_version": 1}

    if args.out:
        if os.path.exists(args.out):
            msg = "refusing to overwrite existing file: %s" % args.out
            if args.json:
                sys.stdout.write(_dumps({"ok": False, "error": msg}))
                sys.stdout.write("\n")
            else:
                sys.stderr.write("ERROR " + msg + "\n")
            return 2
        with open(args.out, "x", encoding="utf-8", newline="\n") as fh:
            json.dump(index, fh, indent=1, ensure_ascii=False, sort_keys=True)
            fh.write("\n")

    if args.json or not args.out:
        result = dict(index)
        payload = {"ok": True, "result": result}
        sys.stdout.write(_dumps(payload))
        sys.stdout.write("\n")
    else:
        sys.stdout.write("OK wrote %d capabilities (%s) to %s\n" % (
            len(caps),
            ", ".join("%s=%d" % kv for kv in sorted(counts.items())),
            args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
