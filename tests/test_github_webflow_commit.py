"""Contract tests for scripts/github_webflow_commit.py."""
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from types import SimpleNamespace

import pytest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")


def _load():
    spec = importlib.util.spec_from_file_location(
        "github_webflow_commit",
        os.path.join(SCRIPTS, "github_webflow_commit.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gwc = _load()


def _run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = gwc.main(argv)
    return rc, json.loads(out.getvalue())


def test_dry_run_explicit_file_has_no_network_side_effect(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "example.txt").write_text("safe content\n", encoding="utf-8")
    monkeypatch.setattr(gwc, "_gh_api", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("dry-run must not call GitHub")))
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--create-branch",
        "--file", "example.txt", "--message", "test commit"])
    assert rc == 0
    assert out["ok"] is True
    assert out["status"] == "dry-run"
    assert out["dry_run"] is True
    assert out["files"]["additions"][0]["path"] == "example.txt"
    assert "contents" not in json.dumps(out["files"])
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "github-webflow-commit"


def test_secret_like_file_is_rejected_without_leaking(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    secret = "cog_" + "a" * 24
    (tmp_path / "secret.txt").write_text("token " + secret, encoding="utf-8")
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--file", "secret.txt",
        "--message", "test commit"])
    assert rc == 2
    assert out["ok"] is False
    assert out["status"] == "rejected"
    assert secret not in json.dumps(out)
    assert "secret-like material" in json.dumps(out)


def test_sensitive_filenames_are_rejected_even_when_masked(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "credentials.toml").write_text(
        'api_token = "MASKED"\n', encoding="utf-8")
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--file", "credentials.toml",
        "--message", "test commit"])
    assert rc == 2
    assert out["ok"] is False
    assert "sensitive local credential filename" in json.dumps(out)


def test_secret_shaped_commit_body_is_rejected_without_leaking(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    secret = "cog_" + "a" * 24
    (tmp_path / "safe.txt").write_text("safe\n", encoding="utf-8")
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--file", "safe.txt",
        "--message", "test commit", "--body", "token " + secret])
    assert rc == 2
    assert secret not in json.dumps(out)
    assert "secret-like material in --body" in json.dumps(out)


def test_ai_signature_in_body_file_is_rejected(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    signature = "Co-Authored-By: " + "Devin <bot@example.test>"
    (tmp_path / "safe.txt").write_text("safe\n", encoding="utf-8")
    (tmp_path / "body.md").write_text(
        "Useful body\n\n" + signature + "\n", encoding="utf-8")
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--file", "safe.txt",
        "--message", "test commit", "--body-file", "body.md"])
    assert rc == 2
    assert "must not contain AI signatures" in json.dumps(out)


def test_default_branch_and_path_escape_are_rejected(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "main", "--file", "../outside.txt",
        "--message", "test commit"])
    assert rc == 2
    text = json.dumps(out)
    assert "--branch must not be the base/default branch" in text
    assert "invalid repo path" in text


def test_mutation_input_shape_and_base64_contents(tmp_path):
    (tmp_path / "a.txt").write_bytes(b"abc\r\n")
    plan, errors = gwc.build_plan(tmp_path, ["a.txt"], ["old.txt"])
    assert errors == []
    payload = gwc.mutation_input(
        "owner/repo", "improvement/cloud-x", "abc123", "headline", "body", plan)
    assert payload["branch"] == {
        "repositoryNameWithOwner": "owner/repo",
        "branchName": "improvement/cloud-x"}
    assert payload["message"] == {"headline": "headline", "body": "body"}
    assert payload["expectedHeadOid"] == "abc123"
    assert payload["fileChanges"]["additions"] == [
        {"path": "a.txt", "contents": "YWJjDQo="}]
    assert payload["fileChanges"]["deletions"] == [{"path": "old.txt"}]


