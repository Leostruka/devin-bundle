#!/usr/bin/env python3
"""github_webflow_commit - dry-run-first server-signed GitHub commit helper.

Builds a GitHub createCommitOnBranch mutation from explicit files. Dry-run is
the default and performs no GitHub request. `--execute` uses `gh api` without
reading or printing tokens, optionally creates the branch, commits the files,
and reads back commit verification metadata.

Envelope v2: api_version=2 + meta.answered_by {bundle, wrapper} via
scripts/bundle_envelope.py (see .devin/docs/CLI-CONTRACT.md).
"""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind
from self_improvement_cloud import SECRET_PATTERNS


_stamp, _dumps = bind("github-webflow-commit")


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


MAX_FILE_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 4 * 1024 * 1024
MAX_FILES = 80

MUTATION = """mutation CommitOnBranch($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit {
      oid
      url
    }
  }
}
"""

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")


def _redact(text):
    out = text or ""
    for name, pattern in SECRET_PATTERNS.items():
        out = pattern.sub("[REDACTED_%s]" % name, out)
    return out


def _secret_hits_bytes(data):
    text = data.decode("utf-8", errors="replace")
    return sorted(name for name, pattern in SECRET_PATTERNS.items()
                  if pattern.search(text))


def _tail(text, limit=2000):
    text = text or ""
    return text if len(text) <= limit else text[-limit:]


def _valid_repo_path(path_text):
    if not path_text or len(path_text) > 300:
        return False
    if path_text.startswith("/") or "\\" in path_text:
        return False
    if path_text.startswith("./") or path_text.endswith("/"):
        return False
    parts = path_text.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    if any(part == ".git" for part in parts):
        return False
    if any(ord(ch) < 32 for ch in path_text):
        return False
    return True


