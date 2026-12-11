"""Shell-aware data-context tests for the Windows ADS/reserved-name gates.

The gate may relax only bytes that are data in the invoking shell command:
literal echo/printf arguments and heredoc bodies consumed by cat/tee without
a pipe into an executor. Interpreter stdin, shell pipelines, expansions,
fake heredoc operators, shadowed commands, and stateful shell channels stay
fail-closed.
"""
import json
import os
import subprocess
import sys

import pytest

HOOK = os.path.join(os.path.dirname(__file__), "..", "scripts",
                    "destructive-gate.py")
PY = sys.executable


def run_gate(cmd, tool_name="exec", extra=None):
    if tool_name == "write_to_process":
        tool_input = {"shell_id": "persistent", "text_input": cmd + "\n"}
    else:
        tool_input = {"command": cmd}
    if extra:
        tool_input.update(extra)
    payload = json.dumps({"hook_event_name": "PreToolUse",
                          "tool_name": tool_name,
                          "tool_input": tool_input})
    return subprocess.run([PY, HOOK], input=payload, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    'echo "cp a b:ads"',
    "printf 'cp a b:ads\\n'",
    "echo 'please install a b:ads'",
    "echo 'first line\ncp a b:ads\nlast line'",
    "echo x; echo 'cp a b:ads'",
    "echo 'cp a b:ads' > notes.txt",
    "printf 'cp a b:ads\\n' >> notes.txt",
    "echo 'cp a b:ads' | tee notes.txt",
])
def test_literal_echo_printf_data_allowed(cmd):
    assert run_gate(cmd).returncode == 0


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    "cat <<EOF\ninstall a b:ads\nEOF",
    "cat<<EOF\ninstall a b:ads\nEOF",
    "cat << EOF\ninstall a b:ads\nEOF",
    "cat <<-EOF\ninstall a b:ads\n\tEOF",
    "cat <<'EOF'\ncp a b:ads\nEOF",
    'cat <<"EOF"\nmv a b:ads\nEOF',
    "cat > out.txt <<EOF\ninstall a b:ads\nEOF",
    "cat <<EOF > out.txt\ninstall a b:ads\nEOF",
    "tee out.txt <<EOF\ninstall a b:ads\nEOF",
    "cat <<EOF | tee out.txt\ninstall a b:ads\nEOF",
    "cat <<EOF | cat\ninstall a b:ads\nEOF",
    "cat <<EOF\ninstall a b:ads\nEOF\necho done",
    "cat <<EOF\n prose mentions python and shell words\ninstall a b:ads\nEOF",
    "mkdir -p out && cat <<EOF\ninstall a b:ads\nEOF",
    "cd out && cat > f.txt <<EOF\ninstall a b:ads\nEOF",
])
def test_data_heredoc_body_allowed(cmd):
    assert run_gate(cmd).returncode == 0


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    # Interpreter stdin is executable input, never inert data.
    "python - <<'PY'\nimport os\nos.system('echo x > f.txt:hidden')\nPY",
    "sh <<EOF\ncp a b:ads\nEOF",
    "bash <<EOF\ninstall a b:ads\nEOF",
    "cmd <<'EOF'\necho x > f.txt:hidden\nexit\nEOF",
    # cat output piped or process-substituted into a shell makes the body
    # executable shell input.
    "cat <<EOF | sh\ncp a b:ads\nEOF",
    "cat <<EOF|sh\ncp a b:ads\nEOF",
    "cat <<EOF > >(sh)\ncp a b:ads\nEOF",
    "exec 3> >(sh)\ncat <<EOF >&3\ncp a b:ads\nEOF",
    "mkfifo p\nsh < p &\ncat <<EOF > p\ncp a b:ads\nEOF",
    "cat > generated.sh <<EOF\ncp a b:ads\nEOF\nsh generated.sh",
    # Unquoted heredoc bodies undergo command substitution before cat runs.
    "cat <<EOF\n$(cp a b:ads)\nEOF",
    # Fake operators in comments/quotes do not create heredocs.
    "# <<EOF\ncp a b:ads\nEOF",
    ": '<<EOF'\ncp a b:ads\nEOF",
    "echo \"x && cat\" <<EOF\ncp a b:ads\nEOF",
    # Uncertainty and malformed structure fail closed. Inline environment
    # assignments can alter loader/startup behavior, so even benign-looking
    # assignment prefixes are outside the relaxable invariant.
    "x=1 cat <<EOF\ncp a b:ads\nEOF",
    "LD_PRELOAD=evil cat <<EOF\ncp a b:ads\nEOF",
    "ls; cat <<EOF\ncp a b:ads\nEOF",
    # Data masking is scoped to write-shape gates only. Destructive text in
    # producer output still sees the legacy raw scan because a written file
    # can become executable state in a later invocation.
    "echo 'rm -rf /' > notes.txt",
    "cat <<EOF > notes.txt\nrm -rf /\nEOF",
    "cat <<EOF\ncp a b:ads",
    "cat <<A <<B\ncp a b:ads\nA\nB",
    # Redirect targets remain executable shell syntax even when the body is data.
    "cat <<EOF > out.txt:hidden\nhello\nEOF",
    "cat > out.txt:hidden <<EOF\nhello\nEOF",
    "echo safe > out.txt:hidden",
])
def test_heredoc_fail_closed_invariants_remain(cmd):
    assert run_gate(cmd).returncode == 2


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
@pytest.mark.parametrize("cmd", [
    "echo 'cp a b:ads' | sh",
    "echo 'cp a b:ads' | tee generated.sh; sh generated.sh",
    "printf 'cp a b:ads\\n' | bash",
    "eval 'cp a b:ads'",
    "sh -c 'cp a b:ads'",
    "bash -c 'echo x; cp a b:ads'",
    "trap 'cp a b:ads' EXIT",
    "find . -name a -exec cp {} b:ads \\;",
    "x=1 cp a b:ads",
    "env cp a b:ads",
    "sudo cp a b:ads",
    "/usr/bin/cp a b:ads",
    "if true; then cp a b:ads; fi",
    "echo() { eval \"$*\"; }; echo 'cp a b:ads'",
])
def test_executable_write_shapes_remain_blocked(cmd):
    assert run_gate(cmd).returncode == 2


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
def test_stateful_exec_shell_does_not_mask_data():
    proc = run_gate('echo "cp a b:ads"', extra={"shell_id": "persistent"})
    assert proc.returncode == 2


@pytest.mark.skipif(os.name != 'nt', reason='ADS gate is Windows-only')
def test_write_to_process_does_not_mask_data():
    proc = run_gate('echo "cp a b:ads"', tool_name="write_to_process")
    assert proc.returncode == 2
