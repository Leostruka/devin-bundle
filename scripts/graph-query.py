#!/usr/bin/env python3
"""graph-query.py - graph-before-grep retrieval spike.

Expands a natural-language-ish query through existing indexes and returns
ranked file paths with rationale, as a JSON envelope:

  {"ok": true, "query": ..., "results": [{"file", "score", "rationale"}],
   "degraded": [...]}

Sources (all optional, degrades gracefully):
- code-graph FTS index (.devin/code-graph/index.db) via extensions/code-graph
- file path substring matches in the same index
- .devin/memory note cues (keyword/path/symbol frontmatter)

Every response carries additive `freshness` metadata. The cheap probe is
mtime-based and conservative: refresh the index when it reports `stale`.
It does not auto-index and does not change result ranking.

Exit non-zero when ok is false. UTF-8 pinned.
"""
import argparse
import glob
import importlib.util
import io
import os
import re
import sys

import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from bundle_envelope import bind


_stamp, _dumps = bind("graph-query")


sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

STOPWORDS = {
    "the", "a", "an", "how", "does", "do", "is", "are", "what", "where",
    "when", "which", "to", "for", "of", "in", "on", "and", "or", "that",
    "this", "it", "i", "we", "can", "should", "would", "with", "from",
    "me", "my", "show", "find", "get", "use", "used", "work", "works",
}


def fail(msg):
    print(_dumps({"ok": False, "error": msg}))
    return 1


def query_terms(q):
    toks = [t.lower() for t in re.findall(r"[A-Za-z_][\w]*", q)]
    return [t for t in toks if t not in STOPWORDS and len(t) > 1]


def load_graph(root, degraded):
    """Open the code-graph DB if present; return (db, ext_dir) or (None, _)."""
    bundle = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ext_dir = os.path.join(bundle, "extensions", "code-graph")
    db_path = os.path.join(root, ".devin", "code-graph", "index.db")
    if not os.path.isfile(db_path):
        degraded.append("code-graph index missing: run "
                        "python extensions/code-graph/index.py")
        return None
    try:
        import sqlite3
        return sqlite3.connect(db_path)
    except Exception as e:  # sqlite failure: degrade, do not die
        degraded.append(f"code-graph open failed: {e}")
        return None


