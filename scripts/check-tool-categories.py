#!/usr/bin/env python3
"""check-tool-categories.py - validate the tool-category registry.

ISSUE-07 pilot gate: the registry is data, not a tool adoption decision.
It proves every extension has exactly one explicit category. In repo mode it
also requires reproducible benchmark evidence; installed mode validates the
distributed registry structure without requiring repo-only eval artifacts or
tests. Stdlib only, offline, read-only. Exit 0 when valid, 2 when invalid or
unreadable.
"""
import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "tool-categories.json"
CALENDAR = ROOT / "data" / "tool-category-review-calendar.json"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
STATUSES = {"pilot", "provisional", "registered"}
REVIEW_STATUSES = {"scheduled", "due", "completed", "deferred"}
DECISION_ORDER = ["hard_constraints", "semantic_equivalence", "benchmarks"]
VERDICTS = {
    "unreviewed", "incumbent-pending-review", "maintain", "complement",
    "substitute", "retire", "defer",
}
CATEGORY_REQUIRED = ("purpose", "status", "extensions", "verdict")
SCORECARD_DIMENSIONS = (
    "target_outcome", "technical_quality", "compute_cost", "financial_cost",
    "latency", "local_operability", "security_privacy", "bundle_integration",
    "upstream_maintenance",
)
PILOT_REQUIRED = (
    "incumbents", "alternatives", "food_sources", "gold_corpus", "benchmark",
    "scorecard", "review_cadence_days", "last_review_at", "next_review_at",
    "human_arbitration",
)


def _strings(value):
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def _category_errors(cid, category):
    errors = []
    if not SLUG.fullmatch(cid):
        errors.append(f"invalid category id: {cid}")
    if not isinstance(category, dict):
        return [f"{cid}: category must be an object"]
    for field in CATEGORY_REQUIRED:
        if field not in category:
            errors.append(f"{cid}: missing required field {field}")
    if not isinstance(category.get("purpose"), str) or not category.get("purpose"):
        errors.append(f"{cid}: purpose must be non-empty text")
    if category.get("status") not in STATUSES:
        errors.append(f"{cid}: invalid status {category.get('status')}")
    if category.get("verdict") not in VERDICTS:
        errors.append(f"{cid}: invalid verdict {category.get('verdict')}")
    if not _strings(category.get("extensions")):
        errors.append(f"{cid}: extensions must be a list of non-empty strings")
    return errors


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _reference_target_errors(label, item, root, strict_evidence=True):
    errors = []
    source = item.get("source")
    path = item.get("path")
    if source is None and path is None:
        errors.append(f"{label} must declare source or path")
    for key, value in (("source", source), ("path", path)):
        if value is not None and not _text(value):
            errors.append(f"{label}.{key} must be non-empty text")
    if strict_evidence and _text(path) and not (root / path).exists():
        errors.append(f"{label} missing on disk: {path}")
    if strict_evidence and path is None and _text(source) and "://" not in source and not (root / source).exists():
        errors.append(f"{label} missing on disk: {source}")
    return errors


def _reference_list_errors(cid, field, items, root, strict_evidence=True, strict_targets=None):
    label = f"{cid}: {field}"
    if not isinstance(items, list) or not items:
        return [f"{label} must be a non-empty list"]
    errors = []
    if strict_targets is None:
        strict_targets = strict_evidence
    for index, item in enumerate(items):
        item_label = f"{label}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_label} must be an object")
            continue
        if not _text(item.get("id")):
            errors.append(f"{item_label}.id must be non-empty text")
        if not _text(item.get("notes")):
            errors.append(f"{item_label}.notes must be non-empty text")
        errors.extend(_reference_target_errors(item_label, item, root, strict_targets))
        evidence = item.get("evidence")
        if evidence is not None:
            if not _strings(evidence):
                errors.append(f"{item_label}.evidence must be a list of non-empty strings")
            elif strict_evidence:
                for evidence_path in evidence:
                    if not (root / evidence_path).is_file():
                        errors.append(f"{item_label}.evidence missing on disk: {evidence_path}")
    return errors


