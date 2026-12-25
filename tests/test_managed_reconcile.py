"""managed-reconcile.py - deterministic one-command reconcile cascade.

Framing (approved proposal .devin/scratch/skill-proposals/managed-live-sync-reconcile.md):
the wiring cascade sync-live -> sync-manifest -> generated docs/counts -> re-audit was a
manual multi-command sequence; forgotten steps surfaced as repo->live drift
warnings and stale-hash audit noise. One deterministic command runs the
cascade and verifies the end state.
"""
import hashlib
import json
import os
import subprocess
import sys
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "managed-reconcile.py")


def _sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _make_repo(base, skill_body="skill body v1\n"):
    """Minimal valid bundle-shaped fixture."""
    repo = base / "repo"
    (repo / "skills" / "sk-a").mkdir(parents=True)
    (repo / "skills" / "sk-a" / "SKILL.md").write_text(
        "---\nname: sk-a\ndescription: Use when x.\n---\n" + skill_body,
        encoding="utf-8")
    (repo / "agents").mkdir()
    (repo / "scripts").mkdir()
    (repo / "scripts" / "x.py").write_text("print('x')\n", encoding="utf-8")
    (repo / ".devin" / "docs").mkdir(parents=True)
    (repo / ".devin" / "docs" / "TOOLS-MAP.md").write_text(
        "## Hooks (8 eventos, 14 entry points, 77 scripts)\n"
        "| skills/ | `./skills/` | `~/.config/devin/skills/` | 194 skills ||\n"
        "| scripts/ | `./scripts/` | `~/.config/devin/scripts/` | 77 scripts Python + 1 JS |\n",
        encoding="utf-8")
    (repo / ".devin" / "docs" / "SKILL-TIERS.md").write_text(
        "# Skill Tiers\n\no índice completo das 194 é `manifest.json`\nUse isto (~1700 tok)\n",
        encoding="utf-8")
    (repo / "README.md").write_text(
        "[![Skills](https://img.shields.io/badge/skills-194-blue.svg)](#2-skills)\n"
        "As 194 skills são workflows.\n"
        "Há 77 scripts Python em `scripts/`.\n"
        "metadados das 194 skills |\n"
        "nota prosa: 3 skills antigas sem relação com contagem\n",
        encoding="utf-8")
    skill_hash = hashlib.sha256(
        "stale\n".encode()).hexdigest()  # deliberately wrong
    manifest = {
        "name": "fixture", "version": "0.0.1",
        "skill_count": 99, "script_count": 98, "agent_count": 0,
        "skills": [{"name": "sk-a", "source": "t", "purpose": "p",
                    "export_hash": skill_hash, "maturity": "standard"}],
        "agents": [],
        "scripts": [{"name": "x.py", "purpose": "p",
                     "export_hash": _sha(repo / "scripts" / "x.py")}],
    }
    (repo / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return repo


def _make_live(base):
    live = base / "live"
    live.mkdir()
    return live


def _mark_live_modified(repo, live_rel="scripts/x.py"):
    ledger_dir = repo / ".devin" / "install-ledger"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    (ledger_dir / "installs.json").write_text(json.dumps({
        "version": 1,
        "files": {live_rel: {
            "dest": "", "source_hash": "stale",
            "rendered_hash": "deadbeef",
            "installed_at": "t", "corpus_version": "0.0.1"}},
    }), encoding="utf-8")


def _run(args, cwd=ROOT):
    env = dict(os.environ)
    return subprocess.run(
        [sys.executable, SCRIPT] + args, capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, cwd=cwd, timeout=120)


def test_envelope_v2_and_dry_run_mutates_nothing(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    before = (repo / "manifest.json").read_bytes()
    proc = _run(["--repo", str(repo), "--live", str(live), "--dry-run",
                 "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload.get("api_version") == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "managed-reconcile"
    assert payload["result"]["dry_run"] is True
    assert (repo / "manifest.json").read_bytes() == before
    assert not (live / "skills").exists()


def test_cascade_repairs_drift_counts_and_manifest(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    # live copy of the skill is stale; manifest.json is missing live entirely
    (live / "skills" / "sk-a").mkdir(parents=True)
    (live / "skills" / "sk-a" / "SKILL.md").write_text("stale\n",
                                                       encoding="utf-8")
    proc = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    stages = payload["result"]["stages"]
    assert [s["name"] for s in stages] == [
        "sync-live", "merge-config", "render-hooks", "sync-manifest",
        "skill-tiers", "counts", "settle", "verify", "audit"]
    # sync-live copied the drifted skill
    assert (live / "skills" / "sk-a" / "SKILL.md").read_text(
        encoding="utf-8").endswith("skill body v1\n")
    # sync-manifest repaired count + hash in repo manifest
    manifest = json.loads((repo / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["skill_count"] == 1
    assert manifest["script_count"] == 1
    assert manifest["skills"][0]["export_hash"] == _sha(
        repo / "skills" / "sk-a" / "SKILL.md")
    # counts stage rewrote only anchored occurrences
    readme = (repo / "README.md").read_text(encoding="utf-8")
    assert "skills-1-blue.svg" in readme
    assert "As 1 skills" in readme
    assert "das 1 skills" in readme
    assert "Há 1 scripts Python" in readme
    assert "3 skills antigas" in readme  # unrelated prose untouched
    toolsmap = (repo / ".devin" / "docs" / "TOOLS-MAP.md").read_text(
        encoding="utf-8")
    assert "1 scripts)" in toolsmap
    assert "| 1 skills |" in toolsmap
    assert "1 scripts Python + 1 JS" in toolsmap
    # settle propagated post-repair manifest + counts docs to live
    assert (live / "manifest.json").read_bytes() == \
        (repo / "manifest.json").read_bytes()
    assert (live / "docs" / "TOOLS-MAP.md").read_bytes() == \
        (repo / ".devin" / "docs" / "TOOLS-MAP.md").read_bytes()
    assert (live / "README.md").read_bytes() == \
        (repo / "README.md").read_bytes()
    # verify stage: no residual drift
    assert payload["result"]["residual_drift"] == []


def _install_hook_fixture(repo, live):
    for script in ("render-user-hooks.py", "install-ledger.py",
                   "bundle_envelope.py"):
        shutil.copy(os.path.join(ROOT, "scripts", script),
                    repo / "scripts" / script)
    (repo / "hooks.v1.json").write_text(json.dumps({
        "PreToolUse": [{"matcher": "^exec$", "hooks": [
            {"type": "command", "command": "python -S scripts/x.py",
             "timeout": 5}]}]
    }), encoding="utf-8")
    (repo / "config.json").write_text(json.dumps({
        "version": 1,
        "devin": {"org_id": "MASKED", "bundle_default": True},
        "agent": {"model": "bundle-model"},
        "hooks": {},
    }), encoding="utf-8")
    (live / "config.json").write_text(json.dumps({
        "devin": {"org_id": "local-org"}, "theme": "local-theme",
        "hooks": {}
    }), encoding="utf-8")


def test_reconcile_renders_stale_live_hooks_preserving_config(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    _install_hook_fixture(repo, live)
    proc = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    stage = [s for s in payload["result"]["stages"]
             if s["name"] == "render-hooks"][0]
    assert stage["changed"] is True
    cfg = json.loads((live / "config.json").read_text(encoding="utf-8"))
    assert cfg["devin"]["org_id"] == "local-org"
    assert cfg["devin"]["bundle_default"] is True
    assert cfg["agent"]["model"] == "bundle-model"
    assert cfg["theme"] == "local-theme"
    command = cfg["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    assert " -S " in command
    expected_suffix = '"' + str(live).replace("\\", "/") + '/scripts/x.py"'
    assert command.endswith(expected_suffix)
    ledger = json.loads((repo / ".devin" / "install-ledger" /
                         "installs.json").read_text(encoding="utf-8"))
    record = ledger["files"]["config.json"]
    assert record["rendered_hash"] == _sha(live / "config.json")


def test_render_hooks_is_idempotent_and_dry_run_does_not_mutate(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    _install_hook_fixture(repo, live)
    args = ["--repo", str(repo), "--live", str(live), "--no-audit"]
    first = _run(args)
    assert first.returncode == 0, first.stderr + first.stdout
    before = (live / "config.json").read_bytes()
    second = _run(args)
    assert second.returncode == 0, second.stderr + second.stdout
    stage = [s for s in json.loads(second.stdout)["result"]["stages"]
             if s["name"] == "render-hooks"][0]
    assert stage["changed"] is False
    assert (live / "config.json").read_bytes() == before

    cfg = json.loads((live / "config.json").read_text(encoding="utf-8"))
    cfg["hooks"] = {}
    stale = json.dumps(cfg, indent=2) + "\n"
    (live / "config.json").write_text(stale, encoding="utf-8")
    dry = _run(args + ["--dry-run"])
    assert dry.returncode == 0, dry.stderr + dry.stdout
    dry_stage = [s for s in json.loads(dry.stdout)["result"]["stages"]
                 if s["name"] == "render-hooks"][0]
    assert dry_stage["status"] == "dry-run-would-render"
    assert (live / "config.json").read_text(encoding="utf-8") == stale


def test_match_render_hooks_still_repairs_stale_config_ledger(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    _install_hook_fixture(repo, live)
    args = ["--repo", str(repo), "--live", str(live), "--no-audit"]
    first = _run(args)
    assert first.returncode == 0, first.stderr + first.stdout
    config_before = (live / "config.json").read_bytes()
    ledger_path = repo / ".devin" / "install-ledger" / "installs.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    ledger["files"]["config.json"]["rendered_hash"] = "stale"
    ledger_path.write_text(json.dumps(ledger), encoding="utf-8")

    second = _run(args)
    assert second.returncode == 0, second.stderr + second.stdout
    assert (live / "config.json").read_bytes() == config_before
    stage = [s for s in json.loads(second.stdout)["result"]["stages"]
             if s["name"] == "render-hooks"][0]
    assert stage["status"] == "ledger-recorded"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    assert ledger["files"]["config.json"]["rendered_hash"] == _sha(
        live / "config.json")


def test_config_is_never_selected_for_byte_copy(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    _install_hook_fixture(repo, live)
    first = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert first.returncode == 0, first.stderr + first.stdout
    # Even when the raw bundle config moves forward, config.json is a rendered
    # merge surface, not a byte-copy payload. The reconcile must repair it only
    # through the merge-config/render-hooks stages.
    repo_cfg = json.loads((repo / "config.json").read_text(encoding="utf-8"))
    repo_cfg["new_bundle_default"] = "yes"
    (repo / "config.json").write_text(json.dumps(repo_cfg), encoding="utf-8")
    second = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert second.returncode == 0, second.stderr + second.stdout
    payload = json.loads(second.stdout)
    sync_stage = payload["result"]["stages"][0]
    assert "config.json" not in sync_stage.get("selected", [])
    cfg = json.loads((live / "config.json").read_text(encoding="utf-8"))
    assert cfg["new_bundle_default"] == "yes"
    assert cfg["devin"]["org_id"] == "local-org"
    assert cfg["theme"] == "local-theme"


def test_render_hooks_stage_is_noop_without_install_surface(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    proc = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    stage = [s for s in json.loads(proc.stdout)["result"]["stages"]
             if s["name"] == "render-hooks"][0]
    assert stage["status"] == "noop"


def test_explicit_file_outside_managed_trees_is_synced(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    (repo / "AGENTS.md").write_text("rules v2\n", encoding="utf-8")
    proc = _run(["AGENTS.md", "--repo", str(repo), "--live", str(live),
                 "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert (live / "AGENTS.md").read_text(encoding="utf-8") == "rules v2\n"


def test_idempotent_second_run_changes_nothing(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    args = ["--repo", str(repo), "--live", str(live), "--no-audit"]
    first = _run(args)
    assert first.returncode == 0, first.stderr + first.stdout
    snapshot = {str(p.relative_to(repo)): p.read_bytes()
                for p in repo.rglob("*") if p.is_file()}
    second = _run(args)
    assert second.returncode == 0, second.stderr + second.stdout
    after = {str(p.relative_to(repo)): p.read_bytes()
             for p in repo.rglob("*") if p.is_file()}
    assert snapshot == after
    payload = json.loads(second.stdout)
    assert payload["result"]["residual_drift"] == []


def test_missing_live_root_fails_nonzero(tmp_path):
    repo = _make_repo(tmp_path)
    proc = _run(["--repo", str(repo), "--live", str(tmp_path / "nope"),
                 "--no-audit"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False


def test_ambiguous_anchor_is_not_rewritten(tmp_path):
    # defect found in self-review 2026-12-03: re.subn replaces ALL matches,
    # so an anchor matching twice corrupts prose in both places instead of
    # being refused as ambiguous. Ambiguity must be a no-op plus report.
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    readme = repo / "README.md"
    text = readme.read_text(encoding="utf-8")
    # introduce a second "As N skills" anchor occurrence (prose duplication)
    readme.write_text(text + "\nAs 194 skills mencionadas de novo\n",
                      encoding="utf-8")
    proc = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    payload = json.loads(proc.stdout)
    counts = [s for s in payload["result"]["stages"] if s["name"] == "counts"][0]
    unmatched = counts.get("unmatched_anchors") or []
    assert any("ambiguous" in u for u in unmatched), \
        "ambiguous anchor not reported: " + str(counts)
    # neither occurrence may be rewritten while the anchor is ambiguous
    after = readme.read_text(encoding="utf-8")
    assert "As 194 skills" in after and "As 1 skills" not in after


def test_subprocess_timeout_emits_envelope_not_traceback(tmp_path):
    # defect found in self-review 2026-12-03: subprocess.TimeoutExpired from
    # the audit stage (or any stage subprocess) propagated uncaught, crashing
    # the CLI with a traceback instead of the envelope contract output.
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    # fixture audit that hangs, forcing the real timeout path
    (repo / "audit.py").write_text("import time\ntime.sleep(60)\n",
                                   encoding="utf-8")
    proc = _run(["--repo", str(repo), "--live", str(live),
                 "--audit-timeout", "1"])
    assert proc.stdout.strip().startswith("{"), \
        "non-envelope output: " + (proc.stdout + proc.stderr)[-300:]
    assert "Traceback" not in proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert payload["failed_stage"] == "audit"
    audit = [s for s in payload["result"]["stages"] if s["name"] == "audit"][0]
    assert audit.get("detail") == "TimeoutExpired"


def test_missing_top_level_script_is_selected_and_synced(tmp_path):
    # defect found 2026-12-04: the missing live managed-reconcile.py copy was
    # invisible to bare reconcile because the top-level scripts/ tree was not
    # part of managed-tree drift discovery.
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    proc = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    stage = payload["result"]["stages"][0]
    assert "scripts/x.py" in stage["selected"]
    assert (live / "scripts" / "x.py").read_text(
        encoding="utf-8") == "print('x')\n"


def test_audit_managed_tree_map_covers_top_level_scripts():
    source = open("audit_checks/m_repo.py", encoding="utf-8").read()
    assert "('scripts', 'scripts')" in source


def test_extension_runtime_cache_is_not_selected_or_synced(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    cache_file = (repo / "extensions" / "asr" / "_cache" /
                  "ggml-small.bin")
    cache_file.parent.mkdir(parents=True)
    cache_file.write_bytes(b"runtime-cache")
    proc = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    stage = payload["result"]["stages"][0]
    assert "extensions/asr/_cache/ggml-small.bin" not in stage["selected"]
    assert not (live / "extensions" / "asr" / "_cache" /
                "ggml-small.bin").exists()


def test_ledger_modified_script_is_not_auto_overwritten(tmp_path):
    # ledger-Modified means local live drift; tree-drift repair must report it
    # but never silently overwrite the local edit (2026-12-04 self-review).
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    (live / "scripts").mkdir()
    (live / "scripts" / "x.py").write_text("print('local edit')\n",
                                           encoding="utf-8")
    _mark_live_modified(repo)
    proc = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    stage = payload["result"]["stages"][0]
    assert "scripts/x.py" not in stage["selected"]
    assert "scripts/x.py" in stage["skipped_modified"]
    assert (live / "scripts" / "x.py").read_text(
        encoding="utf-8") == "print('local edit')\n"
    assert payload["result"]["residual_drift"] == ["scripts/x.py"]


def test_explicit_modified_script_is_synced_when_named(tmp_path):
    # explicit argv is intentional user repair, not an auto-overwrite.
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    (live / "scripts").mkdir()
    (live / "scripts" / "x.py").write_text("print('local edit')\n",
                                           encoding="utf-8")
    _mark_live_modified(repo)
    proc = _run(["scripts/x.py", "--repo", str(repo), "--live", str(live),
                 "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    stage = payload["result"]["stages"][0]
    assert "scripts/x.py" in stage["selected"]
    assert "scripts/x.py" not in stage["skipped_modified"]
    assert (live / "scripts" / "x.py").read_text(
        encoding="utf-8") == "print('x')\n"


def test_cascade_regenerates_skill_tiers_after_manifest_repair(tmp_path):
    repo = _make_repo(tmp_path)
    live = _make_live(tmp_path)
    tiers = repo / ".devin" / "docs" / "SKILL-TIERS.md"
    tiers.write_text(
        "# Skill Tiers\n\n"
        "o índice completo das 99 é `manifest.json`\n"
        "Use isto (~999 tok)\n",
        encoding="utf-8")
    proc = _run(["--repo", str(repo), "--live", str(live), "--no-audit"])
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    stages = payload["result"]["stages"]
    assert "skill-tiers" in [s["name"] for s in stages]
    text = tiers.read_text(encoding="utf-8")
    assert "GENERATED-SKILL-ESCAPE-HATCH:START" in text
    assert "`sk-a`" in text
    assert "o índice completo das 1 é" in text


def test_evaluation_evidence_is_repo_only_not_distribution_contract():
    source = open(os.path.join(ROOT, "scripts", "managed-reconcile.py"),
                  encoding="utf-8").read()
    assert 'os.path.join(".devin", "evals")' not in source
    assert '.devin/evals' not in source
    doc = open(os.path.join(ROOT, ".devin", "docs", "EVALUATION-EVIDENCE.md"),
               encoding="utf-8").read()
    validated_by = next(line for line in doc.splitlines()[:4]
                        if line.startswith("validated_by: "))
    assert "tests/test_managed_reconcile.py" in validated_by
    assert "tests/validation/test_tool_categories.py" in validated_by
    assert "development evidence" in doc
    assert "not distributed runtime resources" in doc
    assert "legacy live copies" in doc.lower()


def test_discover_tree_drift_ignores_eol_only(tmp_path):
    """Line-ending-only differences are not drift: git itself treats
    CRLF/LF as the same content under text=auto."""
    import importlib.util as ilu
    spec = ilu.spec_from_file_location('managed_reconcile_mod', SCRIPT)
    mod_reconcile = ilu.module_from_spec(spec)
    spec.loader.exec_module(mod_reconcile)
    repo = tmp_path / 'repo'
    live = tmp_path / 'live'
    (repo / 'skills' / 'sk').mkdir(parents=True)
    (live / 'skills' / 'sk').mkdir(parents=True)
    (repo / 'skills' / 'sk' / 'SKILL.md').write_bytes(('# skill' + chr(10) + 'body' + chr(10)).encode())
    (live / 'skills' / 'sk' / 'SKILL.md').write_bytes(('# skill' + chr(13)+chr(10) + 'body' + chr(13)+chr(10)).encode())
    drift = mod_reconcile.discover_tree_drift(repo, live)
    assert not any('SKILL.md' in d for d in drift), drift


def test_discover_tree_drift_flags_real_change(tmp_path):
    import importlib.util as ilu
    spec = ilu.spec_from_file_location('managed_reconcile_mod', SCRIPT)
    mod_reconcile = ilu.module_from_spec(spec)
    spec.loader.exec_module(mod_reconcile)
    repo = tmp_path / 'repo'
    live = tmp_path / 'live'
    (repo / 'skills' / 'sk').mkdir(parents=True)
    (live / 'skills' / 'sk').mkdir(parents=True)
    (repo / 'skills' / 'sk' / 'SKILL.md').write_bytes(('# skill v2' + chr(10)).encode())
    (live / 'skills' / 'sk' / 'SKILL.md').write_bytes(('# skill v1' + chr(10)).encode())
    drift = mod_reconcile.discover_tree_drift(repo, live)
    assert any('SKILL.md' in d for d in drift), drift
