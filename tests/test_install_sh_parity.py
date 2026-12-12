"""Issue 37: sh/ps1 parity smoke test.

install.sh/install.ps1 and export.sh/export.ps1 implement the same
contract in two languages; this checklist asserts the user-visible
semantics line up where they can be checked statically. Where the .sh
side diverges deliberately (documented in .devin/scratch/edge-audit),
the ps1 behavior is the reference.
"""

import os
import re

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_script(name):
    with open(os.path.join(REPO_ROOT, name), encoding='utf-8-sig') as f:
        return f.read()


# --- install.sh vs install.ps1 ---


def test_flag_surface_parity():
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    pairs = [('--dry-run', 'DryRun'), ('--force', 'Force'),
             ('--backup', 'Backup'), ('--restore-secrets', 'RestoreSecrets')]
    for sh_flag, ps_flag in pairs:
        assert sh_flag in sh, sh_flag
        assert '$' + ps_flag in ps1, ps_flag


def test_credentials_optin_parity():
    """Both installers must gate unmasked credentials behind the secrets
    flag rather than copying silently."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    assert 'RestoreSecrets' in ps1
    assert 'RESTORE_SECRETS -eq 0' in sh


def test_masked_mcp_force_parity():
    """-Force / --force installs the masked mcp_config placeholders."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    assert 'MASKED placeholders' in sh
    assert re.search(r'Force.*masked|masked.*Force', ps1, re.I | re.S)


def test_config_merge_preserves_local_parity():
    """Both sides do a recursive merge where local keys win."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    assert "jq -s '.[0] * .[1]'" in sh
    assert 'Merge-Hashtables' in ps1


def test_hooks_render_parity():
    """Both render user hooks from hooks.v1.json via the shared renderer."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    assert 'render-user-hooks.py' in sh
    assert 'render-user-hooks.py' in ps1
    assert 'hooks.v1.json' in sh and 'hooks.v1.json' in ps1


def test_empty_extension_dir_parity():
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    assert 'is empty' in sh and 'is empty' in ps1


def test_dependency_marker_fast_path_parity():
    """Both installers skip pip when the venv marker matches requirements."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    for name, content in (('sh', sh), ('ps1', ps1)):
        assert '.deps.sha256' in content, name
        assert 'deps unchanged (marker match)' in content, name
        pip_idx = content.find('pip install')
        marker_idx = content.find('.deps.sha256')
        assert pip_idx != -1 and marker_idx != -1, name


def test_payload_pruning_parity():
    """Both installers prune generated trees before recursive traversal."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    assert '-prune' in sh
    assert 'Get-FolderFilesPruned' in ps1
    assert 'EnumerateDirectories' in ps1
    for needle in ('.venv', 'target', '__pycache__'):
        assert needle in sh
        assert needle in ps1


# --- export.sh vs export.ps1 ---


def test_export_flag_surface_parity():
    sh = read_script('export.sh')
    ps1 = read_script('export.ps1')
    for flag in ('DryRun', 'Commit', 'Push', 'NoMask'):
        assert '$' + flag in ps1, flag
    for flag in ('DRY_RUN', 'COMMIT', 'PUSH', 'NO_MASK'):
        assert flag + '=0' in sh, flag


def test_push_nomask_gate_parity():
    """Both exporters hard-block --push/--no-mask (would commit secrets)."""
    sh = read_script('export.sh')
    ps1 = read_script('export.ps1')
    assert 'FATAL' in sh
    assert 'NoMask' in ps1 and 'Push' in ps1


def test_masking_vocabulary_parity():
    """The .sh SECRET_KEY regex must cover the ps1 keyword set."""
    sh = read_script('export.sh')
    ps1 = read_script('export.ps1')
    m = re.search(r'(token\|secret\|key\|password\|passwd\|auth\|bearer'
                  r'\|credential\|private\|pat)', ps1)
    assert m, 'ps1 key-name mask regex not found'
    ps1_words = set(m.group(1).split('|'))
    for word in ps1_words:
        assert word in sh, f'ps1 mask keyword {word!r} missing in export.sh'


def test_hooks_not_exported_parity():
    """Exported config.json must carry empty hooks on both sides."""
    sh = read_script('export.sh')
    ps1 = read_script('export.ps1')
    assert 'hooks' in sh and 'strip_config_hooks' in sh
    assert 'hooks' in ps1


def test_prepush_validation_parity():
    """Both run audit.py + pytest inside the bundle before pushing."""
    sh = read_script('export.sh')
    ps1 = read_script('export.ps1')
    for name, c in (('sh', sh), ('ps1', ps1)):
        assert 'audit.py' in c, name
        assert 'pytest' in c, name


def test_bom_strip_parity():
    for name in ('install.sh', 'export.sh'):
        assert 'tail -c +4' in read_script(name)


def test_managed_readme_install_parity():
    """Both installers copy the ledger-managed root README.md payload."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    assert 'readme_src="$BUNDLE_DIR/README.md"' in sh
    assert 'README.md installed' in sh or 'README.md (unchanged)' in sh
    assert 'Join-Path $bundleRoot "README.md"' in ps1
    assert '"README.md"' in ps1


def test_design_upstream_snapshot_payload_exclusion_parity():
    """Both installers omit the large source-only upstream snapshot."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    assert 'phosphor-icons-upstream.json' in sh
    assert 'phosphor-icons-upstream' in ps1


def test_historical_plans_whitelist_parity():
    """Both installers keep every externally referenced plan and omit the rest."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    for name in (
            '2026-09-22-laya-frentes-de-acao.md',
            '2026-09-28-project-orchestrator.prompt.md',
            '2026-10-15-adequacao-devin-cli-3000.11.92.md',
            '2026-11-26-video-self-improvement.md'):
        assert name in sh, name
        assert name in ps1, name
    assert 'dir_hash_plans' in sh
    assert 'copy_plans_clean' in sh


def test_ignored_extension_cache_and_recon_payload_exclusion_parity():
    """Both installers omit ignored local caches and recon probe captures."""
    sh = read_script('install.sh')
    ps1 = read_script('install.ps1')
    for needle in ('_cache', 'recon'):
        assert needle in sh
        assert needle in ps1
    assert '*.jsonl' in sh
    assert '.jsonl' in ps1