def load_code_graph(degraded):
    """Import the sibling code-graph core without making retrieval depend on it."""
    bundle = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(bundle, "extensions", "code-graph", "code_graph.py")
    try:
        spec = importlib.util.spec_from_file_location("bundle_code_graph", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception as e:
        degraded.append(f"code-graph freshness unavailable: {e}")
        return None


def index_freshness(db, root, cg):
    """Cheap mtime freshness probe.

    This is deliberately conservative: a touched but unchanged file can be
    reported stale, because refreshing the index is harmless. Content edits
    preserving mtime are outside this cheap probe's contract.
    """
    refresh = "python extensions/code-graph/index.py"
    if db is None:
        return {"state": "missing", "refresh_command": refresh}
    if cg is None:
        return {"state": "unknown", "refresh_command": refresh}
    try:
        recorded = {r[0]: (r[1], r[2]) for r in db.execute(
            "SELECT path, mtime, sha FROM files")}
    except Exception:
        return {"state": "unknown", "refresh_command": refresh}

    live = {}
    root_prefix = os.path.abspath(root).rstrip(os.sep) + os.sep
    for path in cg.iter_files(root):
        if path.startswith(root_prefix):
            rel = path[len(root_prefix):].replace("\\", "/")
        else:
            rel = os.path.relpath(path, root).replace("\\", "/")
        live[rel] = path
    changed, new = [], []
    for rel, path in live.items():
        row = recorded.get(rel)
        if row is None:
            new.append(rel)
            continue
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            continue
        if mtime != row[0]:
            changed.append(rel)
    removed = [rel for rel in recorded if rel not in live]
    state = "fresh" if not changed and not new and not removed else "stale"
    return {
        "state": state,
        "method": "mtime",
        "checked_files": len(live),
        "indexed_files": len(recorded),
        "changed_count": len(changed),
        "new_count": len(new),
        "removed_count": len(removed),
        "refresh_command": refresh,
    }


def _add(hits, f, term, rationale):
    h = hits.setdefault(f, {"terms": set(), "rationale": set()})
    h["terms"].add(term)
    h["rationale"].add(rationale)


def graph_hits(db, terms, limit):
    """Return {file: {"terms", "rationale"}} from symbol FTS + path LIKE."""
    hits = {}
    if not terms:
        return hits
    # AND semantics first: without this, per-term LIMIT truncation can
    # discard the only rows that satisfy the whole query before scoring.
    if len(terms) > 1:
        match_all = " ".join(t + "*" for t in terms)
        try:
            rows = db.execute(
                "SELECT s.name, s.file, s.line FROM fts f "
                "JOIN symbols s ON s.name=f.name AND s.file=f.file "
                "WHERE f.content MATCH ? LIMIT ?",
                (match_all, limit)).fetchall()
        except Exception:
            rows = []
        for name, f, line in rows:
            for t in terms:
                _add(hits, f, t, f"symbol {name}:{line}")
    # OR semantics: each term matches symbol tokens independently
    for t in terms:
        try:
            rows = db.execute(
                "SELECT s.name, s.file, s.line FROM fts f "
                "JOIN symbols s ON s.name=f.name AND s.file=f.file "
                "WHERE f.content MATCH ? LIMIT ?", (t + "*", limit)).fetchall()
        except Exception:
            rows = []
        for name, f, line in rows:
            _add(hits, f, t, f"symbol {name}:{line}")
    for t in terms:
        if len(t) < 3:
            continue
        rows = db.execute(
            "SELECT path FROM files WHERE path LIKE ? LIMIT ?",
            ("%" + t + "%", limit)).fetchall()
        for (p,) in rows:
            _add(hits, p, t, f"path contains '{t}'")
    return hits


def memory_hits(root, terms, limit):
    """Return {file: {"terms", "rationale"}} from memory note cue matches."""
    hits = {}
    mdir = os.path.join(root, ".devin", "memory")
    if not os.path.isdir(mdir):
        return hits
    joined = " ".join(terms)
    for p in glob.glob(os.path.join(mdir, "**", "*.md"), recursive=True):
        if p.endswith("MOC.md"):
            continue
        try:
            with open(p, encoding="utf-8") as fh:
                text = fh.read().lower()
        except OSError:
            continue
        matched = [t for t in terms if t in text]
        if not matched:
            continue
        rel = os.path.relpath(p, root).replace("\\", "/")
        for t in matched:
            _add(hits, rel, t, "memory note mentions terms")
        # cues of kind path: promote referenced paths
        for m in re.finditer(r'-\s*path:\s*"?([^"\n]+)"?', text):
            tgt = m.group(1).strip()
            if (tgt and any(t in tgt for t in terms)) or joined in tgt:
                for t in matched:
                    _add(hits, tgt, t, f"memory cue path from {rel}")
    return hits


def main():
    ap = argparse.ArgumentParser(description="graph-before-grep retrieval")
    ap.add_argument("query", help="natural-language-ish query")
    ap.add_argument("--root", default=None,
                    help="repo root (default: parent of scripts/)")
    ap.add_argument("--limit", type=int, default=10)
    args = ap.parse_args()

    root = os.path.abspath(args.root) if args.root else os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isdir(root):
        return fail(f"root not found: {root}")

    terms = query_terms(args.query)
    degraded = []
    db = load_graph(root, degraded)
    cg = load_code_graph(degraded) if db is not None else None
    freshness = index_freshness(db, root, cg)
    if freshness["state"] == "stale":
        degraded.append(
            "code-graph index stale: "
            f"{freshness['changed_count']} changed, "
            f"{freshness['new_count']} new, "
            f"{freshness['removed_count']} removed; run "
            + freshness["refresh_command"])

    file_hits = {}
    if db is not None:
        file_hits = graph_hits(db, terms, args.limit)
    for f, h in memory_hits(root, terms, args.limit).items():
        e = file_hits.setdefault(f, {"terms": set(), "rationale": set()})
        e["terms"] |= h["terms"]
        e["rationale"] |= h["rationale"]

    results = []
    for f, h in file_hits.items():
        rationale = sorted(h["rationale"])
        nsym = sum(1 for r in rationale if r.startswith("symbol"))
        # term coverage dominates; symbol hits break ties
        score = 10 * len(h["terms"]) + min(nsym, 5)
        results.append({"file": f, "score": score,
                        "matched_terms": sorted(h["terms"]),
                        "rationale": rationale[:8]})
    results.sort(key=lambda r: r["score"], reverse=True)
    results = results[: args.limit]

    out = {"ok": True, "query": args.query, "terms": terms,
           "results": results, "freshness": freshness}
    if degraded:
        out["degraded"] = degraded
    print(_dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
