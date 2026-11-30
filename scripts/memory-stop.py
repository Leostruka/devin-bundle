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


def report_memory_proposals():
    """Report devin-memory pending proposals awaiting review; fail-open always.

    ADR-02 surface (ig8yt1): agent-proposed memory candidates enter the store as
    pending versions and never self-activate. SessionEnd is the governance
    visibility point: the user sees the queue size and the review gesture.
    """
    try:
        wrapper = os.path.join(devin_home(), "extensions", "devin-memory", "wrapper.py")
        if not os.path.isfile(wrapper):
            repo = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "extensions", "devin-memory", "wrapper.py",
            )
            wrapper = repo if os.path.isfile(repo) else None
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
                "inspect with: review KEY --scope project|global")
    except Exception:
        pass


if __name__ == "__main__":
    main()
