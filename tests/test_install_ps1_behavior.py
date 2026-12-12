"""Behavioral installer regressions for install.ps1 (issue 731).

These tests run the real PowerShell installer against a synthetic bundle with
APPDATA/USERPROFILE redirected into pytest temp dirs. They are Windows-only
because the installer contract and venv layout are Windows-specific.
"""

import hashlib
import os
import shutil
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POWERSHELL = shutil.which('powershell') or shutil.which('pwsh')

requires_powershell = pytest.mark.skipif(
    sys.platform != 'win32' or POWERSHELL is None or shutil.which('python') is None,
    reason='requires Windows, PowerShell, and python on PATH')


def path_without_devin(path):
    """Keep installer tests off the real `devin doctor` post-install path."""
    devin = shutil.which('devin', path=path)
    if not devin:
        return path
    devin_dir = os.path.normcase(os.path.dirname(devin))
    parts = [p for p in path.split(os.pathsep)
             if os.path.normcase(p) != devin_dir]
    return os.pathsep.join(parts)


def make_bundle(tmp_path):
    bundle = tmp_path / 'bundle'
    bundle.mkdir()
    shutil.copy(os.path.join(REPO_ROOT, 'install.ps1'), bundle / 'install.ps1')
    (bundle / 'AGENTS.md').write_text('# agents\n', encoding='utf-8')
    skill = bundle / 'skills' / 'demo'
    skill.mkdir(parents=True)
    (skill / 'SKILL.md').write_text('---\nname: demo\n---\n', encoding='utf-8')
    return bundle


def add_extension(bundle, req_text='# no external deps\n', wrapper='x = 1\n'):
    ext = bundle / 'extensions' / 'demoext'
    ext.mkdir(parents=True, exist_ok=True)
    (ext / 'requirements.txt').write_bytes(req_text.encode('utf-8'))
    (ext / 'wrapper.py').write_text(wrapper, encoding='utf-8')
    return ext


def make_fake_python(tmp_path):
    """Create a fast python.cmd double whose fake venv python is real enough
    to execute `python -m pip` for comment-only requirements."""
    fake_bin = tmp_path / 'fake-bin'
    fake_bin.mkdir(exist_ok=True)
    lines = [
        '@echo off',
        'if "%~1"=="-m" if "%~2"=="venv" (',
        '  if not exist "%~3\\Scripts" mkdir "%~3\\Scripts"',
        '  copy /Y "' + sys.executable + '" "%~3\\Scripts\\python.exe" >nul',
        '  exit /b 0',
        ')',
        'exit /b 0',
    ]
    (fake_bin / 'python.cmd').write_bytes(('\r\n'.join(lines) + '\r\n').encode('utf-8'))
    pip_stub = fake_bin / 'pythonlib' / 'pip'
    pip_stub.mkdir(parents=True, exist_ok=True)
    (pip_stub / '__init__.py').write_text('', encoding='utf-8')
    (pip_stub / '__main__.py').write_text('raise SystemExit(0)\n', encoding='utf-8')
    return fake_bin


def run_install(bundle, tmp_path, *args):
    profile = tmp_path / 'profile'
    appdata = profile / 'AppData' / 'Roaming'
    appdata.mkdir(parents=True, exist_ok=True)
    fake_bin = make_fake_python(tmp_path)
    env = dict(os.environ)
    env['USERPROFILE'] = str(profile)
    env['APPDATA'] = str(appdata)
    env['PATH'] = str(fake_bin) + os.pathsep + path_without_devin(env.get('PATH', ''))
    env['PYTHONPATH'] = str(fake_bin / 'pythonlib') + os.pathsep + env.get('PYTHONPATH', '')
    result = subprocess.run(
        [POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass',
         '-File', str(bundle / 'install.ps1')] + list(args),
        cwd=str(bundle), env=env, capture_output=True, text=True,
        encoding='utf-8', errors='replace', timeout=180)
    return result, appdata / 'devin', profile