def _gold_corpus_errors(cid, items, root, strict_evidence=True):
    label = f"{cid}: gold_corpus"
    if not isinstance(items, list) or not items:
        return [f"{label} must be a non-empty list"]
    errors = []
    for index, item in enumerate(items):
        item_label = f"{label}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_label} must be an object")
            continue
        if not _text(item.get("why_exemplary")):
            errors.append(f"{item_label}.why_exemplary must be non-empty text")
        if not _text(item.get("target_outcome")):
            errors.append(f"{item_label}.target_outcome must be non-empty text")
        for key in ("techniques", "subgoals"):
            if not _strings(item.get(key)) or not item.get(key):
                errors.append(f"{item_label}.{key} must be a non-empty list of strings")
        if not _strings(item.get("negative_constraints")):
            errors.append(f"{item_label}.negative_constraints must be a list of strings")
        for key in ("agent_rank", "user_rank"):
            value = item.get(key)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                errors.append(f"{item_label}.{key} must be null or an integer")
        if not isinstance(item.get("agent_notes"), str):
            errors.append(f"{item_label}.agent_notes must be text")
        if not isinstance(item.get("user_notes"), str):
            errors.append(f"{item_label}.user_notes must be text")
        approved = item.get("approved")
        if not isinstance(approved, bool):
            errors.append(f"{item_label}.approved must be a boolean")
        approval = item.get("approval")
        if not isinstance(approval, dict):
            errors.append(f"{item_label}.approval must be an object")
        else:
            status = approval.get("status")
            if status not in {"pending_user", "approved", "rejected"}:
                errors.append(f"{item_label}.approval.status invalid: {status}")
            if status == "approved":
                if approved is not True:
                    errors.append(f"{item_label}.approved must be true when approval.status is approved")
                if approval.get("approved_by") != "user":
                    errors.append(f"{item_label}.approval.approved_by must be user")
                approved_at = approval.get("approved_at")
                try:
                    parsed_approval = date.fromisoformat(approved_at) if isinstance(approved_at, str) else None
                except ValueError:
                    parsed_approval = None
                if parsed_approval is None:
                    errors.append(f"{item_label}.approval.approved_at must be an ISO date")
                if not _text(approval.get("evidence")):
                    errors.append(f"{item_label}.approval.evidence must be non-empty text")
            elif approved is True:
                errors.append(f"{item_label}.approved requires approval.status approved")
        errors.extend(_reference_target_errors(item_label, item, root, strict_evidence))
    return errors


