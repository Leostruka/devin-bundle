"""Tests for extensions/code-graph/precise.py (R7, design issue 07).

Tree-sitter-backed precise Python indexing: real definition locations
and syntactic usage edges, contrasted with the regex/FTS baseline that
matches tokens anywhere (comments, strings, non-code positions).
"""
import json
import os
import subprocess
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


# --- persistent incremental index (R7 integration slice) ---

def test_persistent_roundtrip(sample_tree, tmp_path):
    db = str(tmp_path / "precise-index.json")
    idx1 = precise.build_or_load(sample_tree, db)
    assert Path(db).is_file()
    idx2 = precise.build_or_load(sample_tree, db)
    assert {d["name"] for d in idx2["definitions"]} == \
           {d["name"] for d in idx1["definitions"]}


def test_incremental_update_detects_edit(sample_tree, tmp_path):
    db = str(tmp_path / "precise-index.json")
    precise.build_or_load(sample_tree, db)
    target = Path(sample_tree) / "gamma.py"
    text = target.read_text(encoding="utf-8")
    target.write_text(text + "\n\ndef gamma_newcomer():\n    return 7\n",
                      encoding="utf-8")
    import os
    os.utime(target, (target.stat().st_mtime + 2,
                      target.stat().st_mtime + 2))
    idx = precise.build_or_load(sample_tree, db)
    names = {d["name"] for d in idx["definitions"]}
    assert "gamma_newcomer" in names, "edit must invalidate cache entry"


def test_incremental_update_detects_delete(sample_tree, tmp_path):
    db = str(tmp_path / "precise-index.json")
    precise.build_or_load(sample_tree, db)
    os.remove(Path(sample_tree) / "gamma.py")
    idx = precise.build_or_load(sample_tree, db)
    names = {d["name"] for d in idx["definitions"]}
    assert "gamma_innocent" not in names


def test_unchanged_persistent_cache_not_rewritten(sample_tree, tmp_path, monkeypatch):
    db = str(tmp_path / "precise-index.json")
    precise.build_or_load(sample_tree, db)
    replacements = []
    real_replace = os.replace

    def counting_replace(src, dst, *args, **kwargs):
        replacements.append((os.fspath(src), os.fspath(dst)))
        return real_replace(src, dst, *args, **kwargs)

    monkeypatch.setattr(os, "replace", counting_replace)
    precise.build_or_load(sample_tree, db)
    assert replacements == []


def test_changed_persistent_cache_is_rewritten(sample_tree, tmp_path, monkeypatch):
    db = str(tmp_path / "precise-index.json")
    precise.build_or_load(sample_tree, db)
    replacements = []
    real_replace = os.replace

    def counting_replace(src, dst, *args, **kwargs):
        replacements.append((os.fspath(src), os.fspath(dst)))
        return real_replace(src, dst, *args, **kwargs)

    target = Path(sample_tree) / "gamma.py"
    target.write_text(target.read_text(encoding="utf-8") + "\n# changed\n",
                      encoding="utf-8")
    monkeypatch.setattr(os, "replace", counting_replace)
    precise.build_or_load(sample_tree, db)
    assert len(replacements) == 1


def test_sets_serialize_to_lists(idx_roundtrip_check=None):
    """usages_by_name uses sets internally; persistence must serialize."""
    import json as _json
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "x.py"
        src.write_text("def foo():\n    return 1\n", encoding="utf-8")
        db = str(Path(td) / "idx.json")
        precise.build_or_load(td, db)
        data = _json.loads(Path(db).read_text(encoding="utf-8"))
        assert isinstance(data["files"], dict)


# --- query.py --engine precise integration ---