def _sensitive_path_reason(path_text):
    parts = [part.lower() for part in path_text.split("/")]
    basename = parts[-1]
    if basename in {
            "credentials.toml", "config.local.json", "mcp_config.local.json",
            "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}:
        return "sensitive local credential filename"
    if basename == ".env" or basename.startswith(".env."):
        return "sensitive environment filename"
    if ".ssh" in parts or ".aws" in parts:
        return "sensitive credential directory"
    if basename.endswith((".pem", ".key", ".p12", ".pfx")):
        return "private-key file extension"
    return None


def _inside_root(root, path_text):
    root_resolved = root.resolve()
    raw_candidate = root_resolved / Path(path_text)
    candidate = raw_candidate.resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        return None, None
    return raw_candidate, candidate


def _has_symlink_component(root, path_text):
    current = root.resolve()
    for part in Path(path_text).parts:
        current = current / part
        try:
            if current.is_symlink():
                return True
        except OSError:
            return False
    return False


def _git_check_attrs(root, path_text):
    """Return git eol/text attributes for one path, or {} when unavailable."""
    if not (Path(root) / ".git").exists():
        return {}
    try:
        proc = subprocess.run(
            ["git", "check-attr", "-z", "eol", "text", "--", path_text],
            cwd=str(root), capture_output=True, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return {}
    if proc.returncode != 0:
        return {}
    parts = proc.stdout.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    attrs = {}
    for index in range(0, len(parts) - 2, 3):
        attr = parts[index + 1].decode("utf-8", errors="replace")
        value = parts[index + 2].decode("utf-8", errors="replace")
        attrs[attr] = value
    return attrs


def _canonicalize_blob_bytes(root, path_text, data):
    """Match git's LF-normalized blob bytes for attribute-classified text."""
    if b"\0" in data[:8192]:
        return data
    attrs = _git_check_attrs(root, path_text)
    if attrs.get("text") not in ("auto", "set"):
        return data
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _read_addition(root, path_text):
    if not _valid_repo_path(path_text):
        return None, "invalid repo path: %r" % path_text
    sensitive_reason = _sensitive_path_reason(path_text)
    if sensitive_reason:
        return None, "%s is not committable: %s" % (sensitive_reason, path_text)
    _raw_candidate, candidate = _inside_root(root, path_text)
    if candidate is None:
        return None, "path escapes repository root: %s" % path_text
    if _has_symlink_component(root, path_text):
        return None, "symlink paths are not supported: %s" % path_text
    if not candidate.is_file():
        return None, "file not found: %s" % path_text
    try:
        if os.name == "posix" and candidate.stat().st_mode & 0o111:
            return None, "executable files are unsupported by createCommitOnBranch: %s" % path_text
        data = candidate.read_bytes()
    except OSError as exc:
        return None, "file unreadable: %s: %s" % (path_text, exc)
    data = _canonicalize_blob_bytes(root, path_text, data)
    if len(data) > MAX_FILE_BYTES:
        return None, "file over %d bytes: %s" % (MAX_FILE_BYTES, path_text)
    hits = _secret_hits_bytes(data)
    if hits:
        return None, "secret-like material in %s: %s" % (
            path_text, ",".join(hits))
    return {
        "path": path_text,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "contents": base64.b64encode(data).decode("ascii"),
    }, None


def build_plan(root, files, deletions):
    errors = []
    additions = []
    seen = set()
    for path_text in files:
        if path_text in seen:
            errors.append("duplicate --file: %s" % path_text)
            continue
        seen.add(path_text)
        addition, error = _read_addition(root, path_text)
        if error:
            errors.append(error)
        else:
            additions.append(addition)
    clean_deletions = []
    for path_text in deletions:
        if not _valid_repo_path(path_text):
            errors.append("invalid deletion repo path: %r" % path_text)
        elif path_text in seen:
            errors.append("path cannot be both file and deletion: %s" % path_text)
        elif path_text in clean_deletions:
            errors.append("duplicate --delete: %s" % path_text)
        else:
            clean_deletions.append(path_text)
    if len(additions) + len(clean_deletions) > MAX_FILES:
        errors.append("too many file changes: max %d" % MAX_FILES)
    total = sum(item["size"] for item in additions)
    if total > MAX_TOTAL_BYTES:
        errors.append("additions over %d bytes total" % MAX_TOTAL_BYTES)
    if not files and not deletions:
        errors.append("at least one --file or --delete is required")
    return {
        "additions": additions,
        "deletions": [{"path": path} for path in clean_deletions],
        "total_bytes": total,
    }, errors


def mutation_input(repo, branch, head_oid, message, body, plan):
    file_changes = {}
    if plan["additions"]:
        file_changes["additions"] = [
            {"path": item["path"], "contents": item["contents"]}
            for item in plan["additions"]]
    if plan["deletions"]:
        file_changes["deletions"] = plan["deletions"]
    commit_message = {"headline": message}
    if body:
        commit_message["body"] = body
    return {
        "branch": {
            "repositoryNameWithOwner": repo,
            "branchName": branch,
        },
        "message": commit_message,
        "fileChanges": file_changes,
        "expectedHeadOid": head_oid,
    }


def _gh_api(endpoint, method="GET", payload=None, timeout=30):
    argv = ["gh", "api", endpoint]
    input_text = None
    if method != "GET":
        argv.extend(["-X", method])
    if payload is not None:
        argv.extend(["--input", "-"])
        input_text = json.dumps(payload, separators=(",", ":"))
    try:
        proc = subprocess.run(
            argv, input=input_text, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        return None, "gh executable not found"
    except subprocess.TimeoutExpired:
        return None, "gh api timeout"
    except OSError as exc:
        return None, "gh api failed to start: %s" % exc
    if proc.returncode != 0:
        detail = _tail(_redact((proc.stderr or proc.stdout or "").strip()))
        return None, "gh api rc%s: %s" % (proc.returncode, detail)
    try:
        data = json.loads(proc.stdout or "{}")
    except ValueError as exc:
        return None, "gh api returned non-JSON: %s" % exc
    if isinstance(data, dict) and data.get("errors"):
        return None, "graphql errors: %s" % _tail(_redact(json.dumps(
            data.get("errors"), ensure_ascii=False)))
    return data, None


def _ref_endpoint(repo, branch):
    owner, name = repo.split("/", 1)
    return "repos/%s/%s/git/ref/heads/%s" % (
        quote(owner, safe=""), quote(name, safe=""), quote(branch, safe="/"))


def _object_sha(ref_payload):
    if not isinstance(ref_payload, dict):
        return None
    obj = ref_payload.get("object")
    if isinstance(obj, dict) and isinstance(obj.get("sha"), str):
        return obj["sha"]
    return None


def _parse_github_repo(url):
    patterns = (
        r"^git@github\.com:([^/]+)/([^/]+?)(?:\.git)?$",
        r"^ssh://git@github\.com/([^/]+)/([^/]+?)(?:\.git)?$",
        r"^https://github\.com/([^/]+)/([^/]+?)(?:\.git)?$",
        r"^https://git-manager\.devin\.ai/proxy/github\.com/([^/]+)/([^/]+?)(?:\.git)?$",
    )
    for pattern in patterns:
        match = re.match(pattern, url)
        if match:
            return "%s/%s" % (match.group(1), match.group(2))
    return None


def _infer_local_repo():
    try:
        proc = subprocess.run(
            ["git", "config", "--get", "remote.origin.url"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if proc.returncode != 0:
        return None
    return _parse_github_repo(proc.stdout.strip())


def _git_head_oid(root):
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(root),
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if proc.returncode != 0:
        return None
    value = proc.stdout.strip()
    if len(value) not in (40, 64) or any(
            char not in "0123456789abcdefABCDEF" for char in value):
        return None
    return value.lower()


def execute_commit(root, args, plan):
    local_repo = _infer_local_repo()
    if local_repo is None:
        return {"ok": False, "status": "error",
                "error": "cannot verify local git remote against --repo"}, 1
    if local_repo.lower() != args.repo.lower():
        return {"ok": False, "status": "error",
                "error": "local repo %s does not match --repo %s" % (
                    local_repo, args.repo)}, 1
    local_head = _git_head_oid(root)
    if not local_head:
        return {"ok": False, "status": "error",
                "error": "cannot verify local git HEAD before commit"}, 1
    base_ref, error = _gh_api(_ref_endpoint(args.repo, args.base))
    if error:
        return {"ok": False, "status": "error",
                "error": "base ref lookup failed: %s" % error}, 1
    base_sha = _object_sha(base_ref)
    if not base_sha:
        return {"ok": False, "status": "error",
                "error": "base ref response did not include object.sha"}, 1

    branch_ref, branch_error = _gh_api(_ref_endpoint(args.repo, args.branch))
    branch_created = False
    if branch_error:
        if "404" not in branch_error:
            return {"ok": False, "status": "error",
                    "error": "branch ref lookup failed: %s" % branch_error}, 1
        if not args.create_branch:
            return {"ok": False, "status": "error",
                    "error": "branch missing and --create-branch not set: %s" % branch_error}, 1
        if local_head != base_sha.lower():
            return {"ok": False, "status": "error",
                    "error": "local HEAD does not match remote base; refetch before commit"}, 1
        owner, name = args.repo.split("/", 1)
        create_payload = {"ref": "refs/heads/" + args.branch, "sha": base_sha}
        created, create_error = _gh_api(
            "repos/%s/%s/git/refs" % (quote(owner, safe=""), quote(name, safe="")),
            method="POST", payload=create_payload)
        if create_error:
            branch_ref, retry_error = _gh_api(_ref_endpoint(args.repo, args.branch))
            if retry_error:
                return {"ok": False, "status": "error",
                        "error": "branch create failed: %s" % create_error}, 1
        else:
            branch_ref = created
            branch_created = True
    head_sha = _object_sha(branch_ref)
    if not head_sha:
        return {"ok": False, "status": "error",
                "error": "branch ref response did not include object.sha"}, 1
    if local_head != head_sha.lower():
        return {"ok": False, "status": "error",
                "error": "local HEAD does not match remote branch head; refetch before commit"}, 1

    input_payload = mutation_input(
        args.repo, args.branch, head_sha, args.message, args.body, plan)
    result, error = _gh_api("graphql", method="POST", payload={
        "query": MUTATION,
        "variables": {"input": input_payload},
    })
    if error:
        return {"ok": False, "status": "error",
                "error": "commit mutation failed: %s" % error}, 1
    try:
        commit = result["data"]["createCommitOnBranch"]["commit"]
        commit_sha = commit["oid"]
    except (KeyError, TypeError):
        return {"ok": False, "status": "error",
                "error": "commit mutation response missing commit.oid"}, 1

    owner, name = args.repo.split("/", 1)
    verification = None
    verification_error = None
    commit_payload, lookup_error = _gh_api(
        "repos/%s/%s/commits/%s" % (
            quote(owner, safe=""), quote(name, safe=""), quote(commit_sha, safe="")))
    if lookup_error:
        verification_error = lookup_error
    else:
        verification = ((commit_payload.get("commit") or {}).get("verification")
                        if isinstance(commit_payload, dict) else None)
    verified = isinstance(verification, dict) and verification.get("verified") is True
    public_verification = None
    if isinstance(verification, dict):
        public_verification = {
            key: verification[key] for key in (
                "verified", "reason", "verified_at", "signer")
            if key in verification}
    result = {
        "repo": args.repo,
        "base": args.base,
        "branch": args.branch,
        "branch_created": branch_created,
        "expected_head_oid": head_sha,
        "commit": {
            "oid": commit_sha,
            "url": commit.get("url"),
            "verification": public_verification,
            "verification_lookup_error": verification_error,
        },
        "files": _public_file_plan(plan),
    }
    if not verified:
        result.update({
            "ok": False,
            "status": "error",
            "error": "commit verification unavailable or negative",
        })
        return result, 1
    result.update({"ok": True, "status": "executed", "dry_run": False})
    return result, 0


def _public_file_plan(plan):
    return {
        "additions": [
            {"path": item["path"], "size": item["size"], "sha256": item["sha256"]}
            for item in plan["additions"]],
        "deletions": plan["deletions"],
        "total_bytes": plan["total_bytes"],
    }


def _validation_errors(args):
    errors = []
    if not REPO_RE.match(args.repo or ""):
        errors.append("--repo must be owner/repo")
    if not BRANCH_RE.match(args.branch or "") or ".." in args.branch:
        errors.append("--branch is invalid")
    if not BRANCH_RE.match(args.base or "") or ".." in args.base:
        errors.append("--base is invalid")
    if args.branch in (args.base, "main", "master"):
        errors.append("--branch must not be the base/default branch")
    if args.required_prefix and not args.branch.startswith(args.required_prefix):
        errors.append("--branch must start with %s" % args.required_prefix)
    if not args.message or not args.message.strip():
        errors.append("--message is required")
    elif len(args.message) > 200:
        errors.append("--message is over 200 characters")
    if len(args.body or "") > 20000:
        errors.append("--body is over 20000 characters")
    return errors


def run(argv):
    parser = argparse.ArgumentParser(
        description="dry-run-first GitHub server-signed branch commit helper")
    parser.add_argument("--repo", required=True, help="owner/repo")
    parser.add_argument("--branch", required=True, help="target non-default branch")
    parser.add_argument("--base", default="main", help="base branch for creation")
    parser.add_argument("--required-prefix",
                        help="optional required target branch prefix")
    parser.add_argument("--file", action="append", default=[],
                        help="repo-relative file to add or update; repeatable")
    parser.add_argument("--delete", action="append", default=[],
                        help="repo-relative file to delete; repeatable")
    parser.add_argument("--message", required=True, help="commit headline")
    parser.add_argument("--body", default="", help="commit body")
    parser.add_argument("--body-file", help="UTF-8 file containing commit body")
    parser.add_argument("--create-branch", action="store_true",
                        help="create target branch from base when missing")
    parser.add_argument("--dry-run", action="store_true",
                        help="explicitly plan without GitHub mutation")
    parser.add_argument("--execute", action="store_true",
                        help="perform GitHub API mutations")
    args = parser.parse_args(argv[1:])

    errors = _validation_errors(args)
    if args.dry_run and args.execute:
        errors.append("--dry-run and --execute are mutually exclusive")
    if args.body_file:
        try:
            args.body = Path(args.body_file).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            errors.append("--body-file unreadable: %s" % exc)
        else:
            if len(args.body) > 20000:
                errors.append("--body-file body is over 20000 characters")
    for label, text in (("message", args.message), ("body", args.body)):
        hits = _secret_hits_bytes((text or "").encode("utf-8"))
        if hits:
            errors.append("secret-like material in --%s: %s" % (
                label, ",".join(hits)))
    commit_text = (args.message or "") + "\n" + (args.body or "")
    if re.search(r"generated\s+with\s+devin|co-authored-by:\s*devin\b",
                 commit_text, re.IGNORECASE):
        errors.append("commit text must not contain AI signatures")
    root = Path.cwd()
    plan, plan_errors = build_plan(root, args.file, args.delete)
    errors.extend(plan_errors)
    if errors:
        return {"ok": False, "status": "rejected", "errors": errors}, 2
    if not args.execute:
        return {
            "ok": True,
            "status": "dry-run",
            "dry_run": True,
            "repo": args.repo,
            "base": args.base,
            "branch": args.branch,
            "create_branch": bool(args.create_branch),
            "message": args.message,
            "files": _public_file_plan(plan),
            "note": "no GitHub request performed; pass --execute to mutate",
        }, 0
    return execute_commit(root, args, plan)


def main(argv):
    payload, rc = run(argv)
    print(_dumps(payload, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
