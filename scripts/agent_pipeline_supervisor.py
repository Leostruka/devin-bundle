#!/usr/bin/env python3
"""agent_pipeline_supervisor - small always-on Oracle lane scheduler.

Runs queue roles sequentially through agent_pipeline_controller.py. Radar is
due at 00:00 and 12:00 UTC with catch-up. Weekly digest is due at Thursday
00:00 UTC, corresponding to Wednesday 21:00 in America/Sao_Paulo, with
catch-up. Dry-run is available for validation; real sessions still require
controller --execute, which this supervisor passes only in execute mode.

Envelope v2: api_version=2 + meta.answered_by {bundle, wrapper} via
scripts/bundle_envelope.py (see .devin/docs/CLI-CONTRACT.md).
"""

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_pipeline_preflight import valid_repo
from bundle_envelope import bind

_stamp, _dumps = bind("agent-pipeline-supervisor")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent
CONTROLLER = SCRIPT_DIR / "agent_pipeline_controller.py"
QUEUE_ROLES = ("watchdog", "implementer", "reviewer", "merger", "radar")
ROLE_TIMEOUTS = {
    "watchdog": 300,
    "implementer": 5400,
    "reviewer": 1800,
    "merger": 900,
    "radar": 1200,
    "weekly-digest": 1200,
    "daily-planner": 1200,
}
STOP = False
DEFAULT_RADAR_SLOTS = ((0, 0), (12, 0))
DEFAULT_DIGEST_SLOT = (3, 0, 0)
DEFAULT_PLANNER_SLOT = (9, 0)
WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def _handle_stop(_signum, _frame):
    global STOP
    STOP = True


def _utcnow():
    return datetime.now(timezone.utc)


def _parse_hhmm(value):
    parts = str(value or "").split(":")
    if len(parts) != 2:
        raise ValueError("time must be HH:MM")
    hour, minute = (int(parts[0]), int(parts[1]))
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError("time must be HH:MM")
    return hour, minute


def radar_slots_from_policy(policy):
    values = ((policy.get("oracle") or {}).get("radar_slots_utc")
              or ["00:00", "12:00"])
    slots = tuple(sorted({_parse_hhmm(value) for value in values}))
    if not slots:
        raise ValueError("radar_slots_utc must not be empty")
    return slots


def digest_slot_from_policy(policy):
    raw = str((policy.get("oracle") or {}).get(
        "weekly_digest_slot_utc") or "Thursday 00:00")
    parts = raw.split()
    if len(parts) != 2 or parts[0].lower() not in WEEKDAYS:
        raise ValueError("weekly_digest_slot_utc must be weekday plus HH:MM")
    hour, minute = _parse_hhmm(parts[1])
    return WEEKDAYS[parts[0].lower()], hour, minute


def planner_slot_from_policy(policy):
    raw = str((policy.get("oracle") or {}).get(
        "daily_planner_slot_utc") or "09:00")
    return _parse_hhmm(raw)


def latest_radar_slot(now, slots=None):
    slots = slots or DEFAULT_RADAR_SLOTS
    candidates = []
    for days_back in (0, 1):
        day = (now - timedelta(days=days_back)).replace(
            hour=0, minute=0, second=0, microsecond=0)
        for hour, minute in slots:
            candidates.append(day.replace(hour=hour, minute=minute))
    slot = max(item for item in candidates if item <= now)
    return slot.strftime("radar:%Y-%m-%dT%H%M")


def latest_planner_slot(now, planner_slot=None):
    hour, minute = planner_slot or DEFAULT_PLANNER_SLOT
    slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if slot > now:
        slot -= timedelta(days=1)
    return slot.strftime("planner:%Y-%m-%dT%H%M")


def latest_digest_slot(now, digest_slot=None):
    weekday, hour, minute = digest_slot or DEFAULT_DIGEST_SLOT
    day = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    days_since_slot = (day.weekday() - weekday) % 7
    slot = day - timedelta(days=days_since_slot)
    if slot > now:
        slot -= timedelta(days=7)
    return slot.strftime("digest:%Y-%m-%d")


