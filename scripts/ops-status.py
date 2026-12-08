#!/usr/bin/env python3
"""ops-status - read-only agent operations workbench (issue 03, R8).

Aggregates the operational surfaces an operator checks by hand into one
glanceable report: local Markdown issues with status, effort directories,
git branch/dirty state, and recent ledger activity. Inspired by the
Rose/Jarvis dashboard pattern (media-osint R8): state, progress, counts
in one surface. Read-only forever - never a control plane, never writes,
never mutates what it reports.

Stdlib only. Exit 0 on success; non-zero only for unexpected internal
failure. --json emits Envelope v2; default renders a compact text table.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status_vocab  # noqa: E402

from bundle_envelope import bind

_stamp, _dumps = bind("ops-status")

STATUS_RE = re.compile(
    r"(?im)^\s*(?:[-*]\s*)?\*{0,2}status\*{0,2}:?\*{0,2}\s*[:=]?\s*([\w-]+)")
TITLE_RE = re.compile(r"^#\s+(.+?)\s*$", re.M)


def _read(path, limit=8192):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def scan_issues(root):
    """Collect issue files from .devin/issues and effort issue dirs."""
    found = []
    roots = [os.path.join(root, ".devin", "issues")]
    scratch = os.path.join(root, ".devin", "scratch")
    try:
        for entry in sorted(os.listdir(scratch)):
            idir = os.path.join(scratch, entry, "issues")
            if os.path.isdir(idir):
                roots.append(idir)
    except OSError:
        pass
    for base in roots:
        try:
            names = sorted(os.listdir(base))
        except OSError:
            continue
        for name in names:
            if not name.endswith(".md"):
                continue
            path = os.path.join(base, name)
            text = _read(path)
            title = TITLE_RE.search(text)
            status = STATUS_RE.search(text)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            found.append({
                "path": rel,
                "title": title.group(1).strip() if title else name[:-3],
                "status": status.group(1).lower() if status else "unknown",
            })
    return found


def scan_efforts(root):
    scratch = os.path.join(root, ".devin", "scratch")
    efforts = []
    try:
        entries = sorted(os.listdir(scratch))
    except OSError:
        return efforts
    archived = set()
    try:
        archived = set(status_vocab.archived_efforts(root))
    except Exception:
        archived = set()
    for entry in entries:
        edir = os.path.join(scratch, entry)
        if not os.path.isdir(edir):
            continue
        idir = os.path.join(edir, "issues")
        n_issues = 0
        if os.path.isdir(idir):
            try:
                n_issues = sum(1 for f in os.listdir(idir)
                               if f.endswith(".md"))
            except OSError:
                n_issues = 0
        efforts.append({
            "name": entry,
            "issues": n_issues,
            "archived": entry in archived,
        })
    return efforts


def git_state(root):
    state = {"branch": "", "dirty": 0, "ahead": 0, "error": None}
    try:
        proc = subprocess.run(
            ["git", "-C", root, "status", "--porcelain=v2", "--branch"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=10)
    except (OSError, subprocess.TimeoutExpired) as exc:
        state["error"] = str(exc)
        return state
    if proc.returncode != 0:
        state["error"] = proc.stderr.strip()[:200]
        return state
    dirty = 0
    for line in proc.stdout.splitlines():
        if line.startswith("# branch.head "):
            state["branch"] = line.split(" ", 2)[2].strip()
        elif line.startswith("# branch.ab "):
            m = re.search(r"\+(\d+)", line)
            if m:
                state["ahead"] = int(m.group(1))
        elif line and not line.startswith("#"):
            dirty += 1
    state["dirty"] = dirty
    return state


def scan_ledgers(root, limit=8):
    ldir = os.path.join(root, ".devin", "ledgers")
    out = []
    try:
        names = [f for f in os.listdir(ldir) if f.endswith(".md")]
    except OSError:
        return out
    entries = []
    for name in names:
        path = os.path.join(ldir, name)
        try:
            entries.append((os.path.getmtime(path), name))
        except OSError:
            continue
    for mtime, name in sorted(entries, reverse=True)[:limit]:
        out.append({
            "name": name,
            "mtime_epoch": int(mtime),
            "age_hours": round((time.time() - mtime) / 3600, 1),
        })
    return out


def collect(root):
    return {
        "issues": scan_issues(root),
        "efforts": scan_efforts(root),
        "git": git_state(root),
        "ledgers": scan_ledgers(root),
    }


def _fmt_text(result):
    lines = []
    git = result["git"]
    lines.append("OPS STATUS")
    lines.append("git: branch=%s dirty=%d ahead=%d" % (
        git.get("branch") or "?", git.get("dirty", 0), git.get("ahead", 0)))
    issues = result["issues"]
    by_status = {}
    for it in issues:
        by_status[it["status"]] = by_status.get(it["status"], 0) + 1
    lines.append("issues: %d total (%s)" % (
        len(issues),
        ", ".join("%s=%d" % kv for kv in sorted(by_status.items())) or "none"))
    open_items = [it for it in issues
                  if it["status"] not in ("resolved", "closed", "done",
                                          "archived", "completed")]
    for it in open_items[:12]:
        lines.append("  [%s] %s - %s" % (it["status"], it["path"],
                                         it["title"][:70]))
    if len(open_items) > 12:
        lines.append("  ... %d more open" % (len(open_items) - 12))
    active = [e for e in result["efforts"] if not e["archived"]]
    lines.append("efforts: %d active, %d archived" % (
        len(active), len(result["efforts"]) - len(active)))
    for e in active[:8]:
        lines.append("  %s (%d issues)" % (e["name"], e["issues"]))
    if len(active) > 8:
        lines.append("  ... %d more active" % (len(active) - 8))
    if result["ledgers"]:
        lines.append("ledgers (recent):")
        for led in result["ledgers"][:5]:
            lines.append("  %s (%.1fh ago)" % (led["name"], led["age_hours"]))
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="read-only ops workbench: issues, efforts, git, ledgers")
    parser.add_argument("--json", action="store_true",
                        help="emit Envelope v2 JSON")
    parser.add_argument("--root", default=".",
                        help="repository root (default: cwd)")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)
    result = collect(root)
    if args.json:
        sys.stdout.write(_dumps(_stamp({"result": result, "ok": True})))
        sys.stdout.write("\n")
    else:
        sys.stdout.write(_fmt_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