def _scorecard_document_errors(cid, category, document, root=None):
    label = f"{cid}: scorecard"
    if not isinstance(document, dict):
        return [f"{label} must be a JSON object"]
    errors = []
    if document.get("schema_version") != 1:
        errors.append(f"{label}.schema_version must be 1")
    if document.get("template_type") != "category_scorecard":
        errors.append(f"{label}.template_type must be category_scorecard")
    if document.get("category") != cid:
        errors.append(f"{label}.category must be {cid}")
    comparison = document.get("comparison")
    unevaluated = []
    raw_alternatives = category.get("alternatives")
    if not isinstance(raw_alternatives, list):
        raw_alternatives = []
    registered = {
        item.get("id") for item in raw_alternatives
        if isinstance(item, dict) and _text(item.get("id"))
    }
    if not isinstance(comparison, dict):
        errors.append(f"{label}.comparison must be an object")
    else:
        for key in ("incumbent_id", "alternative_id"):
            if not _text(comparison.get(key)):
                errors.append(f"{label}.comparison.{key} must be non-empty text")
        evaluation = comparison.get("alternative_evaluation")
        if evaluation not in {"measured", "pending_local_evaluation"}:
            errors.append(f"{label}.comparison.alternative_evaluation invalid: {evaluation}")
        unevaluated = comparison.get("unevaluated_alternatives")
        if not isinstance(unevaluated, list) or not all(
                isinstance(item, str) and item for item in unevaluated):
            errors.append(f"{label}.comparison.unevaluated_alternatives must be a list of non-empty strings")
            unevaluated = []
        measured = comparison.get("alternative_id")
        if _text(measured) and measured not in registered:
            errors.append(f"{label} comparison alternative not registered: {measured}")
        if _text(measured) and measured in unevaluated:
            errors.append(f"{label} comparison alternative must not also be unevaluated: {measured}")
        for alternative in unevaluated:
            if alternative not in registered:
                errors.append(f"{label} unevaluated alternative not registered: {alternative}")
    evaluations = document.get("alternative_evaluations", {})
    if not isinstance(evaluations, dict):
        errors.append(f"{label}.alternative_evaluations must be an object")
    else:
        for alternative, entry in evaluations.items():
            entry_label = f"{label}.alternative_evaluations.{alternative}"
            if alternative not in registered:
                errors.append(f"{label} measured alternative not registered: {alternative}")
            if alternative in unevaluated:
                errors.append(f"{label} measured alternative must not also be unevaluated: {alternative}")
            if not isinstance(entry, dict):
                errors.append(f"{entry_label} must be an object")
                continue
            if entry.get("status") != "measured":
                errors.append(f"{entry_label}.status must be measured")
            if not _text(entry.get("evidence")):
                errors.append(f"{entry_label}.evidence must be non-empty text")
            elif root is not None and not (root / entry["evidence"]).is_file():
                errors.append(f"{entry_label}.evidence missing on disk: {entry['evidence']}")
            supplemental = entry.get("supplemental_evidence", [])
            if not isinstance(supplemental, list) or not all(
                    isinstance(item, str) and item for item in supplemental):
                errors.append(f"{entry_label}.supplemental_evidence must be a list of non-empty strings")
            elif root is not None:
                for item in supplemental:
                    if not (root / item).is_file():
                        errors.append(f"{entry_label}.supplemental_evidence missing on disk: {item}")
    if document.get("hard_constraints_first") is not True:
        errors.append(f"{label}.hard_constraints_first must be true")
    dimensions = document.get("dimensions")
    if not isinstance(dimensions, list) or not dimensions:
        errors.append(f"{label}.dimensions must be a non-empty list")
    else:
        ids = [item.get("id") if isinstance(item, dict) else None for item in dimensions]
        if ids != list(SCORECARD_DIMENSIONS):
            errors.append(f"{label}.dimensions must follow the nine-dimension template order")
        for index, item in enumerate(dimensions):
            item_label = f"{label}.dimensions[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{item_label} must be an object")
                continue
            if set(item) != {"id", "incumbent", "alternative", "gold_target", "evidence"}:
                errors.append(f"{item_label} must use the template dimension keys")
            if not _text(item.get("evidence")):
                errors.append(f"{item_label}.evidence must be non-empty text")
    for key in ("facts", "inferences"):
        value = document.get(key)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            errors.append(f"{label}.{key} must be a list of strings")
    judgment = document.get("human_judgment")
    if not isinstance(judgment, dict):
        errors.append(f"{label}.human_judgment must be an object")
    elif judgment.get("required") is not True:
        errors.append(f"{label}.human_judgment.required must be true")
    if document.get("verdict") not in VERDICTS:
        errors.append(f"{label}.verdict invalid: {document.get('verdict')}")
    return errors


