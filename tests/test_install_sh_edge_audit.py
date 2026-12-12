"""Edge-audit regressions for install.sh (issues 01-05, 12, 16, 18-20, 38, 40, 80).

Functional tests run the real script under Git Bash/GNU bash against a
synthetic bundle in a temp dir with DEVIN_HOME redirected, so nothing
touches the real user config.
"""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_script(name):
    with open(os.path.join(REPO_ROOT, name), encoding='utf-8-sig') as f:
        return f.read()


def shell_function_block(content, name):
    m = re.search(re.escape(name) + r'\(\) \{[\s\S]*?\n}\n', content)
    assert m, name + ' function missing'
    return m.group(0)


def _find_bash():
    candidates = []
    if sys.platform == 'win32':
        for env in ('PROGRAMFILES', 'PROGRAMFILES(X86)'):
            root = os.environ.get(env)
            if root:
                candidates.append(os.path.join(root, 'Git', 'bin', 'bash.exe'))
    candidates.append('bash')
    for exe in candidates:
        try:
            r = subprocess.run([exe, '--version'], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=10)
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            continue
        if r.returncode == 0 and 'GNU bash' in r.stdout:
            return exe
    return None


BASH = _find_bash()
requires_bash = pytest.mark.skipif(BASH is None, reason='no GNU bash')


def path_without_devin(path):
    """Keep installer tests off the real `devin doctor` post-install path."""
    devin = shutil.which('devin', path=path)
    if not devin:
        return path
    devin_dir = os.path.normcase(os.path.dirname(devin))
    parts = [p for p in path.split(os.pathsep)
             if os.path.normcase(p) != devin_dir]
    return os.pathsep.join(parts)


def make_bundle(tmp_path, masked_creds=True, masked_mcp=True):
    """Create a minimal bundle dir with install.sh copied in."""
    bundle = tmp_path / 'bundle'
    bundle.mkdir()
    shutil.copy(os.path.join(REPO_ROOT, 'install.sh'), bundle / 'install.sh')
    (bundle / 'AGENTS.md').write_text('# agents\n', encoding='utf-8')
    (bundle / 'config.json').write_text(
        json.dumps({'org_id': 'MASKED', 'hooks': {}, 'auto_update': True}),
        encoding='utf-8')
    skill = bundle / 'skills' / 'demo'
    (skill / 'scripts' / '__pycache__').mkdir(parents=True)
    (skill / 'SKILL.md').write_text('---\nname: demo\n---\n', encoding='utf-8')
    (skill / 'scripts' / 'tool.py').write_text('x = 1\n', encoding='utf-8')
    (skill / 'scripts' / '__pycache__' / 'tool.cpython-314.pyc').write_bytes(b'\x00')
    mcp_val = 'MASKED' if masked_mcp else 'real-token'
    (bundle / 'mcp_config.json').write_text(
        json.dumps({'mcpServers': {'s': {'env': {'TOKEN': mcp_val}}}}),
        encoding='utf-8')
    creds_val = 'MASKED' if masked_creds else 'real-key-123'
    (bundle / 'credentials.toml').write_text(
        'devin_api_key = "%s"\n' % creds_val, encoding='utf-8')
    return bundle


def run_install(bundle, home, *args, env_extra=None):
    env = dict(os.environ, DEVIN_HOME=str(home))
    env['PATH'] = path_without_devin(env.get('PATH', ''))
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [BASH, 'install.sh'] + list(args),
        cwd=str(bundle), env=env,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def add_ext_with_requirements(bundle, req_text='demo-dep==1.0\n', wrapper='x = 1\n'):
    ext = bundle / 'extensions' / 'demoext'
    ext.mkdir(parents=True, exist_ok=True)
    (ext / 'requirements.txt').write_bytes(req_text.encode('utf-8'))
    (ext / 'wrapper.py').write_text(wrapper, encoding='utf-8')
    return ext