@requires_powershell
def test_payload_update_preserves_reusable_venv_when_requirements_match(tmp_path):
    bundle = make_bundle(tmp_path)
    ext = add_extension(bundle)
    first, home, _ = run_install(bundle, tmp_path)
    assert first.returncode == 0, first.stderr + first.stdout
    installed = home / 'extensions' / 'demoext'
    sentinel = installed / '.venv' / 'sentinel.txt'
    sentinel.write_text('reuse me\n', encoding='utf-8')

    ext.joinpath('wrapper.py').write_text('x = 2\n', encoding='utf-8')
    second, _, _ = run_install(bundle, tmp_path, '-Force')
    assert second.returncode == 0, second.stderr + second.stdout
    assert (installed / 'wrapper.py').read_text(encoding='utf-8') == 'x = 2\n'
    assert sentinel.read_text(encoding='utf-8') == 'reuse me\n'
    assert (installed / '.venv' / '.deps.sha256').exists()


@requires_powershell
def test_payload_update_discards_stale_venv_when_requirements_change(tmp_path):
    bundle = make_bundle(tmp_path)
    ext = add_extension(bundle, req_text='# one\n')
    first, home, _ = run_install(bundle, tmp_path)
    assert first.returncode == 0, first.stderr + first.stdout
    installed = home / 'extensions' / 'demoext'
    sentinel = installed / '.venv' / 'sentinel.txt'
    sentinel.write_text('stale\n', encoding='utf-8')

    ext.joinpath('requirements.txt').write_bytes(b'# two\n')
    second, _, _ = run_install(bundle, tmp_path, '-Force')
    assert second.returncode == 0, second.stderr + second.stdout
    assert not sentinel.exists()
    marker = installed / '.venv' / '.deps.sha256'
    assert marker.read_text(encoding='utf-8') == hashlib.sha256(b'# two\n').hexdigest()


@requires_powershell
def test_deps_marker_is_written_lowercase(tmp_path):
    bundle = make_bundle(tmp_path)
    req_text = '# lowercase marker\n'
    add_extension(bundle, req_text=req_text)
    result, home, _ = run_install(bundle, tmp_path)
    assert result.returncode == 0, result.stderr + result.stdout
    marker = home / 'extensions' / 'demoext' / '.venv' / '.deps.sha256'
    want = hashlib.sha256(req_text.encode('utf-8')).hexdigest()
    assert marker.read_text(encoding='utf-8') == want
    assert marker.read_text(encoding='utf-8') == marker.read_text(encoding='utf-8').lower()


@requires_powershell
def test_warm_install_accepts_alternating_case_deps_marker(tmp_path):
    """Mixed-case hex markers from either installer compare canonically."""
    bundle = make_bundle(tmp_path)
    req_text = '# mixed case marker\n'
    add_extension(bundle, req_text=req_text)
    first, home, _ = run_install(bundle, tmp_path)
    assert first.returncode == 0, first.stderr + first.stdout
    marker = home / 'extensions' / 'demoext' / '.venv' / '.deps.sha256'
    lower = hashlib.sha256(req_text.encode('utf-8')).hexdigest()
    alternating = ''.join(
        ch.upper() if idx % 2 else ch.lower()
        for idx, ch in enumerate(lower)
    )
    assert alternating != lower
    marker.write_text(alternating, encoding='utf-8')

    second, _, _ = run_install(bundle, tmp_path)
    assert second.returncode == 0, second.stderr + second.stdout
    assert 'demoext deps unchanged (marker match)' in second.stdout


@requires_powershell
def test_sibling_backup_dirs_are_not_dependency_install_targets(tmp_path):
    bundle = make_bundle(tmp_path)
    add_extension(bundle)
    first, home, _ = run_install(bundle, tmp_path)
    assert first.returncode == 0, first.stderr + first.stdout
    ext_home = home / 'extensions'
    backup = ext_home / 'demoext.backup.20200101_000000'
    backup.mkdir()
    shutil.copy(ext_home / 'demoext' / 'requirements.txt', backup / 'requirements.txt')

    second, _, _ = run_install(bundle, tmp_path)
    assert second.returncode == 0, second.stderr + second.stdout
    assert not (backup / '.venv').exists()