def test_symlinked_directory_component_is_rejected(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "a.txt").write_text("safe\n", encoding="utf-8")
    try:
        os.symlink(str(target), str(tmp_path / "linked"), target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip("directory symlink unavailable: %s" % exc)
    plan, errors = gwc.build_plan(tmp_path, ["linked/a.txt"], [])
    assert plan["additions"] == []
    assert any("symlink paths are not supported" in error for error in errors)


def test_gitattributes_control_payload_line_endings(tmp_path, monkeypatch):
    (tmp_path / "lf.txt").write_bytes(b"abc\r\n")
    monkeypatch.setattr(gwc, "_git_check_attrs",
                        lambda root, path: {"text": "set", "eol": "lf"})
    plan, errors = gwc.build_plan(tmp_path, ["lf.txt"], [])
    assert errors == []
    assert plan["additions"][0]["contents"] == "YWJjCg=="

    (tmp_path / "crlf.ps1").write_bytes(b"abc\r\n")
    monkeypatch.setattr(gwc, "_git_check_attrs",
                        lambda root, path: {"text": "set", "eol": "crlf"})
    plan, errors = gwc.build_plan(tmp_path, ["crlf.ps1"], [])
    assert errors == []
    assert plan["additions"][0]["contents"] == "YWJjCg=="


def test_execute_creates_branch_commits_and_reads_verification(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("safe\n", encoding="utf-8")
    plan, errors = gwc.build_plan(tmp_path, ["a.txt"], [])
    assert errors == []
    calls = []

    def fake_api(endpoint, method="GET", payload=None, timeout=30):
        calls.append((endpoint, method, payload))
        if endpoint.endswith("/git/ref/heads/main"):
            return {"object": {"sha": "base-sha"}}, None
        if endpoint.endswith("/git/ref/heads/improvement/cloud-x"):
            return None, "gh api rc1: HTTP 404"
        if endpoint == "repos/owner/repo/git/refs":
            return {"object": {"sha": "base-sha"}}, None
        if endpoint == "graphql":
            return {"data": {"createCommitOnBranch": {"commit": {
                "oid": "commit-sha", "url": "https://example.test/commit"}}}}, None
        if endpoint == "repos/owner/repo/commits/commit-sha":
            return {"commit": {"verification": {
                "verified": True, "reason": "valid",
                "payload": "raw cryptographic payload"}}}, None
        raise AssertionError(endpoint)

    monkeypatch.setattr(gwc, "_infer_local_repo", lambda: "owner/repo")
    monkeypatch.setattr(gwc, "_git_head_oid", lambda root: "base-sha")
    monkeypatch.setattr(gwc, "_gh_api", fake_api)
    args = SimpleNamespace(
        repo="owner/repo", base="main", branch="improvement/cloud-x",
        create_branch=True, message="headline", body="")
    out, rc = gwc.execute_commit(tmp_path, args, plan)
    assert rc == 0
    assert out["ok"] is True
    assert out["branch_created"] is True
    assert out["commit"]["oid"] == "commit-sha"
    assert out["commit"]["verification"]["verified"] is True
    assert "payload" not in out["commit"]["verification"]
    graphql_payload = [item for item in calls if item[0] == "graphql"][0][2]
    sent = graphql_payload["variables"]["input"]
    assert sent["expectedHeadOid"] == "base-sha"
    assert sent["fileChanges"]["additions"][0]["path"] == "a.txt"


def test_execute_fails_closed_when_commit_verification_is_negative(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("safe\n", encoding="utf-8")
    plan, errors = gwc.build_plan(tmp_path, ["a.txt"], [])
    assert errors == []

    def fake_api(endpoint, method="GET", payload=None, timeout=30):
        if endpoint.endswith("/git/ref/heads/main"):
            return {"object": {"sha": "base-sha"}}, None
        if endpoint.endswith("/git/ref/heads/improvement/cloud-x"):
            return {"object": {"sha": "base-sha"}}, None
        if endpoint == "graphql":
            return {"data": {"createCommitOnBranch": {"commit": {
                "oid": "commit-sha", "url": "https://example.test/commit"}}}}, None
        if endpoint == "repos/owner/repo/commits/commit-sha":
            return {"commit": {"verification": {
                "verified": False, "reason": "unsigned"}}}, None
        raise AssertionError(endpoint)

    monkeypatch.setattr(gwc, "_infer_local_repo", lambda: "owner/repo")
    monkeypatch.setattr(gwc, "_git_head_oid", lambda root: "base-sha")
    monkeypatch.setattr(gwc, "_gh_api", fake_api)
    args = SimpleNamespace(
        repo="owner/repo", base="main", branch="improvement/cloud-x",
        create_branch=True, message="headline", body="")
    out, rc = gwc.execute_commit(tmp_path, args, plan)
    assert rc == 1
    assert out["ok"] is False
    assert out["commit"]["oid"] == "commit-sha"
    assert "verification unavailable or negative" in out["error"]


def test_execute_does_not_create_branch_on_non_404_lookup_error(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("safe\n", encoding="utf-8")
    plan, errors = gwc.build_plan(tmp_path, ["a.txt"], [])
    assert errors == []

    def fake_api(endpoint, method="GET", payload=None, timeout=30):
        if endpoint.endswith("/git/ref/heads/main"):
            return {"object": {"sha": "base-sha"}}, None
        return None, "gh api rc1: network unreachable"

    monkeypatch.setattr(gwc, "_infer_local_repo", lambda: "owner/repo")
    monkeypatch.setattr(gwc, "_git_head_oid", lambda root: "base-sha")
    monkeypatch.setattr(gwc, "_gh_api", fake_api)
    args = SimpleNamespace(
        repo="owner/repo", base="main", branch="improvement/cloud-x",
        create_branch=True, message="headline", body="")
    out, rc = gwc.execute_commit(tmp_path, args, plan)
    assert rc == 1
    assert out["ok"] is False
    assert "branch ref lookup failed" in out["error"]

def test_execute_rejects_stale_local_head_before_mutation(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("safe\n", encoding="utf-8")
    plan, errors = gwc.build_plan(tmp_path, ["a.txt"], [])
    assert errors == []
    calls = []

    def fake_api(endpoint, method="GET", payload=None, timeout=30):
        calls.append(endpoint)
        if endpoint.endswith("/git/ref/heads/main"):
            return {"object": {"sha": "base-sha"}}, None
        if endpoint.endswith("/git/ref/heads/improvement/cloud-x"):
            return {"object": {"sha": "remote-sha"}}, None
        raise AssertionError(endpoint)

    monkeypatch.setattr(gwc, "_infer_local_repo", lambda: "owner/repo")
    monkeypatch.setattr(gwc, "_git_head_oid", lambda root: "stale-sha")
    monkeypatch.setattr(gwc, "_gh_api", fake_api)
    args = SimpleNamespace(
        repo="owner/repo", base="main", branch="improvement/cloud-x",
        create_branch=True, message="headline", body="")
    out, rc = gwc.execute_commit(tmp_path, args, plan)
    assert rc == 1
    assert out["ok"] is False
    assert "local HEAD does not match remote branch head" in out["error"]
    assert "graphql" not in calls


def test_execute_rejects_local_repo_mismatch_before_network(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("safe\n", encoding="utf-8")
    plan, errors = gwc.build_plan(tmp_path, ["a.txt"], [])
    assert errors == []
    monkeypatch.setattr(gwc, "_infer_local_repo", lambda: "other/repo")
    monkeypatch.setattr(gwc, "_gh_api", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("repo mismatch must stop before GitHub")))
    args = SimpleNamespace(
        repo="owner/repo", base="main", branch="improvement/cloud-x",
        create_branch=True, message="headline", body="")
    out, rc = gwc.execute_commit(tmp_path, args, plan)
    assert rc == 1
    assert out["ok"] is False
    assert "does not match --repo" in out["error"]


def test_oversized_body_file_is_rejected_after_read(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "example.txt").write_text("safe\n", encoding="utf-8")
    (tmp_path / "body.md").write_text("x" * 20001, encoding="utf-8")
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--file", "example.txt",
        "--message", "test commit", "--body-file", "body.md"])
    assert rc == 2
    assert "--body-file body is over 20000 characters" in json.dumps(out)

def test_dry_run_and_execute_are_mutually_exclusive(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "example.txt").write_text("safe\n", encoding="utf-8")
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--file", "example.txt",
        "--message", "test commit", "--dry-run", "--execute"])
    assert rc == 2
    assert "mutually exclusive" in json.dumps(out)


def test_secret_like_commit_message_is_rejected_without_leaking(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    secret = "cog_" + "b" * 24
    (tmp_path / "example.txt").write_text("safe\n", encoding="utf-8")
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--file", "example.txt",
        "--message", "use token " + secret])
    assert rc == 2
    assert secret not in json.dumps(out)
    assert "secret-like material in --message" in json.dumps(out)


