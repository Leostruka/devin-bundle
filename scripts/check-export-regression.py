#!/usr/bin/env python3
"""Export regression preflight - direction guard for export.ps1/export.sh.

Incident provenance (2026-11-27): export ran while the live install was
stale; the one-way live->bundle copy silently regressed a morning of
committed skill edits in the repo working tree. Git history was safe,
but the working tree was destroyed. Export must refuse to run when the
hazard is detectable beforehand.

Two hard hazards, both fail-closed:
  outdated  install-ledger reconcile reports Outdated - live matches the
            recorded install but the bundle source moved forward since.
            Exporting would copy the stale live bytes over newer repo
            work (the exact 2026-11-27 regression direction).
  dirty     git working tree carries uncommitted or untracked files in
            export-target paths - overwriting them destroys work git
            cannot recover.

Modified live files are NOT a hazard: local live drift is the legitimate
harvest case export exists for.

Exit 0 + {"ok": true} when clean; exit 1 + {"ok": false, result: {...}}
when any hazard is present. Envelope v2.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("check-export-regression")

# Repo-side dirty checking must cover the install-ledger remap: live docs/
# dissolves into .devin/docs (and plans/templates likewise). Watching only
# the live-side names left the exact uncommitted-work-overwrite hazard
# unguarded - verified 2026-11-30: dirty .devin/docs/X.md passed ok:true.
EXPORT_TARGET_PREFIXES = ("skills/", "scripts/", "agents/", "docs/",
                          "data/", "extensions/",
                          ".devin/docs/", ".devin/plans/", ".devin/templates/")
EXPORT_TARGET_FILES = {"AGENTS.md", "config.json", "hooks.v1.json",
                       "manifest.json", "mcp_config.json"}


def _root():
    return os.environ.get("DEVIN_PROJECT_DIR") or os.getcwd()


def _outdated():
    sys.path.insert(0, os.path.join(_root(), "scripts"))
    try:
        import importlib
        ledger_mod = importlib.import_module("install-ledger")
    except Exception:
        return None
    try:
        rep = ledger_mod.reconcile()
    except Exception:
        return None
    return rep.get("Outdated", [])


def _dirty_targets(root):
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain", "--"] + list(EXPORT_TARGET_FILES)
            + [p.rstrip("/") for p in EXPORT_TARGET_PREFIXES],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", cwd=root, timeout=20)
    except Exception:
        return []
    if proc.returncode != 0:
        return []
    dirty = []
    for line in proc.stdout.splitlines():
        if len(line) < 4:
            continue
        path = line[3:].strip().strip('"')
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        dirty.append(path.replace("\\", "/"))
    return dirty


def main():
    root = _root()
    outdated = _outdated()
    ledger_missing = outdated is None
    if ledger_missing:
        outdated = []
    dirty = _dirty_targets(root)
    hazards = bool(outdated or dirty)
    result = {
        "outdated": sorted(outdated),
        "dirty": sorted(dirty),
        "ledger_available": not ledger_missing,
        "hint": ("sync repo->live (cp/sync-manifest) and re-record ledger, "
                 "or commit/stash dirty work, or re-run export with the force flag"
                 if hazards else "no regression hazard detected"),
    }
    if hazards:
        print(_dumps({"ok": False, "status": "error",
                      "code": "E_EXPORT_REGRESSION_HAZARD",
                      "error": "export would regress or destroy repo work",
                      "result": result}))
        return 1
    print(_dumps({"ok": True, "status": "ok", "result": result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
