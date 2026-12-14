#!/usr/bin/env python3
"""delegation-contract - typed delegation contract validator (ticket 04, F3).

Dossier F3: turn the textual dispatch convention into a validated
contract carrying ownership, budget, artifact schema, stop conditions
and closure evidence. Sophontic/harness lessons apply to delegation
too: a dispatch without bounded ownership and explicit closure criteria
is how scope creep, fabricated cost numbers and premature "done" claims
enter the ledger.

Contract schema v1 (JSON object):
  schema_version   integer, must be 1
  task             non-empty string, the bounded slice statement
  ownership.write_allowlist   non-empty list of project-relative paths;
                   backslashes normalized, absolute paths and any ".."
                   segment rejected (traversal never writable)
  budget.max_minutes          number > 0
  budget.cost_class           known | estimated | unknown
  budget.estimated_*          forbidden when cost_class is unknown -
                              unknown never becomes a fabricated number;
                              caps like max_tokens stay honest and allowed
  artifact_schema.required_fields   non-empty list of non-empty strings
  stop_conditions  non-empty list of non-empty strings
  closure          optional object with evidence_command/expect strings

CLI: validate PATH [--json]. Envelope v2. Exit 0 valid, 2 invalid or
unreadable. Stdlib only, offline, read-only. The validator functions
are importable for the subagent-trace integration.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("delegation-contract")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

COST_CLASSES = ("known", "estimated", "unknown")
# numeric estimate keys forbidden when cost_class is unknown: a cap
# (max_*) constrains spend honestly, an estimate fabricates knowledge
ESTIMATE_KEY_RE = re.compile(r"^(estimated|est_|cost)", re.IGNORECASE)
_DRIVE_OR_ROOT_RE = re.compile(r"^(?:[A-Za-z]:)?[\\/]")


def contract_hash(data):
    """Canonical sha256 over the contract, key order independent."""
    import hashlib
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _norm_path(raw):
    return raw.replace("\\", "/")


def validate_contract(data):
    """Return list of typed error strings; empty means valid."""
    errors = []
    if not isinstance(data, dict):
        return ["contract root must be a JSON object"]

    if data.get("schema_version") != 1:
        errors.append("schema_version missing or not 1")

    task = data.get("task")
    if not (isinstance(task, str) and task.strip()):
        errors.append("task must be a non-empty string")

    ownership = data.get("ownership")
    if not isinstance(ownership, dict):
        errors.append("ownership must be an object")
    else:
        allow = ownership.get("write_allowlist")
        if not (isinstance(allow, list) and allow):
            errors.append("ownership.write_allowlist must be a non-empty list")
        else:
            for entry in allow:
                if not isinstance(entry, str) or not entry.strip():
                    errors.append("ownership entry must be a non-empty string")
                    continue
                norm = _norm_path(entry.strip())
                if _DRIVE_OR_ROOT_RE.match(norm):
                    errors.append(
                        "ownership entry %r is absolute - only "
                        "project-relative paths are writable" % entry)
                    continue
                segments = [s for s in norm.split("/") if s not in ("", ".")]
                if any(s == ".." for s in segments):
                    errors.append(
                        "ownership entry %r contains traversal - '..' "
                        "segments are never writable" % entry)

    budget = data.get("budget")
    if not isinstance(budget, dict):
        errors.append("budget must be an object")
    else:
        minutes = budget.get("max_minutes")
        if not (isinstance(minutes, (int, float))
                and not isinstance(minutes, bool) and minutes > 0):
            errors.append("budget.max_minutes must be a number > 0")
        cost_class = budget.get("cost_class")
        if cost_class not in COST_CLASSES:
            errors.append("budget.cost_class missing or invalid "
                          "(expected one of %s)" % "/".join(COST_CLASSES))
        elif cost_class == "unknown":
            for key in budget:
                if key == "cost_class":
                    continue  # classifier field, not a numeric estimate
                if ESTIMATE_KEY_RE.match(key):
                    errors.append(
                        "budget key %r forbidden when cost_class is unknown - "
                        "unknown cost must never become a fabricated number"
                        % key)

    artifact = data.get("artifact_schema")
    if not isinstance(artifact, dict):
        errors.append("artifact_schema must be an object")
    else:
        fields = artifact.get("required_fields")
        if not (isinstance(fields, list) and fields
                and all(isinstance(f, str) and f for f in fields)):
            errors.append(
                "artifact_schema.required_fields must be a non-empty "
                "list of non-empty strings")

    stops = data.get("stop_conditions")
    if not (isinstance(stops, list) and stops
            and all(isinstance(s, str) and s for s in stops)):
        errors.append("stop_conditions must be a non-empty list "
                      "of non-empty strings")

    closure = data.get("closure")
    if closure is not None:
        if not isinstance(closure, dict):
            errors.append("closure must be an object when present")
        else:
            for key in ("evidence_command", "expect"):
                if key in closure and not isinstance(closure[key], str):
                    errors.append("closure.%s must be a string" % key)

    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="validate a typed delegation contract")
    parser.add_argument("mode", nargs="?", default=None)
    parser.add_argument("path", nargs="?", default=None)
    parser.add_argument("--json", action="store_true",
                        help="emit Envelope v2 JSON")
    args = parser.parse_args(argv)

    path = args.path
    if args.mode and args.mode != "validate" and args.path is None:
        path = args.mode  # bare: delegation_contract.py FILE

    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, TypeError) as exc:
        print(_dumps({"ok": False, "status": "error",
                      "result": {"errors": ["cannot read contract: %s" % exc],
                                 "warnings": []}}))
        return 2

    errors = validate_contract(data)
    ok = not errors
    result = {"errors": errors, "warnings": [],
              "path": os.path.abspath(path)}
    if ok:
        result["contract_hash"] = contract_hash(data)
    print(_dumps({"ok": ok, "status": "ok" if ok else "error",
                  "result": result}))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