def _arbitration_decision_errors(cid, arbitration, root, strict_evidence, pending_ids):
    label = f"{cid}: human_arbitration.decisions"
    decisions = arbitration.get("decisions")
    if not isinstance(decisions, list):
        return []
    errors = []
    seen_ids = set()
    for index, item in enumerate(decisions):
        item_label = f"{label}[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{item_label} must be an object")
            continue
        item_id = item.get("id")
        if not _text(item_id):
            errors.append(f"{item_label}.id must be non-empty text")
        elif item_id in seen_ids:
            errors.append(f"{item_label}.id must be unique")
        else:
            seen_ids.add(item_id)
            if item_id in pending_ids:
                errors.append(f"{item_label}.id duplicates pending detail id")
        pending_index = item.get("pending_index_at_decision")
        if (not isinstance(pending_index, int) or isinstance(pending_index, bool)
                or pending_index < 0):
            errors.append(f"{item_label}.pending_index_at_decision must be a non-negative integer")
        if not _text(item.get("pending_text")):
            errors.append(f"{item_label}.pending_text must be non-empty text")
        options = item.get("decision_options")
        decision = item.get("decision")
        if not _strings(options) or not options:
            errors.append(f"{item_label}.decision_options must be a non-empty list of strings")
        if not _text(decision):
            errors.append(f"{item_label}.decision must be non-empty text")
        elif _strings(options) and options and decision not in options:
            errors.append(f"{item_label}.decision must be one of decision_options")
        for key in ("blocks", "supporting_evidence"):
            value = item.get(key)
            if not _strings(value) or not value:
                errors.append(f"{item_label}.{key} must be a non-empty list of strings")
        evidence = item.get("supporting_evidence")
        if _strings(evidence) and strict_evidence:
            for evidence_path in evidence:
                if "://" in evidence_path:
                    continue
                if not (root / evidence_path).is_file():
                    errors.append(
                        f"{item_label}.supporting_evidence missing on disk: {evidence_path}")
        if item.get("decided_by") != "user":
            errors.append(f"{item_label}.decided_by must be user")
        decided_at = item.get("decided_at")
        try:
            parsed_decided = date.fromisoformat(decided_at) if isinstance(decided_at, str) else None
        except ValueError:
            parsed_decided = None
        if parsed_decided is None:
            errors.append(f"{item_label}.decided_at must be an ISO date")
        if not _text(item.get("decision_evidence")):
            errors.append(f"{item_label}.decision_evidence must be non-empty text")
        if not _text(item.get("user_notes")):
            errors.append(f"{item_label}.user_notes must be non-empty text")
    return errors


def _human_arbitration_errors(cid, arbitration, root, strict_evidence=True):
    label = f"{cid}: human_arbitration"
    if not isinstance(arbitration, dict):
        return [f"{label} must be an object"]
    errors = []
    for key in ("pending", "criterion_lessons", "decisions"):
        if not isinstance(arbitration.get(key), list):
            errors.append(f"{label}.{key} must be a list")
    pending = arbitration.get("pending")
    if isinstance(pending, list) and not _strings(pending):
        errors.append(f"{label}.pending must contain only non-empty strings")
    pending_count = len(pending) if isinstance(pending, list) else 0
    pending_ids = set()
    details = arbitration.get("pending_details")
    if pending_count and details is None:
        errors.append(f"{label}.pending_details required when pending is non-empty")
    elif details is not None:
        if not isinstance(details, list):
            errors.append(f"{label}.pending_details must be a list")
        else:
            seen_ids = set()
            seen_indexes = []
            for index, item in enumerate(details):
                item_label = f"{label}.pending_details[{index}]"
                if not isinstance(item, dict):
                    errors.append(f"{item_label} must be an object")
                    continue
                item_id = item.get("id")
                if not _text(item_id):
                    errors.append(f"{item_label}.id must be non-empty text")
                elif item_id in seen_ids:
                    errors.append(f"{item_label}.id must be unique")
                else:
                    seen_ids.add(item_id)
                    pending_ids.add(item_id)
                pending_index = item.get("pending_index")
                if (not isinstance(pending_index, int)
                        or isinstance(pending_index, bool)):
                    errors.append(f"{item_label}.pending_index must be an integer")
                else:
                    seen_indexes.append(pending_index)
                    if pending_index < 0 or pending_index >= pending_count:
                        errors.append(f"{item_label}.pending_index out of range")
                for key in ("decision_options", "blocks", "evidence"):
                    value = item.get(key)
                    if not _strings(value) or not value:
                        errors.append(f"{item_label}.{key} must be a non-empty list of strings")
                evidence = item.get("evidence")
                if _strings(evidence) and strict_evidence:
                    for evidence_path in evidence:
                        if "://" in evidence_path:
                            continue
                        if not (root / evidence_path).is_file():
                            errors.append(
                                f"{item_label}.evidence missing on disk: {evidence_path}")
            if sorted(seen_indexes) != list(range(pending_count)):
                errors.append(
                    f"{label}.pending_details must cover each pending index exactly once")
    errors.extend(_arbitration_decision_errors(
        cid, arbitration, root, strict_evidence, pending_ids))
    return errors


