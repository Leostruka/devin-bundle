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
  source_url        http(s) URL string
  author            non-empty string
  license           non-empty string
  trust_class       "quarantine" | "proposal" | "trusted"
  commit            optional hex string (7-64 chars)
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

Objective invariants:
- trusted requires review.decision == "approved"
- source_url must be http/https
- enum fields must match exactly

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
WRITE_SCOPES = ("none", "workspace", "repo", "system")
REVIEW_DECISIONS = ("pending", "approved", "rejected")


def _err(errors, path, msg):
    errors.append(f"{path}: {msg}")


def validate(manifest):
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
    if url is None:
        _err(errors, "source_url", "missing required field")
    elif not isinstance(url, str) or not url.startswith(("http://", "https://")):
        _err(errors, "source_url", "must be an http(s) URL")

    tc = manifest.get("trust_class")
    if tc is None:
        _err(errors, "trust_class", "missing required field")
    elif tc not in TRUST_CLASSES:
        _err(errors, "trust_class",
             f"must be one of {TRUST_CLASSES}, got {tc!r}")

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

    errors, warnings = validate(manifest)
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
