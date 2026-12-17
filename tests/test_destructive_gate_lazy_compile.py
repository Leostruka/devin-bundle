"""Regression pins for destructive-gate regex compilation cost."""
import importlib.util
import json
import re
import sys

sys.path.insert(0, "scripts")
import _hookrun


def _compile_sizes_for(command, expected_code=0):
    original = re.compile
    sizes = []

    def probe(pattern, flags=0):
        sizes.append(len(str(pattern)))
        return original(pattern, flags)

    re.compile = probe
    try:
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "exec",
            "tool_input": {"command": command},
            "session_id": "compile-probe",
        }
        code, out, err = _hookrun._run_one("destructive-gate.py", payload)
    finally:
        re.compile = original
    assert code == expected_code, err + out
    return sizes


def test_simple_command_skips_expensive_specialty_regexes():
    sizes = _compile_sizes_for("echo hello")
    # Baseline 2026-12-07: the largest encoded-exec, fetch-pipe, infra,
    # publish, Windows-rm, and protection regexes alone were roughly 6.9k
    # pattern characters and about half of destructive-gate compile time.
    assert sum(size for size in sizes if size >= 700) == 0


def test_encoded_probe_still_compiles_and_blocks():
    original = re.compile
    saw_encoded_shape = False

    def probe(pattern, flags=0):
        nonlocal saw_encoded_shape
        if "encodedcommand" in str(pattern).lower():
            saw_encoded_shape = True
        return original(pattern, flags)

    re.compile = probe
    try:
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "exec",
            "tool_input": {"command": "python -c 'import subprocess'"},
            "session_id": "compile-probe",
        }
        code, out, err = _hookrun._run_one("destructive-gate.py", payload)
    finally:
        re.compile = original
    assert code == 2
    assert saw_encoded_shape
    assert "encoded/obfuscated execution" in out


def _load_destructive(name="destructive_compile_contract"):
    spec = importlib.util.spec_from_file_location(
        name, "scripts/destructive-gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_lazy_wrapper_preserves_regex_object_semantics():
    gate = _load_destructive()
    assert gate.SQL_DESTRUCTIVE.search("DROP TABLE users")
    assert gate.GIT_RECOVERY_KILL.search("net  user alice /delete")
    assert gate.GIT_RECOVERY_KILL.search("reg   delete \\\\HOST\\HKLM\\Software\\X")


def test_prefilter_inventory_is_explicit_and_bounded():
    gate = _load_destructive("destructive_compile_inventory")
    expected = {
        "ACL_WIPE", "CHMOD_DANGEROUS", "DISK_WIPE", "ENCODED_EXEC",
        "FETCH_PIPE_EXEC", "FILE_DESTROY", "GIT_BRANCH_FORCE_DELETE",
        "GIT_BULK_DISCARD", "GIT_CLEAN_DRY_RUN", "GIT_CLEAN_FORCE",
        "GIT_FORCE_PUSH", "GIT_FORCE_SWITCH", "GIT_RECOVERY_KILL",
        "GIT_RESET_HARD", "GIT_STASH_DROP", "INFRA_DESTROY",
        "PROTECTION_KILL", "PS_PIPE_DELETE", "PUBLISH_DEPLOY",
        "RM_RF_RE", "SECURE_ERASE", "SESSION_KILL", "SQL_CLIENTS",
        "SQL_DESTRUCTIVE", "SQL_WARN", "WIN_DISK_WIPE", "WIN_RM_RE",
        "WIN_RM_RE_NOTARGET", "WIN_RM_RE_PATH_FIRST", "_GIT_EXEC_FLAGS",
        "_GIT_SEG", "_STATE_SUBST_TARGET",
    }
    actual = {
        name for name, value in vars(gate).items()
        if isinstance(value, gate._LazyRegex)
        and not gate._regex_possible(value.pattern, "")
    }
    assert actual == expected


def test_devin_output_redirect_without_cd_skips_state_regexes():
    cmd = ("python audit.py > .devin/scratch/x.out 2>&1; "
           "echo audit_rc=$?; pwsh -File export.ps1 -DryRun "
           ">> .devin/scratch/x.out 2>&1")
    sizes = _compile_sizes_for(cmd)
    assert not any(size >= 5000 for size in sizes)


def test_devin_cd_shape_still_compiles_state_regexes():
    sizes = _compile_sizes_for("cd devin && find . -delete", expected_code=2)
    assert any(size >= 5000 for size in sizes)


def _compile_patterns_for(command, expected_code=0):
    original = re.compile
    patterns = []

    def probe(pattern, flags=0):
        patterns.append(str(pattern))
        return original(pattern, flags)

    re.compile = probe
    try:
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "exec",
            "tool_input": {"command": command},
            "session_id": "compile-probe",
        }
        code, out, err = _hookrun._run_one("destructive-gate.py", payload)
    finally:
        re.compile = original
    assert code == expected_code, err + out
    return patterns