def _load_policy(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, "policy unreadable: %s" % exc
    if not isinstance(data, dict) or not isinstance(data.get("oracle"), dict):
        return None, "policy missing oracle object"
    return data, None


def _read_slot(path):
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _write_slot(path, value):
    path.write_text(value + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def cleanup_state(state_dir, now=None, max_age_seconds=7 * 86400):
    """Remove only lane-generated prompt/log/scan files older than retention."""
    now = time.time() if now is None else float(now)
    removed = 0
    root = Path(state_dir)
    try:
        entries = [
            path for pattern in ("*.prompt.md", "*.log")
            for path in root.glob(pattern)]
    except OSError:
        return 0
    for path in entries:
        try:
            if not path.is_file():
                continue
            if now - path.stat().st_mtime <= max_age_seconds:
                continue
            path.unlink()
            removed += 1
        except OSError:
            continue
    return removed


def _controller_argv(args, role, scheduled=False):
    argv = [
        sys.executable, str(CONTROLLER),
        "--repo", args.repo,
        "--role", role,
        "--state-dir", args.state_dir,
        "--policy", args.policy,
        "--workspace", args.workspace,
        "--devin-bin", args.devin_bin,
        "--timeout", str(ROLE_TIMEOUTS[role]),
    ]
    if args.fixture:
        argv.extend(["--fixture", args.fixture])
    if scheduled:
        argv.append("--scheduled")
    if args.execute and not args.dry_run:
        argv.append("--execute")
    return argv


def _run_role(args, role, scheduled=False):
    argv = _controller_argv(args, role, scheduled=scheduled)
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=ROLE_TIMEOUTS[role] + 180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"role": role, "ok": False, "status": "error", "error": str(exc)}
    try:
        payload = json.loads(proc.stdout or "{}")
    except ValueError:
        payload = {"status": "invalid-controller-output"}
    result = {
        "role": role,
        "ok": proc.returncode == 0 and payload.get("ok") is True,
        "status": payload.get("status") or "unknown",
        "rc": proc.returncode,
        "target": payload.get("target"),
        "executed": payload.get("executed", False),
    }
    for key in ("error", "reason", "role_status", "cooldown_remaining_seconds"):
        if payload.get(key) is not None:
            result[key] = payload.get(key)
    return result


def due_roles(args, now=None):
    now = now or _utcnow()
    state = Path(args.state_dir)
    roles = list(QUEUE_ROLES)
    scheduled = {}
    radar_slot = latest_radar_slot(now, getattr(args, "radar_slots", None))
    if _read_slot(state / "radar.slot") != radar_slot:
        if "radar" not in roles:
            roles.append("radar")
        scheduled["radar"] = radar_slot
    digest_slot = latest_digest_slot(now, getattr(args, "digest_slot", None))
    if _read_slot(state / "weekly-digest.slot") != digest_slot:
        roles.append("weekly-digest")
        scheduled["weekly-digest"] = digest_slot
    planner_slot = latest_planner_slot(now, getattr(args, "planner_slot", None))
    if _read_slot(state / "daily-planner.slot") != planner_slot:
        roles.append("daily-planner")
        scheduled["daily-planner"] = planner_slot
    return roles, scheduled


def run_iteration(args, now=None):
    state = Path(args.state_dir)
    state.mkdir(parents=True, exist_ok=True)
    try:
        state.chmod(0o700)
    except OSError:
        pass
    cleanup_removed = cleanup_state(state)
    roles, scheduled = due_roles(args, now)
    results = []
    for role in roles:
        result = _run_role(args, role, scheduled=role in scheduled)
        results.append(result)
        if (
                role in scheduled and result.get("ok")
                and result.get("status") in ("planned", "executed", "no-work")
                and args.execute and not args.dry_run):
            _write_slot(state / (role + ".slot"), scheduled[role])
        if STOP:
            break
    return {
        "roles": roles,
        "scheduled": scheduled,
        "results": results,
        "state_cleanup_removed": cleanup_removed,
        "ok": all(item["ok"] for item in results),
    }


def run(argv):
    parser = argparse.ArgumentParser(
        description="run the Oracle agent lane scheduler")
    parser.add_argument("--repo", required=True, help="owner/repo")
    parser.add_argument(
        "--state-dir",
        help="role-owned pipeline state directory")
    parser.add_argument("--policy", default=".devin/cloud/agent-policy.json")
    parser.add_argument("--workspace")
    parser.add_argument("--devin-bin", default="/opt/devin-cli/bin/devin")
    parser.add_argument("--fixture", help="offline preflight fixture")
    parser.add_argument("--interval-seconds", type=int)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv[1:])

    if not valid_repo(args.repo):
        return {"ok": False, "status": "rejected", "error": "--repo must be owner/repo"}, 2
    policy, error = _load_policy(args.policy)
    if error:
        return {"ok": False, "status": "error", "error": error}, 1
    expected_repo = str(policy.get("repository") or "")
    if expected_repo and args.repo.lower() != expected_repo.lower():
        return {
            "ok": False, "status": "rejected",
            "error": "repo does not match policy repository"}, 2
    oracle = policy.get("oracle", {})
    if args.interval_seconds is None:
        args.interval_seconds = int(oracle.get("queue_interval_seconds") or 300)
    if args.workspace is None:
        args.workspace = str(oracle.get("workspace") or "/workspace")
    if args.state_dir is None:
        args.state_dir = str(oracle.get("state_dir") or "/home/agent/pipeline-state")
    try:
        args.radar_slots = radar_slots_from_policy(policy)
        args.digest_slot = digest_slot_from_policy(policy)
        args.planner_slot = planner_slot_from_policy(policy)
    except (TypeError, ValueError) as exc:
        return {"ok": False, "status": "rejected", "error": str(exc)}, 2
    if args.interval_seconds < 30 and not args.once:
        return {"ok": False, "status": "rejected", "error": "--interval-seconds must be at least 30"}, 2

    if args.once:
        iteration = run_iteration(args)
        iteration.update({
            "status": "completed" if iteration["ok"] else "failed",
            "execute": bool(args.execute and not args.dry_run),
        })
        return iteration, 0 if iteration["ok"] else 1

    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)
    while not STOP:
        iteration = run_iteration(args)
        iteration.update({
            "event": "iteration",
            "execute": bool(args.execute and not args.dry_run),
        })
        print(_dumps(iteration, ensure_ascii=False), flush=True)
        deadline = time.time() + args.interval_seconds
        while not STOP and time.time() < deadline:
            time.sleep(min(1.0, deadline - time.time()))
    return {"ok": True, "status": "stopped"}, 0


def main(argv):
    payload, rc = run(argv)
    print(_dumps(payload, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
