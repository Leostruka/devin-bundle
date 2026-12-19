#!/usr/bin/env python3
"""gcal wrapper: offline free/busy + roteiro planning CLI (ICS-only).

Subcommands:
  free-busy (--ics FILE | --ics-url URL) [--from ISO --to ISO]
  plan      --tasks FILE.json (--ics FILE | --ics-url URL | --slots FILE.json)
            [--from ISO --to ISO]
  doctor    backend capability report

Backend scope (owner decision 2026-12-19): the Google OAuth and CalDAV
network backends were removed - no credentials, no event writes, no
add/apply subcommands. What remains is the offline path: read events
from local .ics files or unauthenticated .ics URLs, compute free/busy
windows, and pack tasks into free slots deterministically.

Output: JSON envelope {status, ...}. Exit 0 = ok.
Defaults: --from today 08:00 UTC, --to same day 20:00 UTC.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ics_local  # noqa: E402
import plan  # noqa: E402


_BUNDLE_VERSION = None


def _bundle_version():
    """Bundle version from the nearest manifest.json ancestor, cached.

    manifest.json sits at the install root in both the repo layout
    (extensions/<name>/ -> repo root) and the live install
    (%APPDATA%/devin/extensions/<name>/ -> %APPDATA%/devin). Only a
    JSON object with a "name" key counts as the bundle manifest;
    malformed or unrelated JSON yields "" rather than a guess.
    """
    global _BUNDLE_VERSION
    if _BUNDLE_VERSION is None:
        _BUNDLE_VERSION = ""
        for parent in Path(__file__).absolute().parents:
            mf = parent / "manifest.json"
            if mf.is_file():
                try:
                    data = json.loads(mf.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    break
                if isinstance(data, dict) and data.get("name"):
                    _BUNDLE_VERSION = str(data.get("version") or "")
                break
    return _BUNDLE_VERSION


def _stamp(payload):
    """Assert envelope contract v2 on a response dict (in place)."""
    if not isinstance(payload, dict):
        return payload
    payload["api_version"] = 2
    if not isinstance(payload.get("meta"), dict):
        payload["meta"] = {}
    payload["meta"].setdefault(
        "answered_by", {"bundle": _bundle_version(), "wrapper": "gcal"})
    return payload


def emit(payload, code=0):
    if isinstance(payload, list):
        payload = {"ok": True, "items": payload}
    _stamp(payload)
    json.dump(payload, sys.stdout, indent=2, sort_keys=False,
              default=str)
    sys.stdout.write("\n")
    sys.exit(code)


VALUE_FLAGS = {
    "--ics", "--ics-url", "--from", "--to", "--tasks", "--slots",
}
BOOL_FLAGS = set()
KNOWN_FLAGS = VALUE_FLAGS | BOOL_FLAGS


def _normalize(argv):
    """Split --flag=value into --flag value; reject unknown --* tokens
    and flags missing a value (issue #413: silent wrong-window bugs)."""
    out = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok.startswith("--") and "=" in tok:
            k, v = tok.split("=", 1)
            if k not in KNOWN_FLAGS:
                emit({"status": "error",
                      "stderr": f"unknown flag: {k}"}, 2)
            out += [k, v]
        elif tok.startswith("--"):
            if tok not in KNOWN_FLAGS:
                emit({"status": "error",
                      "stderr": f"unknown flag: {tok}"}, 2)
            out.append(tok)
        else:
            out.append(tok)
        i += 1
    for j, tok in enumerate(out):
        if tok in VALUE_FLAGS:
            if j + 1 >= len(out) or out[j + 1].startswith("--"):
                emit({"status": "error",
                      "stderr": f"flag {tok} needs a value"}, 2)
    return out


def _arg(argv, flag, default=None):
    if flag in argv:
        i = argv.index(flag)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


def _day_range(argv):
    now = datetime.now(timezone.utc)
    tmin = _arg(argv, "--from",
                now.replace(hour=8, minute=0, second=0,
                            microsecond=0).isoformat())
    tmax = _arg(argv, "--to",
                now.replace(hour=20, minute=0, second=0,
                            microsecond=0).isoformat())
    return tmin, tmax


def cmd_doctor():
    emit({
        "status": "ok",
        "backends": {"ics_file": True, "ics_url": True,
                     "google_oauth": False, "caldav": False},
        "writes": False,
        "hint": "offline ICS mode only; Google OAuth and CalDAV backends "
                "were removed 2026-12-19 - export your calendar to .ics",
    }, 0)


def _ics_result(text, src):
    """ics_busy dict -> (busy, extras) for the busy-from-source path."""
    res = ics_local.ics_busy(text)
    extras = {}
    if res["recurring"]:
        extras["recurring_events"] = res["recurring"]
        extras["hint"] = ("RRULE not expanded: recurring events "
                          "contribute only their first instance")
    if res["warnings"]:
        extras["warnings"] = res["warnings"]
    if res["all_day"]:
        extras["all_day"] = res["all_day"]
    return res["busy"], extras


def _busy_from_source(argv):
    """Return (busy, source, extras) or emit an error envelope."""
    ics = _arg(argv, "--ics")
    if ics:
        if not os.path.isfile(ics):
            emit({"status": "error",
                  "stderr": f"ics file not found: {ics}"}, 2)
        busy, extras = _ics_result(
            open(ics, encoding="utf-8", errors="replace").read(), "ics")
        return busy, "ics", extras
    ics_url = _arg(argv, "--ics-url")
    if ics_url:
        if not ics_url.startswith(("http://", "https://")):
            emit({"status": "error",
                  "stderr": "--ics-url must be http(s)"}, 2)
        try:
            with urllib.request.urlopen(
                    ics_url, timeout=ics_local.HTTP_TIMEOUT) as resp:
                text = resp.read().decode("utf-8", "replace")
        except Exception as e:
            emit({"status": "error",
                  "stderr": f"ics-url fetch failed: {e}"}, 1)
        busy, extras = _ics_result(text, "ics-url")
        return busy, "ics-url", extras
    emit({"status": "missing",
          "stderr": "no calendar source: pass --ics FILE or "
                    "--ics-url URL (offline ICS mode)"}, 1)


def cmd_free_busy(argv):
    tmin, tmax = _day_range(argv)
    busy, src, extras = _busy_from_source(argv)
    out = {"status": "ok", "source": src, "from": tmin, "to": tmax,
           "busy": busy,
           "free_slots": ics_local.free_slots(busy, tmin, tmax)}
    if extras:
        for k in ("recurring_events", "hint", "warnings", "all_day"):
            if k in extras:
                out[k] = extras[k]
    emit(out)


def cmd_plan(argv):
    tasks_file = _arg(argv, "--tasks")
    if not tasks_file or not os.path.isfile(tasks_file):
        emit({"status": "error",
              "stderr": "--tasks FILE.json required and must exist"}, 2)
    try:
        with open(tasks_file, encoding="utf-8") as fh:
            tasks = json.loads(fh.read())
    except (OSError, ValueError) as e:
        emit({"status": "error", "stderr": f"bad tasks file: {e}"}, 2)
    slots_file = _arg(argv, "--slots")
    extras = None
    if slots_file:
        try:
            with open(slots_file, encoding="utf-8") as fh:
                slots = json.loads(fh.read())
        except (OSError, ValueError) as e:
            emit({"status": "error", "stderr": f"bad slots file: {e}"}, 2)
        if isinstance(slots, dict):
            slots = slots.get("free_slots", [])
    else:
        tmin, tmax = _day_range(argv)
        busy, _, extras = _busy_from_source(argv)
        slots = ics_local.free_slots(busy, tmin, tmax)
    try:
        roteiro = plan.pack(tasks, slots)
    except ValueError as e:
        emit({"status": "error", "stderr": f"bad plan input: {e}"}, 2)
    out = {"status": "ok", "roteiro": roteiro}
    if extras:
        for k in ("recurring_events", "hint", "warnings"):
            if k in extras:
                out[k] = extras[k]
    emit(out)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        emit({"usage": "wrapper.py <free-busy|plan|doctor> [args]",
              "subcommands": ["free-busy", "plan", "doctor"]},
             0 if argv else 2)
    argv = [argv[0]] + _normalize(argv[1:])
    if argv[0] == "doctor":
        cmd_doctor()
    elif argv[0] == "free-busy":
        cmd_free_busy(argv[1:])
    elif argv[0] == "plan":
        cmd_plan(argv[1:])
    elif argv[0] in ("add", "apply"):
        emit({"status": "removed",
              "stderr": "event writes left with the network backends "
                        "(2026-12-19); the wrapper is offline read/plan only"},
             2)
    else:
        emit({"status": "rejected",
              "stderr": f"unknown subcommand: {argv[0]}"}, 2)


if __name__ == "__main__":
    main()
