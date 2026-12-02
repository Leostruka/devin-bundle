#!/usr/bin/env python3
"""Validate machine-checkable review-finding dispositions in Markdown ledgers.

Finding block format
--------------------
Put one fenced ``review-finding`` block in a review ledger for each reviewed
finding. The block uses a deliberately small YAML-like subset: one scalar
``key: value`` pair per line, no nesting, no lists, and no multiline values.
Full-line ``#`` comments and blank lines are ignored. Values may be wrapped in
matching single or double quotes. Use the literal value ``none`` when a field
is intentionally not applicable.

Example:

    ```review-finding
    id: RF-001
    severity: critical
    disposition: fixed
    judgment_actor: reviewer/swe-2-1-max
    rationale: The boundary check accepted empty input.
    diff_ref: reviews/change.diff#hunk-2
    fix_commit: 1a2b3c4d
    revalidation_evidence: python -m pytest tests/test_x.py -q (pass)
    ```

Required keys for every finding:

    severity, disposition, judgment_actor, rationale, diff_ref,
    fix_commit, revalidation_evidence

`id` is optional but must be unique when present. Severity is one of
`critical`, `important`, `minor`, or `trivial` (case-insensitive). Disposition
is exactly one of `accepted`, `rejected`, `fixed`, or `deferred` after
case-insensitive normalization.

Disposition semantics:

- `accepted`: the reviewer judged the finding valid, but this block does not
  claim a fix. `fix_commit` and `revalidation_evidence` must be `none`.
- `rejected`: the reviewer judged the finding noise or invalid. Fix fields
  must be `none`; `rationale` records the rejection judgment.
- `fixed`: the accepted finding was fixed. `fix_commit` must be a 7-40 hex
  commit reference and `revalidation_evidence` must name the evidence.
- `deferred`: the reviewer consciously postponed action. Fix fields must be
  `none`; `rationale` records the deferral judgment.

This validator complements review-provenance.py: provenance establishes who
reviewed which artifact, while this schema records the judgment for each
finding. It does not execute revalidation commands or interpret prose outside
fenced blocks. Ledgers with no finding blocks are valid because trivial review
notes are not forced into the schema.

Default mode reports schema violations as warnings and exits 0. `--strict`
turns violations into errors and exits 1. Unreadable input exits 2. Use
`--json` for an envelope-v2 machine-readable report; otherwise a compact
human summary goes to stdout and warnings/errors go to stderr.
"""
import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("review-findings")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

REQUIRED_FIELDS = (
    "severity",
    "disposition",
    "judgment_actor",
    "rationale",
    "diff_ref",
    "fix_commit",
    "revalidation_evidence",
)
OPTIONAL_FIELDS = ("id",)
ALLOWED_FIELDS = frozenset(REQUIRED_FIELDS + OPTIONAL_FIELDS)
SEVERITIES = frozenset(("critical", "important", "minor", "trivial"))
DISPOSITIONS = frozenset(("accepted", "rejected", "fixed", "deferred"))
ABSENT_VALUES = frozenset(("", "none", "n/a", "na", "null", "-"))
COMMIT_RE = re.compile(r"[0-9a-fA-F]{7,40}")
KEY_VALUE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*)\s*:\s*(.*)$")
FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def _opening_fence(line):
    match = FENCE_OPEN_RE.match(line)
    if not match:
        return None
    marker = match.group(1)
    info = match.group(2).strip()
    # CommonMark forbids backticks in the info string of a backtick fence.
    if marker.startswith("`") and "`" in info:
        return None
    return marker[0], len(marker), info


def _closing_fence(line, marker_char, marker_len):
    match = re.match(r"^ {0,3}(" + re.escape(marker_char) + r"+)[ \t]*$", line)
    return bool(match and len(match.group(1)) >= marker_len)


def _problem(kind, detail):
    return {"kind": kind, "detail": detail}


def _is_absent(value):
    return str(value or "").strip().lower() in ABSENT_VALUES


