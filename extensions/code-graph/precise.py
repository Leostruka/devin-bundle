#!/usr/bin/env python3
"""precise.py - tree-sitter-backed precise Python indexing (R7).

Contrasts with the regex/FTS baseline in code_graph.py: tokens are only
recorded from real syntactic positions, never from comments, docstrings,
or string literals. Definitions carry qualified names (class nesting);
usage edges come from syntactic reference positions: calls, attribute
access, callback arguments, return values, assignment aliases, and
decorator references. Import statements are excluded (import-level
noise is the baseline disease), as are definition names and keyword-
argument left sides. `refs` means "files that use the symbol in code"
instead of "files whose import text mentions it" - the precision gap
the benchmark measures. Known noise boundary: parameter names are
indistinguishable from references without scope resolution, a
documented non-goal (name-based retrieval, not semantic).

Stdlib + tree_sitter only. Python scope for the first increment; the
bundle tree is predominantly Python.
"""
import hashlib
import inspect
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

    # usages: call positions PLUS bare references (adversarial-probe
    # driven broadening). Refactoring safety requires seeing callbacks
    # passed as arguments, functions returned as values, assignment
    # aliases, and decorator references - calls-only blinded all four.
    # Exclusions keep the noise contract: import statements (module-
    # level noise is the baseline disease), definition names themselves,
    # and keyword-argument left-side names.
    def excluded(node):
        # climb ancestors: inside import statement, or is a def name,
        # or is keyword-argument left side
        cur = node
        while cur is not None:
            if cur.type in ("import_statement", "import_from_statement"):
                return True
            if cur.type in ("function_definition", "class_definition"):
                # only the NAME child is excluded, body references count
                name_child = cur.child_by_field_name("name")
                if name_child is not None and name_child == node:
                    return True
                return False
            cur = cur.parent
        return False

    def is_param_name(node):
        # parameter-name declarations shadow outer names; counting them
        # as usages leaks precision (adversarial probe: def f(move) marked
        # the file as a user of move). Default values and type annotations
        # still count - they genuinely reference outer names.
        parent = node.parent
        if parent is None:
            return False
        if parent.type in ("parameters", "lambda_parameters",
                           "list_splat_pattern", "dictionary_splat_pattern"):
            return True
        if parent.type == "typed_parameter":
            return bool(parent.children) and parent.children[0] == node
        if parent.type in ("default_parameter", "typed_default_parameter"):
            name_child = parent.child_by_field_name("name")
            return name_child is not None and name_child == node
        return False

    for node in _walk(root):
        if node.type == "keyword_argument":
            # left-side name is not a usage; right side still counts
            continue
        if node.type == "identifier":
            parent = node.parent
            if parent is not None and parent.type == "keyword_argument":
                if parent.children and parent.children[0] == node:
                    continue  # keyword left side
            if is_param_name(node):
                continue
            if excluded(node):
                continue
            usages.add(_text(node, src))
        elif node.type == "attribute":
            attr = node.children[-1]
            if attr.type == "identifier" and not excluded(attr):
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


def _extractor_version():
    """Cache-invalidation key for the extraction logic itself.

    mtime+size keying covers edited files but NOT extractor upgrades:
    adversarial probing showed a stale cache silently serving old
    extraction after precise.py changed. Hashing the extraction source
    makes invalidation automatic - no manual version-bump discipline
    to forget."""
    src = inspect.getsource(_extract_file) + inspect.getsource(_name_of)
    return hashlib.sha256(src.encode("utf-8")).hexdigest()[:12]


def build_or_load(root, db_path):
    """Persistent incremental index: JSON cache keyed by relpath with
    mtime+size invalidation, mirroring the baseline's incremental
    discipline. Only edited/added files are re-parsed; deleted files
    drop out. Sets serialize as sorted lists."""
    cache = {}
    cache_exists = os.path.isfile(db_path)
    if cache_exists:
        try:
            with open(db_path, encoding="utf-8") as fh:
                cache = json.load(fh)
        except (OSError, ValueError):
            cache = {}
    version = _extractor_version()
    extractor_changed = cache.get("extractor_version") != version
    if extractor_changed:
        old_files = {}
    else:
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
    if not cache_exists or extractor_changed or new_files != old_files:
        payload = {"extractor_version": version, "files": new_files}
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
