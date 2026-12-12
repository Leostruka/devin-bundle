"""Static assertions for install.ps1 edge-audit fixes (issues 20, 27, 35, 41).

PowerShell is not guaranteed in the test environment, so these tests verify
the script text matches the fixed behavior, in the same style as
tests/validation/test_install_export_scripts.py.
"""
import os
import re

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_install():
    with open(os.path.join(REPO_ROOT, 'install.ps1'), encoding='utf-8-sig') as f:
        return f.read()


def function_block(content, name):
    m = re.search(r'function\s+' + re.escape(name) + r'\b[\s\S]*?\n}\n', content)
    assert m, name + ' function missing'
    return m.group(0)


# Issue 20: __pycache__ / *.pyc never shipped to install targets.

def test_skills_copy_excludes_pycache():
    content = read_install()
    # skills install must pass an exclude regex covering __pycache__ and .pyc
    m = re.search(r'Install-SkillDir[^\n]*skillsDst[^\n]*-exclude\s+\'([^\']+)\'', content)
    assert m, 'skills Install-SkillDir call must pass -exclude'
    assert '__pycache__' in m.group(1)
    assert '.pyc' in m.group(1) or 'pyc' in m.group(1)


def test_extensions_copy_excludes_pycache():
    content = read_install()
    m = re.search(r'\$extExclude\s*=\s*\'([^\']+)\'', content)
    assert m, 'extensions must share one payload exclusion regex'
    assert '__pycache__' in m.group(1)
    assert 'pyc' in m.group(1)
    assert '-exclude $extExclude' in content


def test_extension_empty_scan_uses_pruned_payload_files():
    content = read_install()
    ext_section = content[content.find('Install extensions/ (local tools)'):]
    assert 'Get-FolderFilesPruned $ext.FullName $extExclude' in ext_section
    assert 'Get-ChildItem $ext.FullName -Recurse -File' not in ext_section


# Issue 731: payload-only scanning, copying, backups, and dependency reuse.

def test_folder_scanning_prunes_before_recursion():
    content = read_install()
    helper = function_block(content, 'Get-FolderFilesPruned')
    assert '[IO.Directory]::EnumerateDirectories' in helper
    assert '[IO.Directory]::EnumerateFiles' in helper
    assert '-match $exclude' in helper or '-notmatch $exclude' in helper
    assert 'continue' in helper


def test_folder_hash_and_copy_use_pruned_files():
    content = read_install()
    for name in ('Get-FolderHash', 'Copy-FilteredDir'):
        block = function_block(content, name)
        assert 'Get-FolderFilesPruned' in block
        assert 'Get-ChildItem' not in block


def test_extension_backup_uses_filtered_payload_copy():
    content = read_install()
    install_block = function_block(content, 'Install-SkillDir')
    assert 'Backup-Or-Abort $dst "skills/$name" $exclude' in install_block
    abort_block = function_block(content, 'Backup-Or-Abort')
    assert 'Backup-Dir $path $exclude' in abort_block
    backup_block = function_block(content, 'Backup-Dir')
    assert 'Copy-FilteredDir $path $bPath $exclude' in backup_block
    assert 'Copy-Item $path $bPath -Recurse' in backup_block


def test_backup_remains_explicitly_gated():
    content = read_install()
    abort_block = function_block(content, 'Backup-Or-Abort')
    assert 'if (-not $Backup) { return }' in abort_block


# Issue 27: render-user-hooks.py output is captured, not piped to Out-Null.

def test_render_hooks_output_captured():
    content = read_install()
    assert re.search(r'\$renderOut\s*=\s*&\s+python\s+\$renderHooks[^\n]*2>&1', content)
    # the render invocation must not be silenced
    render_line = [l for l in content.splitlines() if '& python $renderHooks' in l]
    assert render_line, 'render-user-hooks invocation missing'
    for line in render_line:
        assert 'Out-Null' not in line


def test_render_hooks_failure_reports_exit_and_output():
    content = read_install()
    assert 'render-user-hooks.py failed (exit $LASTEXITCODE)' in content
    assert 'Select-Object -Last 5' in content


# Issue 35: AGENTS.md case-variant dedup enumerates real dir entries.

def test_agents_md_dedup_enumerates_variants():
    content = read_install()
    assert "Get-ChildItem $dir -File" in content
    assert "-ieq 'agents.md'" in content
    assert "-cne 'AGENTS.md'" in content


def test_agents_md_dedup_removes_variants_on_all_fs():
    content = read_install()
    # variant removal must not be gated behind Test-CaseSensitive only;
    # the removal loop appears before the case-sensitivity warning path
    assert 'Remove-Item $v.FullName -Force' in content
    assert 'case-insensitive FS' in content  # warn path retained


# Issue 41: extension venv drift revalidation via deps marker.

def test_venv_deps_marker_written_after_pip_install_utf8_no_bom():
    content = read_install()
    assert '.deps.sha256' in content
    pip_idx = content.find('& $venvPy -m pip install')
    write_idx = content.find('[IO.File]::WriteAllText($markerPath', pip_idx)
    assert pip_idx != -1
    assert write_idx != -1, 'deps marker must be written after successful pip'
    assert '[Text.UTF8Encoding]::new($false)' in content[pip_idx:write_idx + 300]


def test_venv_fast_path_skips_pip_on_marker_match():
    content = read_install()
    assert 'deps unchanged (marker match)' in content
    pip_idx = content.find('& $venvPy -m pip install')
    fast_idx = content.find('deps unchanged (marker match)')
    assert fast_idx != -1 and pip_idx != -1
    assert fast_idx < pip_idx
    prefix = content[max(0, fast_idx - 500):fast_idx]
    assert 'Test-Path $venvPy' in prefix
    assert 'Test-Path $markerPath' in prefix
    assert '[IO.File]::ReadAllText($markerPath)' in prefix
    assert 'Get-FileHash256 $extReq' in prefix


def test_venv_revalidation_checks_missing_marker_and_drift():
    content = read_install()
    assert '.venv missing' in content
    assert 'no deps marker' in content
    assert 'requirements.txt changed since venv build' in content
    assert 'venv deps verified' in content


def test_venv_revalidation_is_fail_soft():
    content = read_install()
    # drift paths warn only - nothing throws or aborts the install
    start = content.find('venv drift revalidation')
    end = content.find('--- 8b.', start)
    assert start != -1 and end != -1
    section = content[start:end]
    assert 'throw' not in section
    assert '$LASTEXITCODE' not in section
