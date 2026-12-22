import os, re, json, hashlib, sys, py_compile, subprocess, glob
from ._ctx import Ctx, text_hash_matches, _scan_py_files, _py_source, _py_ast, _py_nodes, _py_walk


def c29(ctx):
    mg_content = ''
    mg_path = '.devin/docs/MODEL-GUIDE.md'
    if os.path.exists(mg_path):
        with open(mg_path, encoding='utf-8') as fh:
            mg_content = fh.read()
    mg_refs = set(re.findall(r'arXiv:(\d{4}\.\d{4,5})', mg_content))
    code_arxiv_refs = set()
    for scan_dir in ('scripts', 'tests'):
        for root, dirs, files in os.walk(scan_dir):
            if '.git' in root or '__pycache__' in root:
                continue
            for sf in files:
                if not sf.endswith('.py'):
                    continue
                with open(os.path.join(root, sf), encoding='utf-8') as fh:
                    code_arxiv_refs.update(re.findall(r'arXiv:(\d{4}\.\d{4,5})', fh.read()))
    unverified = code_arxiv_refs - mg_refs
    if unverified:
        ctx.errors.append('arXiv refs in scripts/tests not in MODEL-GUIDE source table: ' + ', '.join(sorted(unverified)))
        print('  FAIL ' + str(len(unverified)) + ' unverified refs: ' + ', '.join(sorted(unverified)))
    else:
        print('  OK  all ' + str(len(code_arxiv_refs)) + ' arXiv refs in scripts/tests are in MODEL-GUIDE source table')

    # 30. Hook events match Devin CLI docs in both hooks.v1.json and config.json
    print()


def c30(ctx):
    # c30 pins the bundle's required hook surface, not every upstream-supported
    # event. PreCompact/PostCompact remain intentionally unhooked; SessionTitle
    # has been part of the bundle surface since CLI 3000.17.16.
    required_events = {'PreToolUse', 'PostToolUse', 'PermissionRequest', 'UserPromptSubmit',
                       'Stop', 'PostCompaction', 'SessionStart', 'SessionTitle', 'SessionEnd'}

    missing_any = False
    with open('hooks.v1.json', encoding='utf-8-sig') as fh:
        hooks_data = json.load(fh)
    bundle_events = set(hooks_data.keys())
    missing = required_events - bundle_events
    extra = bundle_events - required_events
    if missing:
        missing_any = True
        ctx.errors.append('hooks.v1.json missing Devin CLI events: ' + ', '.join(sorted(missing)))
        print('  FAIL hooks.v1.json missing events: ' + ', '.join(sorted(missing)))
    if extra:
        ctx.warnings.append('hooks.v1.json has unknown events: ' + ', '.join(sorted(extra)))
        print('  WARN hooks.v1.json unknown events: ' + ', '.join(sorted(extra)))
    if not missing and not extra:
        print('  OK  hooks.v1.json has all ' + str(len(bundle_events)) + ' Devin CLI events')

    # Single-source invariant: user-level hooks are rendered from hooks.v1.json at
    # install time (render-user-hooks.py); config.json must not carry a second copy.
    with open('config.json', encoding='utf-8-sig') as fh:
        cfg_hooks = json.load(fh).get('hooks', {})
    if cfg_hooks:
        ctx.errors.append('config.json.hooks must be {} — hooks.v1.json is the single source (rendered at install)')
        print('  FAIL config.json.hooks non-empty (duplicate hook surface)')
    else:
        print('  OK  config.json.hooks empty (single source: hooks.v1.json)')

    # Stale project copy: .devin/hooks.v1.json double-fires with user-level hooks.
    if os.path.exists(os.path.join('.devin', 'hooks.v1.json')):
        ctx.errors.append('.devin/hooks.v1.json exists — stale duplicate of hooks.v1.json (delete it)')
        print('  FAIL .devin/hooks.v1.json present')
    else:
        print('  OK  no .devin/hooks.v1.json duplicate')

    # 31. Model context-window data file exists and matches bundle model policy
    print()


