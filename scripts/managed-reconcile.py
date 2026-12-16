#!/usr/bin/env python3
"""Deterministic one-command reconcile cascade. Envelope v2.

Approved proposal: .devin/scratch/skill-proposals/managed-live-sync-reconcile.md
(user decision 2026-12-02: script-first, skill shrinks to a one-line trigger).

The wiring cascade after editing managed/exported files was a manual
multi-command sequence (copy to live, repair manifest hashes, repair doc
counts, re-audit); forgotten steps surfaced downstream as repo->live drift
warnings and egm validation failures. This tool runs the cascade in one
invocation and verifies the end state:

  1. sync-live      copy drifted managed files repo->live (+ install-ledger
                    record). Selection = audit-check-16b tree drift UNION
                    install-ledger Outdated/Removed UNION explicit argv.
                    Ledger-Modified files are never auto-overwritten.
  2. sync-manifest  repair manifest.json counts + export hashes.
  3. skill-tiers    regenerate the mechanical SKILL-TIERS.md escape hatch.
  4. counts         rewrite anchored skill/script count mentions in
                    README.md and .devin/docs/TOOLS-MAP.md.
  5. settle         stages 2-4 mutate files already copied in stage 1, so
                    drift is rediscovered and re-synced (fixed point).
  6. verify         residual drift must be empty.
  7. audit          python audit.py, errors must be 0 (unless --no-audit).

Deterministic: same repo+live+ledger state -> same selections, same writes,
same exit code. --dry-run mutates nothing.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("managed-reconcile")

_SKIP_DIRS = (".venv", "__pycache__", "node_modules", "target")
_TREE_MAPS = (
    ("skills", "skills"),
    ("agents", "agents"),
    ("data", "data"),
    ("scripts", "scripts"),
    ("extensions", "extensions"),
    (os.path.join(".devin", "docs"), "docs"),
    (os.path.join(".devin", "plans"), os.path.join("docs", "plans")),
    (os.path.join(".devin", "templates"), os.path.join("docs", "templates")),
)
# install-ledger live-relative prefix -> repo-relative prefix (inverse of
# install-ledger._BUNDLE_REMAP); longest first so plans/templates win.
_INVERSE_REMAP = (("docs/plans/", ".devin/plans/"),
                  ("docs/templates/", ".devin/templates/"),
                  ("docs/", ".devin/docs/"))

# Anchored count rewrites. Each pattern is (prefix)\d+(suffix); the digits
# are replaced with the live disk count. Anchors are mandatory because
# prose like "3 skills antigas" must never be rewritten.
_COUNT_RULES = (
    ("README.md", (
        (r"(badge/skills-)\d+(-blue\.svg)", "skills"),
        (r"(As )\d+( skills)", "skills"),
        (r"(das )\d+( skills)", "skills"),
        (r"(Há )\d+( scripts)", "scripts"),
    )),
    (os.path.join(".devin", "docs", "TOOLS-MAP.md"), (
        (r"(entry points, )\d+( scripts\))", "scripts"),
        (r"(\| )\d+( skills \|\|)", "skills"),
        (r"(\| )\d+( scripts Python \+ 1 JS \|)", "scripts"),
    )),
)


def _sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _disk_counts(repo):
    skills_dir = repo / "skills"
    scripts_dir = repo / "scripts"
    skills = sum(1 for d in skills_dir.iterdir()
                 if d.is_dir() and (d / "SKILL.md").is_file()) \
        if skills_dir.is_dir() else 0
    scripts = sum(1 for f in scripts_dir.iterdir()
                  if f.is_file() and f.name.endswith(".py")) \
        if scripts_dir.is_dir() else 0
    return {"skills": skills, "scripts": scripts}


def discover_tree_drift(repo, live):
    """Mirror audit_checks/m_repo.py check 16b: repo->live only."""
    drift = []
    manifest_repo = repo / "manifest.json"
    if manifest_repo.is_file():
        manifest_live = live / "manifest.json"
        if not manifest_live.is_file() \
                or _sha(manifest_live) != _sha(manifest_repo):
            drift.append("manifest.json")
    # README is a managed generated-count surface, but not a tree mapping.
    readme_repo = repo / "README.md"
    if readme_repo.is_file():
        readme_live = live / "README.md"
        if not readme_live.is_file() or _sha(readme_live) != _sha(readme_repo):
            drift.append("README.md")
    for repo_dir, live_rel in _TREE_MAPS:
        root = repo / repo_dir
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames
                           if d not in _SKIP_DIRS
                           and not (repo_dir == "extensions" and d == "_cache")]
            for fn in filenames:
                if fn.endswith(".pyc"):
                    continue
                bp = Path(dirpath) / fn
                rel = bp.relative_to(root)
                lp = live / live_rel / rel
                tag = (repo_dir + "/" + rel.as_posix()).replace("\\", "/")
                if not lp.is_file() or _sha(lp) != _sha(bp):
                    drift.append(tag)
    return drift


def _inverse_remap(live_rel):
    norm = live_rel.replace("\\", "/")
    for live_pre, repo_pre in _INVERSE_REMAP:
        if norm.startswith(live_pre):
            return repo_pre + norm[len(live_pre):]
    return norm


def ledger_candidates(repo, live):
    """Outdated/Removed entries are safe to overwrite (no local edits);
    Modified entries are reported and never auto-selected."""
    script = Path(__file__).with_name("install-ledger.py")
    env = dict(os.environ, DEVIN_HOME=str(live), DEVIN_PROJECT_DIR=str(repo))
    try:
        proc = subprocess.run(
            [sys.executable, str(script), "reconcile", "--detail", "full"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=60, cwd=str(repo), env=env)
    except (OSError, subprocess.TimeoutExpired):
        return [], []
    if proc.returncode != 0:
        return [], []
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        return [], []
    selected, modified = [], []
    for live_rel in report.get("Outdated", []) + report.get("Removed", []):
        selected.append(_inverse_remap(live_rel))
    for live_rel in report.get("Modified", []):
        modified.append(_inverse_remap(live_rel))
    return selected, modified


def _run_sync_live(files, repo, live, dry_run):
    args = [sys.executable,
            str(Path(__file__).with_name("sync-live.py"))] + list(files) + [
            "--repo", str(repo), "--live", str(live)]
    if dry_run:
        args.append("--dry-run")
    proc = subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300,
                          cwd=str(repo))
    out = {}
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        pass
    return proc.returncode, out, proc.stderr[:200]


def _run_sync_manifest(repo, check_only):
    args = [sys.executable,
            str(Path(__file__).with_name("sync-manifest.py"))]
    if check_only:
        args.append("--check")
    proc = subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120,
                          cwd=str(repo))
    out = {}
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        pass
    return proc.returncode, out, proc.stderr[:200]


def _run_generate_skill_tiers(repo, check_only):
    args = [sys.executable,
            str(Path(__file__).with_name("generate-skill-tiers.py"))]
    args.append("--check" if check_only else "--write")
    proc = subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60,
                          cwd=str(repo))
    out = {}
    try:
        out = json.loads(proc.stdout)
    except ValueError:
        pass
    return proc.returncode, out, proc.stderr[:200]


def sync_counts(repo, dry_run):
    """Rewrite anchored count mentions. Returns (edits, unmatched)."""
    counts = _disk_counts(repo)
    edits, unmatched = [], []
    for rel, rules in _COUNT_RULES:
        path = repo / rel
        if not path.is_file():
            unmatched.append(rel + ": file missing")
            continue
        text = path.read_text(encoding="utf-8")
        new = text
        file_edits = []
        for pattern, kind in rules:
            want = str(counts[kind])

            def _repl(m, want=want):
                return m.group(1) + want + m.group(2)

            newer, n = re.subn(pattern, _repl, new)
            if n == 0:
                unmatched.append(rel + ": anchor absent: " + pattern)
            elif n > 1:
                # ambiguous: refuse the rewrite entirely - replacing every
                # match would corrupt prose in places the anchor was never
                # meant to touch (self-review defect, 2026-12-03)
                unmatched.append(rel + ": anchor ambiguous: " + pattern)
                continue
            elif newer != new:
                file_edits.append(pattern)
            new = newer
        if new != text:
            edits.append({"file": rel, "rules": file_edits})
            if not dry_run:
                # newline="" - no \n -> os.linesep translation (Windows
                # would corrupt LF-only docs); open() newline kwarg is
                # ancient, unlike Path.write_text(newline=) which is 3.13+.
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(new)
    return edits, unmatched


def _default_live():
    if sys.platform == "win32":
        return str(Path.home() / "AppData" / "Roaming" / "devin")
    return str(Path.home() / ".config" / "devin")


def _fail(code, message):
    print(_dumps({"ok": False, "error": {"code": code, "message": message}}))
    return 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="managed-reconcile.py")
    parser.add_argument("files", nargs="*",
                        help="extra repo-relative files to sync")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--live", default=_default_live())
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-audit", action="store_true",
                        help="skip the final audit.py verification stage")
    parser.add_argument("--audit-timeout", type=int, default=300)
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    live = Path(args.live).resolve()
    if not repo.is_dir():
        return _fail("E_IO", f"repo root not found: {repo}")
    if not live.is_dir():
        return _fail("E_IO", f"live root not found: {live}")

    stages = []
    failed = None

    # ---- selection -------------------------------------------------
    tree_drift = discover_tree_drift(repo, live)
    ledger_sel, ledger_modified = ledger_candidates(repo, live)
    explicit = [f.replace("\\", "/") for f in args.files]
    explicit_set = set(explicit)
    # Modified files carry local live edits. Tree/ledger drift may request a
    # repair, but only an explicit path argument may overwrite them.
    protected_modified = sorted(set(ledger_modified) - explicit_set)
    selected = sorted(((set(tree_drift) | set(ledger_sel))
                       - set(protected_modified)) | explicit_set)

    # ---- stage 1: sync-live ----------------------------------------
    stage = {"name": "sync-live", "selected": selected,
             "skipped_modified": protected_modified}
    if selected:
        rc, out, err = _run_sync_live(selected, repo, live, args.dry_run)
        stage["returncode"] = rc
        stage["synced"] = out.get("result", {}).get("synced", [])
        if out.get("result", {}).get("errors"):
            stage["errors"] = out["result"]["errors"]
        if rc != 0:
            stage["detail"] = err or out.get("error", "")
            failed = failed or "sync-live"
    else:
        stage["status"] = "noop"
    stages.append(stage)

    # ---- stage 2: sync-manifest ------------------------------------
    stage = {"name": "sync-manifest"}
    if failed:
        stage["status"] = "skipped"
    else:
        rc, out, err = _run_sync_manifest(repo, check_only=args.dry_run)
        stage["returncode"] = rc
        stage["applied"] = out.get("applied", [])
        if out.get("problems"):
            stage["problems"] = out["problems"]
        # rc 1 in --check mode means drift exists (expected in dry-run);
        # rc 2 is a hard schema/usage failure either way.
        if rc == 2 or (rc != 0 and not args.dry_run):
            stage["detail"] = err or str(out.get("error", ""))
            failed = failed or "sync-manifest"
    stages.append(stage)

    # ---- stage 3: generated skill tiers -----------------------------
    stage = {"name": "skill-tiers"}
    if failed:
        stage["status"] = "skipped"
    else:
        rc, out, err = _run_generate_skill_tiers(repo, check_only=args.dry_run)
        stage["returncode"] = rc
        stage["changed"] = bool(out.get("changed"))
        if "missing_uncurated_count" in out:
            stage["missing_uncurated_count"] = out["missing_uncurated_count"]
        # In dry-run, rc 1 means the generated index is stale and would be
        # rewritten. In apply mode --write exits 0 after a successful rewrite;
        # rc 2 is a hard input/format failure in both modes.
        if rc == 2 or (rc != 0 and not (args.dry_run and rc == 1)):
            stage["detail"] = err or str(out.get("error", ""))
            failed = failed or "skill-tiers"
    stages.append(stage)

    # ---- stage 4: counts -------------------------------------------
    stage = {"name": "counts"}
    if failed:
        stage["status"] = "skipped"
    else:
        edits, unmatched = sync_counts(repo, args.dry_run)
        stage["edits"] = edits
        if unmatched:
            stage["unmatched_anchors"] = unmatched
    stages.append(stage)

    # ---- stage 5: settle (fixed point) ------------------------------
    stage = {"name": "settle"}
    if failed:
        stage["status"] = "skipped"
    else:
        residual = sorted(set(discover_tree_drift(repo, live))
                          - set(protected_modified))
        stage["drift_after_counts"] = residual
        if residual and not args.dry_run:
            rc, out, err = _run_sync_live(residual, repo, live, False)
            stage["returncode"] = rc
            stage["synced"] = out.get("result", {}).get("synced", [])
            if rc != 0:
                stage["detail"] = err
                failed = failed or "settle"
        elif residual:
            stage["status"] = "dry-run-would-sync"
        else:
            stage["status"] = "noop"
    stages.append(stage)

    # ---- stage 6: verify --------------------------------------------
    residual = [] if args.dry_run else \
        sorted(set(discover_tree_drift(repo, live)))
    stages.append({"name": "verify",
                   "status": "skipped" if args.dry_run else
                             ("clean" if not residual else "drift")})

    # ---- stage 7: audit ----------------------------------------------
    audit_errors = None
    if not args.no_audit and not args.dry_run and not failed:
        try:
            proc = subprocess.run(
                [sys.executable, "audit.py"], capture_output=True, text=True,
                encoding="utf-8", errors="replace",
                timeout=args.audit_timeout, cwd=str(repo))
        except (subprocess.TimeoutExpired, OSError) as exc:
            # envelope contract: a hung/missing audit is data, never an
            # uncaught traceback (self-review defect, 2026-12-03)
            stages.append({"name": "audit", "status": "error",
                           "detail": type(exc).__name__})
            failed = failed or "audit"
        else:
            m = re.search(r"^Errors:\s+(\d+)", proc.stdout, re.M)
            audit_errors = int(m.group(1)) if m else -1
            stages.append({"name": "audit", "returncode": proc.returncode,
                           "errors": audit_errors})
            if proc.returncode != 0 or audit_errors != 0:
                failed = failed or "audit"
    else:
        stages.append({"name": "audit", "status": "skipped"})

    ok = not failed and not residual
    result = {
        "dry_run": bool(args.dry_run),
        "stages": stages,
        "residual_drift": residual,
        "ledger_modified_untouched": protected_modified,
    }
    print(_dumps({"ok": ok,
                  "status": "ok" if ok else "error",
                  "failed_stage": failed,
                  "result": result}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
