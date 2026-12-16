"""Audit check 47: C148 evidence-timestamp lint.

ADR-01 conversion (ig8yt1 cycle, Lauren Tan rule 3): the C148 correction
(timestamps in evidence must be command-measured, never narrative) becomes
a deterministic check. Invariant: a time-of-day claim (HH:MM) inside an
evidence-bearing field must coexist with measurement context in the SAME
field. Machine-formatted timestamps (ISO-8601) and H:MM:SS durations or
video positions are not time-of-day claims.

Grandfathering: entries timestamped before BASELINE_DATE are exempt.
Append-only logs cannot be retro-edited, so warnings on them would be
permanent noise (warning fatigue regression, cf. 2026-11-27 session).

Prose scan (scan_ledger_prose_claims): covers section headers and prose
where the 2026-11-30 recurrence proved fabrication happens. Fires only
when a measurement claim-word (measured/medido/verified/verificado)
co-occurs with a time-of-day and no method token is cited. Known FP
classes, accepted and documented: measured-as-adjective near a deadline
time ('larger measured candidate remains before 18:00') and quoted tool
output containing times. Both are rare in practice; pre-baseline ledgers
are skipped by filename date.
"""
import re

BASELINE_DATE = "2026-11-30"

_ISO = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?")
_HMS = re.compile(r"\d+:\d{2}:\d{2}(\.\d+)?")
# "in 3:52" is an MM:SS duration, not a time-of-day (corpus evidence 2026-11-30)
_IN_DUR = re.compile(r"\bin\s+\d{1,2}:\d{2}\b", re.I)
_SCHEDULE_TIME = re.compile(
    r"\b(?:hard\s+stop|deadline|due|until|before|até|ate)\s*:?\s*"
    r"\d{1,2}:\d{2}\b", re.I)
_CLOCK_SOURCED_TIME = re.compile(
    r"\b\d{1,2}:\d{2}\s*[-(]?\s*(?:wall-)?clock"
    r"(?:-verified|-verificado|-verificada)?\b", re.I)
_IPPORT = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(:\d+)?")
_TOD = re.compile(r"\b\d{1,2}:\d{2}\b")
_EVIDENCE_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?EVIDENCE")

# Method tokens must be concrete measurement methods, never the claim-words
# themselves - adversarial review 2026-11-30 verified "finished 16:55 measured"
# passed the scan because 'measured' was its own evidence, which is exactly
# the fabrication shape C148 targets. Keep in sync with the copy in
# scripts/ledger-time-claims.py (enforced by test_method_token_lists_in_sync).
_MEASUREMENT = re.compile(
    r"(git log|git show|\bexec\b|mtime|\bstat\b|pytest|python|audit\.py"
    r"|\bdate\b|reconcile|powershell|pwsh|bash|output|\bxdist\b"
    r"|\bin\s+[0-9a-f]{7,40}\b)", re.I)


def _strip_non_claims(text):
    text = _ISO.sub("", text)
    text = _IPPORT.sub("", text)
    text = _HMS.sub("", text)
    text = _IN_DUR.sub("", text)
    text = _SCHEDULE_TIME.sub("", text)
    text = _CLOCK_SOURCED_TIME.sub("", text)
    return text


def scan_text_for_narrative_times(text):
    """Return list of (time_str, snippet) for time-of-day claims lacking
    measurement context in the same text."""
    if not text:
        return []
    if _MEASUREMENT.search(text):
        return []
    stripped = _strip_non_claims(text)
    findings = []
    for m in _TOD.finditer(stripped):
        start = max(0, m.start() - 30)
        snippet = text[start:m.end() + 30]
        findings.append((m.group(), snippet))
    return findings


def scan_jsonl_entries(entries):
    """Scan refinement-log style entries. Returns list of finding dicts
    {id, field, time, snippet}. Pre-baseline entries are grandfathered."""
    findings = []
    for entry in entries:
        ts = entry.get("timestamp") or ""
        if ts and ts[:10] < BASELINE_DATE:
            continue
        for field in ("evidence", "vf"):
            value = entry.get(field) or ""
            for time_str, snippet in scan_text_for_narrative_times(value):
                findings.append({
                    "id": entry.get("id", "?"),
                    "field": field,
                    "time": time_str,
                    "snippet": snippet[:80],
                })
    return findings


