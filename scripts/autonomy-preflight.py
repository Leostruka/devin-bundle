#!/usr/bin/env python3
"""autonomy-preflight - record an isolation boundary for unattended runs.

This is an attestation and checklist tool, not a sandbox detector. Devin CLI
exposes sandbox launch controls (`--sandbox` / `DEVIN_SANDBOX`) and platform
prerequisites, but no reliable in-session query that proves the current exec
environment is sandboxed. A passing result therefore means the operator has
recorded a coherent boundary decision before dispatch; it never means this
script created or verified OS-level isolation.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("autonomy-preflight")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

MODES = ("sandbox", "container", "host")
NETWORK_POSTURES = ("none", "restricted", "full", "unknown")
CREDENTIAL_POSTURES = ("none", "nonprod-only", "production", "unknown")
DATABASE_BOUNDARIES = ("none", "isolated-test", "nonprod", "production", "unknown")
SAFE_CREDENTIAL_POSTURES = ("none", "nonprod-only")
SAFE_DATABASE_BOUNDARIES = ("none", "isolated-test", "nonprod")

DEFAULT_NETWORK_POSTURE = "restricted"
DEFAULT_CREDENTIAL_POSTURE = "nonprod-only"
DEFAULT_DATABASE_BOUNDARY = "none"

LAUNCH_COMMAND_EXAMPLES = {
    "sandbox": "devin --sandbox --permission-mode autonomous",
    "container": None,
    "host": "devin --permission-mode smart",
}


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def check(checks, check_id, status, detail):
    checks.append({"id": check_id, "status": status, "detail": detail})


def summarize(checks):
    out = {"pass": 0, "fail": 0, "warn": 0, "skip": 0}
    for item in checks:
        status = item.get("status")
        if status in out:
            out[status] += 1
    return out


def normalize_write_root(raw):
    entry = {
        "input": raw,
        "path": "",
        "exists": False,
        "is_dir": False,
        "unscoped_home_or_root": False,
        "error": "",
    }
    if not str(raw or "").strip():
        entry["error"] = "empty write root"
        return entry
    try:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = Path.cwd() / path
        resolved = path.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        entry["error"] = str(exc)
        return entry

    entry["path"] = str(resolved)
    entry["exists"] = resolved.exists()
    entry["is_dir"] = resolved.is_dir()
    try:
        home = Path.home().resolve(strict=False)
    except (OSError, RuntimeError):
        home = None
    is_root = resolved.parent == resolved
    is_home_or_ancestor = bool(home) and (
        resolved == home or resolved in home.parents)
    entry["unscoped_home_or_root"] = is_root or is_home_or_ancestor
    return entry


def high_risk_status(high_risk, detail):
    if high_risk:
        return "fail", detail
    return "warn", detail + " (low risk: warning only)"


def build_report(args):
    high_risk = args.risk == "high"
    network = args.network_posture or DEFAULT_NETWORK_POSTURE
    credentials = args.credential_posture or DEFAULT_CREDENTIAL_POSTURE
    database = args.database_boundary or DEFAULT_DATABASE_BOUNDARY
    launcher = (args.launcher or "").strip() or None
    roots = [normalize_write_root(raw) for raw in args.write_root]
    checks = []

    if not args.mode:
        check(checks, "mode_selected", "fail",
              "select sandbox, container, or host before unattended dispatch")
    else:
        check(checks, "mode_selected", "pass",
              "boundary mode recorded as " + args.mode)

    if roots:
        check(checks, "write_roots_present", "pass",
              str(len(roots)) + " write root(s) recorded")
    else:
        check(checks, "write_roots_present", "fail",
              "at least one explicit --write-root is required")

    invalid = [
        r for r in roots
        if r["error"] or (r["exists"] and not r["is_dir"])]
    missing = [r for r in roots if not r["error"] and not r["exists"]]
    unscoped = [r for r in roots if r["unscoped_home_or_root"]]
    if not roots:
        check(checks, "write_roots_valid", "skip",
              "no write roots to validate")
    elif invalid:
        detail = "; ".join(
            (r["input"] or r["path"]) + " is not a usable directory"
            for r in invalid)
        check(checks, "write_roots_valid", "fail", detail)
    elif missing:
        detail = "; ".join(
            r["input"] + " does not exist in the preflight environment"
            for r in missing)
        check(checks, "write_roots_valid", "warn",
              detail + "; verify it inside the selected boundary")
    else:
        check(checks, "write_roots_valid", "pass",
              "all write roots are existing directories")

    if unscoped:
        detail = "; ".join(
            r["path"] + " is a filesystem root, home directory, or home ancestor"
            for r in unscoped)
        status, detail = high_risk_status(high_risk, detail)
        check(checks, "no_unscoped_home_write_access", status, detail)
    elif roots and not invalid:
        check(checks, "no_unscoped_home_write_access", "pass",
              "write roots do not grant the whole home directory or filesystem root")
    else:
        check(checks, "no_unscoped_home_write_access", "skip",
              "no valid write roots to evaluate")

    if network == "unknown":
        status, detail = high_risk_status(
            high_risk, "network posture is unknown")
        check(checks, "network_posture_declared", status, detail)
    else:
        check(checks, "network_posture_declared", "pass",
              "network posture recorded as " + network)
    if network == "full":
        check(checks, "network_scope", "warn",
              "full network access is declared; confirm it is necessary")
    else:
        check(checks, "network_scope", "pass",
              "network posture is not unrestricted-full")

    if credentials in SAFE_CREDENTIAL_POSTURES:
        check(checks, "no_production_credentials", "pass",
              "credential posture recorded as " + credentials)
    else:
        status, detail = high_risk_status(
            high_risk,
            "credential posture must not be production or unknown for high-risk unattended runs")
        check(checks, "no_production_credentials", status, detail)

    if database in SAFE_DATABASE_BOUNDARIES:
        check(checks, "no_production_database", "pass",
              "database boundary recorded as " + database)
    else:
        status, detail = high_risk_status(
            high_risk,
            "database boundary must not be production or unknown for high-risk unattended runs")
        check(checks, "no_production_database", status, detail)

    reason = (args.host_override_reason or "").strip()
    if args.mode == "host":
        if not args.approve_host:
            check(checks, "host_user_override", "fail",
                  "host execution requires --approve-host")
        elif not reason:
            check(checks, "host_user_override", "fail",
                  "host execution requires --host-override-reason")
        else:
            check(checks, "host_user_override", "pass",
                  "explicit user-approved host override recorded")
    else:
        check(checks, "host_user_override", "skip",
              "host override is not required for "
              + (args.mode or "unselected mode"))

    if args.mode == "sandbox" and sys.platform.startswith("win"):
        check(checks, "sandbox_platform_prerequisite", "warn",
              "Devin sandbox on Windows requires running inside WSL 2")
    else:
        check(checks, "sandbox_platform_prerequisite", "skip",
              "no platform prerequisite warning applies")

    check(checks, "sandbox_state_detection", "warn",
          "sandbox state is not reliably detectable in-session; "
          "this is an attestation, not enforcement")
    if launcher:
        check(checks, "launch_command_documented", "pass",
              "exact launcher recorded")
    else:
        check(checks, "launch_command_documented", "warn",
              "exact launcher not supplied; record the runtime-specific "
              "launch command in the ledger")
    if args.ledger is not None:
        check(checks, "ledger_record", "pass",
              "ledger append requested; final status is reported in the ledger field")
    else:
        check(checks, "ledger_record", "warn",
              "no --ledger supplied; copy this JSON into the run ledger before dispatch")

    root_values = [r["path"] for r in roots if r["path"]]
    failed = any(item["status"] == "fail" for item in checks)
    mode = args.mode
    report = {
        "ok": not failed,
        "status": "rejected" if failed else "ok",
        "generated_at": utc_now(),
        "run_id": args.run_id or None,
        "mode": mode,
        "risk": args.risk,
        "write_roots": root_values,
        "write_root_details": roots,
        "network_posture": network,
        "credential_posture": credentials,
        "database_boundary": database,
        "posture_sources": {
            "network_posture": "cli" if args.network_posture else "default_attestation",
            "credential_posture": "cli" if args.credential_posture else "default_attestation",
            "database_boundary": "cli" if args.database_boundary else "default_attestation",
        },
        "host_override": {
            "approved": bool(args.approve_host),
            "reason": reason,
        },
        "launch_command": {
            "example": LAUNCH_COMMAND_EXAMPLES.get(mode),
            "recorded": launcher,
            "exact_command_required_in_ledger": True,
        },
        "sandbox_state": {
            "detectable_in_session": False,
            "detection_method": None,
            "note": "Devin CLI exposes launch controls and setup prerequisites, "
                    "but no reliable in-session sandbox-state query; do not "
                    "treat this result as enforcement.",
        },
        "enforcement": {
            "preflight_enforces_boundary": False,
            "permission_config_is_security_boundary": False,
            "hooks_are_security_boundary": False,
            "boundary_is_operator_attestation": True,
        },
        "absence_attestations": {
            "no_production_credentials": credentials in SAFE_CREDENTIAL_POSTURES,
            "no_production_database": database in SAFE_DATABASE_BOUNDARIES,
            "no_unscoped_home_directory_write_access": bool(roots) and not unscoped and not invalid,
        },
        "checklist": checks,
        "summary": summarize(checks),
        "ledger": {
            "path": None,
            "appended": False,
            "format": "jsonl",
        },
    }
    return report


def set_check(report, check_id, status, detail):
    for item in report["checklist"]:
        if item["id"] == check_id:
            item["status"] = status
            item["detail"] = detail
            break
    report["summary"] = summarize(report["checklist"])


def resolve_ledger_path(path_text):
    path_text = str(path_text or "").strip()
    if not path_text:
        raise ValueError("ledger path is empty")
    path = Path(path_text).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve(strict=False)


def append_ledger(path_text, payload):
    path = resolve_ledger_path(path_text)
    if path.exists() and path.is_dir():
        raise ValueError("ledger path is a directory: " + str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return str(path)


def parser():
    p = argparse.ArgumentParser(
        description="Preflight attestation for unattended autonomy isolation.")
    p.add_argument("--mode", choices=MODES,
                   help="isolation boundary selected for the run")
    p.add_argument("--write-root", action="append", default=[],
                   help="writable root to record; repeat for multiple roots")
    p.add_argument("--network-posture", choices=NETWORK_POSTURES,
                   help="declared network posture; default attestation is restricted")
    p.add_argument("--credential-posture", choices=CREDENTIAL_POSTURES,
                   help="declared credential posture; default attestation is nonprod-only")
    p.add_argument("--database-boundary", choices=DATABASE_BOUNDARIES,
                   help="declared database boundary; default attestation is none")
    p.add_argument("--risk", choices=("high", "low"), default="high",
                   help="high risk requires nonproduction credentials/database and scoped writes")
    p.add_argument("--approve-host", action="store_true",
                   help="record explicit user approval for host execution")
    p.add_argument("--host-override-reason", default="",
                   help="user-approved reason required with --approve-host")
    p.add_argument("--launcher", default="",
                   help="exact launch command or container invocation being attested")
    p.add_argument("--ledger",
                   help="append the final JSON record to this JSONL run ledger")
    p.add_argument("--run-id", default="",
                   help="optional run identifier copied into the record")
    p.add_argument("--json", action="store_true",
                   help="emit JSON; accepted for explicitness because JSON "
                        "is the only output format")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    report = build_report(args)

    if args.ledger is not None:
        try:
            ledger_path = str(resolve_ledger_path(args.ledger))
            report["ledger"]["path"] = ledger_path
            report["ledger"]["appended"] = True
            append_ledger(args.ledger, _stamp(report))
            set_check(report, "ledger_record", "pass",
                      "preflight record appended to " + ledger_path)
        except (OSError, RuntimeError, ValueError) as exc:
            report["ledger"]["path"] = args.ledger
            report["ledger"]["appended"] = False
            report["ledger"]["error"] = str(exc)
            set_check(report, "ledger_record", "fail",
                      "ledger append failed: " + str(exc))

    failed = any(item["status"] == "fail" for item in report["checklist"])
    report["ok"] = not failed
    if failed:
        report["status"] = (
            "error" if report["ledger"].get("error") else "rejected")
    else:
        report["status"] = "ok"
    report["summary"] = summarize(report["checklist"])

    print(_dumps(report, indent=2, ensure_ascii=False))
    if report["status"] == "error":
        return 2
    if not report["ok"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
