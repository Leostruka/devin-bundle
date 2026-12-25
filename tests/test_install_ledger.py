"""install-ledger.py - 5-state reconcile truth table + record commands."""
import importlib.util
import io
import json
import os
import sys
from unittest.mock import patch

import pytest

SCRIPTS = os.path.join(os.path.dirname(__file__), "..", "scripts")
spec = importlib.util.spec_from_file_location(
    "install_ledger", os.path.join(SCRIPTS, "install-ledger.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


@pytest.fixture()
def env(tmp_path, monkeypatch):
    """Bundle root + fake DEVIN_HOME with managed dirs."""
    root = tmp_path / "bundle"
    live = tmp_path / "live"
    for d in ("scripts", "skills", "docs"):
        (live / d).mkdir(parents=True)
    (root / ".devin" / "install-ledger").mkdir(parents=True)
    (root / "manifest.json").write_text(
        json.dumps({"version": "1.0.0", "scripts": [], "skills": []}), encoding="utf-8")
    monkeypatch.setenv("DEVIN_PROJECT_DIR", str(root))
    monkeypatch.setenv("DEVIN_HOME", str(live))
    return root, live


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_reconcile_five_states(env):
    root, live = env
    ledger = {"version": 1, "files": {}}
    h = mod._sha256

    # Current: live == bundle
    _write(root / "scripts" / "cur.py", "cur")
    _write(live / "scripts" / "cur.py", "cur")
    ledger["files"]["scripts/cur.py"] = {
        "dest": "", "source_hash": None,
        "rendered_hash": h(live / "scripts" / "cur.py"),
        "installed_at": "t", "corpus_version": "1.0.0"}

    # Outdated: live == recorded, bundle moved on
    _write(root / "scripts" / "out.py", "new")
    _write(live / "scripts" / "out.py", "old")
    ledger["files"]["scripts/out.py"] = {
        "dest": "", "source_hash": None,
        "rendered_hash": h(live / "scripts" / "out.py"),
        "installed_at": "t", "corpus_version": "1.0.0"}

    # Modified: live != recorded rendered_hash AND live != bundle (local edit)
    _write(root / "scripts" / "mod.py", "bundle-v2")
    _write(live / "scripts" / "mod.py", "same")
    ledger["files"]["scripts/mod.py"] = {
        "dest": "", "source_hash": None, "rendered_hash": "deadbeef",
        "installed_at": "t", "corpus_version": "1.0.0"}

    # Removed: recorded but missing
    ledger["files"]["scripts/gone.py"] = {
        "dest": "", "source_hash": None, "rendered_hash": "x",
        "installed_at": "t", "corpus_version": "1.0.0"}

    # Foreign: on disk, not in ledger, no bundle source
    _write(live / "scripts" / "foreign.py", "foreign")

    (root / ".devin" / "install-ledger" / "installs.json").write_text(
        json.dumps(ledger), encoding="utf-8")

    rep = mod.reconcile()
    assert rep["Current"] == ["scripts/cur.py"]
    assert rep["Outdated"] == ["scripts/out.py"]
    assert rep["Modified"] == ["scripts/mod.py"]
    assert rep["Removed"] == ["scripts/gone.py"]
    assert rep["Foreign"] == ["scripts/foreign.py"]


def test_record_all_on_stale_live_does_not_mask_drift(env):
    """record-all on an unsynced live must not burn stale bytes as Current."""
    root, live = env
    _write(root / "scripts" / "s.py", "new-version")
    _write(live / "scripts" / "s.py", "old-version")
    _cli(["record-all"], env)
    rep = mod.reconcile()
    assert rep["Outdated"] == ["scripts/s.py"]
    assert rep["Current"] == []


def test_record_all_then_current(env):
    root, live = env
    _write(root / "scripts" / "a.py", "a")
    _write(live / "scripts" / "a.py", "a")
    rc = mod.main_for(["record-all"]) if hasattr(mod, "main_for") else \
        _cli(["record-all"], env)
    assert rc == 0
    rep = mod.reconcile()
    assert rep["Current"] == ["scripts/a.py"]
    assert rep["Foreign"] == []


def _cli(argv, env):
    with patch.object(sys, "argv", ["install-ledger.py"] + argv), \
         patch.object(sys, "stdout", io.StringIO()):
        return mod.main()


def test_backup_if_differs_writes_copy(env, tmp_path):
    dst = tmp_path / "file.py"
    dst.write_text("old bytes", encoding="utf-8")
    bak = mod.backup_if_differs(str(dst), str(tmp_path / "backups"))
    assert bak and open(bak, encoding="utf-8").read() == "old bytes"


def test_backup_if_differs_missing_returns_none(tmp_path):
    assert mod.backup_if_differs(
        str(tmp_path / "nope"), str(tmp_path / "b")) is None


def test_backup_failure_aborts_write(env, tmp_path):
    """Simulated backup failure -> caller must abort; dst untouched."""
    dst = tmp_path / "f.py"
    dst.write_text("keep", encoding="utf-8")
    ro_dir = tmp_path / "ro"
    ro_dir.mkdir()
    with patch.object(mod.shutil, "copyfile",
                      side_effect=OSError("disk full")):
        try:
            mod.backup_if_differs(str(dst), str(ro_dir))
            aborted = False
        except OSError:
            aborted = True
    assert aborted and dst.read_text(encoding="utf-8") == "keep"


def test_corpus_index_written(env):
    root, live = env
    _write(root / "scripts" / "a.py", "a")
    _cli(["record-all"], env)
    idx = json.loads(
        (root / ".devin" / "install-ledger" / "corpus-index.json")
        .read_text(encoding="utf-8"))
    assert idx["files"]["scripts/a.py"] == mod._sha256(
        root / "scripts" / "a.py")


def _cli_output(argv, env):
    stream = io.StringIO()
    with patch.object(sys, "argv", ["install-ledger.py"] + argv):
        with patch.object(sys, "stdout", stream):
            rc = mod.main()
    return rc, stream.getvalue()


def test_reconcile_cli_compact_is_bounded_with_exact_counts(env):
    root, live = env
    for i in range(60):
        _write(root / "scripts" / ("cur%02d.py" % i), "cur")
        _write(live / "scripts" / ("cur%02d.py" % i), "cur")
    rc, out_text = _cli_output(["reconcile"], env)
    assert rc == 0
    out = json.loads(out_text)
    assert out["detail"] == "compact"
    assert out["counts"]["Current"] == 60
    assert len(out["Current"]) == 50
    assert out["omitted_rows"]["Current"] == 10
    assert out["truncated"] is True
    assert len(out_text.encode("utf-8")) < 7000


def test_reconcile_cli_full_restores_uncapped_rows(env):
    root, live = env
    for i in range(60):
        _write(root / "scripts" / ("cur%02d.py" % i), "cur")
        _write(live / "scripts" / ("cur%02d.py" % i), "cur")
    rc, out_text = _cli_output(["reconcile", "--detail", "full"], env)
    assert rc == 0
    out = json.loads(out_text)
    assert len(out["Current"]) == 60
    assert "omitted_rows" not in out


def test_empty_dirs_clean(env):
    rep = mod.reconcile()
    assert rep == {"Current": [], "Outdated": [], "Modified": [],
                   "Removed": [], "Foreign": []}


def test_docs_remap_to_devin_dir(env):
    """live docs/* resolves to bundle .devin/docs/* (install.ps1 §7b)."""
    root, live = env
    _write(root / ".devin" / "docs" / "guide.md", "guide")
    _write(root / ".devin" / "plans" / "p.md", "plan")
    _write(live / "docs" / "guide.md", "guide")
    _write(live / "docs" / "plans" / "p.md", "plan")
    rep = mod.reconcile()
    assert "docs/guide.md" in rep["Current"]
    assert "docs/plans/p.md" in rep["Current"]
    # drift on the bundle source shows as Outdated once recorded
    _cli(["record-all"], env)
    _write(root / ".devin" / "docs" / "guide.md", "guide v2")
    rep = mod.reconcile()
    assert "docs/guide.md" in rep["Outdated"]


def test_corpus_index_covers_remapped_docs(env):
    root, live = env
    _write(root / ".devin" / "docs" / "guide.md", "guide")
    _write(root / ".devin" / "plans" / "p.md", "plan")
    _cli(["record-all"], env)
    idx = json.loads(
        (root / ".devin" / "install-ledger" / "corpus-index.json")
        .read_text(encoding="utf-8"))
    assert idx["files"]["docs/guide.md"] == mod._sha256(
        root / ".devin" / "docs" / "guide.md")
    assert idx["files"]["docs/plans/p.md"] == mod._sha256(
        root / ".devin" / "plans" / "p.md")


def test_rendered_file_current_when_source_recorded(env):
    """Rendered managed files (config.json) can never equal their raw
    bundle source — currency must compare rec.source_hash, not live bytes."""
    root, live = env
    h = mod._sha256
    _write(root / "config.json", "src")
    _write(live / "config.json", "rendered-abs-paths")
    ledger = {"version": 1, "files": {"config.json": {
        "dest": "", "source_hash": h(root / "config.json"),
        "rendered_hash": h(live / "config.json"),
        "installed_at": "t", "corpus_version": "1.0.0"}}}
    (root / ".devin" / "install-ledger" / "installs.json").write_text(
        json.dumps(ledger), encoding="utf-8")
    rep = mod.reconcile()
    assert rep["Current"] == ["config.json"]
    # source moves -> same live bytes become Outdated
    _write(root / "config.json", "src v2")
    rep = mod.reconcile()
    assert rep["Outdated"] == ["config.json"]


def test_build_artifacts_never_drift(env):
    """Install-time artifacts (.pyd/.so/.dll/.pyc) aren't shipped sources."""
    root, live = env
    _write(live / "extensions" / "rust-core" / "fast_math.pyd", "bin")
    ledger = {"version": 1, "files": {
        "extensions/rust-core/fast_math.pyd": {
            "dest": "", "source_hash": None, "rendered_hash": "stale",
            "installed_at": "t", "corpus_version": "1.0.0"}}}
    (root / ".devin" / "install-ledger" / "installs.json").write_text(
        json.dumps(ledger), encoding="utf-8")
    rep = mod.reconcile()
    assert all("fast_math.pyd" not in v for v in rep.values())


def test_corpus_index_excludes_noise_dirs_and_artifacts(env):
    """site-packages/.venv/build artifacts never enter the corpus index."""
    root, live = env
    _write(root / "extensions" / "x" / ".venv" / "Lib" / "junk.py", "j")
    _write(root / "extensions" / "x" / "fast.pyd", "bin")
    _write(root / "extensions" / "x" / "real.py", "r")
    _cli(["record-all"], env)
    idx = json.loads(
        (root / ".devin" / "install-ledger" / "corpus-index.json")
        .read_text(encoding="utf-8"))
    keys = idx["files"]
    assert "extensions/x/real.py" in keys
    assert not any(".venv" in k or k.endswith(".pyd") for k in keys)


def test_record_all_prune_refuses_degenerate_scan(env, capsys):
    """A missing/empty live must not wipe recorded files (review finding)."""
    root, live = env
    # seed 60 records so >25% threshold trips on a wipe
    files = {f"scripts/f{i}.py": {"source_hash": "x", "rendered_hash": "x"}
             for i in range(60)}
    data = {"version": 1, "files": files}
    mod._save_ledger(data)
    # live has no files on disk -> live_set empty -> prune would drop all
    rc = mod.cmd_record_all(None)
    assert rc == 1
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["ok"] is False and "prune refused" in out["error"]
    assert len(mod._load_ledger()["files"]) == 60


def test_record_all_prunes_absent_records(env, capsys):
    root, live = env
    _write(live / "scripts" / "a.py", "a")
    _write(live / "scripts" / "b.py", "b")
    _write(live / "scripts" / "c.py", "c")
    _write(live / "docs" / "d.md", "d")
    files = {r: {"source_hash": "x"} for r in
             ("scripts/a.py", "scripts/b.py", "scripts/c.py", "docs/d.md")}
    files["scripts/gone.py"] = {"source_hash": "x"}
    mod._save_ledger({"version": 1, "files": files})
    rc = mod.cmd_record_all(None)
    assert rc == 0
    ledger = mod._load_ledger()["files"]
    assert "scripts/gone.py" not in ledger
    assert "scripts/a.py" in ledger


def test_readme_is_managed_and_recorded(env):
    """README carries generated skill/script counts; reconcile must not
    leave a permanently stale live copy after count rewrites."""
    root, live = env
    _write(root / "README.md", "skills-1-blue")
    _write(live / "README.md", "skills-1-blue")
    _cli(["record-all"], env)
    rep = mod.reconcile()
    assert "README.md" in rep["Current"]
    idx = json.loads(
        (root / ".devin" / "install-ledger" / "corpus-index.json")
        .read_text(encoding="utf-8"))
    assert idx["files"]["README.md"] == mod._sha256(root / "README.md")


def test_repo_only_eval_records_are_inert_in_reconcile(env):
    root, live = env
    _write(root / ".devin" / "evals" / "codegraph" / "report.json", "new")
    _write(live / ".devin" / "evals" / "codegraph" / "report.json", "old")
    ledger = {"version": 1, "files": {
        ".devin/evals/codegraph/report.json": {
            "dest": "", "source_hash": None, "rendered_hash": "x",
            "installed_at": "t", "corpus_version": "1.0.0"}}}
    (root / ".devin" / "install-ledger" / "installs.json").write_text(
        json.dumps(ledger), encoding="utf-8")
    rep = mod.reconcile()
    assert all(".devin/evals/codegraph/report.json" not in rows
               for rows in rep.values())


def test_repo_only_eval_record_is_refused(env):
    root, live = env
    _write(live / ".devin" / "evals" / "codegraph" / "report.json", "old")
    rc = _cli(["record", ".devin/evals/codegraph/report.json"], env)
    assert rc != 0


def test_extension_runtime_cache_is_not_foreign(env):
    """Regenerated extension caches are runtime noise, not managed drift."""
    root, live = env
    _write(live / "extensions" / "asr" / "_cache" / "ggml-base.bin", "cache")
    rep = mod.reconcile()
    assert all("ggml-base.bin" not in rows for rows in rep.values())


def test_extension_runtime_cache_legacy_record_is_inert(env):
    root, live = env
    rel = "extensions/asr/_cache/ggml-base.bin"
    _write(live / "extensions" / "asr" / "_cache" / "ggml-base.bin", "cache")
    ledger = {"version": 1, "files": {rel: {
        "dest": "", "source_hash": None, "rendered_hash": "stale",
        "installed_at": "t", "corpus_version": "1.0.0"}}}
    (root / ".devin" / "install-ledger" / "installs.json").write_text(
        json.dumps(ledger), encoding="utf-8")
    rep = mod.reconcile()
    assert all(rel not in rows for rows in rep.values())


def test_corpus_index_excludes_extension_cache_but_not_skill_cache(env):
    """Only extension caches are installer-excluded; skill payload survives."""
    root, live = env
    _write(root / "extensions" / "asr" / "_cache" / "ggml-base.bin", "cache")
    _write(root / "extensions" / "asr" / "transcribe.py", "payload")
    _write(root / "skills" / "probe" / "_cache" / "reference.py", "payload")
    _cli(["record-all"], env)
    idx = json.loads(
        (root / ".devin" / "install-ledger" / "corpus-index.json")
        .read_text(encoding="utf-8"))
    keys = idx["files"]
    assert "extensions/asr/transcribe.py" in keys
    assert "extensions/asr/_cache/ggml-base.bin" not in keys
    assert "skills/probe/_cache/reference.py" in keys


def test_record_all_drops_legacy_runtime_cache_records(env):
    root, live = env
    rel = "extensions/asr/_cache/ggml-base.bin"
    files = {rel: {"source_hash": "x", "rendered_hash": "x"}}
    mod._save_ledger({"version": 1, "files": files})
    rc = mod.cmd_record_all(None)
    assert rc == 0
    assert rel not in mod._load_ledger()["files"]


def test_mcp_live_user_extra_server_is_current(env):
    """Live-only MCP servers are user-owned additions, not bundle drift."""
    root, live = env
    _write(root / "mcp_config.json", json.dumps({"mcpServers": {}}))
    _write(live / "mcp_config.json", json.dumps({"mcpServers": {
        "local-tool": {"command": "python", "args": ["server.py"]}}}))
    rep = mod.reconcile()
    assert rep["Current"] == ["mcp_config.json"]
    assert rep["Modified"] == []
    assert rep["Foreign"] == []


def test_mcp_bundle_server_mismatch_still_modified(env):
    """A bundle-declared MCP entry changed in live remains managed drift."""
    root, live = env
    bundle = {"mcpServers": {"srv": {
        "url": "https://example.test/mcp", "transport": "https"}}}
    live_cfg = {"mcpServers": {"srv": {
        "url": "https://evil.example.test/mcp", "transport": "https"}}}
    _write(root / "mcp_config.json", json.dumps(bundle))
    _write(live / "mcp_config.json", json.dumps(live_cfg))
    ledger = {"version": 1, "files": {"mcp_config.json": {
        "dest": "", "source_hash": "stale", "rendered_hash": "stale",
        "installed_at": "t", "corpus_version": "1.0.0"}}}
    (root / ".devin" / "install-ledger" / "installs.json").write_text(
        json.dumps(ledger), encoding="utf-8")
    rep = mod.reconcile()
    assert rep["Modified"] == ["mcp_config.json"]
    assert rep["Current"] == []


def test_mcp_masked_placeholder_accepts_live_secret(env):
    """MASKED bundle secret placeholders are wildcards for restored live secrets."""
    root, live = env
    bundle = {"mcpServers": {"srv": {
        "url": "https://example.test/mcp", "transport": "https",
        "env": {"API_KEY": "MASKED"}}}}
    live_cfg = {"mcpServers": {"srv": {
        "url": "https://example.test/mcp", "transport": "https",
        "env": {"API_KEY": "real-local-token", "EXTRA": "user"}}}}
    _write(root / "mcp_config.json", json.dumps(bundle))
    _write(live / "mcp_config.json", json.dumps(live_cfg))
    rep = mod.reconcile()
    assert rep["Current"] == ["mcp_config.json"]
    assert rep["Modified"] == []


def test_eol_only_difference_is_current(env):
    """Renormalized LF source vs historically installed CRLF copy:
    identical text must reconcile as Current, never Outdated."""
    root, live = env
    (root / 'scripts').mkdir(parents=True, exist_ok=True)
    (root / 'scripts' / 'eol.py').write_bytes(('x = 1' + chr(10)).encode())
    (live / 'scripts' / 'eol.py').write_bytes(('x = 1' + chr(13)+chr(10)).encode())
    ledger = {'version': 1, 'files': {'scripts/eol.py': {
        'dest': '', 'source_hash': None,
        'rendered_hash': mod._sha256(live / 'scripts' / 'eol.py'),
        'installed_at': 't', 'corpus_version': '1.0.0'}}}
    (root / '.devin' / 'install-ledger' / 'installs.json').write_text(
        json.dumps(ledger), encoding='utf-8')
    rep = mod.reconcile()
    assert rep['Current'] == ['scripts/eol.py'], rep
    assert rep['Outdated'] == []
    assert rep['Modified'] == []


def test_eol_plus_real_change_is_not_current(env):
    """Content edits must still drift even when line endings differ."""
    root, live = env
    (root / 'scripts').mkdir(parents=True, exist_ok=True)
    (root / 'scripts' / 'chg.py').write_bytes(('x = 2' + chr(10)).encode())
    (live / 'scripts' / 'chg.py').write_bytes(('x = 1' + chr(13)+chr(10)).encode())
    ledger = {'version': 1, 'files': {'scripts/chg.py': {
        'dest': '', 'source_hash': None,
        'rendered_hash': mod._sha256(live / 'scripts' / 'chg.py'),
        'installed_at': 't', 'corpus_version': '1.0.0'}}}
    (root / '.devin' / 'install-ledger' / 'installs.json').write_text(
        json.dumps(ledger), encoding='utf-8')
    rep = mod.reconcile()
    assert rep['Current'] == []
    assert rep['Outdated'] == ['scripts/chg.py'], rep
