#!/usr/bin/env python3
"""precise.py - tree-sitter-backed precise Python indexing (R7).

Contrasts with the regex/FTS baseline in code_graph.py: tokens are only
recorded from real syntactic positions, never from comments, docstrings,
or string literals. Definitions carry qualified names (class nesting);
usage edges come from actual call/attribute positions, so `refs` means
"files that use the symbol in code" instead of "files whose import text
mentions it" - the precision gap the benchmark measures.

Stdlib + tree_sitter only. Python scope for the first increment; the
bundle tree is predominantly Python.
"""
import json
import os
import sys
from pathlib import Path

import tree_sitter_python
from tree_sitter import Language, Parser

from code_graph import SKIP_DIRS

_BUNDLE_VERSION = None


def _bundle_version():
    """Bundle version from the nearest manifest.json ancestor, cached."""
    global _BUNDLE_VERSION
    if _BUNDLE_VERSION is None:
        _BUNDLE_VERSION = ""
        for parent in Path(__file__).absolute().parents:
            mf = parent / "manifest.json"
            if mf.is_file():
                try:
                    data = json.loads(mf.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    break
                if isinstance(data, dict) and data.get("name"):
                    _BUNDLE_VERSION = str(data.get("version") or "")
                break
    return _BUNDLE_VERSION


def _stamp(payload):
    if not isinstance(payload, dict):
        return payload
    payload["api_version"] = 2
    if not isinstance(payload.get("meta"), dict):
        payload["meta"] = {}
    payload["meta"].setdefault(
        "answered_by", {"bundle": _bundle_version(),
                        "wrapper": "code-graph"})
    return payload


def _dumps(payload, **kw):
    return json.dumps(_stamp(payload), **kw)

_PARSER = None


def _parser():
    global _PARSER
    if _PARSER is None:
        p = Parser()
        p.language = Language(tree_sitter_python.language())
        _PARSER = p
    return _PARSER


def _iter_py(root):
    for dirpath, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for n in names:
            if n.endswith(".py"):
                yield os.path.join(dirpath, n)


def _text(node, src):
    return src[node.start_byte:node.end_byte].decode("utf-8", "replace")


def _name_of(defn_node, src):
    for child in defn_node.children:
        if child.type == "identifier":
            return _text(child, src)
    return None


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _extract_file(path):
    """Parse one file; return (definitions, usages, error).

    definitions: [{name, qualified, kind, line}]
    usages: set of simple names used in call positions.
    Syntax-error files degrade to partial extraction, never abort.
    """
    try:
        with open(path, "rb") as fh:
            src = fh.read()
    except OSError:
        return [], set(), "io"
    tree = _parser().parse(src)
    root = tree.root_node
    definitions = []
    usages = set()
    error = "syntax" if root.has_error else None

    # definitions with qualified names: walk tracking class nesting
    def walk_defs(node, class_stack):
        for child in node.children:
            if child.type == "class_definition":
                name = _name_of(child, src)
                if name:
                    qualified = ".".join(class_stack + [name])
                    definitions.append({
                        "name": name, "qualified": qualified,
                        "kind": "class",
                        "line": child.start_point[0] + 1})
                    walk_defs(child, class_stack + [name])
                    continue
            elif child.type == "function_definition":
                name = _name_of(child, src)
                if name:
                    qualified = ".".join(class_stack + [name])
                    definitions.append({
                        "name": name, "qualified": qualified,
                        "kind": "method" if class_stack else "function",
                        "line": child.start_point[0] + 1})
            walk_defs(child, class_stack)

    walk_defs(root, [])

    # usages: call positions only (identifier or attribute calls)
    for node in _walk(root):
        if node.type != "call" or not node.children:
            continue
        func = node.children[0]
        if func.type == "identifier":
            usages.add(_text(func, src))
        elif func.type == "attribute":
            attr = func.children[-1]
            if attr.type == "identifier":
                usages.add(_text(attr, src))

    return definitions, usages, error


def index_root(root):
    """Index a directory tree of Python files.

    Returns {definitions: [...], usages_by_name: {name: set(files)},
             files: [paths], errors: {file: kind}}.
    """
    definitions = []
    usages_by_name = {}
    files = []
    errors = {}
    for path in _iter_py(root):
        rel = os.path.relpath(path, root)
        files.append(rel)
        defs, usages, err = _extract_file(path)
        if err:
            errors[rel] = err
        for d in defs:
            d = dict(d)
            d["file"] = rel
            definitions.append(d)
        for name in usages:
            usages_by_name.setdefault(name, set()).add(rel)
    return {"definitions": definitions, "usages_by_name": usages_by_name,
            "files": files, "errors": errors}


def build_or_load(root, db_path):
    """Persistent incremental index: JSON cache keyed by relpath with
    mtime+size invalidation, mirroring the baseline's incremental
    discipline. Only edited/added files are re-parsed; deleted files
    drop out. Sets serialize as sorted lists."""
    cache = {}
    if os.path.isfile(db_path):
        try:
            with open(db_path, encoding="utf-8") as fh:
                cache = json.load(fh)
        except (OSError, ValueError):
            cache = {}
    old_files = cache.get("files") or {}
    new_files = {}
    for path in _iter_py(root):
        rel = os.path.relpath(path, root)
        try:
            st = os.stat(path)
        except OSError:
            continue
        prev = old_files.get(rel)
        if (prev and prev.get("mtime") == st.st_mtime
                and prev.get("size") == st.st_size):
            new_files[rel] = prev
            continue
        defs, usages, err = _extract_file(path)
        new_files[rel] = {
            "mtime": st.st_mtime, "size": st.st_size,
            "definitions": defs, "usages": sorted(usages),
            "error": err}
    payload = {"files": new_files}
    tmp = db_path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        os.replace(tmp, db_path)
    except OSError:
        pass

    definitions = []
    usages_by_name = {}
    errors = {}
    for rel, entry in new_files.items():
        for d in entry.get("definitions") or []:
            d = dict(d)
            d["file"] = rel
            definitions.append(d)
        for name in entry.get("usages") or []:
            usages_by_name.setdefault(name, set()).add(rel)
        if entry.get("error"):
            errors[rel] = entry["error"]
    return {"definitions": definitions, "usages_by_name": usages_by_name,
            "files": sorted(new_files), "errors": errors}


def lookup_defs(idx, name):
    """Exact simple-name or qualified-name definition lookup."""
    return [d for d in idx["definitions"]
            if d["name"] == name or d["qualified"] == name]


def lookup_users(idx, name):
    """Files using the name in a syntactic call position."""
    return sorted(idx["usages_by_name"].get(name, set()))


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(
        description="tree-sitter precise index probe")
    parser.add_argument("root")
    parser.add_argument("--defs", help="definition lookup for name")
    parser.add_argument("--users", help="usage lookup for name")
    args = parser.parse_args(argv)
    idx = index_root(args.root)
    if args.defs:
        print(_dumps({"ok": True, "result": lookup_defs(idx, args.defs)}, indent=1))
    elif args.users:
        print(_dumps({"ok": True, "result": lookup_users(idx, args.users)}, indent=1))
    else:
        print(_dumps({"ok": True, "result": {
            "files": len(idx["files"]),
            "definitions": len(idx["definitions"]),
            "usage_names": len(idx["usages_by_name"]),
            "errors": idx["errors"]}}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