def test_parse_github_repo_supports_cloud_proxy_and_rejects_lookalikes():
    assert gwc._parse_github_repo(
        "https://git-manager.devin.ai/proxy/github.com/Leostruka/devin-bundle.git"
    ) == "Leostruka/devin-bundle"
    assert gwc._parse_github_repo(
        "https://git-manager.devin.ai/proxy/github.com/Leostruka/devin-bundle"
    ) == "Leostruka/devin-bundle"
    assert gwc._parse_github_repo(
        "git@github.com:Leostruka/devin-bundle.git") == "Leostruka/devin-bundle"
    assert gwc._parse_github_repo(
        "https://evil.example/github.com/Leostruka/devin-bundle") is None


def test_executable_file_is_rejected_on_posix(tmp_path, monkeypatch):
    if os.name != "posix":
        return
    monkeypatch.chdir(tmp_path)
    (tmp_path / "run.sh").write_text("#!/bin/sh\necho safe\n", encoding="utf-8")
    (tmp_path / "run.sh").chmod(0o755)
    rc, out = _run([
        "github_webflow_commit.py", "--repo", "owner/repo",
        "--branch", "improvement/cloud-test", "--file", "run.sh",
        "--message", "test commit"])
    assert rc == 2
    assert "executable files are unsupported" in json.dumps(out)
