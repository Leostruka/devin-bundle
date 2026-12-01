#!/usr/bin/env python3
"""Validate independent-review provenance in completion records.

Read-only validator for SDD progress ledgers, AFK completion records, and
issue-factory board ledgers. The machine-readable record is a semicolon
separated `Provenance:` line or a factory board `provenance` column:

  Provenance: implementer_id=impl-1; implementer_profile=implementer/swe-2-flash-high; reviewer_id=rev-1; reviewer_profile=reviewer/swe-2-1-max; diff=.devin/sdd/plan/review.diff; evidence=.devin/sdd/plan/task-1-report.md; verdict=pass

Normal multi-agent records require implementer id/profile, reviewer
id/profile, diff artifact, gate evidence artifact, and review verdict.
`qa_ci_id` is optional when a QA/CI agent was used. Escape hatches are
`Provenance: trivial: true` and `Provenance: mode=inline` for small
single-author edits.

Default mode is report-only: validation problems are warnings and the exit
code stays 0. `--strict` makes validation problems exit 1. Unreadable input
exits 2. Completion lines without provenance are reported as legacy
exemptions unless `--no-legacy-exemptions` is set.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("review-provenance")

PROVENANCE_RE = re.compile(r"\bprovenance\s*:\s*(.+?)\s*$", re.IGNORECASE)
TASK_COMPLETE_RE = re.compile(
    r"^\s*(?:[-*]\s*)?Task\s+[A-Za-z0-9_.-]+\s*:\s*complete\b",
    re.IGNORECASE)
KEY_VALUE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*)\s*[:=]\s*(.*)$")
TERMINAL_STATUSES = {"resolved", "pr-opened", "merged", "complete", "done"}
REQUIRED_BOARD_COLUMNS = ["issue", "lane", "risk", "status", "pr", "sha"]


def find_root(path):
    """Nearest ancestor containing .devin, else the current directory."""
    p = os.path.abspath(path)
    d = p if os.path.isdir(p) else os.path.dirname(p)
    while True:
        if os.path.isdir(os.path.join(d, ".devin")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return os.getcwd()
        d = parent


def parse_provenance(text):
    """Parse semicolon separated key=value or key:value fields."""
    fields = {}
    unparsed = []
    clean = text.strip().strip("`").strip()
    if clean.lower() == "inline":
        return {"mode": "inline"}
    for part in clean.split(";"):
        item = part.strip().strip("`").strip()
        if not item:
            continue
        if item.lower() == "inline":
            fields["mode"] = "inline"
            continue
        match = KEY_VALUE_RE.match(item)
        if not match:
            unparsed.append(item)
            continue
        key = match.group(1).strip().lower().replace("-", "_")
        value = match.group(2).strip().strip("`").strip()
        fields[key] = value
    if unparsed:
        fields["_unparsed"] = "; ".join(unparsed)
    return fields


def truthy(value):
    return str(value or "").strip().lower() in ("1", "true", "yes", "y")


def clean_artifact_path(value):
    target = str(value or "").strip().strip("`").strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    return target.split("#", 1)[0].strip()


def artifact_exists(value, record_path, root):
    """Resolve an artifact repo-first, then relative to the record file."""
    target = clean_artifact_path(value)
    if not target:
        return False, ""
    if os.path.isabs(target):
        candidate = os.path.normpath(target)
        return os.path.isfile(candidate), candidate
    rel = target.replace("/", os.sep).replace("\\", os.sep)
    candidates = [
        os.path.normpath(os.path.join(root, rel)),
        os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(record_path)), rel)),
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return True, candidate
    return False, candidates[0]


def problem(kind, detail):
    return {"kind": kind, "detail": detail}


def validate_provenance(fields, record_path, root, kind, line, label):
    """Validate one explicit provenance record."""
    record = {
        "kind": kind,
        "line": line,
        "label": label,
        "fields": {k: v for k, v in fields.items() if not k.startswith("_")},
        "problems": [],
    }
    if not fields:
        record["status"] = "invalid"
        record["problems"].append(
            problem("missing_provenance", "provenance cell or line is empty"))
        return record
    if truthy(fields.get("trivial")):
        record["status"] = "exempt_trivial"
        return record
    if str(fields.get("mode", "")).strip().lower() == "inline" \
            or truthy(fields.get("inline")):
        record["status"] = "exempt_inline"
        return record

    problems = record["problems"]
    implementer_id = fields.get("implementer_id", "").strip()
    implementer_profile = fields.get("implementer_profile", "").strip()
    reviewer_id = fields.get("reviewer_id", "").strip()
    reviewer_profile = fields.get("reviewer_profile", "").strip()

    if not implementer_id or not implementer_profile:
        missing = []
        if not implementer_id:
            missing.append("implementer_id")
        if not implementer_profile:
            missing.append("implementer_profile")
        problems.append(problem(
            "missing_implementer", "missing " + ", ".join(missing)))
    if not reviewer_id or not reviewer_profile:
        missing = []
        if not reviewer_id:
            missing.append("reviewer_id")
        if not reviewer_profile:
            missing.append("reviewer_profile")
        problems.append(problem(
            "missing_reviewer", "missing " + ", ".join(missing)))
    elif implementer_id and reviewer_id \
            and reviewer_id.strip().lower() == implementer_id.strip().lower():
        problems.append(problem(
            "self_review", "reviewer_id matches implementer_id"))

    diff = fields.get("diff", "").strip()
    if not diff:
        problems.append(problem(
            "missing_diff_artifact", "diff artifact path is required"))
    else:
        exists, resolved = artifact_exists(diff, record_path, root)
        if not exists:
            problems.append(problem(
                "diff_artifact_not_found", resolved or diff))
        else:
            record.setdefault("resolved", {})["diff"] = resolved

    evidence = fields.get("evidence", "").strip()
    if not evidence:
        problems.append(problem(
            "missing_gate_evidence", "gate evidence path is required"))
    else:
        exists, resolved = artifact_exists(evidence, record_path, root)
        if not exists:
            problems.append(problem(
                "evidence_artifact_not_found", resolved or evidence))
        else:
            record.setdefault("resolved", {})["evidence"] = resolved

    if not fields.get("verdict", "").strip():
        problems.append(problem(
            "missing_review_verdict", "review verdict is required"))
    if fields.get("qa_ci_profile", "").strip() \
            and not fields.get("qa_ci_id", "").strip():
        problems.append(problem(
            "missing_qa_ci_id", "qa_ci_profile requires qa_ci_id"))
    if fields.get("_unparsed"):
        problems.append(problem(
            "unparsed_provenance", fields["_unparsed"]))

    record["status"] = "invalid" if problems else "valid"
    return record


def legacy_or_missing_record(kind, line, label, no_legacy):
    record = {
        "kind": kind,
        "line": line,
        "label": label,
        "fields": {},
        "problems": [],
        "status": "legacy_exempt",
    }
    if no_legacy:
        record["status"] = "invalid"
        record["problems"].append(problem(
            "missing_provenance",
            "completion record has no provenance line or column"))
    return record


def indentation(line):
    return len(line) - len(line.lstrip())


def has_associated_provenance(lines, index):
    if PROVENANCE_RE.search(lines[index]):
        return True
    base = indentation(lines[index])
    first_content = True
    for pos in range(index + 1, min(len(lines), index + 6)):
        line = lines[pos]
        if not line.strip():
            continue
        if first_content and PROVENANCE_RE.search(line):
            return True
        first_content = False
        if indentation(line) <= base:
            break
        if PROVENANCE_RE.search(line):
            return True
    return False


def split_table_row(line):
    stripped = line.strip()
    if not stripped.startswith("|"):
        return None
    stripped = stripped.strip("|")
    return [cell.strip() for cell in stripped.split("|")]


def is_separator_row(cells):
    return bool(cells) and all(
        re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)


def board_header(cells):
    if not cells or len(cells) < len(REQUIRED_BOARD_COLUMNS):
        return None
    lowered = [cell.strip().lower() for cell in cells]
    if lowered[:len(REQUIRED_BOARD_COLUMNS)] == REQUIRED_BOARD_COLUMNS:
        return lowered
    return None


def scan_factory_row(cells, header, record_path, root, line_no, no_legacy):
    data = {}
    for pos, name in enumerate(header):
        if pos < len(cells):
            data[name] = cells[pos]
    status = data.get("status", "").strip().lower()
    if status not in TERMINAL_STATUSES:
        return None
    label = "issue " + (data.get("issue") or "?")
    if "provenance" not in header:
        return legacy_or_missing_record(
            "factory_row", line_no, label, no_legacy)
    fields = parse_provenance(data.get("provenance", ""))
    return validate_provenance(
        fields, record_path, root, "factory_row", line_no, label)


def scan_markdown(path, root, no_legacy):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        return None, str(exc)

    records = []
    table_lines = set()
    header = None
    for index, line in enumerate(lines):
        cells = split_table_row(line)
        line_no = index + 1
        if cells is not None:
            maybe_header = board_header(cells)
            if maybe_header:
                header = maybe_header
                table_lines.add(index)
                continue
            if header and is_separator_row(cells):
                table_lines.add(index)
                continue
            if header:
                table_lines.add(index)
                record = scan_factory_row(
                    cells, header, path, root, line_no, no_legacy)
                if record:
                    records.append(record)
                continue
        elif header:
            header = None

    for index, line in enumerate(lines):
        if index in table_lines:
            continue
        match = PROVENANCE_RE.search(line)
        if not match:
            continue
        fields = parse_provenance(match.group(1))
        records.append(validate_provenance(
            fields, path, root, "provenance_line", index + 1,
            "line " + str(index + 1)))

    in_index = False
    for index, line in enumerate(lines):
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
        if heading:
            in_index = heading.group(1).strip().lower() == "index"
            continue
        if in_index:
            continue
        if index in table_lines or not TASK_COMPLETE_RE.match(line):
            continue
        if has_associated_provenance(lines, index):
            continue
        label_match = re.match(
            r"^\s*(?:[-*]\s*)?(Task\s+[A-Za-z0-9_.-]+)", line, re.IGNORECASE)
        label = label_match.group(1) if label_match else "line " + str(index + 1)
        records.append(legacy_or_missing_record(
            "task_completion", index + 1, label, no_legacy))

    records.sort(key=lambda item: item["line"])
    return records, None


def iter_markdown_files(paths):
    files = []
    missing = []
    for raw in paths:
        path = os.path.abspath(raw)
        if os.path.isfile(path):
            files.append(path)
        elif os.path.isdir(path):
            for dirpath, dirnames, filenames in os.walk(path):
                dirnames[:] = [
                    d for d in dirnames
                    if d not in (".git", "__pycache__", "node_modules")
                ]
                for name in filenames:
                    if name.lower().endswith(".md"):
                        files.append(os.path.join(dirpath, name))
        else:
            missing.append(raw)
    return sorted(dict.fromkeys(files)), missing


def build_report(paths, strict, no_legacy):
    input_files, missing = iter_markdown_files(paths)
    input_errors = [{"path": p, "error": "input_not_found"} for p in missing]
    file_reports = []
    all_records = []

    for path in input_files:
        root = find_root(path)
        records, error = scan_markdown(path, root, no_legacy)
        if error:
            input_errors.append({"path": path, "error": "unreadable: " + error})
            continue
        file_reports.append({
            "path": path,
            "root": root,
            "records": records,
            "summary": {
                "records": len(records),
                "valid": sum(1 for r in records if r["status"] == "valid"),
                "invalid": sum(1 for r in records if r["status"] == "invalid"),
            },
        })
        all_records.extend((path, r) for r in records)

    findings = []
    severity = "error" if strict else "warning"
    for path, record in all_records:
        if record["status"] == "legacy_exempt":
            findings.append({
                "severity": "info",
                "kind": "legacy_exempt",
                "path": path,
                "line": record["line"],
                "detail": record["label"] + " has no provenance; reported as legacy",
            })
        for item in record["problems"]:
            findings.append({
                "severity": severity,
                "kind": item["kind"],
                "path": path,
                "line": record["line"],
                "detail": item["detail"],
            })

    invalid = sum(1 for _, r in all_records if r["status"] == "invalid")
    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    info = sum(1 for f in findings if f["severity"] == "info")
    scan_ok = not input_errors
    valid = invalid == 0
    ok = scan_ok and (valid if strict else True)
    return {
        "ok": ok,
        "valid": valid,
        "strict": strict,
        "legacy_exemptions": not no_legacy,
        "files": file_reports,
        "input_errors": input_errors,
        "findings": findings,
        "summary": {
            "files": len(file_reports),
            "records": len(all_records),
            "valid": sum(1 for _, r in all_records if r["status"] == "valid"),
            "invalid": invalid,
            "legacy_exempt": sum(
                1 for _, r in all_records if r["status"] == "legacy_exempt"),
            "exempt_trivial": sum(
                1 for _, r in all_records if r["status"] == "exempt_trivial"),
            "exempt_inline": sum(
                1 for _, r in all_records if r["status"] == "exempt_inline"),
            "errors": errors + len(input_errors),
            "warnings": warnings,
            "info": info,
        },
    }


def main():
    parser = argparse.ArgumentParser(
        description="Validate independent-review provenance in completion records.")
    parser.add_argument("paths", nargs="+", help="Markdown files or directories to scan")
    parser.add_argument(
        "--strict", action="store_true",
        help="exit 1 when validation problems are found")
    parser.add_argument(
        "--no-legacy-exemptions", action="store_true",
        help="treat unannotated completion records as missing provenance")
    args = parser.parse_args()

    report = build_report(args.paths, args.strict, args.no_legacy_exemptions)
    print(_dumps(report, indent=2))
    if report["input_errors"]:
        return 2
    if args.strict and report["summary"]["invalid"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
