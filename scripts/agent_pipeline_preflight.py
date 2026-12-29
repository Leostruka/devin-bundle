#!/usr/bin/env python3
"""agent_pipeline_preflight - deterministic GitHub queue scanner.

Reads issue/PR labels through `gh` or an offline fixture and selects at most
one target for one pipeline role. The scanner is read-only against GitHub;
optional state output is limited to a role-owned directory. Issue and PR text
is untrusted data and is never echoed by this tool.

Envelope v2: api_version=2 + meta.answered_by {bundle, wrapper} via
scripts/bundle_envelope.py (see .devin/docs/CLI-CONTRACT.md).
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind
from self_improvement_cloud import SECRET_PATTERNS

_stamp, _dumps = bind("agent-pipeline-preflight")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROLES = ("implementer", "reviewer", "merger", "watchdog", "radar")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def valid_repo(repo):
    return REPO_RE.fullmatch(str(repo or "")) is not None
TIER_LABELS = ("agent:tier0", "agent:tier1", "agent:tier2")
AUTO_MERGE_TIERS = ("agent:tier0", "agent:tier1")
STOP_LABELS = {
    "agent:blocked",
    "agent:human-review",
    "agent:freeze",
}
IMPLEMENTER_BUSY_LABELS = {
    "agent:in-progress",
    "agent:blocked",
    "agent:human-review",
    "agent:freeze",
}


def _label_names(item):
    return {
        str(label.get("name"))
        for label in item.get("labels", [])
        if isinstance(label, dict) and label.get("name")
    }


def _number(item):
    try:
        return int(item.get("number"))
    except (TypeError, ValueError):
        return 0


def _sorted(items):
    return sorted(items, key=lambda item: (_number(item) == 0, _number(item)))


def _tier(labels):
    for tier in TIER_LABELS:
        if tier in labels:
            return tier
    return None


def _tier_count(labels):
    return sum(1 for tier in TIER_LABELS if tier in labels)


def _tier_rank(labels):
    tier = _tier(labels)
    if tier in AUTO_MERGE_TIERS:
        return 0
    if tier == "agent:tier2":
        return 1
    return 2


def _stopped(labels, busy=False):
    if busy:
        return bool(IMPLEMENTER_BUSY_LABELS & labels)
    return bool(STOP_LABELS & labels)


def _upper(value):
    return str(value or "").upper()


def _check_ok(check):
    typename = check.get("__typename")
    if typename == "CheckRun" or check.get("conclusion") is not None:
        return (
            _upper(check.get("status")) == "COMPLETED"
            and _upper(check.get("conclusion")) in ("SUCCESS", "NEUTRAL", "SKIPPED")
        )
    return _upper(check.get("state")) in ("SUCCESS", "NEUTRAL")


def checks_green(pr):
    rollup = pr.get("statusCheckRollup")
    if not isinstance(rollup, list) or not rollup:
        return False
    return all(isinstance(check, dict) and _check_ok(check) for check in rollup)


def _check_terminal(check):
    typename = check.get("__typename")
    if typename == "CheckRun" or check.get("conclusion") is not None:
        return _upper(check.get("status")) == "COMPLETED"
    return _upper(check.get("state")) not in ("", "PENDING", "QUEUED", "IN_PROGRESS")


def checks_terminal(pr):
    rollup = pr.get("statusCheckRollup")
    if not isinstance(rollup, list) or not rollup:
        return False
    return all(isinstance(check, dict) and _check_terminal(check) for check in rollup)


def checks_terminal_failed(pr):
    return checks_terminal(pr) and not checks_green(pr)


def select_implementer(inputs):
    fix_candidates = []
    for pr in inputs.get("changes_requested_prs", []):
        labels = _label_names(pr)
        if (
            _stopped(labels)
            or _tier_count(labels) != 1
            or "agent:review-pass" in labels
        ):
            continue
        fix_candidates.append((_tier_rank(labels), _number(pr), pr))
    if fix_candidates:
        fix_candidates.sort(key=lambda row: (row[0], row[1]))
        pr = fix_candidates[0][2]
        return {
            "kind": "pr",
            "number": _number(pr),
            "reason": "review-changes-requested",
            "tier": _tier(_label_names(pr)),
        }

    issue_candidates = []
    for issue in inputs.get("ready_issues", []):
        labels = _label_names(issue)
        if _stopped(labels, busy=True) or _tier_count(labels) != 1:
            continue
        issue_candidates.append((_tier_rank(labels), _number(issue), issue))
    if not issue_candidates:
        return None
    issue_candidates.sort(key=lambda row: (row[0], row[1]))
    issue = issue_candidates[0][2]
    return {
        "kind": "issue",
        "number": _number(issue),
        "reason": "ready-issue",
        "tier": _tier(_label_names(issue)),
    }


def select_reviewer(inputs):
    candidates = []
    for pr in inputs.get("review_needed_prs", []):
        labels = _label_names(pr)
        if (
            _stopped(labels)
            or _tier_count(labels) != 1
            or "agent:review-pass" in labels
            or "agent:changes-requested" in labels
        ):
            continue
        if not checks_terminal(pr):
            continue
        candidates.append((_tier_rank(labels), _number(pr), pr))
    if not candidates:
        return None
    candidates.sort(key=lambda row: (row[0], row[1]))
    pr = candidates[0][2]
    return {
        "kind": "pr",
        "number": _number(pr),
        "reason": "review-needed",
        "tier": _tier(_label_names(pr)),
    }


def select_merger(inputs):
    candidates = []
    for pr in inputs.get("review_pass_prs", []):
        labels = _label_names(pr)
        if (
            _stopped(labels)
            or _tier_count(labels) != 1
            or _tier(labels) not in AUTO_MERGE_TIERS
            or "agent:changes-requested" in labels
        ):
            continue
        if checks_green(pr):
            candidates.append((_tier_rank(labels), _number(pr), pr, "review-pass-checks-green"))
        elif checks_terminal_failed(pr):
            candidates.append((_tier_rank(labels), _number(pr), pr, "review-pass-checks-failed"))
    if not candidates:
        return None
    candidates.sort(key=lambda row: (row[0], row[1]))
    pr = candidates[0][2]
    return {
        "kind": "pr",
        "number": _number(pr),
        "reason": candidates[0][3],
        "tier": _tier(_label_names(pr)),
    }


def select_radar(inputs):
    candidates = []
    for issue in inputs.get("intake_issues", []):
        labels = _label_names(issue)
        if "agent:intake" not in labels or _stopped(labels, busy=True):
            continue
        if "agent:candidate" in labels or "agent:ready" in labels:
            continue
        candidates.append((_number(issue), issue))
    if not candidates:
        return None
    candidates.sort(key=lambda row: row[0])
    issue = candidates[0][1]
    return {
        "kind": "issue",
        "number": _number(issue),
        "reason": "human-intake",
        "tier": None,
    }


def _parse_updated_at(value):
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _stale_in_progress(inputs, now=None, stale_seconds=7200):
    now = now or datetime.now(timezone.utc)
    candidates = []
    for key, kind in (("in_progress_issues", "issue"), ("in_progress_prs", "pr")):
        for item in inputs.get(key, []):
            labels = _label_names(item)
            if "agent:in-progress" not in labels or _stopped(labels):
                continue
            updated = _parse_updated_at(item.get("updatedAt"))
            if updated is None:
                continue
            age = (now - updated).total_seconds()
            if age >= stale_seconds:
                candidates.append((-age, _number(item), kind))
    if not candidates:
        return None
    candidates.sort()
    _age, number, kind = candidates[0]
    return {
        "kind": kind,
        "number": number,
        "reason": "stale-in-progress",
        "tier": None,
    }


def _stale_queue_prs(inputs, now=None, stale_seconds=7200):
    now = now or datetime.now(timezone.utc)
    candidates = []
    for key, label, reason in (
            ("review_needed_prs", "agent:review-needed", "stale-review-needed"),
            ("review_pass_prs", "agent:review-pass", "stale-review-pass")):
        for item in inputs.get(key, []):
            labels = _label_names(item)
            if label not in labels or _stopped(labels):
                continue
            updated = _parse_updated_at(item.get("updatedAt"))
            if updated is None:
                continue
            age = (now - updated).total_seconds()
            if age >= stale_seconds:
                candidates.append((-age, _number(item), reason))
    if not candidates:
        return None
    candidates.sort()
    _age, number, reason = candidates[0]
    return {
        "kind": "pr",
        "number": number,
        "reason": reason,
        "tier": None,
    }


def select_watchdog(inputs, now=None, stale_seconds=7200):
    checks = inputs.get("main_check_runs", [])
    failures = []
    pending = []
    for check in checks:
        conclusion = _upper(check.get("conclusion"))
        status = _upper(check.get("status"))
        if status != "COMPLETED":
            pending.append(check)
        elif conclusion not in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            failures.append(check)
    if failures:
        return {
            "kind": "main",
            "number": 0,
            "reason": "main-check-failure",
            "tier": None,
        }
    freeze_issues = _sorted(inputs.get("freeze_issues", []))
    if freeze_issues:
        issue = freeze_issues[0]
        return {
            "kind": "issue",
            "number": _number(issue),
            "reason": "freeze-active",
            "tier": None,
        }
    stale = _stale_in_progress(inputs, now=now, stale_seconds=stale_seconds)
    if stale:
        return stale
    stale_queue = _stale_queue_prs(inputs, now=now, stale_seconds=stale_seconds)
    if stale_queue:
        return stale_queue
    if inputs.get("main_check_runs_error"):
        return {
            "kind": "main",
            "number": 0,
            "reason": "main-check-unknown",
            "tier": None,
        }
    if pending:
        return {
            "kind": "main",
            "number": 0,
            "reason": "main-check-pending",
            "tier": None,
        }
    return None


def select_target(role, inputs, now=None, stale_seconds=7200):
    if role != "watchdog" and inputs.get("freeze_issues"):
        return None
    if role == "implementer":
        return select_implementer(inputs)
    if role == "reviewer":
        return select_reviewer(inputs)
    if role == "merger":
        return select_merger(inputs)
    if role == "watchdog":
        return select_watchdog(inputs, now=now, stale_seconds=stale_seconds)
    if role == "radar":
        return select_radar(inputs)
    raise ValueError("unsupported role: " + role)


def _redact(text):
    out = text or ""
    for name, pattern in SECRET_PATTERNS.items():
        out = pattern.sub("[REDACTED_%s]" % name, out)
    return out


def _gh_json(argv):
    try:
        proc = subprocess.run(
            ["gh"] + argv,
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30)
    except FileNotFoundError:
        return None, "gh executable not found"
    except subprocess.TimeoutExpired:
        return None, "gh command timeout"
    except OSError as exc:
        return None, "gh command failed to start: %s" % exc
    if proc.returncode != 0:
        detail = _redact((proc.stderr or proc.stdout or "").strip()[-500:])
        return None, "gh rc%s: %s" % (proc.returncode, detail)
    try:
        return json.loads(proc.stdout or "[]"), None
    except ValueError as exc:
        return None, "gh returned non-JSON: %s" % exc


def _load_fixture(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        return None, "fixture unreadable: %s" % exc
    if not isinstance(data, dict):
        return None, "fixture must contain a JSON object"
    return data, None


def fetch_inputs(repo, fixture=None, role=None):
    if fixture:
        return _load_fixture(fixture)
    fields = "number,labels,createdAt,updatedAt,headRefName,baseRefName,statusCheckRollup"
    role_keys = {
        "implementer": {"ready_issues", "changes_requested_prs", "freeze_issues"},
        "reviewer": {"review_needed_prs", "freeze_issues"},
        "merger": {"review_pass_prs", "freeze_issues"},
        "watchdog": {
            "freeze_issues", "in_progress_issues", "in_progress_prs",
            "review_needed_prs", "review_pass_prs"},
        "radar": {"intake_issues", "freeze_issues"},
    }
    if role in role_keys:
        needed = role_keys[role]
    else:
        needed = {
            "ready_issues", "intake_issues", "changes_requested_prs",
            "review_needed_prs", "review_pass_prs", "freeze_issues",
            "in_progress_issues", "in_progress_prs"}
    queries = {
        "ready_issues": [
            "issue", "list", "--repo", repo, "--state", "open",
            "--label", "agent:ready", "--limit", "100",
            "--json", "number,labels,createdAt,updatedAt"],
        "intake_issues": [
            "issue", "list", "--repo", repo, "--state", "open",
            "--label", "agent:intake", "--limit", "100",
            "--json", "number,labels,createdAt,updatedAt"],
        "freeze_issues": [
            "issue", "list", "--repo", repo, "--state", "open",
            "--label", "agent:freeze", "--limit", "100",
            "--json", "number,labels,createdAt,updatedAt"],
        "in_progress_issues": [
            "issue", "list", "--repo", repo, "--state", "open",
            "--label", "agent:in-progress", "--limit", "100",
            "--json", "number,labels,createdAt,updatedAt"],
        "in_progress_prs": [
            "pr", "list", "--repo", repo, "--state", "open",
            "--label", "agent:in-progress", "--limit", "100",
            "--json", fields],
        "changes_requested_prs": [
            "pr", "list", "--repo", repo, "--state", "open",
            "--label", "agent:changes-requested", "--limit", "100",
            "--json", fields],
        "review_needed_prs": [
            "pr", "list", "--repo", repo, "--state", "open",
            "--label", "agent:review-needed", "--limit", "100",
            "--json", fields],
        "review_pass_prs": [
            "pr", "list", "--repo", repo, "--state", "open",
            "--label", "agent:review-pass", "--limit", "100",
            "--json", fields],
    }
    inputs = {}
    for key, argv in queries.items():
        if key not in needed:
            continue
        data, error = _gh_json(argv)
        if error:
            return None, "%s query failed: %s" % (key, error)
        if not isinstance(data, list):
            return None, "%s query returned non-list JSON" % key
        inputs[key] = data
    if role in (None, "watchdog"):
        checks, error = _gh_json([
            "api", "repos/%s/commits/main/check-runs" % repo,
            "--jq", ".check_runs"])
        if error:
            inputs["main_check_runs"] = []
            inputs["main_check_runs_error"] = error
        elif isinstance(checks, list):
            inputs["main_check_runs"] = checks
        else:
            inputs["main_check_runs"] = []
            inputs["main_check_runs_error"] = "check-runs response was not a list"
    return inputs, None


def _atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def write_state(state_dir, role, report):
    root = Path(state_dir)
    target = report.get("target")
    target_text = ""
    if target:
        target_text = "%s:%s\n" % (target["kind"], target["number"])
    _atomic_write(root / (role + ".target"), target_text)
    public = {
        "role": role,
        "status": report.get("status"),
        "target": target,
        "reason": report.get("reason"),
    }
    _atomic_write(
        root / (role + ".json"),
        json.dumps(public, ensure_ascii=False, sort_keys=True) + "\n")


def run(argv):
    parser = argparse.ArgumentParser(
        description="select one pipeline target from GitHub labels")
    parser.add_argument("--repo", required=True, help="owner/repo")
    parser.add_argument("--role", required=True, choices=ROLES)
    parser.add_argument("--fixture", help="offline JSON fixture instead of gh")
    parser.add_argument("--state-dir", help="write role.target and role.json state")
    parser.add_argument(
        "--stale-seconds", type=int, default=7200,
        help="age after which in-progress work is treated as stale")
    args = parser.parse_args(argv[1:])

    if not valid_repo(args.repo):
        return {"ok": False, "status": "rejected", "error": "--repo must be owner/repo"}, 2
    if args.stale_seconds < 60:
        return {"ok": False, "status": "rejected", "error": "--stale-seconds must be at least 60"}, 2
    inputs, error = fetch_inputs(args.repo, args.fixture, role=args.role)
    if error:
        return {"ok": False, "status": "error", "error": error}, 1
    target = select_target(
        args.role, inputs, stale_seconds=args.stale_seconds)
    frozen = args.role != "watchdog" and bool(inputs.get("freeze_issues"))
    report = {
        "ok": True,
        "status": "frozen" if frozen else ("target" if target else "no-work"),
        "repo": args.repo,
        "role": args.role,
        "target": target,
        "counts": {
            key: len(value) for key, value in inputs.items()
            if isinstance(value, list)
        },
        "reason": "agent-freeze-active" if frozen else None,
    }
    if inputs.get("main_check_runs_error"):
        report["main_check_runs_error"] = inputs["main_check_runs_error"]
    if args.state_dir:
        try:
            write_state(args.state_dir, args.role, report)
        except OSError as exc:
            report.update({
                "ok": False,
                "status": "error",
                "error": "state write failed: %s" % exc,
            })
            return report, 1
        report["state_dir"] = str(Path(args.state_dir))
    return report, 0


def main(argv):
    payload, rc = run(argv)
    print(_dumps(payload, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