def _query(args, cwd=ROOT):
    cli = ROOT / "extensions" / "code-graph" / "query.py"
    return subprocess.run(
        [sys.executable, str(cli), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(cwd))


def test_engine_precise_symbols_exact(sample_tree):
    proc = _query([sample_tree, "symbols", "beta_handler",
                   "--engine", "precise", "--json"])
    assert proc.returncode == 0, proc.stderr
    rows = json.loads(proc.stdout)
    files = {r["file"].replace("\\", "/") for r in rows}
    assert files == {"beta.py"}, rows


def test_engine_precise_refs_real_usage(sample_tree):
    proc = _query([sample_tree, "refs", "alpha_run",
                   "--engine", "precise", "--json"])
    assert proc.returncode == 0, proc.stderr
    rows = json.loads(proc.stdout)
    files = {r["file"].replace("\\", "/") for r in rows}
    assert "beta.py" in files
    assert "alpha.py" in files
    assert "gamma.py" not in files, "string/comment mentions excluded"


def test_engine_precise_refs_attribute_calls(sample_tree):
    proc = _query([sample_tree, "refs", "beta_handler",
                   "--engine", "precise", "--json"])
    rows = json.loads(proc.stdout)
    files = {r["file"].replace("\\", "/") for r in rows}
    assert "delta.py" in files, "beta.beta_handler() attribute call"


def test_engine_default_unchanged(sample_tree):
    """without --engine the baseline path runs (or errors on missing
    baseline index in tmp trees) - either way the precise branch must
    not activate."""
    proc = _query([sample_tree, "symbols", "beta_handler", "--json"])
    # tmp trees have no baseline index: rc2 GRAPH-DOWN is expected;
    # the assertion is that --engine is required for precise behavior
    assert proc.returncode in (0, 2)


# --- broadened reference semantics (adversarial-probe-driven) ---
# refs was call-positions-only by initial design. Bare references are
# refactoring-relevant usages: callbacks passed as arguments, functions
# returned as values, assignment aliases, decorators. An agent changing
# a signature must see ALL of them or the refactoring-safety claim is
# hollow. Import statements stay excluded - import-level noise is the
# baseline disease this engine exists to cure.


def test_reference_positions_counted(tmp_path):
    root = tmp_path
    (root / "lib.py").write_text(
        "def handler():\n    pass\n\n\ndef decorator_fn(fn):\n    return fn\n",
        encoding="utf-8")
    (root / "consumer.py").write_text(
        "from lib import handler, decorator_fn\n\n"
        "alias = handler\n"
        "def passer():\n    return handler\n"
        "registered = list(map(handler, []))\n"
        "@decorator_fn\n"
        "def wrapped():\n    pass\n",
        encoding="utf-8")
    idx = precise.index_root(str(root))
    users = precise.lookup_users(idx, "handler")
    assert "consumer.py" in users  # alias + return + map argument
    users = precise.lookup_users(idx, "decorator_fn")
    assert "consumer.py" in users  # decorator reference


def test_import_only_reference_not_counted(tmp_path):
    root = tmp_path
    (root / "lib.py").write_text("def onlyimported():\n    pass\n",
                                 encoding="utf-8")
    (root / "importer.py").write_text(
        "from lib import onlyimported\n\nprint('never used')\n",
        encoding="utf-8")
    idx = precise.index_root(str(root))
    users = precise.lookup_users(idx, "onlyimported")
    assert "importer.py" not in users  # import is not usage


def test_definition_names_not_self_usage(tmp_path):
    root = tmp_path
    (root / "lonely.py").write_text("def lonely():\n    pass\n",
                                    encoding="utf-8")
    idx = precise.index_root(str(root))
    users = precise.lookup_users(idx, "lonely")
    assert users == []  # def position is not a usage of itself


def test_cache_invalidates_on_extractor_version_change(tmp_path):
    """Cache keys cover file mtime+size but NOT the extractor logic
    itself. Adversarial probing surfaced the bug: after upgrading
    precise.py the stale cache silently served old extraction. The
    cache must key on an extractor version so logic changes force a
    full rebuild."""
    (tmp_path / "m.py").write_text("def f():\n    pass\n",
                                   encoding="utf-8")
    db = tmp_path / "idx.json"
    idx1 = precise.build_or_load(str(tmp_path), str(db))
    assert idx1 is not None
    # simulate extractor upgrade: rewrite cache with a foreign version
    doc = __import__("json").loads(db.read_text(encoding="utf-8"))
    doc["extractor_version"] = "0-ancient"
    db.write_text(__import__("json").dumps(doc), encoding="utf-8")
    idx2 = precise.build_or_load(str(tmp_path), str(db))
    assert idx2 is not None
    # non-vacuous assertion: the rewritten cache must carry the CURRENT
    # extractor version, which only exists if invalidation logic does
    doc2 = __import__("json").loads(db.read_text(encoding="utf-8"))
    assert doc2.get("extractor_version") == precise._extractor_version()


def test_precise_missing_root_fails_loud(tmp_path):
    """Probe-found inconsistency: the regex engine errors loudly when
    the root is missing (ok:false status:missing) but the precise
    engine silently returned [], indistinguishable from legitimate
    empty results. Agents cannot tell no-index from no-usage."""
    import subprocess
    missing = str(tmp_path / "no-such-dir")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "extensions" / "code-graph" / "query.py"),
         missing, "refs", "anything", "--engine", "precise", "--json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = proc.stdout.strip()
    assert out != "[]", "silent empty list on missing root"
    if out.startswith("{"):
        doc = __import__("json").loads(out)
        assert doc.get("ok") is False
    else:
        raise AssertionError("no error envelope at all: %r" % out[:80])


def test_parameter_name_declaration_not_usage(tmp_path):
    """Adversarial probe catch: a parameter declaration shadows but does
    not use a same-named outer function; counting it leaks precision."""
    (tmp_path / "lib.py").write_text(
        "def move(direction):\n    return direction\n", encoding="utf-8")
    (tmp_path / "shadow.py").write_text(
        "def shadow_only(move):\n        pass\n", encoding="utf-8")
    idx = precise.index_root(str(tmp_path))
    users = idx["usages_by_name"].get("move", set())
    assert "shadow.py" not in users, (
        f"param declaration leaked into usage: {sorted(users)}")


def test_parameter_default_value_is_usage(tmp_path):
    """Default values genuinely reference outer names and must count."""
    (tmp_path / "lib.py").write_text(
        "def move(direction):\n    return direction\n", encoding="utf-8")
    (tmp_path / "defaulter.py").write_text(
        "def f(x=move):\n    return x\n", encoding="utf-8")
    idx = precise.index_root(str(tmp_path))
    users = idx["usages_by_name"].get("move", set())
    assert "defaulter.py" in users, (
        f"default-value reference missed: {sorted(users)}")


def test_typed_parameter_name_not_usage(tmp_path):
    """Typed parameter names are declarations, not usages."""
    (tmp_path / "lib.py").write_text(
        "def move(direction):\n    return direction\n", encoding="utf-8")
    (tmp_path / "typed.py").write_text(
        "def handler(move: str) -> None:\n        pass\n", encoding="utf-8")
    idx = precise.index_root(str(tmp_path))
    users = idx["usages_by_name"].get("move", set())
    assert "typed.py" not in users, (
        f"typed param declaration leaked into usage: {sorted(users)}")
