#!/usr/bin/env python3
"""agent_merge_execute - deterministic gated squash-merge executor.

Re-evaluates agent_merge_policy immediately before mutation. Dry-run is the
default. Only explicit --execute calls `gh pr merge --squash`.
The tool never prints PR bodies, file contents, tokens, or secrets. Remote
branch deletion relies on the repository delete-branch-on-merge setting rather
than deleting local worktree branches.

Envelope v2: api_version=2 + meta.answered_by {bundle, wrapper} via
scripts/bundle_envelope.py (see .devin/docs/CLI-CONTRACT.md).
"""

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_merge_policy import (
    _fetch_pr, _load_policy, enrich_pr_verifications, evaluate_pr)
from agent_pipeline_preflight import valid_repo, _redact
from bundle_envelope import bind

_stamp, _dumps = bind("agent-merge-execute")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _gh(argv, timeout=30):
    try:
        proc = subprocess.run(
            ["gh"] + argv, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        return None, "gh executable not found"
    except subprocess.TimeoutExpired:
        return None, "gh command timeout"
    except OSError as exc:
        return None, "gh command failed to start: %s" % exc
    if proc.returncode != 0:
        detail = _redact((proc.stderr or proc.stdout or "").strip()[-500:])
        return None, "gh rc%s: %s" % (proc.returncode, detail)
    return proc.stdout, None


def _repo_delete_branch_enabled(repo):
    output, error = _gh([
        "api", "repos/" + repo, "--jq", ".delete_branch_on_merge"])
    if error:
        return None, error
    return (output or "").strip() == "true", None


def _merge(repo, number, head_oid):
    argv = [
        "pr", "merge", str(number), "--repo", repo,
        "--squash", "--match-head-commit", head_oid]
    _output, error = _gh(argv, timeout=90)
    if error:
        return False, error
    return True, None


def _merge_commit(repo, number):
    output, error = _gh([
        "pr", "view", str(number), "--repo", repo,
        "--json", "state,mergeCommit"])
    if error:
        return None, error
    try:
        data = json.loads(output or "{}")
    except ValueError as exc:
        return None, "merge readback non-JSON: %s" % exc
    if data.get("state") != "MERGED":
        return None, "merge readback state is not MERGED"
    oid = (data.get("mergeCommit") or {}).get("oid")
    if not oid:
        return None, "merge commit missing in readback"
    return str(oid), None


def _verification(repo, sha):
    output, error = _gh([
        "api", "repos/%s/commits/%s" % (repo, sha),
        "--jq", "{verified:.commit.verification.verified,reason:.commit.verification.reason}"])
    if error:
        return None, error
    try:
        data = json.loads(output or "{}")
    except ValueError:
        return None, "verification readback non-JSON"
    return data, None


def run(argv):
    parser = argparse.ArgumentParser(
        description="evaluate then optionally squash-merge one agent PR")
    parser.add_argument("--repo", required=True, help="owner/repo")
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument(
        "--policy", default=".devin/cloud/agent-policy.json",
        help="policy JSON path")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv[1:])

    if not valid_repo(args.repo):
        return {"ok": False, "status": "rejected", "error": "--repo must be owner/repo"}, 2
    if args.pr < 1:
        return {"ok": False, "status": "rejected", "error": "--pr must be positive"}, 2

    policy, error = _load_policy(args.policy)
    if error:
        return {"ok": False, "status": "error", "error": error}, 1
    expected_repo = str(policy.get("repository") or "")
    if expected_repo and args.repo.lower() != expected_repo.lower():
        return {
            "ok": False, "status": "rejected",
            "error": "repo does not match policy repository"}, 2
    merge_policy = policy.get("merge", {})
    merge_method = str(merge_policy.get("method") or "squash")
    if merge_method != "squash":
        return {
            "ok": False, "status": "rejected",
            "error": "unsupported merge method: " + merge_method}, 2
    pr, error = _fetch_pr(args.repo, args.pr)
    if error:
        return {"ok": False, "status": "error", "error": error}, 1
    enrich_pr_verifications(args.repo, pr, policy)
    verdict = evaluate_pr(pr, policy)
    base = {
        "repo": args.repo,
        "pr": args.pr,
        "policy_pass": verdict["pass"],
        "policy_reasons": verdict["reasons"],
        "metrics": verdict["metrics"],
        "tier": verdict["tier"],
    }
    if not verdict["pass"]:
        base.update({
            "ok": False,
            "status": "policy-blocked",
            "executed": False,
        })
        return base, 1
    if not args.execute:
        base.update({
            "ok": True,
            "status": "planned",
            "executed": False,
            "merge_method": merge_method,
            "delete_branch": bool(merge_policy.get("delete_branch", True)),
        })
        return base, 0

    if merge_policy.get("delete_branch", True):
        delete_enabled, error = _repo_delete_branch_enabled(args.repo)
        if error or delete_enabled is not True:
            base.update({
                "ok": False,
                "status": "repository-delete-branch-setting-unavailable",
                "executed": False,
                "error": error or "repository delete_branch_on_merge is disabled",
            })
            return base, 1
    _merged, error = _merge(
        args.repo, args.pr, str(pr.get("headRefOid") or ""))
    if error:
        base.update({
            "ok": False,
            "status": "merge-failed",
            "executed": True,
            "error": error,
        })
        return base, 1
    sha, error = _merge_commit(args.repo, args.pr)
    if error:
        base.update({
            "ok": False,
            "status": "merged-readback-failed",
            "executed": True,
            "error": error,
        })
        return base, 1
    verification, error = _verification(args.repo, sha)
    if error:
        base.update({
            "ok": False,
            "status": "merged-verification-unavailable",
            "executed": True,
            "merge_commit": sha,
            "error": error,
        })
        return base, 1
    verified = verification.get("verified") is True
    base.update({
        "ok": verified,
        "status": "merged" if verified else "merged-unverified",
        "executed": True,
        "merge_commit": sha,
        "verification": verification,
    })
    return base, 0 if verified else 1


def main(argv):
    payload, rc = run(argv)
    print(_dumps(payload, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
