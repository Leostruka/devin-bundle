#!/usr/bin/env python3
"""probe-model-pricing - verify live cost truth for operational model pins.

User decision 2026-12-09 (D1): keep only free tier and be informed about
any switch as early as possible. Static registry facts cannot detect a
vendor pricing change, so this probe compares the live `devin models list`
output against the operational pins declared in data/bundle-models.json
and config.json. Any pin that stops being Free is drift: the free-only
policy is then violated in reality and the user must be notified.

The probe is read-only. It writes a fixed local state file
(.devin/scratch/model-pricing-probe.json) so the audit can check drift
and evidence freshness offline. --out writes an additional dated copy and
refuses to overwrite. Stdout is Envelope v2 JSON.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("probe-model-pricing")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

STATE_PATH = os.path.join(".devin", "scratch", "model-pricing-probe.json")
REGISTRY_PATH = os.path.join("data", "bundle-models.json")
CONFIG_PATH = "config.json"

# Model rows inside `devin models list` look like:
#   swe-2-1-medium                          SWE-2.1 Medium  [262K context, Free]
#   swe-2-1-low-lightning                   SWE-2.1 Ultrafast Low  [262K context, $5 / 1M Input ...]
ROW_RE = re.compile(r"^\s{2}(\S+)\s{2,}.*\[([^\]]+)\]\s*$")


def parse_models_list(text):
    """Parse `devin models list` text into {id: cost row}.

    cost row: {"free": bool, "detail": bracket-content}. Lines that are
    family headers, aliases, or blank are ignored. Only rows carrying a
    bracketed cost annotation count.
    """
    rows = {}
    for line in text.splitlines():
        match = ROW_RE.match(line)
        if not match:
            continue
        model_id, bracket = match.group(1), match.group(2).strip()
        rows[model_id] = {
            "free": "free" in bracket.lower(),
            "detail": bracket[:240],
        }
    return rows


def operational_pins(registry, config):
    """Operational ids: registry role mappings plus config pins.

    Mirrors the audit c31b scoping rule so probe and audit watch exactly
    the same set.
    """
    role_mapped = set()
    for key in ("default_parent_model", "default_subagent_model",
                "fast_role_model", "medium_role_model", "advisor_role_model",
                "max_role_model"):
        val = registry.get(key, "")
        if val:
            role_mapped.add(val)
    for entry in registry.get("models", []):
        if entry.get("is_default_parent") or entry.get("is_default_subagent"):
            mid = entry.get("id", "")
            if mid:
                role_mapped.add(mid)
    pinned = {config.get("agent", {}).get("model", ""),
              config.get("agent", {}).get("subagent_model", "")}
    return sorted((pinned | role_mapped) - {""})


def compare_pins(pins, live_rows):
    """Compare operational pins against live cost rows."""
    compared = {}
    drift = []
    for pin in pins:
        row = live_rows.get(pin)
        if row is None:
            compared[pin] = {"live_status": "missing", "free": None,
                             "drift": True}
            drift.append(pin)
        elif row["free"]:
            compared[pin] = {"live_status": "free", "free": True,
                             "drift": False, "detail": row["detail"]}
        else:
            compared[pin] = {"live_status": "paid", "free": False,
                             "drift": True, "detail": row["detail"]}
            drift.append(pin)
    return {"pins": compared, "drift": sorted(drift),
            "all_free": not drift}


def load_json(path):
    try:
        with open(path, encoding="utf-8-sig") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}


def run_models_list(timeout):
    path = shutil.which("devin")
    if not path:
        return {"status": "unavailable", "detail": "devin CLI not on PATH",
                "stdout": "", "returncode": None}
    try:
        proc = subprocess.run(
            [path, "models", "list"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"status": "error", "detail": "devin models list timed out",
                "stdout": "", "returncode": None}
    except OSError as exc:
        return {"status": "error", "detail": str(exc)[:240],
                "stdout": "", "returncode": None}
    if proc.returncode != 0:
        return {"status": "error",
                "detail": (proc.stderr.strip() or "devin models list failed")[:240],
                "stdout": proc.stdout, "returncode": proc.returncode}
    return {"status": "ok", "detail": "", "stdout": proc.stdout,
            "returncode": proc.returncode}


def build_report(cli_result, registry, config, now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    pins = operational_pins(registry, config)
    report = {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_command": "devin models list",
        "cli_status": cli_result["status"],
        "policy": "free_only",
    }
    if cli_result["status"] != "ok":
        report["verification"] = "incomplete"
        report["detail"] = cli_result["detail"]
        report["pins"] = {}
        report["drift"] = []
        report["all_free"] = None
        return report
    live_rows = parse_models_list(cli_result["stdout"])
    comparison = compare_pins(pins, live_rows)
    report["verification"] = "complete"
    report["live_model_rows"] = len(live_rows)
    report.update(comparison)
    return report


def write_state(report, path=STATE_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def write_dated_copy(path, report):
    if os.path.exists(path):
        return "refusing to overwrite existing file: " + path
    try:
        with open(path, "x", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, indent=1, ensure_ascii=False, sort_keys=True)
            fh.write("\n")
    except OSError as exc:
        return "cannot write report: " + str(exc)
    return ""


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="verify live model pricing for operational pins (free-only policy)")
    parser.add_argument("--json", action="store_true",
                        help="emit Envelope v2 JSON on stdout")
    parser.add_argument("--out", help="write dated evidence copy; refuses overwrite")
    parser.add_argument("--no-write", action="store_true",
                        help="do not update the audit state file")
    parser.add_argument("--timeout", type=float, default=30.0,
                        help="devin CLI timeout in seconds, clamped to 5..120")
    args = parser.parse_args(argv)

    timeout = min(120.0, max(5.0, args.timeout))
    cli_result = run_models_list(timeout)
    registry = load_json(REGISTRY_PATH)
    config = load_json(CONFIG_PATH)
    report = build_report(cli_result, registry, config)

    write_error = ""
    if not args.no_write and report["cli_status"] == "ok":
        try:
            write_state(report)
        except OSError as exc:
            write_error = "cannot write state file: " + str(exc)
    if args.out:
        write_error = write_dated_copy(args.out, report) or write_error

    if write_error:
        payload = {"ok": False, "error": write_error}
        if args.json:
            sys.stdout.write(_dumps(payload) + "\n")
        else:
            sys.stderr.write("ERROR " + write_error + "\n")
        return 2

    if args.json or not args.out:
        sys.stdout.write(_dumps({"ok": True, "result": report}) + "\n")
    else:
        sys.stdout.write("OK wrote pricing probe to %s\n" % args.out)

    if report["cli_status"] != "ok":
        return 3
    if report["drift"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
