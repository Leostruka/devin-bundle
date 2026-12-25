#!/usr/bin/env python3
"""Install drift ledger — installs.json + reconcile.

Upstream pattern (agency-agents-app installs.json, adapted): record every
managed file with slug, dest, source_hash (bundle), rendered_hash (sha256
of the bytes on disk), installed_at, corpus_version (bundle version).

Reconcile reports five states per managed file:
  Current   live == bundle hash, OR live == recorded rendered_hash and the
            record's source_hash matches the current bundle source
            (rendered files never equal their raw source)
  Outdated  live == recorded rendered_hash but the recorded source_hash
            differs from the current bundle source — or is absent
            (bundle moved forward, install not yet refreshed)
  Modified  live exists, live hash != rendered_hash (local edit or
            never-recorded content) — local drift
  Removed   file recorded but missing on disk
  Foreign   file exists in a managed dir but is not in the ledger/manifest

Install-time build artifacts (.pyc/.pyd/.so/.dll, ADR 003) are not
shipped sources and never drift — excluded from iteration and reconcile.

backup_if_differs is already covered by the installers (Backup-File /
byte-identical skip); this module is the missing drift detection +
audit trail. Renderers must be deterministic: render timestamps belong in
the ledger record, not in rendered bytes.

Commands:
    record-all    snapshot every managed file (post-install pass)
    record NAME   snapshot one live-relative file
    reconcile     print the 5-state report (JSON on stdout)
    status        human-readable summary

Paths: bundle root = DEVIN_PROJECT_DIR or cwd; live root = DEVIN_HOME or
$APPDATA%/devin (Windows) / ~/.config/devin. Ledger lives at
.devin/install-ledger/installs.json in the bundle repo.
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys

import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from bundle_envelope import bind


_stamp, _dumps = bind("install-ledger")


LEDGER_REL = os.path.join(".devin", "install-ledger", "installs.json")
MANAGED_TOP = ("skills", "scripts", "agents", "docs", "data",
               "extensions")
MANAGED_FILES = ("AGENTS.md", "README.md", "config.json", "hooks.v1.json",
                 "manifest.json", "mcp_config.json")

# Managed files whose live bytes legitimately differ from bundle source
# (merged/rendered at install: config.json keeps local org_id etc.).
_RENDERED_FILES = ("config.json", "hooks.v1.json")


def _canon_bytes(path):
    """CRLF/LF-canonical bytes for drift comparison.

    git (text=auto eol=lf) rewrites working-tree line endings on
    checkout/renormalize, so byte-identity is not a stable property of
    text sources - the repo itself considers CRLF/LF the same content.
    Binary payloads (NUL heuristic) keep raw byte identity.
    """
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return None
    if bytes([0]) in raw:
        return raw
    return raw.replace(bytes([13, 10]), bytes([10]))


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _root():
    return os.environ.get("DEVIN_PROJECT_DIR") or os.getcwd()


def _live():
    if os.environ.get("DEVIN_HOME"):
        return os.environ["DEVIN_HOME"]
    if os.name == "nt":
        return os.path.join(os.environ.get("APPDATA", ""), "devin")
    return os.path.expanduser(os.path.join("~", ".config", "devin"))


def _ledger_path():
    return os.path.join(_root(), LEDGER_REL)


def _load_ledger():
    try:
        with open(_ledger_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "files": {}}


def _save_ledger(data):
    path = _ledger_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
    os.replace(tmp, path)


# installer remaps (install.ps1 §7b): live dirs whose sources are
# dissolved under .devin/ in the bundle repo
_BUNDLE_REMAP = (("docs/plans/", ".devin/plans/"),
                 ("docs/templates/", ".devin/templates/"),
                 ("docs/", ".devin/docs/"))


def _bundle_rel(rel):
    """Live-side relative path -> bundle-side relative path."""
    for pre, bundle_pre in _BUNDLE_REMAP:
        if rel.startswith(pre):
            return bundle_pre + rel[len(pre):]
    return rel


def _bundle_hash(root, rel):
    """Hash of the bundle-side source bytes for a managed relative path."""
    src = os.path.join(root, *_bundle_rel(rel).split("/"))
    return _sha256(src) if os.path.isfile(src) else None


def _bundle_src(root, rel):
    return os.path.join(root, *_bundle_rel(rel).split("/"))


def _canon_equal(pa, pb):
    """True when both files are byte-equal or text-equal modulo CRLF/LF."""
    ca, cb = _canon_bytes(pa), _canon_bytes(pb)
    return ca is not None and ca == cb


def _record_file(root, live, rel, files):
    dst = os.path.join(live, rel)
    if not os.path.isfile(dst):
        return
    files[rel] = {
        "dest": dst,
        "source_hash": _bundle_hash(root, rel),
        "rendered_hash": _sha256(dst),
        "installed_at": datetime.datetime.now(
            datetime.timezone.utc).isoformat(timespec="seconds"),
        "corpus_version": _corpus_version(root),
    }


def _corpus_version(root):
    try:
        m = json.load(open(os.path.join(root, "manifest.json"),
                           encoding="utf-8"))
        return m.get("version", "")
    except (OSError, ValueError):
        return ""


_NOISE_DIRS = ("__pycache__", ".venv", "venv", "target",
               "node_modules", ".git", ".backups")


def _prune_noise_dirs(dirnames, top):
    """Prune non-payload dirs without hiding payload outside extensions.

    install.ps1/install.sh never ship `_cache` trees inside extensions;
    ASR regenerates its large model/binary cache there at runtime. A
    `_cache` dir under skills/scripts/agents remains managed source.
    """
    dirnames[:] = [d for d in dirnames
                   if d not in _NOISE_DIRS
                   and not (top == "extensions" and d == "_cache")]


def _is_runtime_cache(rel):
    """True for files below an installer-excluded extension cache tree."""
    parts = rel.replace("\\", "/").split("/")
    return (len(parts) > 3 and parts[0] == "extensions"
            and "_cache" in parts[1:-1])


def _is_artifact(rel):
    """Install-time build artifacts (ADR 003) — never shipped sources."""
    return rel.endswith((".pyc", ".pyd", ".so", ".dll"))


_REPO_ONLY_PREFIXES = (".devin/evals/",)


def _is_repo_only(rel):
    """Development evidence is never a live-install distribution contract."""
    return rel.replace("\\", "/").startswith(_REPO_ONLY_PREFIXES)


def _iter_live_files(live):
    """Yield relative paths of files under managed live dirs."""
    for top in MANAGED_TOP:
        base = os.path.join(live, top)
        if not os.path.isdir(base):
            continue
        for dirpath, dirs, names in os.walk(base):
            _prune_noise_dirs(dirs, top)
            for n in names:
                if _is_artifact(n):
                    continue
                yield os.path.relpath(
                    os.path.join(dirpath, n), live).replace("\\", "/")
    for f in MANAGED_FILES:
        if os.path.isfile(os.path.join(live, f)):
            yield f


def cmd_record_all(_args):
    root, live = _root(), _live()
    data = _load_ledger()
    files = data.setdefault("files", {})
    live_set = set(_iter_live_files(live))
    # Runtime caches are outside the install contract. Drop legacy records
    # before the degenerate-scan guard so cache cleanup cannot look like a
    # mass disappearance of managed files.
    for rel in [r for r in list(files) if _is_runtime_cache(r)]:
        del files[rel]
    n = 0
    for rel in sorted(live_set):
        _record_file(root, live, rel, files)
        n += 1
    pruned = [rel for rel in list(files) if rel not in live_set]
    # Guard: a degenerate live scan (missing dir, ACL, mid-install) must not
    # wipe the recorded set — pruning >25% of records or all of them means
    # the scan is suspect, not that every file vanished at once.
    if files and (len(pruned) == len(files)
                  or len(pruned) > max(50, len(files) // 4)):
        print(_dumps({"ok": False,
                          "error": "prune refused: would drop %d/%d records"
                                   % (len(pruned), len(files))}))
        return 1
    for rel in pruned:
        del files[rel]
    _save_ledger(data)
    _write_corpus_index(root)
    print(_dumps({"ok": True, "recorded": n, "pruned": len(pruned)}))
    return 0


def cmd_record(args):
    root, live = _root(), _live()
    data = _load_ledger()
    rel = args.name.replace("\\", "/")
    if _is_repo_only(rel):
        print(_dumps({"ok": False,
                      "error": "repo-only evaluation evidence is not recordable: " + rel}))
        return 1
    if _is_runtime_cache(rel):
        print(_dumps({"ok": False,
                      "error": "runtime cache is not recordable: " + rel}))
        return 1
    if not os.path.isfile(os.path.join(live, rel)):
        print(_dumps({"ok": False,
                          "error": "live file not found: " + rel}))
        return 1
    _record_file(root, live, rel, data.setdefault("files", {}))
    _save_ledger(data)
    print(_dumps({"ok": True, "recorded": rel}))
    return 0


def _agents_compare_hash(path):
    """Hash only the devin-bundle managed block of an installed AGENTS.md.

    install.ps1 merges bundle rules into live AGENTS.md as a managed block
    plus preserved user content, so full-file hashes can never match the
    bundle source (same false-positive family fixed in audit_checks/m_repo
    on 2026-11-27). Returns None when no managed block markers exist.
    """
    import re as _re
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return None
    m = _re.search(
        rb"<!-- devin-bundle:begin -->(.*?)<!-- devin-bundle:end -->",
        raw, _re.S)
    if not m:
        return None
    return hashlib.sha256(m.group(1).strip()).hexdigest()


def _json_subset_with_masked_wildcards(bundle, live):
    """True when every bundle-owned JSON field survives in live.

    Kept install-side independent from audit_checks: live user additions
    are extras, while bundle-declared fields remain managed drift signals.
    """
    if bundle == "MASKED":
        return live not in ("", None)
    if isinstance(bundle, dict):
        return isinstance(live, dict) and all(
            key in live and _json_subset_with_masked_wildcards(value, live[key])
            for key, value in bundle.items())
    if isinstance(bundle, list):
        return isinstance(live, list) and len(bundle) == len(live) and all(
            _json_subset_with_masked_wildcards(bv, lv)
            for bv, lv in zip(bundle, live))
    return bundle == live


def _mcp_live_satisfies_bundle(root, dst):
    src = os.path.join(root, "mcp_config.json")
    try:
        with open(src, encoding="utf-8-sig") as fh:
            bundle = json.load(fh)
        with open(dst, encoding="utf-8-sig") as fh:
            live = json.load(fh)
    except (OSError, ValueError, TypeError):
        return False
    return _json_subset_with_masked_wildcards(bundle, live)


def reconcile():
    """Return {state: [rels]} across the five states."""
    root, live = _root(), _live()
    ledger = _load_ledger().get("files", {})
    out = {"Current": [], "Outdated": [], "Modified": [],
           "Removed": [], "Foreign": []}
    for rel in sorted(set(_iter_live_files(live)) | set(ledger)):
        if _is_artifact(rel):
            continue  # stale records for build artifacts don't drift
        if _is_runtime_cache(rel):
            continue  # installer-excluded runtime noise never drifts
        if _is_repo_only(rel):
            continue  # legacy mirror residue is inert, not distribution drift
        dst = os.path.join(live, rel)
        rec = ledger.get(rel)
        if not os.path.isfile(dst):
            if rec:
                out["Removed"].append(rel)
            continue
        live_hash = _sha256(dst)
        bundle_hash = _bundle_hash(root, rel)
        live_matches_bundle = bundle_hash is not None and (
            live_hash == bundle_hash
            or _canon_equal(dst, _bundle_src(root, rel)))
        if rel == "AGENTS.md" and bundle_hash is not None:
            # managed-block merge: compare the block against stripped source
            block_hash = _agents_compare_hash(dst)
            if block_hash is not None:
                src = os.path.join(root, rel)
                try:
                    with open(src, "rb") as fh:
                        src_stripped = fh.read().strip()
                except OSError:
                    src_stripped = b""
                if block_hash == hashlib.sha256(src_stripped).hexdigest():
                    out["Current"].append(rel)
                    continue
        if rel == "mcp_config.json" and _mcp_live_satisfies_bundle(root, dst):
            out["Current"].append(rel)
            continue
        if rec is None:
            if live_matches_bundle:
                out["Current"].append(rel)
            else:
                out["Foreign"].append(rel)
            continue
        rendered = rec.get("rendered_hash")
        rec_src = rec.get("source_hash")
        if live_matches_bundle:
            out["Current"].append(rel)
        elif rendered and live_hash == rendered:
            # live is the recorded render/copy; it is stale only when the
            # bundle source moved since the record. Only rendered files
            # (config.json, hooks.v1.json) may legitimately differ from
            # source bytes; for byte-copy paths reaching this branch at
            # all means the record burned an unsynced live state.
            if (rel in _RENDERED_FILES and rec_src is not None
                    and rec_src == bundle_hash):
                out["Current"].append(rel)
            else:
                out["Outdated"].append(rel)
        else:
            out["Modified"].append(rel)
    return out


_RECONCILE_STATES = ("Current", "Outdated", "Modified", "Removed", "Foreign")
_RECONCILE_DETAIL_ROW_CAP = 50


def compact_reconcile(report, row_cap=_RECONCILE_DETAIL_ROW_CAP):
    """Progressive reconcile view: exact counts, bounded rows, full opt-in."""
    counts = {state: len(report[state]) for state in _RECONCILE_STATES}
    rows = {state: report[state][:row_cap] for state in _RECONCILE_STATES}
    omitted = {state: max(0, counts[state] - len(rows[state]))
               for state in _RECONCILE_STATES}
    out = dict(rows)
    out.update({
        "detail": "compact",
        "counts": counts,
        "row_cap": row_cap,
        "omitted_rows": omitted,
        "truncated": any(omitted.values()),
        "full_detail_hint": "use reconcile --detail full for uncapped rows",
    })
    return out


def cmd_reconcile(args):
    report = reconcile()
    if getattr(args, "detail", "compact") == "full":
        out = report
    else:
        out = compact_reconcile(report)
    print(_dumps(out, indent=2, sort_keys=True))
    return 0


def cmd_status(_args):
    rep = reconcile()
    total = sum(len(v) for v in rep.values())
    print("Install ledger status (%d files tracked):" % total)
    for state in ("Current", "Outdated", "Modified", "Removed", "Foreign"):
        n = len(rep[state])
        print("  %-9s %d" % (state, n))
        for rel in rep[state][:10]:
            print("    %s" % rel)
        if n > 10:
            print("    ... +%d more" % (n - 10))
    return 0


def backup_if_differs(dst, backup_root):
    """Copy dst to backup_root/<name>.<fs-safe-ts> before overwrite.

    Returns the backup path, or None when dst is absent. Raises OSError
    on failure — callers must abort the pending write.
    """
    if not os.path.isfile(dst):
        return None
    ts = datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ")
    target = os.path.join(backup_root, os.path.basename(dst) + "." + ts)
    os.makedirs(backup_root, exist_ok=True)
    shutil.copyfile(dst, target)
    return target


def _write_corpus_index(root):
    """Index bundle-side managed files (sha256), stable key order."""
    files = {}
    for top in MANAGED_TOP + MANAGED_FILES:
        base = os.path.join(root, top)
        if os.path.isfile(base):
            files[top] = _sha256(base)
        elif os.path.isdir(base):
            for dirpath, dirs, names in os.walk(base):
                _prune_noise_dirs(dirs, top)
                for n in names:
                    if _is_artifact(n) or "__pycache__" in dirpath:
                        continue
                    p = os.path.join(dirpath, n)
                    files[os.path.relpath(p, root).replace(
                        "\\", "/")] = _sha256(p)
    # remapped sources (.devin/* -> live docs/*) keyed under live rels;
    # a live rel claimed by a more specific prefix (docs/plans ->
    # .devin/plans) is skipped by the generic docs/ walk
    for pre, bundle_pre in _BUNDLE_REMAP:
        base = os.path.join(root, *bundle_pre.split("/"))
        if not os.path.isdir(base):
            continue
        for dirpath, dirs, names in os.walk(base):
            dirs[:] = [d for d in dirs if d not in _NOISE_DIRS]
            for n in names:
                if _is_artifact(n) or "__pycache__" in dirpath:
                    continue
                p = os.path.join(dirpath, n)
                rel = pre + os.path.relpath(p, base).replace("\\", "/")
                if any(len(other) > len(pre) and rel.startswith(other)
                       for other, _bp in _BUNDLE_REMAP):
                    continue
                files[rel] = _sha256(p)
    path = os.path.join(
        root, ".devin", "install-ledger", "corpus-index.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"version": 1, "corpus_version": _corpus_version(root),
                   "files": files}, fh, indent=2, sort_keys=True)


def main():
    ap = argparse.ArgumentParser(prog="install-ledger")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("record-all")
    p = sub.add_parser("record")
    p.add_argument("name", help="live-relative path under a managed dir")
    rec = sub.add_parser("reconcile")
    rec.add_argument("--detail", choices=("compact", "full"),
                     default="compact",
                     help="compact caps rows at 50 per state; full is uncapped")
    sub.add_parser("status")
    args = ap.parse_args()
    fn = {"record-all": cmd_record_all, "record": cmd_record,
          "reconcile": cmd_reconcile, "status": cmd_status}[args.cmd]
    return fn(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # callers tolerate non-zero (install.sh `|| true`,
        # install.ps1 pipes to Out-Null); ok:false must exit non-zero (contract).
        print(_dumps({"ok": False, "error": str(exc)}))
        sys.exit(1)