def c31(ctx):
    model_data_path = 'data/model-context-windows.json'
    registry_path = 'data/bundle-models.json'
    # Generation-independent invariant: every model id in the bundle registry
    # must resolve a context window, or context-pressure falls back silently.
    required_models = {}
    if os.path.isfile(registry_path):
        try:
            with open(registry_path, encoding='utf-8-sig') as fh:
                registry = json.load(fh)
            for entry in registry.get('models', []):
                mid = entry.get('id', '')
                if mid:
                    # 262K is the documented SWE-2/2.1/flash family window; other
                    # families only get a presence requirement (window None).
                    required_models[mid] = 262144 if mid.startswith('swe-2') else None
        except (OSError, json.JSONDecodeError):
            pass
    if not required_models:
        required_models = {
            'swe-2-medium': 262144,
            'swe-2-high': 262144,
            'swe-2-max': 262144,
        }
    if os.path.isfile(model_data_path):
        try:
            with open(model_data_path, encoding='utf-8-sig') as fh:
                model_data = json.load(fh)
            found_models = {m.get('id', ''): m.get('context_window', 0) for m in model_data.get('models', [])}
            missing = []
            wrong_window = []
            for mid, expected in required_models.items():
                if mid not in found_models:
                    missing.append(mid)
                elif expected is not None and found_models[mid] != expected:
                    wrong_window.append(f"{mid} expected {expected} got {found_models[mid]}")
            if missing:
                ctx.errors.append('data/model-context-windows.json missing models: ' + ', '.join(missing))
                print('  FAIL missing models: ' + ', '.join(missing))
            if wrong_window:
                ctx.errors.append('data/model-context-windows.json wrong context_window: ' + '; '.join(wrong_window))
                print('  FAIL wrong context_window: ' + '; '.join(wrong_window))
            if not missing and not wrong_window:
                print('  OK  data/model-context-windows.json covers all registry models (' + str(len(required_models)) + ', 262K)')
        except (OSError, json.JSONDecodeError) as e:
            ctx.errors.append('data/model-context-windows.json is invalid: ' + str(e))
            print('  FAIL invalid data/model-context-windows.json: ' + str(e))
    else:
        ctx.errors.append('data/model-context-windows.json not found')
        print('  FAIL data/model-context-windows.json not found')

    # 32. CHANGELOG [Unreleased] covers PR merges since the released version
    print()


def c31b(ctx):
    """Free-window transitions: promotional cost_tier free entries go stale
    silently when free_until passes. Warn ahead, error when a config pin
    violates the free-primary policy in reality."""
    import datetime, importlib.util
    registry_path = 'data/bundle-models.json'
    if not os.path.isfile(registry_path):
        print('  SKIP bundle-models.json missing')
        return
    try:
        spec = importlib.util.spec_from_file_location(
            'context_pressure', os.path.join('scripts', 'context-pressure.py'))
        cp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cp)
    except Exception as exc:
        ctx.warnings.append('could not load context-pressure for free-window check ' + str(exc))
        print('  WARN context-pressure load failed')
        return
    registry = json.load(open(registry_path, encoding='utf-8-sig'))
    now = datetime.datetime.now(datetime.timezone.utc)
    warn_days = 7
    try:
        config = json.load(open('config.json', encoding='utf-8-sig'))
        pinned = {config.get('agent', {}).get('model', ''),
                  config.get('agent', {}).get('subagent_model', '')}
    except (OSError, json.JSONDecodeError):
        pinned = set()
    # Scope: only operationally used ids trip the wire - config pins plus
    # registry role mappings. Legacy entries nobody routes through would
    # produce perpetual warning noise and train warning-blindness.
    role_mapped = set()
    for key in ('default_parent_model', 'default_subagent_model',
                'fast_role_model', 'medium_role_model', 'advisor_role_model'):
        val = registry.get(key, '')
        if val:
            role_mapped.add(val)
    for entry in registry.get('models', []):
        if entry.get('is_default_parent') or entry.get('is_default_subagent'):
            role_mapped.add(entry.get('id', ''))
    operational = (pinned | role_mapped) - {''}
    account_tier = registry.get('account_context', {}).get('tier', '')
    normalized_tier = cp.normalize_account_tier(account_tier)
    approaching = []
    violated = []
    for entry in registry.get('models', []):
        mid = entry.get('id', '')
        if mid not in operational:
            continue
        if entry.get('cost_tier') != 'free' or entry.get('free_tier_permanent'):
            continue
        free_plans = {cp.normalize_account_tier(plan)
                      for plan in entry.get('free_on_plans', [])}
        if normalized_tier and normalized_tier in free_plans:
            continue
        expiry = cp.free_window_expiry(entry)
        if expiry is None:
            continue
        delta = (expiry - now).total_seconds() / 86400.0
        if delta < 0:
            violated.append(mid)
        elif delta <= warn_days:
            approaching.append(mid + ' (' + str(int(delta) + 1) + 'd left)')
    for mid in violated:
        ctx.errors.append(
            'free-primary policy violated - operational pin ' + mid + ' free window closed;'
            ' re-pin or consciously accept paid and update the policy')
        print('  FAIL free window closed for pinned ' + mid)
    for item in approaching:
        ctx.warnings.append('free window closing soon ' + item)
        print('  WARN free window closing ' + item)
    if not violated and not approaching:
        print('  OK  no free-window transitions within ' + str(warn_days) + 'd'
              ' (' + str(len(operational)) + ' operational ids watched)')


