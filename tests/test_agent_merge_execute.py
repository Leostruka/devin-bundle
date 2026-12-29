"""Contract tests for scripts/agent_merge_execute.py."""
import importlib.util
import json
import os
from pathlib import Path

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / ".devin" / "cloud" / "agent-policy.json"


def _load():
    spec = importlib.util.spec_from_file_location(
        "agent_merge_execute", os.path.join(SCRIPTS, "agent_merge_execute.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ame = _load()


def _check():
    return {
        "__typename": "CheckRun",
        "name": "ci",
        "status": "COMPLETED",
        "conclusion": "SUCCESS",
    }


def _pr(**overrides):
    data = {
        "number": 42,
        "state": "OPEN",
        "labels": [{"name": "agent:review-pass"}, {"name": "agent:tier1"}],
        "headRefName": "improvement/agent-20261229-x",
        "headRefOid": "0123456789abcdef0123456789abcdef01234567",
        "headRepository": {"nameWithOwner": "Leostruka/devin-bundle"},
        "headRepositoryOwner": {"login": "Leostruka"},
        "isCrossRepository": False,
        "baseRefName": "main",
        "mergeable": "MERGEABLE",
        "additions": 2,
        "deletions": 1,
        "files": [{
            "path": "scripts/example.py",
            "additions": 2,
            "deletions": 1,
            "changeType": "MODIFIED",
        }],
        "statusCheckRollup": [_check()],
        "diffModeViolations": [],
        "reviews": [],
        "comments": [{
            "body": "LANE_REVIEW: pass head=0123456789abcdef0123456789abcdef01234567",
            "authorAssociation": "OWNER",
            "createdAt": "2026-12-29T11:00:00Z",
        }],
        "commits": [{
            "oid": "0123456789abcdef0123456789abcdef01234567",
            "committedDate": "2026-12-29T10:00:00Z",
            "authoredDate": "2026-12-29T10:00:00Z",
        }],
        "commitVerifications": {
            "0123456789abcdef0123456789abcdef01234567": {
                "verified": True, "reason": "valid"},
        },
    }
    data.update(overrides)
    return data


def _argv(*extra):
    return [
        "agent_merge_execute.py", "--repo", "Leostruka/devin-bundle", "--pr", "42",
        "--policy", str(POLICY), *extra]


def test_policy_pass_without_execute_is_planned(monkeypatch):
    monkeypatch.setattr(ame, "_fetch_pr", lambda repo, number: (_pr(), None))
    monkeypatch.setattr(
        ame, "_merge", lambda repo, number, head_oid: (_ for _ in ()).throw(
            AssertionError("merge must not run in dry-run")))
    payload, rc = ame.run(_argv())
    assert rc == 0
    assert payload["ok"] is True
    assert payload["status"] == "planned"
    assert payload["executed"] is False
    assert payload["policy_pass"] is True
    assert payload["merge_method"] == "squash"


def test_executor_enriches_commit_verification_before_policy(monkeypatch):
    calls = []
    pr = _pr()
    del pr["commitVerifications"]

    def enrich(repo, value, policy):
        calls.append((repo, value["number"]))
        value["commitVerifications"] = {
            "0123456789abcdef0123456789abcdef01234567": {
                "verified": True, "reason": "valid"},
        }
        return value

    monkeypatch.setattr(ame, "_fetch_pr", lambda repo, number: (pr, None))
    monkeypatch.setattr(ame, "enrich_pr_verifications", enrich)
    payload, rc = ame.run(_argv())
    assert rc == 0
    assert calls == [("Leostruka/devin-bundle", 42)]
    assert payload["policy_pass"] is True


def test_policy_block_prevents_merge(monkeypatch):
    blocked = _pr(files=[{
        "path": "hooks.v1.json",
        "additions": 1,
        "deletions": 0,
        "changeType": "MODIFIED",
    }])
    monkeypatch.setattr(ame, "_fetch_pr", lambda repo, number: (blocked, None))
    monkeypatch.setattr(
        ame, "_merge", lambda repo, number, head_oid: (_ for _ in ()).throw(
            AssertionError("merge must not run when policy fails")))
    payload, rc = ame.run(_argv("--execute"))
    assert rc == 1
    assert payload["ok"] is False
    assert payload["status"] == "policy-blocked"
    assert payload["executed"] is False
    assert any(
        reason.startswith("forbidden_exact_path:hooks.v1.json")
        for reason in payload["policy_reasons"])


def test_execute_merges_and_requires_positive_verification(monkeypatch):
    calls = []
    monkeypatch.setattr(ame, "_fetch_pr", lambda repo, number: (_pr(), None))
    monkeypatch.setattr(
        ame, "_repo_delete_branch_enabled", lambda repo: (True, None))
    monkeypatch.setattr(
        ame, "_merge",
        lambda repo, number, head_oid: (
            calls.append((repo, number, head_oid)) or (True, None)))
    monkeypatch.setattr(
        ame, "_merge_commit", lambda repo, number: ("deadbeef", None))
    monkeypatch.setattr(
        ame, "_verification", lambda repo, sha: (
            {"verified": True, "reason": "valid"}, None))
    payload, rc = ame.run(_argv("--execute"))
    assert rc == 0
    assert calls == [(
        "Leostruka/devin-bundle", 42,
        "0123456789abcdef0123456789abcdef01234567")]
    assert payload["status"] == "merged"
    assert payload["executed"] is True
    assert payload["merge_commit"] == "deadbeef"
    assert payload["verification"]["verified"] is True


def test_unverified_merge_is_nonzero_after_mutation(monkeypatch):
    monkeypatch.setattr(ame, "_fetch_pr", lambda repo, number: (_pr(), None))
    monkeypatch.setattr(
        ame, "_repo_delete_branch_enabled", lambda repo: (True, None))
    monkeypatch.setattr(ame, "_merge", lambda repo, number, head_oid: (True, None))
    monkeypatch.setattr(
        ame, "_merge_commit", lambda repo, number: ("deadbeef", None))
    monkeypatch.setattr(
        ame, "_verification", lambda repo, sha: (
            {"verified": False, "reason": "unsigned"}, None))
    payload, rc = ame.run(_argv("--execute"))
    assert rc == 1
    assert payload["ok"] is False
    assert payload["status"] == "merged-unverified"
    assert payload["executed"] is True


def test_execute_fails_closed_when_delete_branch_setting_is_disabled(monkeypatch):
    monkeypatch.setattr(ame, "_fetch_pr", lambda repo, number: (_pr(), None))
    monkeypatch.setattr(
        ame, "_repo_delete_branch_enabled", lambda repo: (False, None))
    monkeypatch.setattr(
        ame, "_merge", lambda repo, number, head_oid: (_ for _ in ()).throw(
            AssertionError("merge must not run without branch cleanup")))
    payload, rc = ame.run(_argv("--execute"))
    assert rc == 1
    assert payload["status"] == "repository-delete-branch-setting-unavailable"
    assert payload["executed"] is False


def test_merge_uses_match_head_commit_race_guard(monkeypatch):
    calls = []

    def fake_gh(argv, timeout=30):
        calls.append(argv)
        return "", None

    monkeypatch.setattr(ame, "_gh", fake_gh)
    ok, error = ame._merge(
        "Leostruka/devin-bundle", 42,
        "0123456789abcdef0123456789abcdef01234567")
    assert ok is True and error is None
    assert "--match-head-commit" in calls[0]
    assert "0123456789abcdef0123456789abcdef01234567" in calls[0]
    assert "--delete-branch" not in calls[0]


def test_non_squash_policy_method_is_rejected_before_fetch(tmp_path, monkeypatch):
    policy_data = json.loads(POLICY.read_text(encoding="utf-8"))
    policy_data["merge"]["method"] = "merge"
    policy_path = tmp_path / "policy.json"
    policy_path.write_text(json.dumps(policy_data), encoding="utf-8")
    monkeypatch.setattr(
        ame, "_fetch_pr", lambda repo, number: (_ for _ in ()).throw(
            AssertionError("fetch must not run for unsupported method")))
    payload, rc = ame.run([
        "agent_merge_execute.py", "--repo", "Leostruka/devin-bundle",
        "--pr", "42", "--policy", str(policy_path)])
    assert rc == 2
    assert payload["status"] == "rejected"
    assert payload["error"] == "unsupported merge method: merge"


def test_policy_repository_mismatch_is_rejected_before_fetch(monkeypatch):
    monkeypatch.setattr(
        ame, "_fetch_pr", lambda repo, number: (_ for _ in ()).throw(
            AssertionError("fetch must not run for wrong repo")))
    payload, rc = ame.run([
        "agent_merge_execute.py", "--repo", "owner/other", "--pr", "1",
        "--policy", str(POLICY)])
    assert rc == 2
    assert payload["ok"] is False
    assert payload["error"] == "repo does not match policy repository"


def test_invalid_repo_is_rejected():
    payload, rc = ame.run([
        "agent_merge_execute.py", "--repo", "bad", "--pr", "1",
        "--policy", str(POLICY)])
    assert rc == 2
    assert payload["ok"] is False
    assert "--repo must be owner/repo" in payload["error"]
