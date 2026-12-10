"""False-positive regression pins: destructive-gate ADS verb scan (yt7 issue 07).

Measured 2026-11-30: 3 blocks in one 80-minute ledger-writing session, plus
the issue's documented cases from 2026-11-27. Two distinct amplifiers in
ADS_VERB - (1) the verb alternation matches inside quoted strings and prose,
not just command position; (2) the argument scan window `[^|;&]*?` crosses
newlines, so heredoc/ledger prose containing the word "install" anywhere
before a `token:` false-positives. Real shell syntax places verbs at command
position; scan must not match verbs embedded in string data.

INTEGRATED 2026-12-09: the quoted-data cases were already covered by the
shell-aware data mask (echo/printf argument blanking). The remaining FP was
shell comment text; fixed by blanking comment spans in _shellmask with
escape-aware comment detection, plus evasion pins proving an escaped-space
hash is not treated as a comment. Every exploit pin stays red-blocking.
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


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    # verb word inside quoted echo data - install is not a command here
    'echo "install coherent state frozen-tree: done"',
    "echo 'cp files to dst: backup complete'",
    # prose in a python heredoc - the measured 2026-11-30 FP pattern:
    # the word install in English text, then a capitalized label with colon
    'python -c "print(\'install the package then run tests:\')"',
    # verb in a comment, not a command
    'echo x # touch note:draft.txt is dangerous',
])
def test_ads_verb_in_data_position_allowed(cmd):
    assert run_gate(cmd).returncode == 0


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    # real attacks MUST stay blocked - pins mirroring the exploit suite
    'tee f.txt:hidden',
    'tee f.txt:evil?',
    'tee f.txt:evil*',
    'touch note:draft.txt',
    'cp src dst:ads',
    'mv a b:c',
    'install x f:s',
    'mkdir dir:ads',
    'ln x y:z',
])
def test_ads_real_attacks_still_blocked(cmd):
    assert run_gate(cmd).returncode == 2


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    # attacks at command position after separators must stay blocked
    'echo hi; cp src dst:ads',
    'echo hi && touch note:draft.txt',
    'cd /tmp && install x f:s',
])
def test_ads_attacks_after_separators_blocked(cmd):
    assert run_gate(cmd).returncode == 2


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    # 2026-12-09 evasion pins: escaped whitespace glues the hash into the
    # current word in real shells, so it is NOT a comment and the separator
    # plus write after it really execute; masking must not blank them.
    'echo x\\ #;cp a b:c',
    'echo x\\ #;cp a b:c && echo done',
    # a real comment after unescaped whitespace stays free text and is masked
    # only when nothing executable follows; the write here comes first, so
    # the gate must still see and block it.
    'cp a b:c # trailing comment mentioning install x:y',
])
def test_ads_escaped_hash_is_not_a_comment(cmd):
    assert run_gate(cmd).returncode == 2


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    # regex syntax in executable Python stdin is not a shell write target;
    # '?', '*', and '<' cannot occur in literal Windows base filenames.
    "python - <<'PY' | tee .devin/scratch/x.out\n"
    "import re\n"
    "x = re.compile(r'(?:RSA)')\n"
    "PY",
    "python - <<'PY' | tee .devin/scratch/x.out\n"
    "import re\n"
    "x = re.compile(r'(?=status:ok)')\n"
    "PY",
])
def test_ads_regex_constructs_in_interpreter_stdin_allowed(cmd):
    assert run_gate(cmd).returncode == 0