def test_simple_command_skips_impossible_small_gate_regexes():
    patterns = _compile_patterns_for("echo hello")
    assert not any(p.startswith("\\brm\\s+") for p in patterns)
    assert not any("PhysicalDrive" in p or "zero-superblock" in p for p in patterns)
    assert not any("remove-item|rename-item" in p.lower() and "xargs" in p.lower() for p in patterns)
    assert not any("nul|con|aux|prn" in p for p in patterns)
    assert not any("delete\\s+from" in p.lower() for p in patterns)
    assert not any("git(?:\\." in p and "branch" in p for p in patterns)
    assert not any("command|builtin|exec|eval" in p and "git(?:\\." in p for p in patterns)


def test_relevant_shapes_still_compile_small_gate_regexes():
    git_patterns = _compile_patterns_for("git branch -D topic", expected_code=2)
    assert any("git(?:\\." in p and "branch" in p for p in git_patterns)
    rm_cmd = "rm" + " -rf /"
    rm_patterns = _compile_patterns_for(rm_cmd, expected_code=2)
    assert any(p.startswith("\\brm\\s+") for p in rm_patterns)
    subst_patterns = _compile_patterns_for("rm $(echo x)", expected_code=2)
    assert any("xargs" in p.lower() and "\\$\\(" in p for p in subst_patterns)


def test_shell_status_expansion_skips_encoded_regex():
    original = re.compile
    saw_encoded_shape = False

    def probe(pattern, flags=0):
        nonlocal saw_encoded_shape
        if "encodedcommand" in str(pattern).lower():
            saw_encoded_shape = True
        return original(pattern, flags)

    re.compile = probe
    try:
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "exec",
            "tool_input": {"command": "python audit.py > out 2>&1; echo audit_rc=$?"},
            "session_id": "compile-probe",
        }
        code, out, err = _hookrun._run_one("destructive-gate.py", payload)
    finally:
        re.compile = original
    assert code == 0, err + out
    assert not saw_encoded_shape


def test_simple_command_skips_normalization_regexes():
    patterns = _compile_patterns_for("echo hello")
    assert not any(p.startswith("\\$?([") for p in patterns)
    assert not any(p.startswith("(''") for p in patterns)
    assert not any("(?<![A-Za-z]:)" in p or "$IFS" in p for p in patterns)


def test_quoted_and_escaped_shapes_still_normalize():
    gate = _load_destructive("destructive_normalization_controls")
    assert gate.build_scan_command("echo 'x'") == "echo x"
    dangerous = "r\\m" " -rf /"
    assert "rm" + " -rf /" in gate.build_scan_command(dangerous)


def test_git_status_skips_irrelevant_git_and_infra_regexes():
    patterns = _compile_patterns_for("git status --short")
    assert not any(r"git(?:\." in p and r"\s+push\b" in p.lower()
                   for p in patterns)
    assert not any(r"git(?:\." in p and r"\s+clean\s+" in p.lower()
                   for p in patterns)
    assert not any(r"git(?:\." in p and r"\s+branch\s+" in p.lower()
                   for p in patterns)
    assert not any(r"git(?:\." in p and r"reset\s+--hard" in p.lower()
                   for p in patterns)
    assert not any(r"git(?:\." in p and r"stash\s+" in p.lower()
                   for p in patterns)
    assert not any(r"git(?:\." in p and r"reflog\s+expire" in p.lower()
                   for p in patterns)
    assert not any("terraform" in p.lower() and "kubectl" in p.lower()
                   for p in patterns)
    assert not any("command|builtin|exec|eval" in p and r"git(?:\." in p
                   for p in patterns)
