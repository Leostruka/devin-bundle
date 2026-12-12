#!/usr/bin/env python3
"""validate-skill-intake — third-party skill intake contract validator.

Media-driven-improvements issue 04 (synthesis R11). Portable zip/folder
skills spread with unsafe "no security worries" framing; upstream vendors
themselves warn to audit unknown skills. Format validation already exists
(`validate-skill-format.py`); this validator covers the missing axis:
provenance, trust class, permission surface, and review decision.

Manifest schema v1 (JSON object):

  schema_version    int, must be 1
  name              non-empty string
  source_url        http(s) URL string; optional when artifact_id is present
  artifact_id       optional exact artifact identifier string
  author            non-empty string
  license           non-empty string
  trust_class       "quarantine" | "proposal" | "trusted"
  commit            optional hex string (7-64 chars)
  version           optional version pin string
  hash_sha256       optional 64-char hex string
  permissions       object:
      network_egress    bool
      file_write_scope  "none" | "workspace" | "repo" | "system"
      subprocess        bool
      secret_access     bool
      requested         optional list of strings
  install_diff      optional object (summary of what install changes)
  review            object:
      decision   "pending" | "approved" | "rejected"
      reviewer   optional string
      date       optional ISO date string

Additional fields required when trust_class is "proposal" or "trusted":

  license_evidence                  license evidence path or http(s) URL
  local_evidence_path               local evaluation evidence artifact path
  reproduction                     object with exactly one of:
      command                       offline reproduction command string
      blocked_reason                explicit reproduction blocker string
  transitive_dependency_risk_note   non-empty risk note string
  rollback_or_non_adoption_path     non-empty rollback or non-adoption plan string

A version or commit pin is required for proposal/trusted intake. Local
evidence paths are resolved relative to the manifest file and must exist.
License evidence may be a local path or an http(s) URL; URLs are syntax-
checked only. Validation never uses the network.

Objective invariants:
- trusted requires review.decision == "approved"
- source_url, when present, must be http/https
- every intake has source_url or artifact_id
- enum fields must match exactly
- quarantine intake can represent an unevaluated hypothesis and is not
  blocked by the adoption-proposal checklist

Risk warnings (non-fatal, reported):
- network_egress + secret_access: exfiltration-shaped combination
- subprocess + file_write_scope in (repo, system): code execution with
  wide write reach

Usage: python scripts/validate-skill-intake.py <manifest.json> [--json]
Exit 0 when valid, non-zero otherwise; stdout carries the envelope.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("validate-skill-intake")

TRUST_CLASSES = ("quarantine", "proposal", "trusted")
ADOPTION_TRUST_CLASSES = ("proposal", "trusted")
WRITE_SCOPES = ("none", "workspace", "repo", "system")
REVIEW_DECISIONS = ("pending", "approved", "rejected")


def _err(errors, path, msg):
    errors.append(f"{path}: {msg}")


def _non_empty_string(value):
    return isinstance(value, str) and bool(value.strip())


def _is_http_url(value):
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def _local_path_exists(value, base_dir):
    path = Path(value).expanduser()
    if not path.is_absolute():
        if base_dir is None:
            return None
        path = base_dir / path
    return path.exists()


def _validate_local_artifact(errors, key, value, base_dir):
    if not _non_empty_string(value):
        _err(errors, key, "must be a non-empty string")
        return
    exists = _local_path_exists(value, base_dir)
    if exists is False:
        _err(errors, key, "local artifact path does not exist")


def _validate_license_evidence(errors, value, base_dir):
    key = "license_evidence"
    if not _non_empty_string(value):
        _err(errors, key, "must be a non-empty string")
        return
    if _is_http_url(value):
        return
    _validate_local_artifact(errors, key, value, base_dir)


def _validate_reproduction(errors, value):
    key = "reproduction"
    if not isinstance(value, dict):
        _err(errors, key, "must be an object")
        return
    command = value.get("command")
    blocked = value.get("blocked_reason")
    for field, item in (("command", command), ("blocked_reason", blocked)):
        if item is not None and not isinstance(item, str):
            _err(errors, f"{key}.{field}", "must be a string when present")
    command_ok = _non_empty_string(command)
    blocked_ok = _non_empty_string(blocked)
    if command_ok and blocked_ok:
        _err(errors, key, "use exactly one of command or blocked_reason")
    elif not command_ok and not blocked_ok:
        _err(errors, key, "requires a non-empty command or blocked_reason")


def _validate_adoption_provenance(manifest, errors, base_dir):
    license_evidence = manifest.get("license_evidence")
    if license_evidence is None:
        _err(errors, "license_evidence", "missing required field")
    else:
        _validate_license_evidence(errors, license_evidence, base_dir)

    version = manifest.get("version")
    if not _non_empty_string(version) and not _non_empty_string(manifest.get("commit")):
        _err(errors, "version/commit", "version or commit pin is required")

    local_evidence = manifest.get("local_evidence_path")
    if local_evidence is None:
        _err(errors, "local_evidence_path", "missing required field")
    elif _is_http_url(local_evidence):
        _err(errors, "local_evidence_path", "must be a local artifact path, not a URL")
    else:
        _validate_local_artifact(errors, "local_evidence_path", local_evidence, base_dir)

    reproduction = manifest.get("reproduction")
    if reproduction is None:
        _err(errors, "reproduction", "missing required field")
    else:
        _validate_reproduction(errors, reproduction)

    for key in ("transitive_dependency_risk_note", "rollback_or_non_adoption_path"):
        value = manifest.get(key)
        if value is None:
            _err(errors, key, "missing required field")
        elif not _non_empty_string(value):
            _err(errors, key, "must be a non-empty string")


def validate(manifest, base_dir=None):
    """Return (errors, warnings) for an intake manifest dict."""
    errors, warnings = [], []
    if not isinstance(manifest, dict):
        return ["manifest: not a JSON object"], []

    sv = manifest.get("schema_version")
    if sv is None:
        _err(errors, "schema_version", "missing required field")
    elif sv != 1:
        _err(errors, "schema_version", f"must be 1, got {sv!r}")

    for key in ("name", "author", "license"):
        val = manifest.get(key)
        if val is None:
            _err(errors, key, "missing required field")
        elif not isinstance(val, str) or not val.strip():
            _err(errors, key, "must be a non-empty string")

    url = manifest.get("source_url")
    artifact_id = manifest.get("artifact_id")
    if url is None and artifact_id is None:
        _err(errors, "source_url/artifact_id",
             "either upstream source_url or exact artifact_id is required")
    if url is not None and not _is_http_url(url):
        _err(errors, "source_url", "must be an http(s) URL")
    if artifact_id is not None and not _non_empty_string(artifact_id):
        _err(errors, "artifact_id", "must be a non-empty string")

    tc = manifest.get("trust_class")
    if tc is None:
        _err(errors, "trust_class", "missing required field")
    elif tc not in TRUST_CLASSES:
        _err(errors, "trust_class",
             f"must be one of {TRUST_CLASSES}, got {tc!r}")

    version = manifest.get("version")
    if version is not None and not _non_empty_string(version):
        _err(errors, "version", "must be a non-empty string")
    commit = manifest.get("commit")
    if commit is not None:
        if not isinstance(commit, str) or not (7 <= len(commit) <= 64) \
                or any(c not in "0123456789abcdefABCDEF" for c in commit):
            _err(errors, "commit", "must be a hex string of 7-64 chars")
    digest = manifest.get("hash_sha256")
    if digest is not None:
        if not isinstance(digest, str) or len(digest) != 64 \
                or any(c not in "0123456789abcdefABCDEF" for c in digest):
            _err(errors, "hash_sha256", "must be a 64-char hex string")

    perms = manifest.get("permissions")
    if perms is None:
        _err(errors, "permissions", "missing required field")
        perms = {}
    elif not isinstance(perms, dict):
        _err(errors, "permissions", "must be an object")
        perms = {}
    if perms:
        for key in ("network_egress", "subprocess", "secret_access"):
            val = perms.get(key)
            if not isinstance(val, bool):
                _err(errors, f"permissions.{key}",
                     f"must be a bool, got {val!r}")
        scope = perms.get("file_write_scope")
        if scope not in WRITE_SCOPES:
            _err(errors, "permissions.file_write_scope",
                 f"must be one of {WRITE_SCOPES}, got {scope!r}")
        req = perms.get("requested")
        if req is not None and not (
                isinstance(req, list)
                and all(isinstance(x, str) for x in req)):
            _err(errors, "permissions.requested",
                 "must be a list of strings when present")

    review = manifest.get("review")
    if review is None:
        _err(errors, "review", "missing required field")
        review = {}
    elif not isinstance(review, dict):
        _err(errors, "review", "must be an object")
        review = {}
    if review:
        decision = review.get("decision")
        if decision not in REVIEW_DECISIONS:
            _err(errors, "review.decision",
                 f"must be one of {REVIEW_DECISIONS}, got {decision!r}")
        if tc == "trusted" and decision != "approved":
            _err(errors, "trust_class/review",
                 "trust_class 'trusted' requires review.decision 'approved'")

    if tc in ADOPTION_TRUST_CLASSES:
        _validate_adoption_provenance(manifest, errors, base_dir)

    if perms.get("network_egress") and perms.get("secret_access"):
        warnings.append(
            "network_egress+secret_access: exfiltration-shaped "
            "permission combination; require explicit per-secret consent")
    if perms.get("subprocess") and perms.get("file_write_scope") in ("repo", "system"):
        warnings.append(
            f"subprocess+file_write_scope={perms.get('file_write_scope')}: "
            "code execution with wide write reach")

    return errors, warnings


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if not args:
        print(_dumps({"ok": False,
                      "error": "usage: validate-skill-intake.py <manifest.json> [--json]"}))
        return 2
    path = Path(args[0])
    if not path.is_file():
        print(_dumps({"ok": False, "error": f"manifest not found: {path}"}))
        return 2
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(_dumps({"ok": False, "error": f"invalid manifest JSON: {e}"}))
        return 2

    errors, warnings = validate(manifest, base_dir=path.resolve().parent)
    result = {"valid": not errors, "errors": errors, "warnings": warnings,
              "manifest": str(path)}
    if errors:
        print(_dumps({"ok": False, "error": "intake manifest invalid",
                      "result": result}))
        return 1
    print(_dumps({"ok": True, "result": result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