def _pilot_errors(cid, category, root, strict_evidence=True):
    errors = []
    for field in PILOT_REQUIRED:
        if field not in category:
            errors.append(f"{cid}: missing pilot field {field}")
    if category.get("review_cadence_days") != 180:
        errors.append(f"{cid}: review_cadence_days must be 180 for the pilot")
    incumbents = category.get("incumbents")
    if not _strings(incumbents) or not incumbents:
        errors.append(f"{cid}: incumbents must be a non-empty list of paths")
    else:
        for incumbent in incumbents:
            if not (root / incumbent).exists():
                errors.append(f"{cid}: incumbents missing on disk: {incumbent}")
    errors.extend(_reference_list_errors(
        cid, "alternatives", category.get("alternatives"), root,
        strict_evidence, strict_targets=True))
    errors.extend(_reference_list_errors(
        cid, "food_sources", category.get("food_sources"), root, strict_evidence))
    errors.extend(_gold_corpus_errors(
        cid, category.get("gold_corpus"), root, strict_evidence))
    scorecard = category.get("scorecard")
    if not _text(scorecard):
        errors.append(f"{cid}: scorecard must be a path string")
    elif not (root / scorecard).is_file():
        if strict_evidence:
            errors.append(f"{cid}: scorecard missing on disk: {scorecard}")
    elif strict_evidence:
        try:
            document = json.loads((root / scorecard).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"{cid}: scorecard unreadable: {exc}")
        else:
            errors.extend(_scorecard_document_errors(cid, category, document, root=root))
    bench = category.get("benchmark")
    if not isinstance(bench, dict):
        errors.append(f"{cid}: benchmark must be an object")
        return errors
    for key in ("path", "harness", "latest_report"):
        value = bench.get(key)
        if not isinstance(value, str) or not value:
            errors.append(f"{cid}: benchmark.{key} must be a path string")
        elif strict_evidence and not (root / value).is_file():
            errors.append(f"{cid}: benchmark.{key} missing on disk: {value}")
    tests = bench.get("tests")
    if not _strings(tests) or not tests:
        errors.append(f"{cid}: benchmark.tests must list test files")
    else:
        for test in tests:
            if strict_evidence and not (root / test).is_file():
                errors.append(f"{cid}: benchmark test missing on disk: {test}")
    if not _text(bench.get("oracle")):
        errors.append(f"{cid}: benchmark.oracle must be non-empty text")
    parsed_dates = {}
    for key in ("last_review_at", "next_review_at"):
        value = category.get(key)
        try:
            parsed = date.fromisoformat(value) if isinstance(value, str) else None
        except ValueError:
            parsed = None
        parsed_dates[key] = parsed
        if parsed is None:
            errors.append(f"{cid}: {key} must be an ISO date")
    last = parsed_dates["last_review_at"]
    following = parsed_dates["next_review_at"]
    if last is not None and following is not None and following <= last:
        errors.append(f"{cid}: next_review_at must be after last_review_at")
    errors.extend(_human_arbitration_errors(
        cid, category.get("human_arbitration"), root, strict_evidence))
    return errors