def make_fake_python(tmp_path):
    fake_bin = tmp_path / 'fake-bin'
    fake_bin.mkdir(exist_ok=True)
    fake_python = fake_bin / 'python3'
    fake_python.write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "${1:-}" == "-m" && "${2:-}" == "venv" ]]; then\n'
        '  mkdir -p "$3/bin"\n'
        '  cat > "$3/bin/python" <<\'EOF\'\n'
        '#!/usr/bin/env bash\n'
        'printf \'%s\\n\' "$*" >> "$FAKE_PIP_LOG"\n'
        'exit 0\n'
        'EOF\n'
        '  chmod +x "$3/bin/python"\n'
        '  exit 0\n'
        'fi\n'
        'if [[ "${1:-}" == "-c" ]]; then\n'
        '  cat\n'
        '  exit 0\n'
        'fi\n'
        'exit 0\n',
        encoding='utf-8')
    os.chmod(fake_python, 0o755)
    pip_log = tmp_path / 'pip.log'
    return {
        'PATH': str(fake_bin) + os.pathsep + path_without_devin(os.environ.get('PATH', '')),
        'FAKE_PIP_LOG': str(pip_log),
    }, pip_log


# --- static assertions (portable, always run) ---


def test_sha256_tool_fallbacks():
    """Issue 03: sha256sum missing on macOS must not silently no-op."""
    c = read_script('install.sh')
    assert 'SHA256_CMD' in c
    assert 'shasum -a 256' in c
    assert 'openssl dgst -sha256' in c
    assert 'no sha256 tool found' in c


def test_strip_bom_portable():
    """Issue 04: GNU-only `sed -i` syntax breaks under BSD sed."""
    c = read_script('install.sh')
    assert "sed -i '1s/" not in c
    assert 'tail -c +4' in c


def test_backup_handles_directories():
    """Issue 05: --backup on a directory must recurse."""
    c = read_script('install.sh')
    assert 'elif [[ -d "$file" ]]' in c
    assert 'cp -r "$file" "$backup"' in c


# Issue 731: payload-only traversal/backups and dependency reuse.

def test_dir_hashes_prune_generated_dirs_before_descent():
    c = read_script('install.sh')
    for name in ('dir_hash', 'dir_hash_ext'):
        block = shell_function_block(c, name)
        assert '-prune' in block
        for dirname in ("'.venv'", "'target'", "'__pycache__'"):
            assert dirname in block, name + ' must prune ' + dirname
        assert "-not -path '*/.venv/*'" not in block


def test_extension_backup_helper_is_payload_only_and_used():
    c = read_script('install.sh')
    helper = shell_function_block(c, 'backup_payload_dir')
    copy_helper = shell_function_block(c, 'copy_ext_payload')
    assert 'tar -C' not in copy_helper
    assert '-print0' in copy_helper
    for needle in ('.venv', 'target', '__pycache__', '*.pyc', '*.pyd', '*.so', '*.dylib'):
        assert needle in copy_helper
    assert 'copy_ext_payload "$file" "$backup"' in helper
    ext_section = c[c.find('Install extensions/') if 'Install extensions/' in c else 0:]
    assert 'backup_payload_dir "$dst_dir"' in ext_section


def test_extension_empty_scan_prunes_before_probing():
    c = read_script('install.sh')
    empty_idx = c.find('extensions/$name is empty')
    assert empty_idx != -1
    probe = c[max(0, empty_idx - 700):empty_idx]
    assert '-prune' in probe
    assert "-name '.venv'" in probe
    assert "-name 'target'" in probe
    assert "-name '__pycache__'" in probe


def test_shell_deps_fast_path_skips_pip_on_marker_match():
    c = read_script('install.sh')
    assert 'deps unchanged (marker match)' in c
    fast_idx = c.find('deps unchanged (marker match)')
    pip_idx = c.find('"$venv_py" -m pip install')
    assert fast_idx != -1 and pip_idx != -1
    assert fast_idx < pip_idx
    assert '.deps.sha256' in c
    assert 'printf \'%s\' "$req_hash" > "$marker"' in c


def test_config_merge_is_deep():
    """Issue 02/18: merge must be a recursive deep-merge, not sed surgery."""
    c = read_script('install.sh')
    assert "jq -s '.[0] * .[1]'" in c
    assert 'sed-based merge' not in c
    assert 'jq not found; skipping config.json merge' in c


