#!/usr/bin/env python3
"""agent_merge_policy - deterministic Tier 0/1 merge gate.

Evaluates one PR against .devin/cloud/agent-policy.json. The tool is read-only;
it never merges, labels, or comments. Live mode reads through `gh`. Fixture mode
accepts a JSON object with the same shape for offline tests.

Envelope v2: api_version=2 + meta.answered_by {bundle, wrapper} via
scripts/bundle_envelope.py (see .devin/docs/CLI-CONTRACT.md).
"""

import argparse
import json
import os
import re
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_pipeline_preflight import checks_green, valid_repo, _redact
from bundle_envelope import bind

_stamp, _dumps = bind("agent-merge-policy")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PR_FIELDS = (
    "number,state,labels,headRefName,headRefOid,headRepository,headRepositoryOwner,isCrossRepository,"
    "baseRefName,mergeable,additions,deletions,"
    "files,statusCheckRollup,reviews,comments,commits"
)


def _label_names(pr):
    return {
        str(label.get("name"))
        for label in pr.get("labels", [])
        if isinstance(label, dict) and label.get("name")
    }


def _upper(value):
    return str(value or "").upper()


def _is_forbidden(path, policy):
    merge = policy["merge"]
    normalized = path.lower()
    exact = {str(item).lower() for item in merge.get("forbidden_exact_paths", [])}
    if normalized in exact:
        return "forbidden_exact_path"
    for raw_prefix in merge.get("forbidden_prefixes", []):
        prefix = str(raw_prefix).lower()
        if normalized == prefix or normalized.startswith(prefix.rstrip("/") + "/"):
            return "forbidden_prefix"
    return None


def _path_safe(path):
    if not path or len(path) > 300:
        return False
    if path.startswith("/") or "\\" in path:
        return False
    parts = path.split("/")
    return all(part not in ("", ".", "..") for part in parts)


def _trusted_actor(item, policy):
    trusted = {
        _upper(value) for value in
        policy.get("merge", {}).get(
            "trusted_actor_associations",
            ["OWNER", "MEMBER", "COLLABORATOR"])
    }
    return _upper((item or {}).get("authorAssociation")) in trusted


def _review_rounds(pr, policy):
    formal_rounds = 0
    for review in pr.get("reviews", []):
        if not _trusted_actor(review, policy):
            continue
        if _upper(review.get("state")) == "CHANGES_REQUESTED":
            formal_rounds += 1
    marker_rounds = 0
    for comment in pr.get("comments", []):
        if not _trusted_actor(comment, policy):
            continue
        body = comment.get("body") or ""
        if "LANE_REVIEW: changes-requested" in body:
            marker_rounds += 1
    return max(marker_rounds, formal_rounds)


def _pass_marker_matches_head(body, head_oid):
    text = body or ""
    if not re.search(r"\bLANE_REVIEW:\s*pass\b", text):
        return False
    pattern = r"\bhead[=<:]" + re.escape(head_oid) + r"\b"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _check_name(check):
    return str(check.get("name") or check.get("context") or "")


def _strict_check_success(check):
    typename = check.get("__typename")
    if typename == "CheckRun" or check.get("conclusion") is not None:
        return (
            _upper(check.get("status")) == "COMPLETED"
            and _upper(check.get("conclusion")) == "SUCCESS"
        )
    return _upper(check.get("state")) == "SUCCESS"


def _required_check_green(pr, required):
    for check in pr.get("statusCheckRollup", []):
        if not isinstance(check, dict):
            continue
        if _check_name(check) == required:
            return _strict_check_success(check)
    return False


def _item_time(item, *keys):
    for key in keys:
        value = str((item or {}).get(key) or "")
        if value:
            return value
    return ""


def _latest_rejection_time(pr, policy):
    latest = ""
    for review in pr.get("reviews", []):
        if not isinstance(review, dict) or not _trusted_actor(review, policy):
            continue
        if _upper(review.get("state")) != "CHANGES_REQUESTED":
            continue
        stamp = _item_time(review, "submittedAt", "createdAt", "updatedAt")
        if stamp > latest:
            latest = stamp
    for comment in pr.get("comments", []):
        if not isinstance(comment, dict) or not _trusted_actor(comment, policy):
            continue
        if "LANE_REVIEW: changes-requested" not in (comment.get("body") or ""):
            continue
        stamp = _item_time(comment, "createdAt", "updatedAt")
        if stamp > latest:
            latest = stamp
    return latest