def _review_calendar_errors(calendar, categories):
    errors = []
    if not isinstance(calendar, dict):
        return ["review-calendar: root must be an object"]
    if calendar.get("schema_version") != 1:
        errors.append("review-calendar: schema_version must be 1")
    protocol = calendar.get("protocol")
    if not isinstance(protocol, dict):
        errors.append("review-calendar: protocol must be an object")
    else:
        if protocol.get("cadence_days") != 180:
            errors.append("review-calendar: protocol.cadence_days must be 180")
        if protocol.get("decision_order") != DECISION_ORDER:
            errors.append("review-calendar: protocol.decision_order must pin hard constraints, semantic equivalence, then benchmarks")
        if protocol.get("human_arbitration_required") is not True:
            errors.append("review-calendar: protocol.human_arbitration_required must be true")
        for key in ("required_inputs", "outputs"):
            if not _strings(protocol.get(key)) or not protocol.get(key):
                errors.append(f"review-calendar: protocol.{key} must be a non-empty list of strings")
        if not _text(protocol.get("quality_doubt_rule")):
            errors.append("review-calendar: protocol.quality_doubt_rule must be non-empty text")

    entries = calendar.get("entries")
    if not isinstance(entries, list):
        errors.append("review-calendar: entries must be a non-empty list")
        entries = []
    elif not entries:
        errors.append("review-calendar: entries must be a non-empty list")

    by_category = {}
    for index, entry in enumerate(entries):
        label = f"review-calendar: entries[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{label} must be an object")
            continue
        cid = entry.get("category")
        if not _text(cid):
            errors.append(f"{label}.category must be non-empty text")
        elif cid not in categories:
            errors.append(f"{label}.category unknown in registry: {cid}")
        elif cid in by_category:
            errors.append(f"review-calendar: duplicate entry for category {cid}")
        else:
            by_category[cid] = entry
        for key in ("owner", "action", "source"):
            if not _text(entry.get(key)):
                errors.append(f"{label}.{key} must be non-empty text")
        if entry.get("status") not in REVIEW_STATUSES:
            errors.append(f"{label}.status invalid: {entry.get('status')}")
        if entry.get("human_arbitration_required") is not True:
            errors.append(f"{label}.human_arbitration_required must be true")
        due_at = entry.get("due_at")
        try:
            parsed_due = date.fromisoformat(due_at) if isinstance(due_at, str) else None
        except ValueError:
            parsed_due = None
        if parsed_due is None:
            errors.append(f"{label}.due_at must be an ISO date")
        if entry.get("cadence_days") != 180:
            errors.append(f"{label}.cadence_days must be 180")

    for cid, category in categories.items():
        if not isinstance(category, dict) or category.get("status") != "pilot":
            continue
        entry = by_category.get(cid)
        if entry is None:
            errors.append(f"review-calendar: missing review calendar entry for pilot category {cid}")
            continue
        expected_due = category.get("next_review_at")
        if entry.get("due_at") != expected_due:
            errors.append(f"review-calendar: {cid} due_at must match category next_review_at {expected_due}")
        if entry.get("cadence_days") != category.get("review_cadence_days"):
            errors.append(f"review-calendar: {cid} cadence_days must match category review_cadence_days")
    return errors


