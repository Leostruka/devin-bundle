#!/usr/bin/env python3
"""PreToolUse(write|edit) - blocks narrative time-of-day claims in ledger
files at write time rather than audit time.

Conversion of the C148 recurrence pattern: the audit-time lint (check 47)
passes on a clean ledger, so any new violation must arrive in a newly
written line - scanning only added lines is exact, never blocks on
grandfathered content. Scope is narrow by design: `.devin/ledgers/**.md`
only, where measured-time discipline matters most and calibration showed
zero false positives.

Rule (same semantics as audit_checks/m_evidence.py prose scan): a line
carrying a claim-word (measured/verified/medido/verificado) and a
time-of-day token, but no measurement-method citation, is a fabrication
vector - the writer is asserting measurement without a method. Deadlines
and bare times without claim-words stay silent by construction.

Fail-open everywhere: a hook must never block work because it broke.
Exit 0 = allow, 2 = block.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookrun  # noqa: F401  (consistent stdio pinning pattern)

_CLAIM_WORD = re.compile(r"\b(measured|medido|medida|verified|verificado|verificada)\b", re.I)
_CLAIM_PROXIMITY_CHARS = 40


def _sentence_boundary_between(line, left, right):
    return any(ch in ".!?" for ch in line[left:right])


def _claim_near_time(line, start, end):
    window = _CLAIM_PROXIMITY_CHARS
    for claim in _CLAIM_WORD.finditer(line):
        if claim.start() <= end + window and claim.end() >= start - window:
            if claim.end() <= start:
                between = (claim.end(), start)
            elif end <= claim.start():
                between = (end, claim.start())
            else:
                between = (0, 0)
            if _sentence_boundary_between(line, *between):
                continue
            return True
    return False


_METHOD_TOKEN = re.compile(
    r"(git log|git show|\bexec\b|mtime|\bstat\b|pytest|python|audit\.py"
    r"|\bdate\b|reconcile|powershell|pwsh|bash|output|\bxdist\b"
    r"|\bin\s+[0-9a-f]{7,40}\b)", re.I)
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?")
_HMS = re.compile(r"\d+:\d{2}:\d{2}(\.\d+)?")
# "in 3:52" is an MM:SS duration, not a time-of-day - corpus scan 2026-11-30:
# every "in M:SS" occurrence in the ledger corpus is a runtime duration.
_IN_DUR = re.compile(r"\bin\s+\d{1,2}:\d{2}\b", re.I)
_SCHEDULE_TIME = re.compile(
    r"\b(?:hard\s+stop|deadline|due|until|before|até|ate)\s*:?\s*"
    r"\d{1,2}:\d{2}\b", re.I)
_CLOCK_SOURCED_TIME = re.compile(
    r"\b\d{1,2}:\d{2}\s*[-(]?\s*(?:wall-)?clock"
    r"(?:-verified|-verificado|-verificada)?\b", re.I)
_IPPORT = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(:\d+)?")
_TOD = re.compile(r"\b\d{1,2}:\d{2}\b")


def _violations(line):
    if not _CLAIM_WORD.search(line):
        return []
    if _METHOD_TOKEN.search(line):
        return []
    stripped = _ISO.sub("", line)
    stripped = _IPPORT.sub("", stripped)
    stripped = _HMS.sub("", stripped)
    stripped = _IN_DUR.sub("", stripped)
    stripped = _SCHEDULE_TIME.sub("", stripped)
    stripped = _CLOCK_SOURCED_TIME.sub("", stripped)
    return [m.group() for m in _TOD.finditer(stripped)
            if _claim_near_time(stripped, m.start(), m.end())]


def _heading_has_section_method(lines, index):
    """Whether a heading's newly written section body cites a method."""
    if not lines[index].lstrip().startswith("#"):
        return False
    for following in lines[index + 1:]:
        if following.lstrip().startswith("#"):
            break
        if _METHOD_TOKEN.search(following):
            return True
    return False


def _is_ledger_path(file_path):
    norm = str(file_path).replace("\\", "/")
    # relative paths like ".devin/ledgers/x.md" lack the leading slash that
    # substring matching required - a bypass verified 2026-11-30
    return (norm.startswith(".devin/ledgers/") or "/.devin/ledgers/" in norm) \
        and norm.endswith(".md")


def _added_lines(file_path, content):
    if not os.path.isfile(file_path):
        return content.splitlines()
    try:
        with open(file_path, encoding="utf-8") as fh:
            existing = set(fh.read().splitlines())
    except OSError:
        return content.splitlines()
    return [line for line in content.splitlines() if line not in existing]


def main():
    try:
        _hookrun.pin_stdio_utf8(sys.stdin)
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):
        return 0
    if not isinstance(payload, dict):
        return 0
    if payload.get("hook_event_name") != "PreToolUse":
        return 0
    tool = payload.get("tool_name")
    if tool not in ("write", "edit"):
        return 0
    ti = payload.get("tool_input") or {}
    file_path = ti.get("file_path") or ""
    if not _is_ledger_path(file_path):
        return 0

    if tool == "edit":
        lines = str(ti.get("new_string") or "").splitlines()
    else:
        content = str(ti.get("content") or "")
        lines = _added_lines(file_path, content)

    hits = []
    for index, line in enumerate(lines):
        for tod in _violations(line):
            if _heading_has_section_method(lines, index):
                continue
            hits.append((tod, line.strip()[:100]))
    if not hits:
        return 0
    first = hits[0]
    reason = (
        f"ledger time-of-day claim '{first[0]}' carries a claim-word without "
        "a measurement-method citation (C148 pattern: narrative time written "
        "as if measured). Measure with a clock/command NOW and cite the method "
        f"on the same line or in the section body, or drop the claim-word. Line: {first[1]!r}")
    print(json.dumps({
        "decision": "block",
        "reason": reason,
        "hookSpecificOutput": {"additionalContext": reason},
    }))
    return 2


if __name__ == "__main__":
    sys.exit(main())