@requires_powershell
def test_dry_run_backup_creates_no_backup_directories(tmp_path):
    bundle = make_bundle(tmp_path)
    first, home, profile = run_install(bundle, tmp_path)
    assert first.returncode == 0, first.stderr + first.stdout
    skill = home / 'skills' / 'demo' / 'SKILL.md'
    skill.write_text('local divergence\n', encoding='utf-8')

    dry, _, _ = run_install(bundle, tmp_path, '-Force', '-Backup', '-DryRun')
    assert dry.returncode == 0, dry.stderr + dry.stdout
    assert not list(profile.glob('.devin-import-backup-*'))


@requires_powershell
def test_filtered_backup_preserves_empty_payload_directories(tmp_path):
    bundle = make_bundle(tmp_path)
    ext = add_extension(bundle)
    first, home, profile = run_install(bundle, tmp_path)
    assert first.returncode == 0, first.stderr + first.stdout
    installed_empty = home / 'extensions' / 'demoext' / 'emptydir'
    installed_empty.mkdir()

    ext.joinpath('wrapper.py').write_text('x = 2\n', encoding='utf-8')
    second, _, _ = run_install(bundle, tmp_path, '-Force', '-Backup')
    assert second.returncode == 0, second.stderr + second.stdout
    backup_roots = list(profile.glob('.devin-import-backup-*'))
    assert backup_roots, 'no backup root created'
    backup_exts = [p / 'AppData' / 'Roaming' / 'devin' / 'extensions' / 'demoext'
                   for p in backup_roots]
    backup_exts = [p for p in backup_exts if p.exists()]
    assert backup_exts, 'no filtered extension backup created'
    assert any((p / 'emptydir').is_dir() for p in backup_exts)


def vcvars_present():
    candidates = [
        os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
                     'Microsoft Visual Studio', '2022', edition, 'VC', 'Auxiliary', 'Build', 'vcvars64.bat')
        for edition in ('BuildTools', 'Community', 'Professional', 'Enterprise')
    ]
    vswhere = os.path.join(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'),
                           'Microsoft Visual Studio', 'Installer', 'vswhere.exe')
    return any(os.path.isfile(c) for c in candidates) or os.path.isfile(vswhere)


@requires_powershell
@pytest.mark.skipif(not vcvars_present(), reason='requires Visual Studio vcvars64.bat')
def test_rustcore_build_falls_back_to_vcvars_when_path_linker_is_gnu(tmp_path):
    """With a GNU-style link.exe shadowing PATH, the installer must probe the
    linker banner, reject it, and build inside the vcvars64 environment rather
    than failing or trusting GNU link."""
    bundle = make_bundle(tmp_path)
    rc = bundle / 'extensions' / 'rust-core'
    rc.mkdir(parents=True)
    (rc / 'Cargo.toml').write_text('[package]\nname = "probe"\n', encoding='utf-8')
    fake_bin = tmp_path / 'fake-bin'
    fake_bin.mkdir(exist_ok=True)
    # GNU-style link.exe double: banner is not Microsoft, so the installer
    # must not trust it as the MSVC linker.
    (fake_bin / 'link.exe').write_bytes(b'not-a-real-binary')
    # cargo double: succeeds only when INCLUDE is set (proof vcvars ran),
    # and drops a fake cdylib into the manifest target dir.
    cargo_lines = [
        '@echo off',
        'if "%INCLUDE%"=="" exit /b 3',
        'for %%A in (%*) do set "LAST=%%~A"',
        'mkdir "%LAST%\\..\\target\\release" 2>nul',
        'echo x>> "%LAST%\\..\\target\\release\\probe.dll"',
        'exit /b 0',
    ]
    (fake_bin / 'cargo.cmd').write_bytes(('\r\n'.join(cargo_lines) + '\r\n').encode('utf-8'))
    result, target, _ = run_install(bundle, tmp_path, '-Force')
    assert result.returncode == 0, result.stdout[-800:] + result.stderr[-800:]
    assert (target / 'extensions' / 'rust-core' / 'probe.pyd').is_file(), result.stdout[-800:]
    assert 'vcvars64 environment' in result.stdout
