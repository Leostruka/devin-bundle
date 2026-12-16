"""Rendered hook audit comparison keeps interpreter paths non-semantic."""
import copy
import json
import os
import subprocess
import sys

from audit_checks.m_repo import _canonical_hooks_for_compare

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _hook_with_command(command):
    return {"PreToolUse": [{"matcher": "^exec$", "hooks": [
        {"type": "command", "command": command, "timeout": 5}]}]}


def test_canonical_hook_compare_ignores_interpreter_location_only():
    bs = chr(92)
    windows = '"' + bs.join([
        "C:", "Users", "leand", "scoop", "apps", "python", "current",
        "pythonw.exe"]) + '" -S "C:/Users/leand/AppData/Roaming/devin/scripts/x.py"'
    posix = '/usr/bin/python3 -S "C:/Users/leand/AppData/Roaming/devin/scripts/x.py"'
    assert _canonical_hooks_for_compare(_hook_with_command(windows)) == \
        _canonical_hooks_for_compare(_hook_with_command(posix))


def test_canonical_hook_compare_still_detects_command_drift():
    base = _hook_with_command(
        'python -S "C:/Users/leand/AppData/Roaming/devin/scripts/x.py"')
    missing_no_site = _hook_with_command(
        'python "C:/Users/leand/AppData/Roaming/devin/scripts/x.py"')
    assert _canonical_hooks_for_compare(base) != \
        _canonical_hooks_for_compare(missing_no_site)

    changed_timeout = copy.deepcopy(base)
    changed_timeout["PreToolUse"][0]["hooks"][0]["timeout"] = 6
    assert _canonical_hooks_for_compare(base) != \
        _canonical_hooks_for_compare(changed_timeout)


def test_actual_renderer_output_matches_until_no_site_is_removed(tmp_path):
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "scripts", "render-user-hooks.py"),
         str(tmp_path)], capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=20)
    assert proc.returncode == 0, proc.stderr
    rendered = json.loads(proc.stdout)
    assert _canonical_hooks_for_compare(rendered) == \
        _canonical_hooks_for_compare(copy.deepcopy(rendered))

    stale = copy.deepcopy(rendered)
    command = stale["PreToolUse"][0]["hooks"][0]["command"]
    stale["PreToolUse"][0]["hooks"][0]["command"] = command.replace(
        '" -S "', '" "', 1)
    assert _canonical_hooks_for_compare(rendered) != \
        _canonical_hooks_for_compare(stale)
