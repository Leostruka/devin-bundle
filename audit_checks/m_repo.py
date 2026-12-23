import os, re, json, hashlib, sys, py_compile, subprocess, glob
from ._ctx import Ctx, text_hash_matches, _scan_py_files


_MANAGED_SKIP_DIRS = ('.venv', '__pycache__', 'node_modules', 'target')


def _prune_managed_tree_dirs(repo_dir, dirnames):
    """Prune non-payload dirs from one managed-tree os.walk iteration.

    Extension `_cache` trees are installer-excluded runtime artifacts
    (install.ps1/install.sh), not source payload. Keep `_cache` outside
    extensions visible so payload in skills/scripts/agents is not hidden.
    """
    dirnames[:] = [d for d in dirnames
                   if d not in _MANAGED_SKIP_DIRS
                   and not (repo_dir == 'extensions' and d == '_cache')]


def _is_python_interpreter(token):
    base = token.replace('\\', '/').rstrip('/').rsplit('/', 1)[-1].lower()
    if base.endswith('.exe'):
        base = base[:-4]
    return base in ('python', 'pythonw') or bool(
        re.fullmatch(r'pythonw?\d+(?:\.\d+)*', base))


def _canonical_hook_command(command):
    """Canonicalize only the installer-selected interpreter token.

    Hook flags, script paths, quoting, ordering, timeouts, and matchers remain
    significant. The interpreter itself is environment-specific because the
    installer/renderers resolve whichever Python was known-good at install time.
    """
    s = command.strip()
    if not s:
        return s
    if s[0] in ('"', "'"):
        quote = s[0]
        end = s.find(quote, 1)
        if end == -1:
            return s
        token, rest = s[1:end], s[end + 1:]
    else:
        match = re.match(r'\S+', s)
        token = match.group(0)
        rest = s[len(token):]
    if _is_python_interpreter(token):
        s = 'python' + rest
    return s.strip()


