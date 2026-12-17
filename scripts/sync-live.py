#!/usr/bin/env python3
"""One-step repo-to-live sync for managed files. Envelope v2.

Closes the wiring-cascade friction measured 3x on 2026-11-30: after editing
a managed file the correct sequence (copy to live, record in install
ledger, verify reconcile) was manual per-file, and forgotten steps surfaced
downstream as egm validation failures. This tool does the sequence in one
step and reports the post-sync reconcile state.

Path mapping mirrors install-ledger._BUNDLE_REMAP inverted: repo-side
.devin/docs/X maps to live docs/X (same for .devin/plans, .devin/templates);
everything else is identity.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys

_BUNDLE_VERSION = None

# repo-side prefix to live-side prefix (inverse of install-ledger remap)
_REMAP = ((".devin/plans/", "docs/plans/"),
          (".devin/templates/", "docs/templates/"),
          (".devin/docs/", "docs/"))


def _bundle_version(repo):
    try:
        data = json.loads((Path(repo) / "manifest.json").read_text(encoding="utf-8"))
        return str(data.get("version") or "")
    except (OSError, ValueError):
        return ""


def _stamp(payload, repo):
    return dict(payload, api_version=2,
                meta={"answered_by": {"bundle": _bundle_version(repo),
                                      "wrapper": "sync-live"}})


def _dumps(payload, repo):
    return json.dumps(_stamp(payload, repo))


def _fail(code, message, repo):
    print(_dumps({"ok": False, "error": {"code": code, "message": message}}, repo))
    return 1


def _live_rel(repo_rel):
    norm = repo_rel.replace("\\", "/")
    if norm.startswith("./"):
        norm = norm[2:]
    for pre, live_pre in _REMAP:
        if norm.startswith(pre):
            return live_pre + norm[len(pre):]
    return norm


def _content_problem(src, norm):
    """Structural validation before copy: corrupt managed content must
    never reach the live install.

    Incident 2026-12-17: a batch edit concatenated a SKILL.md description
    tail with the following preflight key, producing invalid YAML, and the
    sync propagated it live where the skill loader dropped the skill until
    the next repair. Byte-copying is only safe when the structural types
    that machines parse are proven parseable first. Prose documents are
    deliberately out of scope.
    """
    try:
        raw = src.read_bytes()
    except OSError:
        return None  # copy-path errors are reported downstream
    if norm.endswith(".json"):
        try:
            json.loads(raw.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as exc:
            return "invalid JSON: " + str(exc).split("\n")[0][:120]
    elif norm.endswith(".py"):
        try:
            compile(raw, norm, "exec")
        except (SyntaxError, ValueError) as exc:
            return "python syntax error: " + str(exc).split("\n")[0][:120]
    elif "/SKILL.md" in norm.replace("\\", "/"):
        text = raw.decode("utf-8", errors="replace")
        if not text.startswith("---"):
            return "SKILL.md missing frontmatter fence"
        end = text.find("\n---", 3)
        if end < 0:
            return "SKILL.md frontmatter not terminated"
        frontmatter = text[3:end]
        fmt = _skill_format_module()
        if fmt is None:
            return None  # validator unavailable: fail open, audit catches drift
        try:
            issues = fmt.frontmatter_yaml_issues(frontmatter)
        except Exception as exc:
            return "frontmatter validation error: " + str(exc)[:80]
        if issues:
            return "; ".join(issues)[:160]
    return None


_FMT_MODULE = "unloaded"


def _skill_format_module():
    """Lazy cached import of validate-skill-format by file path; the dashed
    filename is not importable through the normal module system."""
    global _FMT_MODULE
    if _FMT_MODULE != "unloaded":
        return _FMT_MODULE
    import importlib.util
    path = Path(__file__).with_name("validate-skill-format.py")
    try:
        spec = importlib.util.spec_from_file_location("validate_skill_format", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _FMT_MODULE = mod
    except (OSError, ImportError, AttributeError, ValueError):
        _FMT_MODULE = None
    return _FMT_MODULE


def _default_live():
    if sys.platform == "win32":
        return str(Path.home() / "AppData" / "Roaming" / "devin")
    return str(Path.home() / ".config" / "devin")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sync-live.py")
    parser.add_argument("files", nargs="+", help="repo-relative managed file paths")
    parser.add_argument("--live", default=_default_live())
    parser.add_argument("--repo", default=".")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-record", action="store_true",
                        help="skip install-ledger record step")
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    live = Path(args.live).resolve()
    if not live.is_dir():
        return _fail("E_IO", f"live root not found: {live}", str(repo))

    synced = []
    errors = []
    planned = []
    for rel in args.files:
        # Containment validation - adversarial review 2026-11-30: unvalidated
        # input joined into both sides, so ../outside.py resolved a live
        # target outside the live root (verified with a real copy attempt).
        norm_probe = rel.replace("\\", "/")
        if os.path.isabs(rel) or norm_probe.startswith("/") \
                or any(seg == ".." for seg in norm_probe.split("/")):
            errors.append(f"{rel}: absolute/traversal paths rejected")
            continue
        if norm_probe.startswith(".devin/evals/"):
            errors.append(f"{rel}: repo-only evaluation evidence is not distributable")
            continue
        src = repo / rel
        try:
            if not src.resolve().is_relative_to(repo):
                errors.append(f"{rel}: escapes repo root")
                continue
        except OSError:
            errors.append(f"{rel}: unresolvable source path")
            continue
        if not src.is_file():
            errors.append(f"{rel}: not found in repo")
            continue
        problem = _content_problem(src, norm_probe)
        if problem:
            errors.append(f"{rel}: content validation refused sync: {problem}")
            continue
        dst = live / _live_rel(rel)
        try:
            if not dst.resolve().parent.is_relative_to(live) \
                    and dst.resolve().parent != live:
                errors.append(f"{rel}: escapes live root")
                continue
        except OSError:
            errors.append(f"{rel}: unresolvable target path")
            continue
        planned.append((rel, src, dst))

    if errors and not planned:
        return _fail("E_IO", "; ".join(errors), str(repo))

    if args.dry_run:
        result = {"would_sync": [r for r, _, _ in planned],
                  "targets": [str(d) for _, _, d in planned],
                  "errors": errors, "dry_run": True}
        print(_dumps({"ok": not errors, "status": "ok", "result": result}, str(repo)))
        return 0 if not errors else 1

    ledger_script = Path(__file__).with_name("install-ledger.py")
    # propagate the effective live root - install-ledger resolves DEVIN_HOME
    # itself, and a custom --live would otherwise operate on the wrong tree
    # (review 2026-11-30)
    ledger_env = dict(os.environ, DEVIN_HOME=str(live))
    for rel, src, dst in planned:
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(src), str(dst))
        except OSError as exc:
            errors.append(f"{rel}: copy failed: {exc}")
            continue
        if not args.no_record:
            import subprocess
            proc = subprocess.run(
                [sys.executable, str(ledger_script), "record", _live_rel(rel)],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=30, cwd=str(repo), env=ledger_env)
            if proc.returncode != 0:
                detail = " ".join((proc.stderr or proc.stdout or "").split())
                errors.append(
                    f"{rel}: ledger record failed: {detail[:160]}")
                continue
        synced.append(rel)

    reconcile = None
    if not args.no_record:
        try:
            rep = subprocess.run(
                [sys.executable, str(ledger_script), "reconcile"],
                capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=30, cwd=str(repo), env=ledger_env)
            if rep.returncode == 0:
                report = json.loads(rep.stdout)
                if isinstance(report.get("counts"), dict):
                    counts = report["counts"]
                else:
                    counts = {k: len(v) for k, v in report.items()
                              if isinstance(v, list)}
                reconcile = counts
        except Exception:
            reconcile = None  # reporting is advisory; sync already succeeded

    result = {"synced": synced, "errors": errors, "reconcile": reconcile}
    print(_dumps({"ok": not errors, "status": "ok" if not errors else "error",
                  "result": result}, str(repo)))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