def _review_pass_matches_head(pr, policy, head_oid):
    # ISO-8601 timestamps sort lexicographically within mixed offsets only
    # approximately; lane actors are single-timezone automation, and exact-head
    # evidence is minutes-to-hours apart in practice. Missing timestamps fail
    # closed whenever a rejection exists, because ordering is unverifiable.
    rejection = _latest_rejection_time(pr, policy)
    for comment in pr.get("comments", []):
        if not isinstance(comment, dict):
            continue
        if not _trusted_actor(comment, policy):
            continue
        if not _pass_marker_matches_head(comment.get("body"), head_oid):
            continue
        stamp = _item_time(comment, "createdAt", "updatedAt")
        if rejection and (not stamp or stamp <= rejection):
            continue
        return True
    for review in pr.get("reviews", []):
        if not isinstance(review, dict):
            continue
        if not _trusted_actor(review, policy):
            continue
        if _upper(review.get("state")) != "APPROVED":
            continue
        commit = review.get("commit")
        if not (isinstance(commit, dict) and str(commit.get("oid") or "") == head_oid):
            continue
        stamp = _item_time(review, "submittedAt", "createdAt", "updatedAt")
        if rejection and (not stamp or stamp <= rejection):
            continue
        return True
    return False


def _diff_mode_violations(diff_text):
    violations = []
    for line in (diff_text or "").splitlines():
        if not line.startswith((
                "new file mode ", "old mode ", "new mode ",
                "deleted file mode ")):
            continue
        mode = line.rsplit(" ", 1)[-1]
        if mode == "120000":
            violations.append("symlink_mode")
        elif mode == "160000":
            violations.append("submodule_mode")
    return sorted(set(violations))