def test_credentials_gated_and_restricted():
    """Issues 01/80: unmasked credentials need --restore-secrets and 0600."""
    c = read_script('install.sh')
    assert 'RESTORE_SECRETS -eq 0' in c
    assert 'use --restore-secrets to install' in c
    assert 'restrict_secret_mode' in c
    assert 'chmod 600' in c


def test_masked_mcp_force_install():
    """Issue 12: --force installs masked mcp_config placeholders (ps1 parity)."""
    c = read_script('install.sh')
    assert 'MASKED placeholders' in c


def test_usage_no_false_restore_promise():
    """Issue 19: usage must not promise automatic secret restoration."""
    c = read_script('install.sh')
    usage = c.split('EOF')[0]
    assert 'cannot be restored' in c
    assert 'Restore masked values in credentials.toml' not in usage


def test_hooks_render_windows_path():
    """Issue 16: Git Bash must pass a Windows-style home to the renderer."""
    c = read_script('install.sh')
    assert 'cygpath -w "$DEVIN_HOME")' in c
    assert 'render_home' in c


def test_pycache_excluded():
    """Issue 20 (sh): skill/doc copies must drop __pycache__/.pyc."""
    c = read_script('install.sh')
    assert 'copy_tree_clean' in c
    assert "-name '__pycache__'" in c
    assert "-name '*.pyc'" in c


def test_skip_receipt_and_summary():
    """Issue 40: degraded steps must be listed and persisted."""
    c = read_script('install.sh')
    assert 'record_skip' in c
    assert '.install-receipt.json' in c
    assert 'Skipped steps' in c


def test_cli_version_drift_notice():
    """Issue 38: runtime check against validated_cli_version."""
    c = read_script('install.sh')
    assert 'validated_cli_version' in c
    assert 'devin --version' in c


def test_single_python_resolution():
    """Issues 11/16-adjacent: one interpreter resolved once."""
    c = read_script('install.sh')
    assert 'PY="python3"' in c
    assert 'python() {' in c


def test_windows_gnu_fallback_uses_gnu_toolchain():
    """MSVC-less Windows needs the GNU toolchain, not a target-only build."""
    c = read_script('install.sh')
    assert 'rustup toolchain list' in c
    assert 'x86_64-pc-windows-gnu' in c
    assert 'cargo_cmd=(rustup run "$gnu_toolchain" cargo)' in c
    assert '--target x86_64-pc-windows-gnu' not in c


def test_rust_artifact_glob_quotes_release_dir():
    """Shellcheck SC2231: variable glob prefixes stay quoted."""
    c = read_script('install.sh')
    assert '"$rc_dir/$release_dir"/*.so' in c
    assert '"$rc_dir/$release_dir"/*.dylib' in c
    assert '"$rc_dir/$release_dir"/*.dll' in c
    assert '"$rc_dir"/$release_dir/' not in c


