"""Regression tests for audit scan caching and managed-tree cache pruning."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from audit_checks._ctx import (  # noqa: E402
    Ctx, _scan_py_files, _py_source, _py_ast, _py_nodes, _py_walk)
from audit_checks import m_repo  # noqa: E402


def test_extension_cache_pruned_but_skill_cache_kept():
    dirs = ["_cache", "src"]
    m_repo._prune_managed_tree_dirs("extensions", dirs)
    assert dirs == ["src"]

    dirs = ["_cache", "src"]
    m_repo._prune_managed_tree_dirs("skills", dirs)
    assert dirs == ["_cache", "src"]


def test_scan_py_files_cached_per_audit_ctx(tmp_path, monkeypatch):
    probe = tmp_path / "extensions" / "probe"
    probe.mkdir(parents=True)
    first = probe / "a.py"
    first.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    ctx = Ctx()
    initial = _scan_py_files(ctx)
    assert os.path.join("extensions", "probe", "a.py") in initial

    second = probe / "b.py"
    second.write_text("x = 2\n", encoding="utf-8")
    assert _scan_py_files(ctx) == initial

    fresh = Ctx()
    assert os.path.join("extensions", "probe", "b.py") in _scan_py_files(fresh)


def test_py_source_and_ast_cached_per_audit_ctx(tmp_path):
    path = tmp_path / "probe.py"
    path.write_text("x = 1\n", encoding="utf-8")
    ctx = Ctx()

    assert _py_source(ctx, str(path)) is _py_source(ctx, str(path))
    assert _py_ast(ctx, str(path)) is _py_ast(ctx, str(path))
    # A successful stricter-floor parse is the same AST the normal grammar
    # would produce; sharing it avoids a second parse of every managed file.
    assert _py_ast(ctx, str(path), feature_version=(3, 11)) is \
        _py_ast(ctx, str(path))


def test_py_nodes_cached_per_audit_ctx(tmp_path):
    path = tmp_path / "probe.py"
    path.write_text("import os\nx = 1\n", encoding="utf-8")
    ctx = Ctx()

    nodes = _py_nodes(ctx, str(path))
    assert nodes is _py_nodes(ctx, str(path))
    assert type(nodes[0]).__name__ == "Module"
    assert any(type(n).__name__ == "Import" for n in nodes)
    assert _py_nodes(ctx, str(path), feature_version=(3, 11)) is not nodes


def test_py_walk_matches_stdlib_breadth_first_order():
    import ast
    import audit_checks._ctx as ctx_mod
    path = ROOT + "/extensions/api-bridge/bridge.py"
    tree = ast.parse(_py_source(Ctx(), path))
    expected = tuple(ast.walk(tree))

    def fail_walk(_root):
        raise AssertionError("stdlib ast.walk used")

    real_walk = ctx_mod.ast.walk
    ctx_mod.ast.walk = fail_walk
    try:
        direct = tuple(_py_walk(tree))
        cached = _py_nodes(Ctx(), path)
    finally:
        ctx_mod.ast.walk = real_walk
    assert direct == expected
    shape = [(type(n).__name__, getattr(n, "lineno", None)) for n in cached]
    expected_shape = [(type(n).__name__, getattr(n, "lineno", None))
                      for n in expected]
    assert shape == expected_shape


@pytest.mark.skipif(sys.version_info < (3, 12),
                    reason="PEP 695 syntax parses in no grammar on runtimes below 3.12; "
                           "the normal-grammar fallback is only exercisable when the "
                           "interpreter itself supports the newer construct")
def test_py_ast_newer_syntax_falls_back_for_normal_grammar(tmp_path):
    path = tmp_path / "newer.py"
    path.write_text("type X = int\n", encoding="utf-8")
    ctx = Ctx()

    assert type(_py_ast(ctx, str(path))).__name__ == "Module"
    with pytest.raises(SyntaxError):
        _py_ast(ctx, str(path), feature_version=(3, 11))