def c31c(ctx):
    """Free-only live pricing drift (user decision 2026-12-09): static
    registry facts cannot see a vendor pricing change, so
    scripts/probe-model-pricing.py records live `devin models list` truth
    in .devin/scratch/model-pricing-probe.json. This check reads that
    offline state: drift is an error (the free-only policy is violated in
    reality), stale or incomplete evidence is a warning prompting a
    re-probe. Missing state is a skip because fresh clones and CI have no
    local probe history yet."""
    import datetime
    state_path = os.path.join('.devin', 'scratch', 'model-pricing-probe.json')
    if not os.path.isfile(state_path):
        print('  SKIP no live pricing probe state yet')
        return
    try:
        with open(state_path, encoding='utf-8-sig') as fh:
            state = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        ctx.warnings.append('model pricing probe state unreadable: ' + str(exc)[:120])
        print('  WARN pricing probe state unreadable')
        return
    drift = state.get('drift') or []
    pins = state.get('pins') or {}
    for pin in sorted(drift):
        row = pins.get(pin, {})
        status = row.get('live_status', 'unknown')
        detail = row.get('detail', '')
        ctx.errors.append(
            'free-only policy violated in live account - operational pin ' + pin
            + ' is ' + status + ' in devin models list'
            + (' (' + detail + ')' if detail else '')
            + '; re-pin to a free model or consciously accept paid and update the policy')
    if drift:
        print('  FAIL live pricing drift on ' + str(len(drift)) + ' pin(s)')
        return
    generated = state.get('generated_at', '')
    age_days = None
    try:
        stamped = datetime.datetime.strptime(generated, '%Y-%m-%dT%H:%M:%SZ')
        stamped = stamped.replace(tzinfo=datetime.timezone.utc)
        age_days = (datetime.datetime.now(datetime.timezone.utc) - stamped).total_seconds() / 86400.0
    except (ValueError, TypeError):
        pass
    if state.get('verification') != 'complete':
        ctx.warnings.append('last live pricing probe incomplete; re-run scripts/probe-model-pricing.py')
        print('  WARN pricing probe incomplete')
    elif age_days is None:
        ctx.warnings.append('pricing probe state missing generated_at; re-run scripts/probe-model-pricing.py')
        print('  WARN pricing probe state undated')
    elif age_days > 7:
        ctx.warnings.append('live pricing probe evidence is ' + str(int(age_days)) + 'd old; re-run scripts/probe-model-pricing.py')
        print('  WARN pricing probe stale ' + str(int(age_days)) + 'd')
    else:
        print('  OK  live pricing verified free for ' + str(len(pins)) + ' operational pin(s)'
              + ' (' + str(max(0, int(age_days))) + 'd old)')


def c32(ctx):
    try:
        import subprocess
        manifest_v = json.load(open('manifest.json', encoding='utf-8-sig'))['version']
        tag = 'v' + manifest_v
        subjects = subprocess.check_output(
            ['git', 'log', tag + '..HEAD', '--format=%s|%cI'],
            text=True, encoding="utf-8", errors="replace", stderr=subprocess.DEVNULL, timeout=15)
        # merges younger than RECENT_MERGE_H can lack refs yet - warn, not fail
        import time
        from datetime import datetime
        RECENT_MERGE_H = 24
        now = time.time()
        recent = set()
        for line in subjects.splitlines():
            subj, _, iso = line.rpartition('|')
            m = re.search(r'\(#(\d+)\)\s*$', subj)
            if not m:
                continue
            try:
                age_h = (now - datetime.fromisoformat(iso.strip()).timestamp()) / 3600
            except ValueError:
                age_h = RECENT_MERGE_H + 1
            if age_h < RECENT_MERGE_H:
                recent.add(m.group(1))
        subjects = '\n'.join(l.rpartition('|')[0] for l in subjects.splitlines())
        # docs(changelog) PRs cannot cite their own number pre-merge; skip them
        pr_nums = sorted(set(re.findall(
            r'\(#(\d+)\)\s*$', subjects, re.M))
            - set(re.findall(
            r'^docs\(changelog\)[^\n]*\(#(\d+)\)\s*$', subjects, re.M)),
            key=int)
        m = re.search(r'## \[Unreleased\](.*?)(?=\n## \[)',
                      open('CHANGELOG.md', encoding='utf-8-sig').read(), re.S)
        if not m:
            ctx.errors.append('CHANGELOG.md missing ## [Unreleased] section')
            print('  FAIL no [Unreleased] section')
        elif not pr_nums:
            print('  OK  no PR merges since ' + tag)
        else:
            missing = [n for n in pr_nums if '#' + n not in m.group(1)]
            stale = [n for n in missing if n not in recent]
            fresh = [n for n in missing if n in recent]
            if stale:
                ctx.errors.append('CHANGELOG [Unreleased] missing PR refs: '
                              + ', '.join('#' + n for n in stale))
                print('  FAIL missing refs: '
                      + ', '.join('#' + n for n in stale))
            if fresh:
                ctx.warnings.append('CHANGELOG [Unreleased] missing refs for '
                                'recent merges (<24h): '
                                + ', '.join('#' + n for n in fresh))
                print('  WARN missing refs (recent merges): '
                      + ', '.join('#' + n for n in fresh))
            if not missing:
                print('  OK  [Unreleased] covers ' + str(len(pr_nums))
                      + ' merged PRs since ' + tag)
    except Exception as e:
        ctx.warnings.append('changelog coverage check skipped: ' + str(e))
        print('  WARN changelog coverage check skipped: ' + str(e))

    # 33. Resolved issue files must carry an Answer section
    print()


