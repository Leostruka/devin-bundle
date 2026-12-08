"""Tests for extensions/code-graph/precise.py (R7, design issue 07).

Tree-sitter-backed precise Python indexing: real definition locations
and syntactic usage edges, contrasted with the regex/FTS baseline that
matches tokens anywhere (comments, strings, non-code positions).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions" / "code-graph"))

precise = pytest.importorskip("precise", reason="precise.py not implemented")


@pytest.fixture
def sample_tree(tmp_path):
    """small multi-file python tree with known definitions/usages."""
    (tmp_path / "alpha.py").write_text(
        '"""module docstring mentioning beta_handler in prose"""\n'
        "def alpha_run():\n"
        "    return 1\n"
        "\n"
        "class AlphaHelper:\n"
        "    def helper_method(self):\n"
        "        return alpha_run()\n",
        encoding="utf-8")
    (tmp_path / "beta.py").write_text(
        "from alpha import alpha_run\n"
        "\n"
        "def beta_handler():\n"
        "    # alpha_run is called below\n"
        "    x = alpha_run()\n"
        "    return x\n",
        encoding="utf-8")
    (tmp_path / "gamma.py").write_text(
        'NOTE = "beta_handler appears in this string literal"\n'
        "# beta_handler also appears in this comment\n"
        "\n"
        "def gamma_innocent():\n"
        "    return 42\n",
        encoding="utf-8")
    (tmp_path / "delta.py").write_text(
        "import beta\n"
        "\n"
        "def delta_use():\n"
        "    return beta.beta_handler()\n",
        encoding="utf-8")
    return str(tmp_path)


def test_definitions_extracted(sample_tree):
    idx = precise.index_root(sample_tree)
    names = {d["name"] for d in idx["definitions"]}
    assert "alpha_run" in names
    assert "beta_handler" in names
    assert "AlphaHelper" in names
    assert "gamma_innocent" in names


def test_definition_files_precise(sample_tree):
    idx = precise.index_root(sample_tree)
    defs = precise.lookup_defs(idx, "beta_handler")
    files = {Path(d["file"]).name for d in defs}
    assert files == {"beta.py"}, "only the real definition, not mentions"


def test_definition_excludes_comments_and_strings(sample_tree):
    """the regex baseline cannot tell a mention in a string/comment from
    code; the precise index never records them as definitions."""
    idx = precise.index_root(sample_tree)
    defs = precise.lookup_defs(idx, "beta_handler")
    files = {Path(d["file"]).name for d in defs}
    assert "gamma.py" not in files, \
        "string/comment mentions are not definitions"


def test_usage_edges_real_calls(sample_tree):
    idx = precise.index_root(sample_tree)
    users = precise.lookup_users(idx, "alpha_run")
    files = {Path(u).name for u in users}
    assert "beta.py" in files, "real caller"
    assert "alpha.py" in files, "internal call in helper_method"


def test_usage_excludes_string_mentions(sample_tree):
    idx = precise.index_root(sample_tree)
    users = precise.lookup_users(idx, "beta_handler")
    files = {Path(u).name for u in users}
    assert "gamma.py" not in files, \
        "string/comment mentions are not usages"


def test_attribute_call_detected(sample_tree):
    idx = precise.index_root(sample_tree)
    users = precise.lookup_users(idx, "beta_handler")
    files = {Path(u).name for u in users}
    assert "delta.py" in files, "beta.beta_handler() attribute call"


def test_qualified_names(sample_tree):
    idx = precise.index_root(sample_tree)
    methods = [d for d in idx["definitions"] if d["name"] == "helper_method"]
    assert methods and methods[0]["qualified"] == "AlphaHelper.helper_method"


def test_syntax_error_file_skipped(tmp_path):
    (tmp_path / "broken.py").write_text("def nope(:\n", encoding="utf-8")
    (tmp_path / "fine.py").write_text("def fine():\n    return 1\n",
                                      encoding="utf-8")
    idx = precise.index_root(str(tmp_path))
    names = {d["name"] for d in idx["definitions"]}
    assert "fine" in names, "broken files must not abort the index"


def test_index_build_time_bundle_scale():
    """smoke: indexing a real subtree completes in bounded time."""
    import time
    root = str(ROOT / "extensions" / "media-tools")
    t0 = time.time()
    idx = precise.index_root(root)
    dt = time.time() - t0
    assert dt < 10.0, "index build %.1fs too slow for subtree" % dt
    assert idx["definitions"], "media-tools must yield definitions"
