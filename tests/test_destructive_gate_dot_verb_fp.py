"""False-positive regression pins: destructive-gate DOT verb scan.

Measured 2026-12-25 during a real doc-writing session: a python heredoc
whose markdown payload contained the prose fragment "Both install trees
were preserved ... byte-identical across the two trees." was blocked by
the trailing-dot gate. The verb alternation matches the English word
"install" mid-sentence because the scan imposes no command-position
requirement; the lazy argument window `[^|;&]*?` then spans the whole
sentence (50 tokens in the measured case, crossing a paragraph boundary)
until any token ending in a dot at a pipe or string end.

Markdown payloads amplify the exposure: backticks disable the shell-data
mask by design (backtick is command substitution), so prose reaches the
verb scan raw. English prose places verbs mid-sentence; shell syntax
places them at command position (start of command or after a separator).
The scan must require command position. Real attack pins stay blocked.
"""
import json
import os
import subprocess
import sys

import pytest

SCRIPTS_DIR = os.path.join(os.path.dirname(__file__), "..", "scripts")
GATE_SCRIPT = os.path.join(SCRIPTS_DIR, "destructive-gate.py")


def run_gate(command: str):
    payload = json.dumps({
        "hook_event_name": "PreToolUse",
        "tool_name": "exec",
        "tool_input": {"command": command},
        "session_id": "test",
    })
    return subprocess.run(
        [sys.executable, GATE_SCRIPT],
        input=payload, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=20)


@pytest.mark.skipif(os.name != 'nt', reason='DOT gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    # measured 2026-12-25 FP: prose with "install" mid-sentence, period at end
    'python -c "print(\'Both install trees were preserved. The diff is exact.\')"',
    # same prose shape without the python wrapper
    'echo Both install trees were preserved. The diff is exact.',
    # prose verb mid-sentence in a longer pipeline of words
    'python -c "print(\'use cp to copy files. done\')"',
    # markdown-ish prose with backticks (mask disabled) and a table pipe
    'python -c "print(\'install trees preserved under `dir`, docs. Hook data.\')"',
    # exact measured shape: dot-ending prose token followed by a markdown
    # table pipe across a paragraph break - the pipe is the regex terminator
    'python -c "print(\'install trees were preserved.\' + chr(10) + \'|\')"',
    # same shape, pipe on the same line
    'python -c "print(\'install trees were preserved. | col |\')"',
])
def test_dot_verb_in_prose_position_allowed(cmd):
    assert run_gate(cmd).returncode == 0


@pytest.mark.skipif(os.name != 'nt', reason='DOT gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    # real attacks MUST stay blocked - command-position verbs
    'cp file.txt dest.',
    'mkdir mydir.',
    'mv a b. && echo done',
    'cp -r src dest.',
    'echo x; touch note.',
    'echo x && mkdir foo.',
    'echo x | tee out.',
    'rmdir target.',
    'ln a b.',
    'install pkg dest.',
])
def test_dot_real_attacks_still_blocked(cmd):
    assert run_gate(cmd).returncode == 2
