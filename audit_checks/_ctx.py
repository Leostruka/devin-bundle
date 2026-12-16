import os, re, json, hashlib, sys, py_compile, subprocess, glob
import ast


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
    """Parse a Python file once per ctx/feature_version (stat-invalidated)."""
    key = (_py_file_key(path), feature_version)
    if key not in ctx._py_asts:
        src = _py_source(ctx, path)
        if feature_version is None:
            ctx._py_asts[key] = ast.parse(src)
        else:
            ctx._py_asts[key] = ast.parse(
                src, feature_version=feature_version)
    return ctx._py_asts[key]


def _py_nodes(ctx, path, feature_version=None):
    """Materialize ast.walk once per ctx/feature_version."""
    key = (_py_file_key(path), feature_version)
    if key not in ctx._py_nodes:
        ctx._py_nodes[key] = tuple(
            ast.walk(_py_ast(ctx, path, feature_version=feature_version)))
    return ctx._py_nodes[key]