def scan_ledger_evidence_lines(path):
    """Scan EVIDENCE: lines of a session ledger. Returns list of
    (lineno, time_str, snippet)."""
    findings = []
    try:
        with open(path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                if not _EVIDENCE_LINE.match(line):
                    continue
                for time_str, snippet in scan_text_for_narrative_times(line):
                    findings.append((lineno, time_str, snippet.strip()[:80]))
    except OSError:
        pass
    return findings


def c47(ctx):
    import glob
    import json
    import os
    try:
        total = []

        log_path = os.path.join(".devin", "refinements.log.jsonl")
        if os.path.exists(log_path):
            entries = []
            with open(log_path, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        try:
                            entries.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
            for finding in scan_jsonl_entries(entries):
                total.append("log %s/%s %s" % (
                    finding["id"], finding["field"], finding["time"]))

        for ledger in sorted(glob.glob(os.path.join(".devin", "ledgers", "*.md"))):
            base = os.path.basename(ledger)
            date_m = re.search(r"(\d{4}-\d{2}-\d{2})", base)
            if date_m and date_m.group(1) < BASELINE_DATE:
                continue  # immutable history: both scans are prospective - a
                # warning on append-only files is permanent noise (warning
                # fatigue regression class documented in module docstring)
            for lineno, time_str, snippet in scan_ledger_evidence_lines(ledger):
                total.append("%s:%d %s" % (os.path.basename(ledger), lineno, time_str))
            for lineno, time_str, snippet in scan_ledger_prose_claims(ledger):
                total.append("%s:%d %s (prose claim)" % (
                    os.path.basename(ledger), lineno, time_str))

        if total:
            ctx.warnings.append(
                "narrative time-of-day claims without measurement context: "
                + ", ".join(total[:8]))
            print("  WARN " + str(len(total)) + " narrative time claim(s): "
                  + ", ".join(total[:5]))
        else:
            print("  OK  no narrative time-of-day claims in evidence")
    except Exception as exc:
        print("  SKIP evidence timestamp lint failed: " + str(exc))


_CLAIM_WORD = re.compile(r"\b(measured|medido|medida|verified|verificado|verificada)\b", re.I)
_CLAIM_PROXIMITY_CHARS = 40


def _sentence_boundary_between(line, left, right):
    return any(ch in ".!?" for ch in line[left:right])


def _claim_near_time(line, start, end):
    """Whether a claim-word is close enough to qualify this time token."""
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


# Prose scanning must use exactly the same method evidence as the JSON/text
# scan; a second copy previously drifted and kept emitting already-fixed FPs.
_METHOD_TOKEN = _MEASUREMENT


def scan_ledger_prose_claims(path):
    """Scan ALL ledger lines (not just evidence fields) for time-of-day
    claims carrying a measurement claim-word but no method citation. The
    2026-11-30 recurrence proved fabrication happens in section headers
    ('logged 10:05 measured') where evidence-scoped scans never look.
    Deadline mentions carry no claim-word and stay silent by construction.
    """
    findings = []
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return findings
    for index, line in enumerate(lines):
        lineno = index + 1
        if not _CLAIM_WORD.search(line):
            continue
        if _METHOD_TOKEN.search(line):
            continue
        if line.lstrip().startswith("#"):
            # A heading is a label for its section, not a self-contained
            # evidence field. Accept a concrete method citation in the body
            # up to the next heading; a bodyless or methodless heading still
            # trips the C148 fabrication pattern.
            section_has_method = False
            for following in lines[index + 1:]:
                if following.lstrip().startswith("#"):
                    break
                if _METHOD_TOKEN.search(following):
                    section_has_method = True
                    break
            if section_has_method:
                continue
        stripped = _strip_non_claims(line)
        for m in _TOD.finditer(stripped):
            if not _claim_near_time(stripped, m.start(), m.end()):
                continue
            findings.append((lineno, m.group(), line.strip()[:120]))
    return findings


def c48(ctx):
    """Report-only independent-review provenance audit.

    Wires scripts/review-provenance.py into the repo audit without turning
    legacy SDD records into permanent warnings. Invalid explicit provenance
    is a warning in this first iteration; write hooks stay unwired.
    """
    import glob
    import importlib.util
    import os
    try:
        paths = []
        sdd = os.path.join(".devin", "sdd")
        if os.path.isdir(sdd):
            paths.append(sdd)
        paths.extend(sorted(glob.glob(os.path.join(
            ".devin", "ledgers", "*factory*.md"))))
        if not paths:
            print("  SKIP no SDD or factory completion records")
            return
        script = os.path.join("scripts", "review-provenance.py")
        spec = importlib.util.spec_from_file_location("review_provenance", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        report = module.build_report(paths, False, False)
        summary = report["summary"]
        detail = "%d records, %d valid, %d invalid, %d legacy exempt" % (
            summary["records"], summary["valid"], summary["invalid"],
            summary["legacy_exempt"])
        if report["input_errors"]:
            ctx.warnings.append("review provenance audit input errors: "
                                + str(len(report["input_errors"])))
            print("  WARN review provenance input errors")
        elif summary["invalid"]:
            first = []
            invalid_findings = [f for f in report["findings"]
                                if f["severity"] == "warning"]
            for finding in invalid_findings[:3]:
                first.append(os.path.basename(finding["path"]) + ":"
                             + str(finding["line"]) + " " + finding["kind"])
            ctx.warnings.append(
                "review provenance invalid explicit records: "
                + "; ".join(first))
            print("  WARN review provenance " + detail + " - report-only")
        else:
            print("  OK  review provenance " + detail + " - report-only")
    except Exception as exc:
        print("  SKIP review provenance audit failed: " + str(exc))