def evaluate_pr(pr, policy):
    reasons = []
    merge = policy["merge"]
    labels = _label_names(pr)

    for required in merge.get("required_labels", []):
        if required not in labels:
            reasons.append("missing_required_label:" + required)
    for blocking in merge.get("blocking_labels", []):
        if blocking in labels:
            reasons.append("blocking_label:" + blocking)
    label_policy = policy.get("labels", {})
    queue_labels = {
        str(value) for key, value in label_policy.items()
        if key != "tiers" and isinstance(value, str)
    }
    allowed_outcome_labels = set(merge.get("required_labels", []))
    for queue_label in sorted(queue_labels - allowed_outcome_labels):
        if queue_label in labels:
            reasons.append("conflicting_queue_label:" + queue_label)

    all_tiers = label_policy.get("tiers", merge.get("allowed_tiers", []))
    tier_count = sum(1 for tier in all_tiers if tier in labels)
    tiers = [tier for tier in merge.get("allowed_tiers", []) if tier in labels]
    if tier_count != 1:
        reasons.append("tier_count:%d" % tier_count)
    if len(tiers) != 1:
        reasons.append("auto_merge_tier_count:%d" % len(tiers))

    if _upper(pr.get("state")) != "OPEN":
        reasons.append("pr_not_open")
    if pr.get("isCrossRepository") is not False:
        reasons.append("cross_repository_or_unknown")
    head_repo = pr.get("headRepository")
    expected_repo = str(policy.get("repository") or "").lower()
    if not isinstance(head_repo, dict) or str(
            head_repo.get("nameWithOwner") or "").lower() != expected_repo:
        reasons.append("head_repository_mismatch")
    head_owner = pr.get("headRepositoryOwner")
    expected_owner = expected_repo.split("/", 1)[0] if "/" in expected_repo else ""
    if not isinstance(head_owner, dict) or str(
            head_owner.get("login") or "").lower() != expected_owner:
        reasons.append("head_owner_mismatch")

    if pr.get("baseRefName") != merge.get("base"):
        reasons.append("base_branch_mismatch")
    prefix = merge.get("branch_prefix") or ""
    if not str(pr.get("headRefName") or "").startswith(prefix):
        reasons.append("branch_prefix_mismatch")
    head_oid = str(pr.get("headRefOid") or "")
    if len(head_oid) not in (40, 64) or any(
            char not in "0123456789abcdefABCDEF" for char in head_oid):
        reasons.append("head_oid_missing")

    mergeable = _upper(pr.get("mergeable"))
    if mergeable == "CONFLICTING":
        reasons.append("merge_conflicts")
    elif mergeable != "MERGEABLE":
        reasons.append("mergeable_not_confirmed")

    if not checks_green(pr):
        reasons.append("checks_not_green")
    for required_check in merge.get("required_checks", []):
        if not _required_check_green(pr, required_check):
            reasons.append("required_check_not_green:" + required_check)

    files = pr.get("files")
    if not isinstance(files, list):
        reasons.append("files_missing")
        files = []
    max_files = int(merge.get("max_files", 0))
    if max_files and len(files) > max_files:
        reasons.append("too_many_files:%d>%d" % (len(files), max_files))

    additions = int(pr.get("additions") or 0)
    deletions = int(pr.get("deletions") or 0)
    changed_lines = additions + deletions
    max_lines = int(merge.get("max_changed_lines", 0))
    if max_lines and changed_lines > max_lines:
        reasons.append("too_many_changed_lines:%d>%d" % (changed_lines, max_lines))

    for violation in pr.get("diffModeViolations", []):
        reasons.append("diff_" + str(violation))
    if pr.get("diffModeError"):
        reasons.append("diff_mode_unavailable")

    for item in files:
        if not isinstance(item, dict):
            reasons.append("file_entry_invalid")
            continue
        path = str(item.get("path") or "")
        if not _path_safe(path):
            reasons.append("unsafe_file_path:" + path[:80])
            continue
        forbidden = _is_forbidden(path, policy)
        if forbidden:
            reasons.append(forbidden + ":" + path)
        change_type = _upper(item.get("changeType"))
        if change_type == "DELETED":
            reasons.append("file_removal:" + path)
        elif change_type in ("RENAMED", "COPIED"):
            # the visible path is the destination; the source path is not in
            # the gh payload, so forbidden-path verification is impossible
            reasons.append("file_rename_copy:" + path)
        elif change_type not in ("ADDED", "MODIFIED", "CHANGED"):
            reasons.append("file_changetype_unknown:" + change_type[:40])

    max_rounds = int(merge.get("max_review_rounds", 0))
    rounds = _review_rounds(pr, policy)
    if max_rounds and rounds > max_rounds:
        reasons.append("review_rounds_exceeded:%d>%d" % (rounds, max_rounds))

    if not _review_pass_matches_head(pr, policy, head_oid):
        reasons.append("review_pass_not_current")

    commits = pr.get("commits")
    commit_oids = []
    if not isinstance(commits, list) or not commits:
        reasons.append("commits_missing")
    else:
        max_commits = int(merge.get("max_commits", 0))
        if max_commits and len(commits) > max_commits:
            reasons.append("too_many_commits:%d>%d" % (len(commits), max_commits))
        for item in commits:
            oid = str((item or {}).get("oid") or "") if isinstance(item, dict) else ""
            if not re.fullmatch(r"[0-9a-fA-F]{40}", oid):
                reasons.append("commit_oid_invalid")
                continue
            commit_oids.append(oid.lower())
        if head_oid and commit_oids and head_oid not in commit_oids:
            reasons.append("head_commit_not_in_pr_commits")

    verifications = pr.get("commitVerifications")
    if pr.get("commitVerificationError"):
        reasons.append("commit_verification_unavailable")
    elif not isinstance(verifications, dict):
        reasons.append("commit_unverified")
    else:
        for oid in commit_oids:
            verification = verifications.get(oid) or verifications.get(oid.upper())
            if not isinstance(verification, dict) or verification.get("verified") is not True:
                reasons.append("commit_unverified:" + oid[:12])

    return {
        "pass": not reasons,
        "reasons": sorted(set(reasons)),
        "metrics": {
            "files": len(files),
            "additions": additions,
            "deletions": deletions,
            "changed_lines": changed_lines,
            "review_rounds": rounds,
        },
        "tier": tiers[0] if len(tiers) == 1 and tier_count == 1 else None,
    }


