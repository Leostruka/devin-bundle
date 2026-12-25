import os, re, json, hashlib, sys, py_compile, subprocess, glob
import ast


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


def canon_file_equal(pa, pb):
    """True when both files are byte-equal or text-equal modulo CRLF/LF."""
    ca, cb = _canon_bytes(pa), _canon_bytes(pb)
    return ca is not None and ca == cb


def text_hash_matches(path, expected):
    with open(path, 'rb') as source:
        raw = source.read()
    lf = raw.replace(b'\r\n', b'\n')
    variants = (raw, lf, lf.replace(b'\n', b'\r\n'))
    return expected.upper() in {hashlib.sha256(data).hexdigest().upper() for data in variants}


class Ctx:
    """Shared audit state: result lists + cross-check carriers."""
    def __init__(self):
        self.errors = []
        self.warnings = []
        self._py_files = None
        self._py_sources = {}
        self._py_asts = {}
        self._py_nodes = {}


def _py_walk(root):
    """Return ast.walk's exact breadth-first order with less traversal overhead.

    The output list doubles as the queue: children append in field order while
    the read index advances, matching collections.deque append/popleft order
    without per-level generator and deque machinery.
    """
    nodes = [root]
    index = 0
    ast_type = ast.AST
    while index < len(nodes):
        node = nodes[index]
        index += 1
        yield node
        for field in node._fields:
            value = getattr(node, field, None)
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, ast_type):
                        nodes.append(item)
            elif isinstance(value, ast_type):
                nodes.append(value)


def _iter_py_files():
    for _root in ('extensions', 'scripts', 'skills'):
        for _dirpath, _dirnames, _filenames in os.walk(_root):
            _dirnames[:] = [d for d in _dirnames
                            if d not in ('.venv', '__pycache__', 'tests')]
            for _fn in _filenames:
                if _fn.endswith('.py'):
                    yield os.path.join(_dirpath, _fn)


def _scan_py_files(ctx=None):
    """Python files under managed source roots, cached on the audit ctx."""
    if ctx is None:
        return tuple(_iter_py_files())
    if ctx._py_files is None:
        ctx._py_files = tuple(_iter_py_files())
    return ctx._py_files


def _py_file_key(path):
    st = os.stat(path)
    return (os.path.abspath(path), st.st_mtime_ns, st.st_size)


def _py_source(ctx, path):
    """Read a Python source file once per audit run (stat-invalidated)."""
    key = _py_file_key(path)
    if key not in ctx._py_sources:
        ctx._py_sources[key] = open(path, encoding='utf-8').read()
    return ctx._py_sources[key]


def _py_ast(ctx, path, feature_version=None):
    """Parse a Python file once per ctx/feature_version (stat-invalidated).

    A parse that succeeds under the supported 3.11 floor is reused for the
    normal grammar too: the floor grammar only rejects newer syntax, it does
    not produce different nodes for syntax valid in both grammars.
    """
    file_key = _py_file_key(path)
    key = (file_key, feature_version)
    if key not in ctx._py_asts:
        src = _py_source(ctx, path)
        if feature_version is None:
            try:
                tree = ast.parse(src, feature_version=(3, 11))
            except SyntaxError:
                tree = ast.parse(src)
            else:
                ctx._py_asts[(file_key, (3, 11))] = tree
        elif feature_version == (3, 11):
            tree = ast.parse(src, feature_version=feature_version)
            ctx._py_asts[(file_key, None)] = tree
        else:
            tree = ast.parse(src, feature_version=feature_version)
        ctx._py_asts[key] = tree
    return ctx._py_asts[key]


def _py_nodes(ctx, path, feature_version=None):
    """Materialize ast.walk once per ctx/feature_version."""
    key = (_py_file_key(path), feature_version)
    if key not in ctx._py_nodes:
        ctx._py_nodes[key] = tuple(_py_walk(
            _py_ast(ctx, path, feature_version=feature_version)))
    return ctx._py_nodes[key]