@requires_bash
def test_bash_syntax():
    r = subprocess.run([BASH, '-n', os.path.join(REPO_ROOT, 'install.sh')],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    assert r.returncode == 0, r.stderr


# --- functional tests ---


@requires_bash
def test_unmasked_credentials_skipped_without_flag(tmp_path):
    """Issue 01: real credentials must not install without opt-in."""
    bundle = make_bundle(tmp_path, masked_creds=False)
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    assert not (home / 'credentials.toml').exists()
    assert '--restore-secrets' in r.stdout


@requires_bash
def test_unmasked_credentials_install_with_flag_mode_600(tmp_path):
    """Issues 01/80: opt-in installs credentials with owner-only mode."""
    bundle = make_bundle(tmp_path, masked_creds=False)
    home = tmp_path / 'home'
    r = run_install(bundle, home, '--restore-secrets')
    assert r.returncode == 0, r.stderr
    creds = home / 'credentials.toml'
    assert creds.exists()
    assert 'real-key-123' in creds.read_text(encoding="utf-8")
    if sys.platform != 'win32':
        mode = stat.S_IMODE(os.stat(creds).st_mode)
        assert mode == 0o600, oct(mode)


@requires_bash
def test_masked_mcp_skipped_then_force_installed(tmp_path):
    """Issue 12: masked mcp_config skips by default, installs with --force."""
    bundle = make_bundle(tmp_path, masked_mcp=True)
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0
    assert not (home / 'mcp_config.json').exists()
    r = run_install(bundle, home, '--force')
    assert r.returncode == 0
    assert (home / 'mcp_config.json').exists()
    assert 'MASKED' in (home / 'mcp_config.json').read_text(encoding="utf-8")


@requires_bash
def test_backup_directory_contains_files(tmp_path):
    """Issue 05: --backup of a skill dir copies contents, not an empty dir."""
    bundle = make_bundle(tmp_path)
    home = tmp_path / 'home'
    assert run_install(bundle, home).returncode == 0
    # Diverge the installed skill, then force+backup.
    (home / 'skills' / 'demo' / 'extra.txt').write_text('local', encoding="utf-8")
    r = run_install(bundle, home, '--force', '--backup')
    assert r.returncode == 0, r.stderr
    backups = list(home.glob('skills/demo.backup.*'))
    assert backups, 'no directory backup created'
    assert (backups[0] / 'SKILL.md').exists()


@requires_bash
def test_extension_payload_copy_and_backup_exclude_runtime_trees(tmp_path):
    """Issue 731: extension payload copies/backups omit regenerable trees."""
    bundle = make_bundle(tmp_path)
    ext = bundle / 'extensions' / 'demoext'
    (ext / '.venv').mkdir(parents=True)
    (ext / 'target').mkdir()
    (ext / '__pycache__').mkdir()
    (ext / 'wrapper.py').write_text('x = 1\n', encoding='utf-8')
    (ext / '.venv' / 'junk.py').write_text('venv = True\n', encoding='utf-8')
    (ext / 'target' / 'build.o').write_bytes(b'obj')
    (ext / '__pycache__' / 'wrapper.cpython-311.pyc').write_bytes(b'pyc')
    (ext / 'empty-payload-dir').mkdir()
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    installed = home / 'extensions' / 'demoext'
    assert (installed / 'wrapper.py').exists()
    assert (installed / 'empty-payload-dir').is_dir()
    assert not (installed / '.venv').exists()
    assert not (installed / 'target').exists()
    assert not (installed / '__pycache__').exists()

    def add_local_divergence():
        (installed / 'local.txt').write_text('local\n', encoding='utf-8')
        (installed / '.venv').mkdir(exist_ok=True)
        (installed / '.venv' / 'junk.py').write_text('venv = True\n', encoding='utf-8')
        (installed / 'target').mkdir(exist_ok=True)
        (installed / 'target' / 'build.o').write_bytes(b'obj')
        (installed / '__pycache__').mkdir(exist_ok=True)
        (installed / '__pycache__' / 'wrapper.cpython-311.pyc').write_bytes(b'pyc')

    add_local_divergence()
    r = run_install(bundle, home, '--force')
    assert r.returncode == 0, r.stderr
    assert not list(home.glob('extensions/demoext.backup.*'))

    add_local_divergence()
    r = run_install(bundle, home, '--force', '--backup')
    assert r.returncode == 0, r.stderr
    backups = list(home.glob('extensions/demoext.backup.*'))
    assert backups, 'no extension backup created'
    backup = backups[0]
    assert (backup / 'wrapper.py').exists()
    assert (backup / 'local.txt').exists()
    assert (backup / 'empty-payload-dir').is_dir()
    assert not (backup / '.venv').exists()
    assert not (backup / 'target').exists()
    assert not (backup / '__pycache__').exists()


@requires_bash
def test_warm_install_skips_pip_when_deps_marker_matches(tmp_path):
    """Issue 731: a second install reuses a marker-current extension venv."""
    bundle = make_bundle(tmp_path)
    ext = bundle / 'extensions' / 'demoext'
    ext.mkdir(parents=True)
    req_text = 'demo-dep==1.0\n'
    (ext / 'requirements.txt').write_bytes(req_text.encode('utf-8'))
    (ext / 'wrapper.py').write_text('x = 1\n', encoding='utf-8')
    fake_bin = tmp_path / 'fake-bin'
    fake_bin.mkdir()
    fake_python = fake_bin / 'python3'
    fake_python.write_text(
        '#!/usr/bin/env bash\n'
        'if [[ "${1:-}" == "-m" && "${2:-}" == "venv" ]]; then\n'
        '  mkdir -p "$3/bin"\n'
        '  cat > "$3/bin/python" <<\'EOF\'\n'
        '#!/usr/bin/env bash\n'
        'printf \'%s\\n\' "$*" >> "$FAKE_PIP_LOG"\n'
        'exit 0\n'
        'EOF\n'
        '  chmod +x "$3/bin/python"\n'
        '  exit 0\n'
        'fi\n'
        'if [[ "${1:-}" == "-c" ]]; then\n'
        '  cat\n'
        '  exit 0\n'
        'fi\n'
        'exit 0\n',
        encoding='utf-8')
    os.chmod(fake_python, 0o755)
    pip_log = tmp_path / 'pip.log'
    env_extra = {
        'PATH': str(fake_bin) + os.pathsep + path_without_devin(os.environ.get('PATH', '')),
        'FAKE_PIP_LOG': str(pip_log),
    }
    home = tmp_path / 'home'
    first = run_install(bundle, home, env_extra=env_extra)
    assert first.returncode == 0, first.stderr
    marker = home / 'extensions' / 'demoext' / '.venv' / '.deps.sha256'
    assert marker.exists()
    want_hash = hashlib.sha256(req_text.encode('utf-8')).hexdigest()
    assert marker.read_text(encoding='utf-8') == want_hash
    first_lines = pip_log.read_text(encoding='utf-8').splitlines()
    assert len(first_lines) == 1

    second = run_install(bundle, home, env_extra=env_extra)
    assert second.returncode == 0, second.stderr
    assert 'deps unchanged (marker match)' in second.stdout
    assert pip_log.read_text(encoding='utf-8').splitlines() == first_lines


@requires_bash
def test_payload_update_preserves_reusable_venv_when_requirements_match(tmp_path):
    """Payload replacement must not discard a marker-current reusable venv."""
    bundle = make_bundle(tmp_path)
    req_text = 'demo-dep==1.0\n'
    ext = add_ext_with_requirements(bundle, req_text=req_text)
    env_extra, pip_log = make_fake_python(tmp_path)
    home = tmp_path / 'home'
    first = run_install(bundle, home, env_extra=env_extra)
    assert first.returncode == 0, first.stderr
    installed = home / 'extensions' / 'demoext'
    sentinel = installed / '.venv' / 'sentinel.txt'
    sentinel.write_text('reuse me\n', encoding='utf-8')
    first_lines = pip_log.read_text(encoding='utf-8').splitlines()
    assert len(first_lines) == 1

    ext.joinpath('wrapper.py').write_text('x = 2\n', encoding='utf-8')
    second = run_install(bundle, home, '--force', env_extra=env_extra)
    assert second.returncode == 0, second.stderr
    assert (installed / 'wrapper.py').read_text(encoding='utf-8') == 'x = 2\n'
    assert sentinel.read_text(encoding='utf-8') == 'reuse me\n'
    assert pip_log.read_text(encoding='utf-8').splitlines() == first_lines


@requires_bash
def test_payload_update_discards_stale_venv_when_requirements_change(tmp_path):
    """The reuse distinction is keyed to the incoming requirements hash."""
    bundle = make_bundle(tmp_path)
    ext = add_ext_with_requirements(bundle, req_text='demo-dep==1.0\n')
    env_extra, pip_log = make_fake_python(tmp_path)
    home = tmp_path / 'home'
    first = run_install(bundle, home, env_extra=env_extra)
    assert first.returncode == 0, first.stderr
    installed = home / 'extensions' / 'demoext'
    sentinel = installed / '.venv' / 'sentinel.txt'
    sentinel.write_text('stale\n', encoding='utf-8')

    ext.joinpath('requirements.txt').write_bytes(b'demo-dep==2.0\n')
    second = run_install(bundle, home, '--force', env_extra=env_extra)
    assert second.returncode == 0, second.stderr
    assert not sentinel.exists()
    marker = installed / '.venv' / '.deps.sha256'
    want_hash = hashlib.sha256(b'demo-dep==2.0\n').hexdigest()
    assert marker.read_text(encoding='utf-8') == want_hash
    assert len(pip_log.read_text(encoding='utf-8').splitlines()) == 2


@requires_bash
def test_warm_install_accepts_uppercase_deps_marker(tmp_path):
    """Markers written by the PowerShell installer remain reusable in bash."""
    bundle = make_bundle(tmp_path)
    req_text = 'demo-dep==1.0\n'
    add_ext_with_requirements(bundle, req_text=req_text)
    env_extra, pip_log = make_fake_python(tmp_path)
    home = tmp_path / 'home'
    first = run_install(bundle, home, env_extra=env_extra)
    assert first.returncode == 0, first.stderr
    marker = home / 'extensions' / 'demoext' / '.venv' / '.deps.sha256'
    lower = hashlib.sha256(req_text.encode('utf-8')).hexdigest()
    marker.write_text(lower.upper(), encoding='utf-8')
    first_lines = pip_log.read_text(encoding='utf-8').splitlines()

    second = run_install(bundle, home, env_extra=env_extra)
    assert second.returncode == 0, second.stderr
    assert 'deps unchanged (marker match)' in second.stdout
    assert pip_log.read_text(encoding='utf-8').splitlines() == first_lines


@requires_bash
def test_sibling_backup_dirs_are_not_dependency_install_targets(tmp_path):
    """A demoext.backup.* sibling is never venv-mutated on warm installs."""
    bundle = make_bundle(tmp_path)
    ext = add_ext_with_requirements(bundle)
    env_extra, pip_log = make_fake_python(tmp_path)
    home = tmp_path / 'home'
    first = run_install(bundle, home, env_extra=env_extra)
    assert first.returncode == 0, first.stderr
    first_lines = pip_log.read_text(encoding='utf-8').splitlines()
    assert len(first_lines) == 1

    ext.joinpath('wrapper.py').write_text('x = 2\n', encoding='utf-8')
    second = run_install(bundle, home, '--force', '--backup', env_extra=env_extra)
    assert second.returncode == 0, second.stderr
    backups = list((home / 'extensions').glob('demoext.backup.*'))
    assert backups, 'no sibling extension backup created'
    for backup in backups:
        assert (backup / 'requirements.txt').exists()
        assert not (backup / '.venv').exists(), backup
    assert pip_log.read_text(encoding='utf-8').splitlines() == first_lines

    third = run_install(bundle, home, env_extra=env_extra)
    assert third.returncode == 0, third.stderr
    for backup in backups:
        assert not (backup / '.venv').exists(), backup
    assert pip_log.read_text(encoding='utf-8').splitlines() == first_lines


def test_extension_payload_copy_is_portable_nontar_and_prunes_root_recon():
    """BSD/GNU tar exclusion differences must not decide payload contents."""
    c = read_script('install.sh')
    helper = shell_function_block(c, 'copy_ext_payload')
    assert 'tar -C' not in helper
    assert '-print0' in helper
    assert "-path './recon/*.jsonl'" in helper
    assert "-path '*/recon/*.jsonl'" in helper


@requires_bash
def test_pycache_not_installed(tmp_path):
    """Issue 20: __pycache__ in bundle skills must not reach the target."""
    bundle = make_bundle(tmp_path)
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    assert not (home / 'skills' / 'demo' / 'scripts' / '__pycache__').exists()


@requires_bash
def test_install_receipt_written(tmp_path):
    """Issue 40: a durable record of the install is written."""
    bundle = make_bundle(tmp_path)
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    receipt = home / '.install-receipt.json'
    assert receipt.exists()
    data = json.loads(receipt.read_text(encoding="utf-8"))
    assert isinstance(data['skipped'], list)
    # masked creds + masked mcp must appear as recorded skips
    assert any('credentials.toml' in s for s in data['skipped'])


@requires_bash
def test_jq_deep_merge_preserves_local_keys(tmp_path):
    """Issue 02: local-only config keys survive the merge."""
    if shutil.which('jq') is None:
        pytest.skip('jq not installed')
    bundle = make_bundle(tmp_path)
    home = tmp_path / 'home'
    (home).mkdir(parents=True)
    (home / 'config.json').write_text(
        json.dumps({'org_id': 'real-org', 'theme': 'dark',
                    'devin': {'org_id': 'real-devin-org'}}),
        encoding='utf-8')
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    merged = json.loads((home / 'config.json').read_text(encoding='utf-8-sig'))
    assert merged['theme'] == 'dark'
    assert merged['org_id'] == 'real-org'
    assert merged['devin']['org_id'] == 'real-devin-org'
    assert merged['auto_update'] is True


@requires_bash
def test_installer_copies_managed_readme(tmp_path):
    """README.md is install-ledger managed; fresh installs must not omit it."""
    bundle = make_bundle(tmp_path)
    (bundle / 'README.md').write_text('# bundle readme\n', encoding='utf-8')
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    assert (home / 'README.md').read_text(encoding='utf-8') == '# bundle readme\n'


@requires_bash
def test_design_upstream_snapshot_not_installed(tmp_path):
    """Runtime design data installs; the source-only upstream snapshot does not."""
    bundle = make_bundle(tmp_path)
    data = bundle / 'extensions' / 'design-intelligence' / 'data'
    data.mkdir(parents=True)
    (data / 'icons.csv').write_text('Category,Icon Name\nui,check\n', encoding='utf-8')
    (data / 'phosphor-icons-upstream.json').write_text('{"source_only":true}\n', encoding='utf-8')
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    installed = home / 'extensions' / 'design-intelligence' / 'data'
    assert (installed / 'icons.csv').exists()
    assert not (installed / 'phosphor-icons-upstream.json').exists()


@requires_bash
def test_historical_plans_install_whitelist_and_stay_unchanged(tmp_path):
    """Referenced plans install; unreferenced history is omitted without perpetual drift."""
    bundle = make_bundle(tmp_path)
    plans = bundle / '.devin' / 'plans'
    plans.mkdir(parents=True)
    keep = [
        '2026-09-22-laya-frentes-de-acao.md',
        '2026-09-28-project-orchestrator.prompt.md',
        '2026-10-15-adequacao-devin-cli-3000.11.92.md',
        '2026-11-26-video-self-improvement.md',
    ]
    for name in keep:
        (plans / name).write_text('# keep\n', encoding='utf-8')
    (plans / '2020-01-01-unreferenced-history.md').write_text('# omit\n', encoding='utf-8')
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    installed = home / 'docs' / 'plans'
    for name in keep:
        assert (installed / name).exists(), name
    assert not (installed / '2020-01-01-unreferenced-history.md').exists()
    second = run_install(bundle, home)
    assert second.returncode == 0, second.stderr
    assert 'docs/plans (unchanged)' in second.stdout


@requires_bash
def test_ignored_extension_cache_and_recon_payloads_not_installed(tmp_path):
    """Ignored local caches/probe captures are not runtime payload."""
    bundle = make_bundle(tmp_path)
    asr_cache = bundle / 'extensions' / 'asr' / '_cache'
    asr_cache.mkdir(parents=True)
    (asr_cache / 'ggml-small.bin').write_bytes(b'cache')
    (bundle / 'extensions' / 'asr' / 'wrapper.py').write_text('x = 1\n', encoding='utf-8')
    recon = bundle / 'extensions' / 'api-bridge' / 'recon'
    recon.mkdir(parents=True)
    (recon / 'forward-test.jsonl').write_text('{}\n', encoding='utf-8')
    (recon / 'capture.py').write_text('x = 1\n', encoding='utf-8')
    home = tmp_path / 'home'
    r = run_install(bundle, home)
    assert r.returncode == 0, r.stderr
    assert (home / 'extensions' / 'asr' / 'wrapper.py').exists()
    assert not (home / 'extensions' / 'asr' / '_cache' / 'ggml-small.bin').exists()
    assert (home / 'extensions' / 'api-bridge' / 'recon' / 'capture.py').exists()
    assert not (home / 'extensions' / 'api-bridge' / 'recon' / 'forward-test.jsonl').exists()
    second = run_install(bundle, home)
    assert second.returncode == 0, second.stderr
    assert 'extensions/asr (unchanged)' in second.stdout
    assert 'extensions/api-bridge (unchanged)' in second.stdout



def _run_splice(tmp_path, scenario_body, inject_cp=True):
    content = read_script('install.sh')
    fns = '\n'.join(shell_function_block(content, name) for name in (
        'copy_ext_payload', 'replace_ext_payload',
        'venv_reusable_for_requirements'))
    cp_override = (
        'cp() {\n'
        '  for a in "$@"; do case "$a" in *poisoned*) return 1;; esac; done\n'
        '  command cp "$@"\n'
        '}\n') if inject_cp else ''
    script = tmp_path / 'harness.sh'
    script.write_text(
        'set -uo pipefail\n' + fns + '\n' + cp_override + '\n' + scenario_body,
        encoding='utf-8')
    return subprocess.run(
        [BASH, str(script)], capture_output=True, text=True,
        encoding='utf-8', errors='replace', timeout=60)


@requires_bash
def test_copy_ext_payload_mid_loop_failure_propagates(tmp_path):
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'ok.txt').write_text('ok\n', encoding='utf-8')
    (src / 'poisoned.txt').write_text('boom\n', encoding='utf-8')
    dst = tmp_path / 'dst'
    posix = lambda p: str(p).replace('\\', '/')
    proc = _run_splice(
        tmp_path,
        'copy_ext_payload "%s" "%s"\necho fn_rc=$?\n' % (posix(src), posix(dst)))
    assert 'fn_rc=1' in proc.stdout, proc.stdout + proc.stderr