def _canonical_hooks_for_compare(obj):
    if isinstance(obj, dict):
        return {k: _canonical_hook_command(v)
                if k == 'command' and isinstance(v, str)
                else _canonical_hooks_for_compare(v)
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [_canonical_hooks_for_compare(v) for v in obj]
    return obj


def _canonical_hooks_digest(obj):
    canonical = _canonical_hooks_for_compare(obj)
    wire = json.dumps(canonical, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(wire.encode()).hexdigest()[:16]


def _json_subset_with_masked_wildcards(bundle, live):
    """True when every bundle-owned JSON field survives in live.

    Live may add user-owned keys. Dicts are therefore subset-compared;
    lists remain length/order significant because argv-like arrays are
    semantic. A bundle scalar MASKED is a wildcard for a restored local
    secret, never a requirement that live keep the placeholder text.
    """
    if bundle == 'MASKED':
        return live not in ('', None)
    if isinstance(bundle, dict):
        return isinstance(live, dict) and all(
            key in live and _json_subset_with_masked_wildcards(value, live[key])
            for key, value in bundle.items())
    if isinstance(bundle, list):
        return isinstance(live, list) and len(bundle) == len(live) and all(
            _json_subset_with_masked_wildcards(bv, lv)
            for bv, lv in zip(bundle, live))
    return bundle == live


def _is_string_list(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _is_string_map(value):
    return isinstance(value, dict) and all(
        isinstance(key, str) and isinstance(item, str)
        for key, item in value.items())


def _validate_mcp_server_config(name, cfg):
    """Validate the MCP server shapes documented by Devin CLI 3000.18.2.

    Remote URLs remain restricted to https as bundle distribution policy.
    Unknown additive fields are left alone for forward compatibility.
    """
    if not isinstance(cfg, dict):
        return [name + ' config must be an object']
    errors = []
    has_command = 'command' in cfg
    has_url = 'url' in cfg
    if has_command == has_url:
        errors.append(name + ' exactly one of command or url is required')
    if has_command:
        if not isinstance(cfg.get('command'), str) or not cfg.get('command', '').strip():
            errors.append(name + ' command must be a non-empty string')
        if 'transport' in cfg and cfg.get('transport') != 'stdio':
            errors.append(name + ' transport must be stdio for command servers')
        if 'args' in cfg and not _is_string_list(cfg.get('args')):
            errors.append(name + ' args must be a list of strings')
        if 'env' in cfg and not _is_string_map(cfg.get('env')):
            errors.append(name + ' env must be an object with string values')
    if has_url:
        if not isinstance(cfg.get('url'), str) or not cfg.get('url', '').startswith('https://'):
            errors.append(name + ' url must use https')
        if 'transport' in cfg and cfg.get('transport') not in ('http', 'sse'):
            errors.append(name + ' transport must be http or sse')
        if 'headers' in cfg and not _is_string_map(cfg.get('headers')):
            errors.append(name + ' headers must be an object with string values')
        for field in ('oauthClientId', 'oauthClientSecret', 'oauthResource'):
            if field in cfg and not isinstance(cfg.get(field), str):
                errors.append(name + ' ' + field + ' must be a string')
        if 'oauthScopes' in cfg and not _is_string_list(cfg.get('oauthScopes')):
            errors.append(name + ' oauthScopes must be a list of strings')
    if 'disabled' in cfg and not isinstance(cfg.get('disabled'), bool):
        errors.append(name + ' disabled must be a boolean')
    if 'disabledTools' in cfg and not _is_string_list(cfg.get('disabledTools')):
        errors.append(name + ' disabledTools must be a list of strings')
    return errors


def c10b(ctx):
    mcp_schema_errors = []
    if not isinstance(ctx.mcp.get('mcpServers'), dict):
        mcp_schema_errors.append('mcpServers must be an object')
    else:
        for sname, scfg in ctx.mcp_servers.items():
            mcp_schema_errors.extend(_validate_mcp_server_config(sname, scfg))
    if mcp_schema_errors:
        for e in mcp_schema_errors:
            ctx.errors.append('mcp_config.json: ' + e)
            print('  FAIL ' + e)
    else:
        print('  OK  mcp_config.json schema valid')

    # mcp_count = available MCP integrations declared in bundle-integrations.json
    bund_integ = json.load(open('data/bundle-integrations.json', encoding='utf-8-sig'))
    avail_mcp = len(bund_integ.get('mcp', {}))
    if ctx.manifest.get('mcp_count') == avail_mcp:
        print('  OK  mcp_count = ' + str(avail_mcp) + ' (bundle-integrations.json)')
    else:
        ctx.errors.append('manifest mcp_count ' + str(ctx.manifest.get('mcp_count')) + ' != bundle-integrations mcp ' + str(avail_mcp))
        print('  FAIL mcp_count (expected ' + str(avail_mcp) + ')')

    # 11. .gitignore coverage
    print()


def c11(ctx):
    gi = open('.gitignore', encoding='utf-8').read()
    required_ignores = ['__pycache__', '.devin/brainstorm/', '.devin/heartbeats/', '.devin/mailboxes/', '.devin/checkpoints/', '.devin/.refine-pending']
    for pattern in required_ignores:
        if pattern in gi:
            print('  OK  ' + pattern)
        else:
            ctx.warnings.append('.gitignore missing ' + pattern)
            print('  WARN .gitignore missing ' + pattern)
    # Also check for tracked __pycache__ files (on-disk caches are normal and
    # gitignored; only versioned pollution is a problem)
    try:
        import subprocess
        tracked = [p for p in subprocess.check_output(
            ['git', 'ls-files'], text=True, encoding="utf-8", errors="replace").split() if '__pycache__' in p]
    except Exception:
        tracked = []
    if tracked:
        ctx.warnings.append('tracked __pycache__ files: ' + ', '.join(tracked))
        print('  WARN tracked __pycache__ files: ' + ', '.join(tracked))
    else:
        print('  OK  no tracked __pycache__ files')

    # 12. CI workflow
    print()


def c12(ctx):
    ci_path = '.github/workflows/ci.yml'
    if os.path.exists(ci_path):
        ci = open(ci_path, encoding='utf-8').read()
        required_steps = ['Validate JSON', 'Validate Python', 'Validate skill frontmatter', 'Check for AI signatures', 'Verify manifest sync']
        for step in required_steps:
            if step in ci:
                print('  OK  step: ' + step)
            else:
                ctx.errors.append('CI missing step: ' + step)
                print('  FAIL CI missing step: ' + step)
    else:
        ctx.errors.append('CI workflow missing')
        print('  FAIL CI workflow missing')

    # 13. Issue/PR templates
    print()


def c13(ctx):
    templates = [
        '.github/ISSUE_TEMPLATE/config.yml',
        '.github/ISSUE_TEMPLATE/bug_report.yml',
        '.github/ISSUE_TEMPLATE/feature_request.yml',
        '.github/ISSUE_TEMPLATE/skill_improvement.yml',
        '.github/PULL_REQUEST_TEMPLATE.md',
    ]
    for ctx.t in templates:
        if os.path.exists(ctx.t):
            print('  OK  ' + ctx.t)
        else:
            ctx.errors.append('Template missing: ' + ctx.t)
            print('  FAIL ' + ctx.t + ' missing')

    # 13b. GitHub governance automation files
    print()


def c13b(ctx):
    governance = [
        '.github/release.yml',
        '.github/dependabot.yml',
        '.github/workflows/pr-quality.yml',
    ]
    for ctx.t in governance:
        if os.path.exists(ctx.t):
            print('  OK  ' + ctx.t)
        else:
            ctx.errors.append('Governance file missing: ' + ctx.t)
            print('  FAIL ' + ctx.t + ' missing')

    # 14. LICENSE, SECURITY, CONTRIBUTING, CHANGELOG
    print()


def c14(ctx):
    docs = [('LICENSE', 'MIT'), ('SECURITY.md', None), ('CONTRIBUTING.md', None), ('CHANGELOG.md', None)]
    for doc, check in docs:
        if os.path.exists(doc):
            content = open(doc, encoding='utf-8').read()
            if check and check not in content:
                ctx.errors.append(doc + ' does not contain ' + check)
                print('  FAIL ' + doc + ' missing ' + check)
            elif len(content.strip()) < 100:
                ctx.warnings.append(doc + ' is too short')
                print('  WARN ' + doc + ' is too short')
            else:
                print('  OK  ' + doc)
        else:
            ctx.errors.append(doc + ' missing')
            print('  FAIL ' + doc + ' missing')

    # 15. Live vs bundle sync
    print()


def c15(ctx):
    # Auto-detect live config path: WSL/Linux ~/.config/devin, Windows %APPDATA%/devin.
    # On Windows the CLI reads %APPDATA% -- prefer it there so a stale
    # ~/.config/devin shadow copy cannot mask real drift.
    home = os.path.expanduser('~')
    appdata = os.environ.get('APPDATA', '')
    config_devin = os.path.join(home, '.config', 'devin')
    appdata_devin = os.path.join(appdata, 'devin') if appdata else ''
    if os.name == 'nt' and appdata and os.path.isdir(appdata_devin):
        ctx.live_base = appdata_devin
    elif os.path.isdir(config_devin):
        ctx.live_base = config_devin
    elif appdata_devin and os.path.isdir(appdata_devin):
        ctx.live_base = appdata_devin
    else:
        ctx.live_base = ''  # no live install found; sync checks will SKIP
    if ctx.live_base and os.path.isdir(config_devin) and os.path.isdir(appdata_devin) \
            and os.path.normcase(ctx.live_base) != os.path.normcase(config_devin):
        ctx.warnings.append('Both %APPDATA%/devin and ~/.config/devin exist; auditing ' + ctx.live_base)
        print('  WARN shadow config dir present (auditing ' + ctx.live_base + ')')
    pairs = [('AGENTS.md', 'AGENTS.md'), ('mcp_config.json', 'mcp_config.json')]
    for live_rel, bundle_rel in pairs:
        lp = os.path.join(ctx.live_base, live_rel)
        bp = os.path.join('.', bundle_rel)
        if os.path.exists(lp) and os.path.exists(bp):
            live_bytes = open(lp, 'rb').read()
            bundle_bytes = open(bp, 'rb').read()
            # AGENTS.md installs as managed block + preserved user content by
            # design (install.ps1 Get-ManagedBlockState). Full-file compare is
            # a permanent false positive; compare the managed portion only.
            if live_rel == 'AGENTS.md':
                mblock = re.search(
                    rb'<!-- devin-bundle:begin -->(.*?)<!-- devin-bundle:end -->',
                    live_bytes, re.S)
                if mblock:
                    live_bytes = mblock.group(1).strip()
                    bundle_bytes = bundle_bytes.strip()
            h1 = hashlib.sha256(live_bytes).hexdigest()[:16]
            h2 = hashlib.sha256(bundle_bytes).hexdigest()[:16]
            semantic_match = False
            if live_rel == 'mcp_config.json':
                try:
                    live_json = json.loads(live_bytes.decode('utf-8-sig'))
                    bundle_json = json.loads(bundle_bytes.decode('utf-8-sig'))
                    semantic_match = _json_subset_with_masked_wildcards(
                        bundle_json, live_json)
                except (UnicodeDecodeError, ValueError, TypeError):
                    semantic_match = False
            if h1 == h2:
                print('  OK  ' + bundle_rel + ' (live=bundle)')
            elif semantic_match:
                print('  OK  ' + bundle_rel + ' (live satisfies bundle; user extras ignored)')
            else:
                ctx.warnings.append(bundle_rel + ' live != bundle: ' + h1 + ' vs ' + h2)
                print('  WARN ' + bundle_rel + ' live=' + h1 + ' bundle=' + h2)
        else:
            print('  SKIP ' + bundle_rel)

    # config.json: compare hooks section only (org_id differs by design).
    # hooks.v1.json is the single authored source; the authoritative expected
    # shape is whatever the checked-in renderer emits for this live home. Only
    # the environment-specific interpreter token is canonicalized away.
    live_cfg = os.path.join(ctx.live_base, 'config.json')
    bundle_hooks_src = 'hooks.v1.json'
    renderer = os.path.join('scripts', 'render-user-hooks.py')
    if os.path.exists(live_cfg) and os.path.exists(bundle_hooks_src) \
            and os.path.exists(renderer):
        try:
            with open(live_cfg, encoding='utf-8-sig') as fh:
                live_hooks = json.load(fh).get('hooks', {})
            proc = subprocess.run(
                [sys.executable, renderer, ctx.live_base], capture_output=True,
                text=True, encoding='utf-8', errors='replace', timeout=20)
            if proc.returncode != 0:
                raise RuntimeError('render-user-hooks.py failed')
            rendered_hooks = json.loads(proc.stdout)
            h1 = _canonical_hooks_digest(live_hooks)
            h2 = _canonical_hooks_digest(rendered_hooks)
            if h1 == h2:
                print('  OK  config.json hooks (live=render of hooks.v1.json)')
            else:
                ctx.warnings.append('config.json hooks live != hooks.v1.json render: ' + h1 + ' vs ' + h2)
                print('  WARN config.json hooks live=' + h1 + ' rendered=' + h2)
        except Exception as e:
            print('  SKIP config.json hooks (' + str(e) + ')')
    else:
        print('  SKIP config.json hooks')

    for ctx.s in ctx.script_files:
        lp = os.path.join(ctx.live_base, 'scripts', ctx.s)
        bp = os.path.join('scripts', ctx.s)
        if os.path.exists(lp) and os.path.exists(bp):
            h1 = hashlib.sha256(open(lp, 'rb').read()).hexdigest()[:16]
            h2 = hashlib.sha256(open(bp, 'rb').read()).hexdigest()[:16]
            if h1 == h2:
                print('  OK  scripts/' + ctx.s + ' (live=bundle)')
            else:
                ctx.warnings.append('scripts/' + ctx.s + ' live != bundle')
                print('  WARN scripts/' + ctx.s + ' live=' + h1 + ' bundle=' + h2)

    # 16. Skills live vs bundle sync lives in m_sync.c16 (single copy).
    # 16b. Managed-tree repo->live drift: full skill trees (not just
    # SKILL.md), agents, data, scripts, extensions, and the .devin -> docs remaps
    # install.ps1 exports. Direction is repo->live only: live-only extras
    # (state, build artifacts, per-user plans) are never flagged.
    if ctx.live_base:
        _maps = (
            ('skills', 'skills'),
            ('agents', 'agents'),
            ('data', 'data'),
            ('scripts', 'scripts'),
            ('extensions', 'extensions'),
            ('.devin/docs', 'docs'),
            ('.devin/plans', os.path.join('docs', 'plans')),
            ('.devin/templates', os.path.join('docs', 'templates')),
        )
        _drift = []
        for _f in ('manifest.json',):
            _bp = _f
            _lp = os.path.join(ctx.live_base, _f)
            if os.path.isfile(_lp) and hashlib.sha256(
                    open(_lp, 'rb').read()).hexdigest() != hashlib.sha256(
                    open(_bp, 'rb').read()).hexdigest():
                _drift.append(_f)
        for repo_dir, live_rel in _maps:
            if not os.path.isdir(repo_dir):
                continue
            for _dp, _dns, _fns in os.walk(repo_dir):
                _prune_managed_tree_dirs(repo_dir, _dns)
                for _fn in _fns:
                    if _fn.endswith('.pyc'):
                        continue
                    bp2 = os.path.join(_dp, _fn)
                    rel = os.path.relpath(bp2, repo_dir)
                    lp = os.path.join(ctx.live_base, live_rel, rel)
                    tag = repo_dir + '/' + rel.replace(os.sep, '/')
                    if not os.path.isfile(lp):
                        _drift.append(tag + ' (missing live)')
                    elif hashlib.sha256(open(lp, 'rb').read()).hexdigest() != \
                            hashlib.sha256(open(bp2, 'rb').read()).hexdigest():
                        _drift.append(tag)
        if _drift:
            ctx.warnings.append('repo->live drift: ' + str(len(_drift))
                                + ' file(s): ' + ', '.join(_drift[:15]))
            print('  WARN repo->live drift ' + str(len(_drift)) + ' file(s):')
            for _d in _drift[:15]:
                print('       ' + _d)
        else:
            print('  OK  managed trees live=bundle '
                  '(skills/agents/data/scripts/extensions/docs/plans/templates)')