def c33(ctx):
    import glob
    unanswered = []
    issue_files = glob.glob(os.path.join('.devin', 'scratch', '**', 'issues', '*.md'),
                            recursive=True)
    for issue_path in issue_files:
        try:
            body = open(issue_path, encoding='utf-8-sig').read()
        except (OSError, IOError):
            continue
        if re.search(r'(?im)^\s*-?\s*\*\*status\*\*\s*:\s*resolved\b', body) \
                and '## Answer' not in body:
            unanswered.append(issue_path)
    if unanswered:
        ctx.errors.append('issues marked resolved without an Answer section: '
                      + ', '.join(unanswered))
        print('  FAIL ' + str(len(unanswered)) + ' resolved issues lack an Answer section')
    elif issue_files:
        print('  OK  all resolved issues carry an Answer section')
    else:
        print('  SKIP no issue files under .devin/scratch/**/issues/')

    # 34. Install drift ledger reconcile (M2_06)
    print()


def c34(ctx):
    try:
        sys.path.insert(0, 'scripts')
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            'install_ledger', os.path.join('scripts', 'install-ledger.py'))
        _il = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_il)
        _rep = _il.reconcile()
        _drift = _rep['Modified'] + _rep['Foreign']
        if _drift:
            ctx.warnings.append('ledger drift: ' + ', '.join(_drift[:20]))
            print('  WARN drift: Modified=' + str(len(_rep['Modified']))
                  + ' Foreign=' + str(len(_rep['Foreign'])))
        _stale = _rep.get('Outdated', []) + _rep.get('Removed', [])
        if _stale:
            ctx.warnings.append('ledger stale-install: ' + ', '.join(_stale[:20]))
            print('  WARN stale-install: Outdated=' + str(len(_rep.get('Outdated', [])))
                  + ' Removed=' + str(len(_rep.get('Removed', []))))
        if not _drift and not _stale:
            print('  OK  no Modified/Foreign drift ('
                  + str(len(_rep['Current'])) + ' current)')
    except Exception as _e:
        print('  SKIP ledger check failed to run: ' + str(_e))

    # 35. tools.json schema + renderer byte-identity (M2_07)
    print()