def review_due_warnings(calendar, today=None):
    """Return report-only warnings for due category reviews.

    Structural invalidity is handled by validate(); this helper deliberately
    skips malformed rows so a bad calendar fails validation without also
    crashing the time-aware report path.
    """
    if today is None:
        today = date.today()
    if not isinstance(calendar, dict):
        return []
    entries = calendar.get("entries")
    if not isinstance(entries, list):
        return []
    warnings = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if entry.get("status") not in {"scheduled", "due"}:
            continue
        due_at = entry.get("due_at")
        try:
            due = date.fromisoformat(due_at) if isinstance(due_at, str) else None
        except ValueError:
            due = None
        if due is None or due > today:
            continue
        cid = entry.get("category") or "unknown"
        owner = entry.get("owner") or "unknown"
        warnings.append(
            f"tool-category review due: {cid} due_at {due.isoformat()} owner {owner}"
        )
    return warnings


def _has_any_file(path):
    for _, _, files in os.walk(path):
        if files:
            return True
    return False


def extension_dirs(root):
    root = Path(root) / "extensions"
    if not root.is_dir():
        return []
    return sorted(
        path.name for path in root.iterdir()
        if path.is_dir() and _has_any_file(path))


def validation_mode(root):
    root = Path(root)
    repo_markers = (root / "audit.py").is_file() and (root / "pytest.ini").is_file()
    if (root / ".git").exists() or repo_markers:
        return "repo"
    return "installed"


def validate(data, extension_dirs, root, calendar=None, strict_evidence=True):
    """Return validation errors for parsed registry data."""
    errors = []
    if not isinstance(data, dict):
        return ["registry root must be a JSON object"]
    if data.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    categories = data.get("categories")
    if not isinstance(categories, dict) or not categories:
        errors.append("categories must be a non-empty object")
        return errors

    seen = {}
    for cid, category in categories.items():
        errors.extend(_category_errors(cid, category))
        if not isinstance(category, dict) or not _strings(category.get("extensions")):
            continue
        for extension in category["extensions"]:
            if extension in seen:
                errors.append(
                    f"duplicate category coverage: {extension} in {seen[extension]} and {cid}"
                )
            seen.setdefault(extension, cid)

    known = set(extension_dirs)
    for extension, cid in sorted(seen.items()):
        if extension not in known:
            errors.append(f"unknown extension in category {cid}: {extension}")
    missing = sorted(known - set(seen))
    if missing:
        errors.append("missing category coverage: " + ", ".join(missing))

    pilot = categories.get("code-graph")
    if not isinstance(pilot, dict):
        errors.append("missing code-graph pilot category")
    elif pilot.get("status") != "pilot":
        errors.append("code-graph: status must be pilot")
    for cid, category in categories.items():
        if not isinstance(category, dict):
            continue
        if category.get("status") == "pilot":
            errors.extend(_pilot_errors(cid, category, Path(root), strict_evidence))
            continue
        for field in ("alternatives", "food_sources"):
            if field in category:
                errors.extend(_reference_list_errors(
                    cid, field, category.get(field), Path(root), strict_evidence))
        if "human_arbitration" in category:
            errors.extend(_human_arbitration_errors(
                cid, category.get("human_arbitration"), Path(root), strict_evidence))
    if calendar is not None:
        errors.extend(_review_calendar_errors(calendar, categories))
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(prog="check-tool-categories.py")
    parser.add_argument(
        "--mode", choices=("auto", "repo", "installed"), default="auto",
        help="repo mode requires dev evidence; installed mode validates distributed structure")
    args = parser.parse_args(argv)
    mode = validation_mode(ROOT) if args.mode == "auto" else args.mode
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
        calendar = json.loads(CALENDAR.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"FAIL tool-categories unreadable: {exc}")
        return 2
    extensions = extension_dirs(ROOT)
    errors = validate(
        data, extensions, ROOT, calendar=calendar,
        strict_evidence=(mode == "repo"))
    if errors:
        print(f"FAIL tool-categories mode={mode}")
        for error in errors:
            print("  " + error)
        return 2
    print(f"OK tool-categories: {len(extensions)} extension(s), {len(data['categories'])} categories mode={mode}")
    for warning in review_due_warnings(calendar):
        print("WARN " + warning)
    return 0


if __name__ == "__main__":
    sys.exit(main())