def _unquote(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def extract_blocks(text):
    """Extract top-level review-finding fences as Markdown-aware blocks.

    Markdown fences do not nest. While any non-finding fence is open, apparent
    inner ``review-finding`` openings are literal content and are ignored. A
    closing fence must use the same marker character and be at least as long
    as the opening fence.
    """
    blocks = []
    in_block = False
    outer_fence = None
    block_fence = None
    start_line = 0
    content = []
    fence_problems = []

    for line_no, line in enumerate(text.splitlines(), 1):
        if in_block:
            marker_char, marker_len = block_fence
            if _closing_fence(line, marker_char, marker_len):
                blocks.append((start_line, content, fence_problems))
                in_block = False
                block_fence = None
                start_line = 0
                content = []
                fence_problems = []
            else:
                content.append((line_no, line))
            continue

        if outer_fence is not None:
            marker_char, marker_len = outer_fence
            if _closing_fence(line, marker_char, marker_len):
                outer_fence = None
            continue

        opened = _opening_fence(line)
        if opened is None:
            continue
        marker_char, marker_len, info = opened
        if marker_char == "`" and info.lower().startswith("review-finding"):
            in_block = True
            block_fence = (marker_char, marker_len)
            start_line = line_no
            content = []
            fence_problems = []
            if marker_len != 3 or info != "review-finding":
                fence_problems.append(_problem(
                    "malformed_fence",
                    "opening fence must be exactly ```review-finding; got "
                    + "`" * marker_len + info))
        else:
            outer_fence = (marker_char, marker_len)

    if in_block:
        fence_problems.append(_problem(
            "unclosed_block", "finding block has no closing fence"))
        blocks.append((start_line, content, fence_problems))
    return blocks


def parse_block(content):
    """Parse the restricted key-value subset used inside a finding fence."""
    fields = {}
    problems = []
    for line_no, raw in content:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = KEY_VALUE_RE.match(stripped)
        if not match:
            problems.append(_problem(
                "malformed_line",
                "line {} is not a scalar key: value pair".format(line_no)))
            continue
        key = match.group(1).lower().replace("-", "_")
        value = _unquote(match.group(2).strip())
        if key in fields:
            problems.append(_problem(
                "duplicate_field",
                "line {} duplicates field {}".format(line_no, key)))
            continue
        fields[key] = value
    return fields, problems


def validate_fields(fields, line_no, parse_problems):
    problems = list(parse_problems)
    unknown = sorted(key for key in fields if key not in ALLOWED_FIELDS)
    for key in unknown:
        problems.append(_problem(
            "unknown_field", "unknown field {}; allowed fields: {}".format(
                key, ", ".join(sorted(ALLOWED_FIELDS)))))

    for key in REQUIRED_FIELDS:
        if key not in fields:
            problems.append(_problem(
                "missing_field", "required field {} is missing".format(key)))
        elif not fields[key].strip():
            problems.append(_problem(
                "empty_field", "required field {} is empty".format(key)))

    if "id" in fields and not fields["id"].strip():
        problems.append(_problem("empty_field", "optional field id is empty"))

    severity = fields.get("severity", "").strip().lower()
    if severity and severity not in SEVERITIES:
        problems.append(_problem(
            "invalid_severity",
            "severity must be one of {}; got {}".format(
                ", ".join(sorted(SEVERITIES)), fields.get("severity", ""))))

    disposition = fields.get("disposition", "").strip().lower()
    if disposition and disposition not in DISPOSITIONS:
        problems.append(_problem(
            "unknown_disposition",
            "disposition must be one of {}; got {}".format(
                ", ".join(sorted(DISPOSITIONS)), fields.get("disposition", ""))))

    if disposition in DISPOSITIONS:
        fix_commit = fields.get("fix_commit", "")
        revalidation = fields.get("revalidation_evidence", "")
        if disposition == "fixed":
            if _is_absent(fix_commit):
                problems.append(_problem(
                    "missing_fix_commit",
                    "fixed findings require a fix_commit"))
            elif not COMMIT_RE.fullmatch(fix_commit.strip()):
                problems.append(_problem(
                    "invalid_fix_commit",
                    "fix_commit must be a 7-40 character hex commit reference"))
            if _is_absent(revalidation):
                problems.append(_problem(
                    "missing_revalidation_evidence",
                    "fixed findings require revalidation_evidence"))
        elif not _is_absent(fix_commit) or not _is_absent(revalidation):
            problems.append(_problem(
                "inconsistent_disposition",
                "fix_commit and revalidation_evidence are only applicable "
                "when disposition is fixed; use none otherwise"))

    return {
        "line": line_no,
        "id": fields.get("id", ""),
        "fields": fields,
        "problems": problems,
        "status": "invalid" if problems else "valid",
    }


def validate_text(text):
    findings = []
    for line_no, content, fence_problems in extract_blocks(text):
        fields, parse_problems = parse_block(content)
        parse_problems = list(fence_problems) + parse_problems
        findings.append(validate_fields(fields, line_no, parse_problems))

    ids = {}
    for finding in findings:
        finding_id = finding.get("id", "").strip()
        if finding_id:
            ids.setdefault(finding_id, []).append(finding)
    for duplicates in ids.values():
        if len(duplicates) < 2:
            continue
        for finding in duplicates:
            finding["problems"].append(_problem(
                "duplicate_id",
                "finding id {} is used {} times".format(
                    finding["id"], len(duplicates))))
            finding["status"] = "invalid"
    return findings


def _summary(findings):
    by_disposition = {key: 0 for key in sorted(DISPOSITIONS)}
    for finding in findings:
        disposition = finding.get("fields", {}).get("disposition", "")
        disposition = disposition.strip().lower()
        if disposition in by_disposition:
            by_disposition[disposition] += 1
    return {
        "findings": len(findings),
        "valid": sum(1 for finding in findings if finding["status"] == "valid"),
        "invalid": sum(1 for finding in findings if finding["status"] == "invalid"),
        "unresolved": sum(
            1 for finding in findings
            if finding.get("fields", {}).get("disposition", "").strip().lower()
            in ("accepted", "deferred")),
        "by_disposition": by_disposition,
    }


def build_report(path, strict):
    ledger = Path(path)
    try:
        text = ledger.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return None, str(exc)

    findings = validate_text(text)
    invalid = sum(1 for finding in findings if finding["status"] == "invalid")
    problem_severity = "error" if strict else "warning"
    problems = []
    for finding in findings:
        for item in finding["problems"]:
            problems.append({
                "severity": problem_severity,
                "kind": item["kind"],
                "line": finding["line"],
                "finding_id": finding.get("id", ""),
                "detail": item["detail"],
            })

    valid = invalid == 0
    ok = valid if strict else True
    return {
        "ok": ok,
        "status": "pass" if ok else "fail",
        "valid": valid,
        "strict": strict,
        "ledger": str(ledger),
        "summary": _summary(findings),
        "schema": {
            "required_fields": list(REQUIRED_FIELDS),
            "optional_fields": list(OPTIONAL_FIELDS),
            "severities": sorted(SEVERITIES),
            "dispositions": sorted(DISPOSITIONS),
        },
        "findings": findings,
        "problems": problems,
    }, ""


def _emit_json(payload):
    print(_dumps(payload, indent=1, ensure_ascii=False))


def _emit_human(report):
    summary = report["summary"]
    print(
        "review-findings: {} finding(s), {} valid, {} invalid, {} unresolved".format(
            summary["findings"], summary["valid"], summary["invalid"],
            summary["unresolved"]))
    for problem in report["problems"]:
        label = problem["finding_id"] or "finding@line-{}".format(problem["line"])
        print(
            "{}: {}:{}: {}: {}".format(
                problem["severity"], report["ledger"], problem["line"],
                label, problem["detail"]),
            file=sys.stderr)


def _input_error_payload(path, strict, error):
    return {
        "ok": False,
        "status": "error",
        "valid": False,
        "strict": strict,
        "ledger": str(path),
        "error": error,
        "summary": {
            "findings": 0,
            "valid": 0,
            "invalid": 0,
            "unresolved": 0,
            "by_disposition": {key: 0 for key in sorted(DISPOSITIONS)},
        },
        "findings": [],
        "problems": [],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Validate structured review-finding disposition blocks.")
    parser.add_argument("ledger", help="Markdown review ledger to validate")
    parser.add_argument(
        "--strict", action="store_true",
        help="exit 1 when any finding block has schema violations")
    parser.add_argument(
        "--json", action="store_true", dest="json_output",
        help="emit an envelope-v2 JSON report")
    args = parser.parse_args(argv)

    report, error = build_report(args.ledger, args.strict)
    if error:
        payload = _input_error_payload(args.ledger, args.strict, error)
        if args.json_output:
            _emit_json(payload)
        else:
            print("error: {}: {}".format(args.ledger, error), file=sys.stderr)
        return 2

    if args.json_output:
        _emit_json(report)
    else:
        _emit_human(report)
    if args.strict and report["summary"]["invalid"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