def c35(ctx):
    try:
        _ct_out = subprocess.run(
            [sys.executable, os.path.join('scripts', 'check-tools.py')],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        if _ct_out.returncode == 0:
            print('  OK  ' + _ct_out.stdout.strip().splitlines()[-1])
        else:
            ctx.errors.append('check-tools.py failed: '
                          + _ct_out.stdout.strip()[-200:])
            print('  FAIL check-tools.py')
    except Exception as _e:
        print('  SKIP check-tools failed to run: ' + str(_e))

    # Shared scanner for checks 36-38: yields .py files under extensions/
    # and scripts/, skipping vendored/runtime dirs.
    # 36. CLI exit-code contract: mains that can emit {"ok": false} must not
    # exit 0 unconditionally (scripts/CI cannot detect failure otherwise).
    print()


def c36(ctx):
    try:
        import ast as _ast
        _suspects = []
        for _fp in _scan_py_files(ctx):
            try:
                _src = _py_source(ctx, _fp)
                _tree = _py_ast(ctx, _fp)
            except (OSError, SyntaxError, UnicodeDecodeError):
                continue
            if '"ok": False' not in _src and "'ok': False" not in _src:
                continue
            for _node in _py_nodes(ctx, _fp):
                if not (isinstance(_node, _ast.FunctionDef)
                        and _node.name == 'main'):
                    continue
                _seg = _ast.get_source_segment(_src, _node) or ''
                # Bug shape: envelope emitted via print(json.dumps(...)),
                # print(_dumps(...)), json.dump(..., sys.stdout) or
                # sys.stdout.write, then bare return 0 while the emitted
                # envelope can carry ok:false and main shows no
                # ok-awareness (ok ACCESS pattern deciding the exit,
                # nonzero literal returns, or sys.exit paths).
                # Mutation-probe tightening 2026-12-08 (issue 11):
                # json.dump/stdout.write idioms added; ok-awareness now
                # requires an access pattern - inline envelope construction
                # alone no longer counts (the literal "ok" key in the
                # envelope source satisfied the old substring test).
                _emits = (
                    'print(json.dumps(' in _seg
                    or 'print(_dumps(' in _seg
                    or ('json.dump(' in _seg and 'sys.stdout' in _seg)
                    or 'sys.stdout.write' in _seg)
                if not _emits:
                    continue
                _has_bare0 = False
                _ok_aware = ('.get("ok"' in _seg or ".get('ok'" in _seg
                             or '["ok"]' in _seg or "['ok']" in _seg)
                _can_fail = False
                # emission-payload analysis: main can only carry ok:false
                # if some emission payload is dynamic or a dict literal
                # holding ok False. All-literal-ok-True emissions (the
                # rules-coverage shape) cannot violate the contract.
                def _payloads(call):
                    for arg in call.args:
                        if (isinstance(arg, _ast.Call)
                                and isinstance(arg.func, _ast.Name)
                                and arg.func.id in ('dumps', '_dumps')
                                and arg.args):
                            yield arg.args[0]
                        elif (isinstance(arg, _ast.Call)
                                and isinstance(arg.func, _ast.Attribute)
                                and arg.func.attr == 'dumps' and arg.args):
                            yield arg.args[0]
                        elif isinstance(arg, (_ast.Name, _ast.Dict)):
                            yield arg

                def _payload_dangerous(expr):
                    if isinstance(expr, _ast.Dict):
                        for k, v in zip(expr.keys, expr.values):
                            if (isinstance(k, _ast.Constant)
                                    and k.value == 'ok'
                                    and isinstance(v, _ast.Constant)
                                    and v.value is False):
                                return True
                        return False  # literal without ok False cannot emit it
                    return True  # dynamic payload: unprovable, conservative

                _dangerous_emission = False
                for _c in _py_walk(_node):
                    if isinstance(_c, _ast.Return):
                        if (isinstance(_c.value, _ast.Constant)
                                and _c.value.value == 0):
                            _has_bare0 = True
                        if _c.value is not None and not (
                                isinstance(_c.value, _ast.Constant)
                                and (_c.value.value == 0
                                     or _c.value.value is None)):
                            _can_fail = True
                        continue
                    if not isinstance(_c, _ast.Call):
                        continue
                    _fname = ''
                    if isinstance(_c.func, _ast.Name):
                        _fname = _c.func.id
                    elif isinstance(_c.func, _ast.Attribute):
                        _fname = _c.func.attr
                    if _fname in ('print', 'dump', 'write'):
                        for _pl in _payloads(_c):
                            if _payload_dangerous(_pl):
                                _dangerous_emission = True
                _exits = ('sys.exit' in _seg or 'SystemExit' in _seg
                          or '_fail(' in _seg or '_out(' in _seg)
                if (_has_bare0 and _dangerous_emission
                        and not (_ok_aware or _can_fail or _exits)):
                    _suspects.append(_fp + ':' + str(_node.lineno))
        if _suspects:
            ctx.warnings.append('cli mains may exit 0 on ok:false: '
                            + ', '.join(_suspects[:10]))
            print('  WARN ' + str(len(_suspects)) + ' suspect main(s): '
                  + ', '.join(_suspects[:5]))
        else:
            print('  OK  no ok-envelope mains with unguarded exit 0')
    except Exception as _e:
        print('  SKIP exit-code check failed: ' + str(_e))

    # 37. subprocess text decode: text=True without encoding= decodes with the
    # Windows locale codepage (cp1252) - UTF-8 output with non-ASCII mojibakes
    # or crashes on undefined bytes. Every subprocess text=True call needs an
    # encoding= kwarg on the same call (count heuristics mask per-call gaps).
    print()
