#!/usr/bin/env python3
"""leo-menu - deterministic situation-aware action menu for the LEO skill.

Stdlib only, no network. Envelope v2 (api_version 2 + meta.answered_by).
The command observes local repository signals and returns numbered options;
it never executes the proposed actions.

Usage:
    python leo_menu.py menu [--root PATH]
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

WRAPPER = "leo-menu"
_BUNDLE_VERSION_CACHE = None


def _bundle_version():
    global _BUNDLE_VERSION_CACHE
    if _BUNDLE_VERSION_CACHE is not None:
        return _BUNDLE_VERSION_CACHE
    for parent in Path(__file__).absolute().parents:
        manifest = parent / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            if isinstance(data, dict) and data.get("name"):
                _BUNDLE_VERSION_CACHE = str(data.get("version") or "")
            else:
                _BUNDLE_VERSION_CACHE = ""
            return _BUNDLE_VERSION_CACHE
    _BUNDLE_VERSION_CACHE = ""
    return _BUNDLE_VERSION_CACHE


def _stamp(payload):
    if isinstance(payload, dict):
        meta = payload.get("meta")
        if not isinstance(meta, dict):
            meta = {}
            payload["meta"] = meta
        payload["api_version"] = 2
        meta.setdefault(
            "answered_by",
            {"bundle": _bundle_version(), "wrapper": WRAPPER},
        )
    return payload


def _emit(payload, code=0):
    text = json.dumps(
        _stamp(payload), sort_keys=True, indent=2, ensure_ascii=False
    )
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    return code


def _run_git(root, args):
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", str(exc)
    return proc.returncode, proc.stdout, proc.stderr


def _parse_branch_status(header):
    ahead = 0
    behind = 0
    ahead_match = re.search(r"ahead (\d+)", header)
    behind_match = re.search(r"behind (\d+)", header)
    if ahead_match:
        ahead = int(ahead_match.group(1))
    if behind_match:
        behind = int(behind_match.group(1))
    return ahead, behind


def _git_signals(root):
    rc, out, err = _run_git(root, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0 or out.strip() != "true":
        return {"present": False, "error": err.strip() or out.strip()}

    rc, branch_out, _ = _run_git(root, ["branch", "--show-current"])
    branch = branch_out.strip() if rc == 0 else ""
    if not branch:
        rc, head_out, _ = _run_git(root, ["rev-parse", "--short", "HEAD"])
        branch = f"detached:{head_out.strip()}" if rc == 0 and head_out.strip() else "unborn"

    rc, status_out, status_err = _run_git(
        root, ["status", "--porcelain=v1", "--branch"]
    )
    if rc != 0:
        return {
            "present": True,
            "branch": branch,
            "error": status_err.strip() or "git status failed",
        }

    lines = status_out.splitlines()
    header = lines[0] if lines else ""
    ahead, behind = _parse_branch_status(header)
    rows = lines[1:]
    untracked = sum(1 for line in rows if line.startswith("??"))
    modified = sum(
        1
        for line in rows
        if not line.startswith("??") and len(line) >= 2 and line[1] != " "
    )
    staged = sum(
        1
        for line in rows
        if not line.startswith("??") and len(line) >= 1 and line[0] not in (" ", "?")
    )
    dirty = len(rows)
    return {
        "present": True,
        "branch": branch,
        "ahead": ahead,
        "behind": behind,
        "dirty": dirty,
        "modified": modified,
        "staged": staged,
        "untracked": untracked,
    }


def _issue_signals(root):
    scratch = root / ".devin" / "scratch"
    ready = []
    if scratch.is_dir():
        for path in sorted(scratch.glob("*/issues/*.md")):
            try:
                text = path.read_text(encoding="utf-8", errors="replace")[:8192]
            except OSError:
                continue
            if re.search(r"^Status:\s*ready-for-agent\s*$", text, re.IGNORECASE | re.MULTILINE):
                ready.append(path.relative_to(root).as_posix())
    return {"ready_for_agent_count": len(ready), "ready_for_agent_files": ready}


def _option(number, option_id, label, description, skill, evidence):
    return {
        "number": number,
        "id": option_id,
        "label": label,
        "description": description,
        "skill": skill,
        "evidence": evidence,
    }


def _build_options(root, git, issues):
    candidates = []
    if git.get("present") and git.get("dirty", 0):
        parts = []
        if git.get("modified"):
            parts.append(f"{git['modified']} modified")
        if git.get("staged"):
            parts.append(f"{git['staged']} staged")
        if git.get("untracked"):
            parts.append(f"{git['untracked']} untracked")
        detail = ", ".join(parts) or f"{git['dirty']} changed"
        candidates.append((
            "continue-in-progress-work",
            "Continue in-progress work",
            f"{detail} file(s) on branch `{git.get('branch', 'unknown')}`; inspect, finish, validate, and commit atomic slices.",
            "finishing-a-development-branch",
            "git status --porcelain=v1 --branch",
        ))
    if issues.get("ready_for_agent_count"):
        count = issues["ready_for_agent_count"]
        evidence = issues["ready_for_agent_files"][0]
        candidates.append((
            "run-ready-afk-issues",
            "Run ready AFK issues",
            f"{count} ready local issue(s) found; execute the DAG unattended only after confirming scope.",
            "afk-loop",
            evidence,
        ))
    if git.get("present") and not git.get("dirty") and git.get("ahead", 0):
        branch = git.get("branch", "current branch")
        candidates.append((
            "finish-current-branch",
            "Finish current branch",
            f"`{branch}` is {git['ahead']} commit(s) ahead; run final gates and prepare integration.",
            "finishing-a-development-branch",
            "git status --porcelain=v1 --branch",
        ))

    candidates.extend([
        (
            "assemble-or-expand-idea",
            "Assemble or expand an idea",
            "Turn a raw idea into a hardened dossier or execute a MICRO design pass.",
            "montador-de-ideias",
            "situation router",
        ),
        (
            "build-or-change-repo",
            "Build or change something",
            "Capture intent, size the change, implement through TDD, and verify completion.",
            "grilling",
            "situation router",
        ),
        (
            "improve-bundle-capability",
            "Improve a bundle capability",
            "Improve a skill, rule, hook, script, or MCP with FASE 0 evidence and held-out validation.",
            "continuous-improvement",
            "situation router",
        ),
        (
            "debug-or-research",
            "Debug or research",
            "Diagnose a concrete failure or research the codebase/external sources before acting.",
            "diagnosing-bugs",
            "situation router",
        ),
    ])

    deduped = []
    seen = set()
    for item in candidates:
        if item[0] in seen:
            continue
        seen.add(item[0])
        deduped.append(item)
    return [
        _option(index, *item)
        for index, item in enumerate(deduped[:8], 1)
    ]


def cmd_menu(args):
    root = Path(args.root).expanduser().resolve()
    if not root.exists():
        return _emit({"ok": False, "error": f"root not found: {root}"}, 1)
    if not root.is_dir():
        return _emit({"ok": False, "error": f"root is not a directory: {root}"}, 1)

    git = _git_signals(root)
    issues = _issue_signals(root)
    options = _build_options(root, git, issues)
    selector_options = [
        {"number": item["number"], "label": item["label"], "description": item["description"]}
        for item in options[:4]
    ]
    payload = {
        "ok": True,
        "root": str(root),
        "signals": {"git": git, "issues": issues},
        "options": options,
        "selector": {
            "question": "Choose the next bundle action",
            "options": selector_options,
            "other_instructions": "Choose Other, then type a number from the full numbered list or describe a different action in plain text.",
        },
    }
    return _emit(payload)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    menu = sub.add_parser("menu")
    menu.add_argument("--root", default=".")
    menu.set_defaults(fn=cmd_menu)
    args = parser.parse_args(argv)
    try:
        return args.fn(args)
    except Exception as exc:
        return _emit({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 1)


if __name__ == "__main__":
    sys.exit(main())