@requires_bash
def test_replace_ext_payload_copy_failure_keeps_original(tmp_path):
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'updated.txt').write_text('new\n', encoding='utf-8')
    (src / 'poisoned.txt').write_text('boom\n', encoding='utf-8')
    dst = tmp_path / 'parent' / 'demoext'
    dst.mkdir(parents=True)
    (dst / 'original.txt').write_text('old\n', encoding='utf-8')
    posix = lambda p: str(p).replace('\\', '/')
    proc = _run_splice(
        tmp_path,
        'if replace_ext_payload "%s" "%s"; then echo replace_rc=0; else echo replace_rc=1; fi\n'
        'ls "%s"\n' % (posix(src), posix(dst), posix(dst)))
    assert 'replace_rc=1' in proc.stdout, proc.stdout + proc.stderr
    assert (dst / 'original.txt').read_text(encoding='utf-8') == 'old\n'
    assert not (dst / 'updated.txt').exists()
    leftovers = [p for p in dst.parent.iterdir() if '.new.' in p.name]
    assert leftovers == []


@requires_bash
def test_replace_ext_payload_clean_copy_swaps_payload(tmp_path):
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'updated.txt').write_text('new\n', encoding='utf-8')
    dst = tmp_path / 'parent' / 'demoext'
    dst.mkdir(parents=True)
    (dst / 'original.txt').write_text('old\n', encoding='utf-8')
    posix = lambda p: str(p).replace('\\', '/')
    proc = _run_splice(
        tmp_path,
        'if replace_ext_payload "%s" "%s"; then echo replace_rc=0; else echo replace_rc=1; fi\n'
        % (posix(src), posix(dst)),
        inject_cp=False)
    assert 'replace_rc=0' in proc.stdout, proc.stdout + proc.stderr
    assert (dst / 'updated.txt').read_text(encoding='utf-8') == 'new\n'
    assert not (dst / 'original.txt').exists()
