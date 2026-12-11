#!/usr/bin/env python3
"""tool-category-curation.py - human arbitration for ISSUE-07 gold artifacts.

The agent may prepare and validate evidence, but final gold-standard quality
approval belongs to the user. This CLI records that decision with explicit
provenance instead of allowing opaque manual edits or agent self-approval.

Commands:
  pending  --registry PATH
  approve CATEGORY --index N --evidence TEXT [--user-rank N] [--user-notes TEXT]
  reject   CATEGORY --index N --evidence TEXT [--user-notes TEXT]
  arbitrate CATEGORY --id TEXT --decision TEXT --evidence TEXT --user-notes TEXT

Decisions are write-once: an approved or rejected artifact is never silently
overwritten by this tool. All output is envelope v2 JSON.
"""
import argparse
import datetime
import importlib.util
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("tool-category-curation")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "data" / "tool-categories.json"
DEFAULT_CALENDAR = ROOT / "data" / "tool-category-review-calendar.json"


def _fail(code, message, rc=2):
    print(_dumps({"ok": False, "error": {"code": code, "message": message}}))
    return rc


def _load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"registry unreadable: {exc}") from exc


def _write_json_atomic(path, data):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    os.replace(tmp, path)


def _validator_module():
    script = ROOT / "scripts" / "check-tool-categories.py"
    spec = importlib.util.spec_from_file_location("check_tool_categories", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _validate_registry(data):
    module = _validator_module()
    extensions = module.extension_dirs(ROOT)
    try:
        calendar = json.loads(DEFAULT_CALENDAR.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        calendar = None
    return module.validate(
        data, extensions, ROOT, calendar=calendar,
        strict_evidence=(module.validation_mode(ROOT) == "repo"))


def _category(data, cid):
    categories = data.get("categories") if isinstance(data, dict) else None
    category = categories.get(cid) if isinstance(categories, dict) else None
    if not isinstance(category, dict):
        raise KeyError(f"unknown category: {cid}")
    return category


def _entry(data, cid, index):
    category = _category(data, cid)
    corpus = category.get("gold_corpus")
    if not isinstance(corpus, list):
        raise IndexError(f"{cid}: gold_corpus missing")
    if index < 0 or index >= len(corpus):
        raise IndexError(f"{cid}: gold_corpus index out of range: {index}")
    return corpus[index]


def _pending_rows(data):
    rows = []
    categories = data.get("categories") if isinstance(data, dict) else {}
    if not isinstance(categories, dict):
        return rows
    for cid, category in sorted(categories.items()):
        corpus = category.get("gold_corpus") if isinstance(category, dict) else None
        if not isinstance(corpus, list):
            continue
        for index, entry in enumerate(corpus):
            if not isinstance(entry, dict):
                continue
            approval = entry.get("approval")
            if isinstance(approval, dict) and approval.get("status") == "pending_user":
                rows.append({
                    "category": cid,
                    "index": index,
                    "source": entry.get("source") or entry.get("path") or "",
                    "target_outcome": entry.get("target_outcome") or "",
                    "why_exemplary": entry.get("why_exemplary") or "",
                    "techniques": entry.get("techniques") or [],
                    "subgoals": entry.get("subgoals") or [],
                    "agent_notes": entry.get("agent_notes") or "",
                    "negative_constraints": entry.get("negative_constraints") or [],
                    "approval": approval,
                })
    return rows


def _arbitration_rows(data):
    rows = []
    categories = data.get("categories") if isinstance(data, dict) else {}
    if not isinstance(categories, dict):
        return rows
    for cid, category in sorted(categories.items()):
        if not isinstance(category, dict):
            continue
        arbitration = category.get("human_arbitration")
        if not isinstance(arbitration, dict):
            continue
        pending = arbitration.get("pending")
        if not isinstance(pending, list):
            continue
        details = arbitration.get("pending_details")
        if not isinstance(details, list):
            details = []
        by_index = {
            item.get("pending_index"): item for item in details
            if isinstance(item, dict)
        }
        for index, text in enumerate(pending):
            detail = by_index.get(index, {})
            rows.append({
                "category": cid,
                "pending_index": index,
                "text": text,
                "id": detail.get("id") or "",
                "decision_options": detail.get("decision_options") or [],
                "blocks": detail.get("blocks") or [],
                "evidence": detail.get("evidence") or [],
            })
    return rows


def _require_evidence(args):
    evidence = str(args.evidence or "").strip()
    if not evidence:
        raise ValueError("--evidence is required and must cite the user decision")
    return evidence


def _apply_decision(data, args, decision):
    entry = _entry(data, args.category, args.index)
    approval = entry.get("approval")
    if not isinstance(approval, dict):
        raise ValueError("gold artifact has no approval object")
    status = approval.get("status")
    if status != "pending_user":
        raise RuntimeError(
            f"decision already recorded with status {status}; refusing overwrite")
    evidence = _require_evidence(args)
    user_notes = str(getattr(args, "user_notes", None) or "").strip()
    if not user_notes:
        raise ValueError("--user-notes is required so the human quality judgment is explicit")
    today = datetime.date.today().isoformat()
    approval.update({
        "status": decision,
        "approved_by": "user",
        "approved_at": today,
        "evidence": evidence,
    })
    entry["approved"] = decision == "approved"
    if getattr(args, "user_rank", None) is not None:
        entry["user_rank"] = args.user_rank
    entry["user_notes"] = user_notes
    return entry


def _apply_arbitration_decision(data, args):
    category = _category(data, args.category)
    arbitration = category.get("human_arbitration")
    if not isinstance(arbitration, dict):
        raise ValueError(f"{args.category}: human_arbitration missing")
    decisions = arbitration.get("decisions")
    if not isinstance(decisions, list):
        raise ValueError(f"{args.category}: human_arbitration.decisions missing")
    if any(isinstance(item, dict) and item.get("id") == args.id for item in decisions):
        raise RuntimeError(f"arbitration decision already recorded for {args.id}")
    details = arbitration.get("pending_details")
    if not isinstance(details, list):
        raise ValueError(f"{args.category}: human_arbitration.pending_details missing")
    detail = next(
        (item for item in details
         if isinstance(item, dict) and item.get("id") == args.id),
        None)
    if detail is None:
        raise ValueError(f"unknown pending arbitration id: {args.id}")
    options = detail.get("decision_options")
    if not isinstance(options, list) or args.decision not in options:
        raise ValueError(
            "decision must be one of decision_options: " + ", ".join(
                str(item) for item in options or []))
    pending = arbitration.get("pending")
    pending_index = detail.get("pending_index")
    if (not isinstance(pending, list) or not isinstance(pending_index, int)
            or isinstance(pending_index, bool)
            or pending_index < 0 or pending_index >= len(pending)):
        raise ValueError(f"{args.id}: pending_index is not resolvable")
    evidence = _require_evidence(args)
    user_notes = str(getattr(args, "user_notes", None) or "").strip()
    if not user_notes:
        raise ValueError("--user-notes is required so the human arbitration judgment is explicit")
    decision = {
        "id": detail["id"],
        "pending_index_at_decision": pending_index,
        "pending_text": pending[pending_index],
        "decision": args.decision,
        "decision_options": list(options),
        "blocks": list(detail.get("blocks") or []),
        "supporting_evidence": list(detail.get("evidence") or []),
        "decided_by": "user",
        "decided_at": datetime.date.today().isoformat(),
        "decision_evidence": evidence,
        "user_notes": user_notes,
    }
    decisions.append(decision)
    del pending[pending_index]
    remaining = []
    for item in details:
        if not isinstance(item, dict) or item.get("id") == args.id:
            continue
        item_index = item.get("pending_index")
        if isinstance(item_index, int) and not isinstance(item_index, bool) and item_index > pending_index:
            item["pending_index"] = item_index - 1
        remaining.append(item)
    arbitration["pending_details"] = remaining
    return decision


def _add_registry_arg(parser):
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY),
                        help="tool-categories JSON path")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tool-category-curation.py")
    sub = parser.add_subparsers(dest="command", required=True)
    pending = sub.add_parser("pending")
    _add_registry_arg(pending)
    for name, decision in (("approve", "approved"), ("reject", "rejected")):
        cmd = sub.add_parser(name)
        cmd.set_defaults(decision=decision)
        cmd.add_argument("category")
        cmd.add_argument("--index", type=int, required=True)
        cmd.add_argument("--evidence")
        cmd.add_argument("--user-rank", type=int)
        cmd.add_argument("--user-notes")
        _add_registry_arg(cmd)
    arbitrate = sub.add_parser("arbitrate")
    arbitrate.add_argument("category")
    arbitrate.add_argument("--id", required=True)
    arbitrate.add_argument("--decision", required=True)
    arbitrate.add_argument("--evidence")
    arbitrate.add_argument("--user-notes")
    _add_registry_arg(arbitrate)
    args = parser.parse_args(argv)

    try:
        data = _load_json(args.registry)
    except ValueError as exc:
        return _fail("E_IO", str(exc))

    if args.command == "pending":
        rows = _pending_rows(data)
        arbitration = _arbitration_rows(data)
        print(_dumps({"ok": True, "result": {
            "pending": rows,
            "count": len(rows),
            "arbitration": arbitration,
            "arbitration_count": len(arbitration),
        }}))
        return 0

    if args.command == "arbitrate":
        pre_errors = _validate_registry(data)
        if pre_errors:
            return _fail("E_VALIDATION", "registry invalid before arbitration: " + "; ".join(pre_errors[:8]))
        try:
            decision = _apply_arbitration_decision(data, args)
        except ValueError as exc:
            return _fail("E_INPUT", str(exc))
        except KeyError as exc:
            return _fail("E_INPUT", str(exc))
        except RuntimeError as exc:
            return _fail("E_CONFLICT", str(exc), rc=3)
        errors = _validate_registry(data)
        if errors:
            return _fail("E_VALIDATION", "; ".join(errors[:8]))
        try:
            _write_json_atomic(args.registry, data)
        except OSError as exc:
            return _fail("E_IO", f"registry write failed: {exc}")
        print(_dumps({"ok": True, "result": {
            "category": args.category,
            "id": args.id,
            "decision": decision,
            "registry": str(args.registry),
        }}))
        return 0

    try:
        entry = _apply_decision(data, args, args.decision)
    except ValueError as exc:
        return _fail("E_INPUT", str(exc))
    except (KeyError, IndexError) as exc:
        return _fail("E_INPUT", str(exc))
    except RuntimeError as exc:
        return _fail("E_CONFLICT", str(exc), rc=3)

    errors = _validate_registry(data)
    if errors:
        return _fail("E_VALIDATION", "; ".join(errors[:8]))

    try:
        _write_json_atomic(args.registry, data)
    except OSError as exc:
        return _fail("E_IO", f"registry write failed: {exc}")

    print(_dumps({"ok": True, "result": {
        "category": args.category,
        "index": args.index,
        "decision": args.decision,
        "approved": entry.get("approved"),
        "approval": entry.get("approval"),
        "registry": str(args.registry),
    }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