def _load_policy(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        return None, "policy unreadable: %s" % exc
    if not isinstance(data, dict) or not isinstance(data.get("merge"), dict):
        return None, "policy missing merge object"
    return data, None


def _load_fixture(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        return None, "fixture unreadable: %s" % exc
    if not isinstance(data, dict):
        return None, "fixture must contain a JSON object"
    return data, None


def _fetch_pr_diff(repo, number):
    argv = ["gh", "pr", "diff", str(number), "--repo", repo]
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8",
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
    return proc.stdout or "", None


def _fetch_pr(repo, number):
    argv = [
        "gh", "pr", "view", str(number), "--repo", repo,
        "--json", PR_FIELDS]
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8",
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
        data = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        return None, "gh returned non-JSON: %s" % exc
    if not isinstance(data, dict):
        return None, "gh returned non-object JSON"
    diff_text, diff_error = _fetch_pr_diff(repo, number)
    if diff_error:
        data["diffModeError"] = diff_error
    else:
        data["diffModeViolations"] = _diff_mode_violations(diff_text)
    return data, None


def _fetch_commit_verification(repo, head_oid):
    if not re.fullmatch(r"[0-9a-fA-F]{40}", str(head_oid or "")):
        return None, "head oid is not a full commit SHA"
    argv = [
        "gh", "api", "repos/%s/commits/%s" % (repo, head_oid),
        "--jq", ".commit.verification"]
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8",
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
        data = json.loads(proc.stdout or "null")
    except ValueError as exc:
        return None, "gh returned non-JSON: %s" % exc
    if not isinstance(data, dict):
        return None, "commit verification response was not an object"
    return data, None


def _fetch_commit_verifications(repo, commits, max_commits):
    if not isinstance(commits, list) or not commits:
        return None, "commits missing from PR payload"
    if max_commits and len(commits) > max_commits:
        return None, "commit count exceeds policy verification bound"
    result = {}
    seen = set()
    for item in commits:
        oid = str((item or {}).get("oid") or "") if isinstance(item, dict) else ""
        if oid.lower() in seen:
            continue
        seen.add(oid.lower())
        verification, error = _fetch_commit_verification(repo, oid)
        if error:
            return result, error
        result[oid.lower()] = verification
    return result, None


def enrich_pr_verifications(repo, pr, policy):
    if "commitVerifications" in pr or "commitVerificationError" in pr:
        return pr
    merge_policy = policy.get("merge", {})
    verifications, verification_error = _fetch_commit_verifications(
        repo, pr.get("commits"), int(merge_policy.get("max_commits") or 0))
    if verification_error:
        pr["commitVerificationError"] = verification_error
    else:
        pr["commitVerifications"] = verifications
    return pr


def run(argv):
    parser = argparse.ArgumentParser(
        description="evaluate one PR against the Tier 0/1 merge policy")
    parser.add_argument("--repo", required=True, help="owner/repo")
    parser.add_argument("--pr", type=int, help="PR number for live gh mode")
    parser.add_argument("--fixture", help="offline PR JSON fixture")
    parser.add_argument(
        "--policy", default=".devin/cloud/agent-policy.json",
        help="policy JSON path")
    args = parser.parse_args(argv[1:])

    if not valid_repo(args.repo):
        return {"ok": False, "status": "rejected", "error": "--repo must be owner/repo"}, 2
    if args.fixture and args.pr:
        return {"ok": False, "status": "rejected", "error": "--fixture and --pr are mutually exclusive"}, 2
    if not args.fixture and not args.pr:
        return {"ok": False, "status": "rejected", "error": "--pr is required without --fixture"}, 2

    policy, error = _load_policy(args.policy)
    if error:
        return {"ok": False, "status": "error", "error": error}, 1
    expected_repo = str(policy.get("repository") or "")
    if expected_repo and args.repo.lower() != expected_repo.lower():
        return {
            "ok": False, "status": "rejected",
            "error": "repo does not match policy repository"}, 2
    if args.fixture:
        pr, error = _load_fixture(args.fixture)
    else:
        pr, error = _fetch_pr(args.repo, args.pr)
    if error:
        return {"ok": False, "status": "error", "error": error}, 1
    if not args.fixture:
        enrich_pr_verifications(args.repo, pr, policy)

    verdict = evaluate_pr(pr, policy)
    report = {
        "ok": verdict["pass"],
        "status": "pass" if verdict["pass"] else "fail",
        "repo": args.repo,
        "pr": args.pr or pr.get("number"),
        "policy": str(Path(args.policy)),
    }
    report.update(verdict)
    return report, 0 if verdict["pass"] else 1


def main(argv):
    payload, rc = run(argv)
    print(_dumps(payload, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
