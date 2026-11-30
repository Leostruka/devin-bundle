#!/usr/bin/env python3
"""SessionEnd hook for reporting .devin/memory/ state.

The hook only writes lifecycle and memory summaries to stderr; it never blocks.
It is silent on Stop: stderr from a Stop hook is surfaced as a new turn, and
unconditional reporting on every Stop re-prompts the agent in a loop.
"""
import json, os, subprocess, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookrun
try:
    from _hookrun import emit_metric
except Exception:
    emit_metric = None


def get_memory_dir():
    """Resolve memory directory from env, falling back to project .devin/memory."""
    return os.environ.get('BUNDLE_MEMORY_DIR') or os.environ.get('DEVIN_MEMORY_DIR') or os.path.join(
        os.environ.get('DEVIN_PROJECT_DIR') or os.getcwd(), '.devin', 'memory'
    )


BASE = get_memory_dir()


def count_md(path):
    if not os.path.isdir(path):
        return 0
    return sum(
        1 for root, _, files in os.walk(path)
        for f in files if f.endswith('.md')
    )


def log(msg):
    print(f'memory-stop: {msg}', file=sys.stderr)


def main():
    try:
        _hookrun.pin_stdio_utf8(sys.stdin)
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("payload not a dict")
    except (json.JSONDecodeError, EOFError, ValueError):
        sys.exit(0)

    event = data.get('hookEventName') or data.get('hook_event_name')
    if event != 'SessionEnd':
        sys.exit(0)
    if event == 'SessionEnd':
        log(f"session ended: {data.get('reason', 'unknown')}")

    # devin-memory SQLite reporting is independent of the legacy Markdown
    # system: proposals exist even in projects without .devin/memory/.
    propose_session_lessons()
    report_memory_proposals()

    if not os.path.isdir(BASE):
        sys.exit(0)

    notes = count_md(os.path.join(BASE, 'notes'))
    decisions = count_md(os.path.join(BASE, 'decisions'))
    logbook = count_md(os.path.join(BASE, 'logbook'))
    total = notes + decisions + logbook

    if emit_metric is not None:
        emit_metric('memory-stop', notes=notes, decisions=decisions,
                    logbook=logbook, total=total)

    if total == 0:
        sys.exit(0)

    log(f'{total} memory page(s): {notes} note(s), {decisions} decision(s), {logbook} logbook entry(ies)')

    # Check for today's logbook entry
    today = date.today().isoformat()
    y, m, _ = today.split('-')
    today_path = os.path.join(BASE, 'logbook', y, m, f'{today}.md')
    if not os.path.exists(today_path):
        log(f'no logbook entry for {today}; consider capturing today\'s session')
    else:
        log(f'logbook entry for {today} exists')

    # Suggest next actions
    log('consider running: python .devin/memory/scripts/audit-memory.py')
    if notes:
        log('consider capturing any unanswered question/convention before stopping')

    sys.exit(0)


def devin_home():
    """Devin user config home: %APPDATA%/devin or $XDG_CONFIG_HOME/devin or ~/.config/devin."""
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        return os.path.join(appdata, "devin")
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    if xdg:
        return os.path.join(xdg, "devin")
    return os.path.join(os.path.expanduser("~"), ".config", "devin")


def memory_wrapper():
    """Resolve the devin-memory wrapper path, live install first then repo."""
    wrapper = os.path.join(devin_home(), "extensions", "devin-memory", "wrapper.py")
    if os.path.isfile(wrapper):
        return wrapper
    repo = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "extensions", "devin-memory", "wrapper.py",
    )
    return repo if os.path.isfile(repo) else None


def propose_session_lessons():
    """Shallow distillation loop closure (ADR-02). Todays memory/agent
    refinement entries become pending devin-memory proposals. High precision
    by construction - entries are already curated lessons captured inline.
    Cap 3 per session, idempotent keys, fail-open always."""
    import re
    import tempfile
    try:
        project = os.environ.get('DEVIN_PROJECT_DIR') or os.getcwd()
        logpath = os.path.join(project, '.devin', 'refinements.log.jsonl')
        if not os.path.isfile(logpath):
            return
        today = date.today().isoformat()
        entries = []
        with open(logpath, encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if (str(rec.get('timestamp', ''))[:10] == today
                        and rec.get('type') in ('memory', 'agent')
                        and rec.get('status') == 'applied'
                        and rec.get('change')):
                    entries.append(rec)
        if not entries:
            return
        wrapper = memory_wrapper()
        if not wrapper:
            return
        slug = re.sub(r'[^a-z0-9]+', '-', os.path.basename(project).lower()).strip('-') or 'proj'
        proposed = 0
        for rec in entries[-3:]:
            key = ('lesson-%s-%s' % (slug, str(rec.get('id', 'x')).lower()))[:80]
            body = (rec['change']
                    + '\n\nevidence: ' + str(rec.get('evidence') or '')[:400]
                    + '\nsource: refinement ' + str(rec.get('id', '?'))
                    + ' in ' + os.path.basename(project) + ', session ' + str(rec.get('session') or '?')
                    + '\n')
            tmp = None
            try:
                with tempfile.NamedTemporaryFile(
                        mode='w', encoding='utf-8', suffix='.md', delete=False) as tf:
                    tf.write(body)
                    tmp = tf.name
                proc = subprocess.run(
                    [sys.executable, wrapper, '--json', 'propose',
                     '--scope', 'global', '--key', key, '--file', tmp],
                    capture_output=True, text=True, encoding='utf-8',
                    errors='replace', timeout=5)
                if proc.returncode == 0 and proc.stdout.strip():
                    if json.loads(proc.stdout).get('ok'):
                        proposed += 1
            except Exception:
                pass
            finally:
                if tmp:
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
        if proposed:
            log('%d session lesson(s) proposed to memory as pending candidates' % proposed)
    except Exception:
        pass


def report_memory_proposals():

    """Report devin-memory pending proposals awaiting review; fail-open always.

    ADR-02 surface (ig8yt1): agent-proposed memory candidates enter the store as
    pending versions and never self-activate. SessionEnd is the governance
    visibility point: the user sees the queue size and the review gesture.
    """
    try:
        wrapper = memory_wrapper()
        if not wrapper:
            return
        proc = subprocess.run(
            [sys.executable, wrapper, "--json", "status"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return
        data = json.loads(proc.stdout)
        pending = (data.get("result") or {}).get("pending", 0)
        if pending:
            log(f"{pending} devin-memory proposal(s) pending review; "
                "keys listed in: status (pending_keys); inspect with: review KEY --scope project|global")
    except Exception:
        pass


if __name__ == "__main__":
    main()
