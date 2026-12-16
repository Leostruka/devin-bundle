"""scripts/staged-artifact-guard.py hook contract."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "staged-artifact-guard.py"
PY = sys.executable

pytestmark = pytest.mark.skipif(shutil.which("git") is None,
                                reason="git executable required")


def run_hook(payload, cwd=None, env=None):
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        [PY, str(SCRIPT)], input=json.dumps(payload),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(cwd or ROOT), env=merged)


def payload(command, workdir=None, tool="exec"):
    ti = {"command": command}
    if workdir is not None:
        ti["workdir"] = str(workdir)
    return {"hook_event_name": "PreToolUse", "tool_name": tool,
            "tool_input": ti}


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True,
        capture_output=True, text=True, encoding="utf-8", errors="replace")


def init_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    git(repo, "config", "user.name", "Fixture User")
    git(repo, "config", "user.email", "fixture@example.com")
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    git(repo, "add", "README.md")
    git(repo, "commit", "-qm", "base")
    return repo


def stage_bytes(repo, rel, data):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, int):
        with open(path, "wb") as f:
            f.seek(data - 1)
            f.write(b"\0")
    else:
        path.write_bytes(data)
    git(repo, "add", rel)
    return path


def large_bytes(size=1024 * 1024 + 1):
    return size


def test_non_exec_payload_is_silent(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "big.bin", large_bytes())
    r = run_hook(payload("git commit -m x", repo, tool="write"), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_non_commit_exec_is_silent(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "big.bin", large_bytes())
    r = run_hook(payload("git status --short", repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_commit_with_clean_index_is_silent(tmp_path):
    repo = init_repo(tmp_path)
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_small_text_fixture_is_silent(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "fixture.bin", b"small intentional fixture\n")
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_large_staged_blob_blocks_commit(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/reel.mp4", large_bytes())
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    out = json.loads(r.stdout)
    assert out["decision"] == "block"
    reason = out["reason"]
    assert "artifacts/reel.mp4" in reason
    assert "1048577" in reason
    assert "git restore --staged" in reason


def test_small_media_blob_is_allowed(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "tiny.mp4", b"tiny generated media")
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_generated_media_over_soft_limit_blocks(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", 300 * 1024)
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    reason = json.loads(r.stdout)["reason"]
    assert "proof.mp4" in reason
    assert "generated media" in reason


def test_exact_path_allowance_is_honored(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/reel.mp4", large_bytes())
    env = {"BUNDLE_STAGED_ARTIFACT_ALLOW": "artifacts/reel.mp4"}
    r = run_hook(payload("git commit -m x", repo), cwd=repo, env=env)
    assert r.returncode == 0
    assert r.stdout == ""


def test_inline_allowance_assignment_is_honored(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/reel.mp4", large_bytes())
    cmd = "BUNDLE_STAGED_ARTIFACT_ALLOW=artifacts/reel.mp4 git commit -m x"
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_env_command_allowance_assignment_is_honored(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/reel.mp4", large_bytes())
    cmd = "env BUNDLE_STAGED_ARTIFACT_ALLOW=artifacts/reel.mp4 git commit -m x"
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_exported_allowance_in_same_command_is_honored(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/reel.mp4", large_bytes())
    cmd = "export BUNDLE_STAGED_ARTIFACT_ALLOW=artifacts/reel.mp4 && git commit -m x"
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_allowance_inside_commit_message_does_not_bypass(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/reel.mp4", large_bytes())
    cmd = 'git commit -m "BUNDLE_STAGED_ARTIFACT_ALLOW=artifacts/reel.mp4"'
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 2
    assert "artifacts/reel.mp4" in json.loads(r.stdout)["reason"]


def load_guard():
    import importlib.util
    spec = importlib.util.spec_from_file_location("staged_artifact_guard", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shell_tokenizer_treats_commit_message_as_data():
    mod = load_guard()
    hits = mod.find_commit_invocations(
        'git commit -m "fix; git commit --dry-run"', "/repo")
    assert len(hits) == 1
    assert hits[0]["repo"] == os.path.abspath("/repo")


def test_git_c_quoted_path_is_used(tmp_path):
    repo = init_repo(tmp_path / "repo with space")
    stage_bytes(repo, "proof.mp4", large_bytes())
    outside = tmp_path / "outside"
    outside.mkdir()
    cmd = f'git -C "{repo}" commit -m x'
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2
    assert "proof.mp4" in json.loads(r.stdout)["reason"]


def test_cd_then_git_commit_uses_changed_directory(tmp_path):
    repo = init_repo(tmp_path / "nested")
    stage_bytes(repo, "proof.mp4", large_bytes())
    outside = tmp_path / "outside"
    outside.mkdir()
    cmd = f'cd "{repo}" && git commit -m x'
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2
    assert "proof.mp4" in json.loads(r.stdout)["reason"]


def test_inline_git_config_before_commit_is_still_detected(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("git -c user.name=x commit -m x", repo), cwd=repo)
    assert r.returncode == 2


def test_real_dry_run_does_not_scan_index(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("git commit --dry-run -m x", repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_dry_run_text_inside_message_does_not_disable_guard(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload('git commit -m "not a --dry-run"', repo), cwd=repo)
    assert r.returncode == 2


def test_echoed_git_commit_text_is_not_command(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload('echo "git commit -m x"', repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_deleted_large_file_does_not_block(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "old.mp4", large_bytes())
    git(repo, "commit", "-qm", "add large")
    git(repo, "rm", "-q", "old.mp4")
    r = run_hook(payload("git commit -m remove", repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_index_size_not_post_stage_worktree_size_decides(tmp_path):
    repo = init_repo(tmp_path)
    path = stage_bytes(repo, "proof.mp4", large_bytes())
    path.write_bytes(b"tiny after staging")
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    assert "1048577" in json.loads(r.stdout)["reason"]


def test_identical_blob_staged_at_two_paths_reports_both(tmp_path):
    repo = init_repo(tmp_path)
    data = b"x" * (300 * 1024)
    stage_bytes(repo, "a/proof.mp4", data)
    stage_bytes(repo, "b/proof.mp4", data)
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    reason = json.loads(r.stdout)["reason"]
    assert "a/proof.mp4" in reason
    assert "b/proof.mp4" in reason


def test_renamed_large_file_blocks_new_path(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "small.txt", b"base\n")
    git(repo, "commit", "-qm", "add small")
    git(repo, "mv", "small.txt", "renamed.mp4")
    staged = repo / "renamed.mp4"
    with open(staged, "ab") as f:
        f.truncate(large_bytes())
    git(repo, "add", "renamed.mp4")
    r = run_hook(payload("git commit -m rename", repo), cwd=repo)
    assert r.returncode == 2
    assert "renamed.mp4" in json.loads(r.stdout)["reason"]


def test_initial_commit_index_is_scanned(tmp_path):
    repo = tmp_path / "initial"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    git(repo, "config", "user.name", "Fixture User")
    git(repo, "config", "user.email", "fixture@example.com")
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("git commit -m initial", repo), cwd=repo)
    assert r.returncode == 2
    assert "proof.mp4" in json.loads(r.stdout)["reason"]


def test_more_than_ten_violations_are_capped_with_count(tmp_path):
    repo = init_repo(tmp_path)
    for i in range(12):
        stage_bytes(repo, f"artifacts/proof-{i:02d}.mp4", 300 * 1024)
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    reason = json.loads(r.stdout)["reason"]
    assert "- artifacts/proof-00.mp4" in reason
    assert "2 more" in reason
    assert "proof-11.mp4" not in reason


def test_multiple_repositories_in_one_shell_command_are_identified(tmp_path):
    repo_a = init_repo(tmp_path / "a")
    repo_b = init_repo(tmp_path / "b")
    stage_bytes(repo_a, "proof.mp4", large_bytes())
    stage_bytes(repo_b, "proof.mp4", large_bytes())
    cmd = (f'git -C "{repo_a}" commit -m a && '
           f'git -C "{repo_b}" commit -m b')
    r = run_hook(payload(cmd, tmp_path), cwd=tmp_path)
    assert r.returncode == 2
    reason = json.loads(r.stdout)["reason"]
    assert str(repo_a) in reason
    assert str(repo_b) in reason


def test_pre_exec_guard_chain_blocks_large_staged_artifact(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    hook = ROOT / "scripts" / "pre-exec-guard.py"
    r = subprocess.run(
        [PY, str(hook)], input=json.dumps(payload("git commit -m x", repo)),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(repo))
    assert r.returncode == 2
    assert "proof.mp4" in json.loads(r.stdout)["reason"]


def test_path_with_space_blocks_and_is_reported_exactly(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "dir with space/proof video.mp4", large_bytes())
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    assert "dir with space/proof video.mp4" in json.loads(r.stdout)["reason"]


def test_unicode_path_blocks_and_is_reported_exactly(tmp_path):
    repo = init_repo(tmp_path)
    rel = "mídia/prova-ção.mp4"
    stage_bytes(repo, rel, large_bytes())
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    assert rel in json.loads(r.stdout)["reason"]


def test_raw_parser_preserves_newline_in_filename():
    mod = load_guard()
    raw = (b":000000 100644 " + b"0" * 40 + b" " + b"1" * 40 +
           b" A\0line1\nline2.mp4\0")
    entries = mod.parse_raw_diff_z(raw)
    assert entries == [{"path": "line1\nline2.mp4", "sha": "1" * 40,
                        "status": "A"}]


def test_allowance_supports_comma_whitespace_and_windows_separators(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "dir with space/proof video.mp4", large_bytes())
    env = {"BUNDLE_STAGED_ARTIFACT_ALLOW": r" other.bin, dir with space\proof video.mp4 "}
    r = run_hook(payload("git commit -m x", repo), cwd=repo, env=env)
    assert r.returncode == 0


def test_allowance_does_not_cover_sibling_path(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/allowed.mp4", large_bytes())
    stage_bytes(repo, "artifacts/other.mp4", large_bytes())
    env = {"BUNDLE_STAGED_ARTIFACT_ALLOW": "artifacts/allowed.mp4"}
    r = run_hook(payload("git commit -m x", repo), cwd=repo, env=env)
    assert r.returncode == 2
    reason = json.loads(r.stdout)["reason"]
    assert "artifacts/other.mp4" in reason
    assert "artifacts/allowed.mp4:" not in reason


def test_block_reason_contains_exact_restore_command(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "dir with space/proof video.mp4", large_bytes())
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    reason = json.loads(r.stdout)["reason"]
    assert "git restore --staged -- 'dir with space/proof video.mp4'" in reason


def test_exact_dry_run_text_as_message_does_not_disable_guard(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload('git commit -m "--dry-run"', repo), cwd=repo)
    assert r.returncode == 2


def test_file_message_form_is_scanned(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    (repo / "msg.txt").write_text("commit message\n", encoding="utf-8")
    r = run_hook(payload("git commit -F msg.txt", repo), cwd=repo)
    assert r.returncode == 2


def test_non_repository_fails_open(tmp_path):
    r = run_hook(payload("git commit -m x", tmp_path), cwd=tmp_path)
    assert r.returncode == 0
    assert r.stdout == ""


def test_amend_with_unmodified_large_head_file_is_silent(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "old.bin", large_bytes())
    git(repo, "commit", "-qm", "large base")
    (repo / "small.txt").write_text("small\n", encoding="utf-8")
    git(repo, "add", "small.txt")
    r = run_hook(payload("git commit --amend --no-edit", repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_allow_empty_without_staged_diff_is_silent(tmp_path):
    repo = init_repo(tmp_path)
    r = run_hook(payload("git commit --allow-empty -m x", repo), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_newline_separated_git_commit_is_detected(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = 'printf setup\n git commit -m x'
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 2


def test_newline_inside_quoted_message_is_not_a_separator(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    mod = load_guard()
    hits = mod.find_commit_invocations(
        'git commit -m "first line\nnot a git commit"', str(repo))
    assert len(hits) == 1


def test_relative_git_c_directory_is_resolved(tmp_path):
    repo = init_repo(tmp_path / "base")
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = 'git -C repo commit -m x'
    r = run_hook(payload(cmd, tmp_path / "base"), cwd=tmp_path / "base")
    assert r.returncode == 2


def test_path_qualified_git_binary_is_detected(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    git_exe = shutil.which("git") or "git"
    r = run_hook(payload(f'"{git_exe}" commit -m x', repo), cwd=repo)
    assert r.returncode == 2


def test_heredoc_body_does_not_hide_following_real_commit(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = "cat > msg <<'EOF'\ngit commit -m fake\nEOF\ngit commit -F msg"
    mod = load_guard()
    hits = mod.find_commit_invocations(cmd, str(repo))
    assert len(hits) == 1
    assert hits[0]["args"][:2] == ["-F", "msg"]


def test_heredoc_inside_command_substitution_does_not_inject_commit(tmp_path):
    repo = init_repo(tmp_path)
    mod = load_guard()
    cmd = 'git commit -m "$(cat <<\'EOF\'\ngit commit -m fake\nEOF\n)"'
    hits = mod.find_commit_invocations(cmd, str(repo))
    assert len(hits) == 1
    assert hits[0]["args"][0] == "-m"


def test_parenthesized_cd_and_commit_are_detected(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = f'(cd "{repo}" && git commit -m x)'
    r = run_hook(payload(cmd, tmp_path), cwd=tmp_path)
    assert r.returncode == 2


def test_generated_media_exact_soft_limit_is_allowed(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "boundary.mp4", 256 * 1024)
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 0


def test_generated_media_one_byte_over_soft_limit_blocks(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "boundary.mp4", 256 * 1024 + 1)
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2


def test_hard_limit_exactly_one_mebibyte_is_allowed(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "blob.dat", 1024 * 1024)
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 0


def test_generated_extension_matching_is_case_insensitive(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "PROOF.MP4", 300 * 1024)
    r = run_hook(payload("git commit -m x", repo), cwd=repo)
    assert r.returncode == 2


def test_absolute_path_allowance_inside_repo_is_accepted(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/reel.mp4", large_bytes())
    env = {"BUNDLE_STAGED_ARTIFACT_ALLOW": str(repo / "artifacts" / "reel.mp4")}
    r = run_hook(payload("git commit -m x", repo), cwd=repo, env=env)
    assert r.returncode == 0


def test_absolute_allowance_outside_repo_does_not_allow(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "artifacts/reel.mp4", large_bytes())
    env = {"BUNDLE_STAGED_ARTIFACT_ALLOW": str(tmp_path / "artifacts" / "reel.mp4")}
    r = run_hook(payload("git commit -m x", repo), cwd=repo, env=env)
    assert r.returncode == 2


def test_if_then_git_commit_is_detected(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = 'if true; then git commit -m x; fi'
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 2


def test_loop_body_git_commit_is_detected(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = 'for x in one; do git commit -m x; done'
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 2


def test_negated_git_commit_is_detected(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = '! git commit -m x'
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 2


def test_cat_file_batch_input_deduplicates_repeated_blob_ids(monkeypatch):
    mod = load_guard()
    oid = "a" * 40
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(kwargs.get("input"))
        class Result:
            returncode = 0
            stdout = (oid + " blob 12\n").encode("ascii")
        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    entries = [{"path": "x", "sha": oid}, {"path": "y", "sha": oid}]
    assert mod._sizes("repo", entries, {}) == {"x": 12, "y": 12}
    assert calls[0].decode("ascii").count(oid) == 1


def test_git_queries_use_bounded_hook_timeout(monkeypatch):
    mod = load_guard()
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(kwargs)
        class Result:
            returncode = 1
            stdout = b""
        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)
    mod._staged_entries("repo", {})
    assert calls[0]["timeout"] == mod.GIT_TIMEOUT_SECONDS
    assert mod.GIT_TIMEOUT_SECONDS <= 2


def test_non_git_commands_skip_shell_tokenization(monkeypatch):
    mod = load_guard()

    def explode(command):
        raise AssertionError("tokenizer should not run")

    monkeypatch.setattr(mod, "_shell_tokens", explode)
    command = "python - <<'PY'\nprint('no vcs here')\nPY"
    assert mod.find_commit_invocations(command, "repo") == []


def test_repeated_commit_invocations_scan_same_repo_once(monkeypatch, tmp_path):
    mod = load_guard()
    payload_json = json.dumps(payload(
        'git commit -m one && git commit -m two', tmp_path))
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(payload_json))
    calls = []
    monkeypatch.setattr(mod, "_staged_entries",
                        lambda repo, invocation: calls.append(repo) or [])
    monkeypatch.setattr(mod, "_sizes", lambda repo, entries, invocation: {})
    mod.main()
    assert calls == [str(tmp_path)]


def test_global_git_dir_and_work_tree_are_honored(tmp_path):
    repo = init_repo(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = (f'git --git-dir "{repo / ".git"}" --work-tree "{repo}" '
           'commit -m x')
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2


def test_assigned_global_git_dir_and_work_tree_are_honored(tmp_path):
    repo = init_repo(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = (f'git --git-dir="{repo / ".git"}" --work-tree="{repo}" '
           'commit -m x')
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2


def test_separate_git_dir_layout_is_scanned(tmp_path):
    gitdir = tmp_path / "metadata.git"
    repo = tmp_path / "worktree"
    subprocess.run(["git", "init", "-q", "--separate-git-dir",
                    str(gitdir), str(repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@example.com"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "T"],
                   check=True, capture_output=True)
    (repo / "base.txt").write_text("base", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "base.txt"], check=True,
                   capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "base"],
                   check=True, capture_output=True)
    stage_bytes(repo, "proof.mp4", large_bytes())
    outside = tmp_path / "outside"
    outside.mkdir()
    cmd = (f'git --git-dir "{gitdir}" --work-tree "{repo}" commit -m x')
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2


def test_relative_global_git_dir_and_work_tree_are_resolved_after_c(tmp_path):
    repo = init_repo(tmp_path / "base")
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = ('git -C base/repo --git-dir .git --work-tree . '
           'commit -m x')
    r = run_hook(payload(cmd, tmp_path), cwd=tmp_path)
    assert r.returncode == 2


def test_allowance_environment_is_bounded_and_ignores_pathological_entries(monkeypatch):
    mod = load_guard()
    entries = [f"path-{i}.mp4" for i in range(mod.MAX_ALLOWANCES + 20)]
    entries.append("x" * (mod.MAX_ALLOWANCE_CHARS + 1) + ".mp4")
    monkeypatch.setenv("BUNDLE_STAGED_ARTIFACT_ALLOW", ",".join(entries))
    allowances = mod._allowances("repo")
    assert len(allowances) <= mod.MAX_ALLOWANCES
    assert "path-0.mp4" in allowances
    assert not any(len(item) > mod.MAX_ALLOWANCE_CHARS for item in allowances)


def test_control_characters_in_paths_are_escaped_for_terminal_output():
    mod = load_guard()
    rel = "bad-\x1b.mp4"
    assert "\x1b" not in mod._display_path(rel)
    assert mod._display_path(rel) == "bad-\\x1b.mp4"
    assert mod._quote_path(rel) == "$'bad-\\x1b.mp4'"


def test_newline_path_is_escaped_with_exact_bash_corrective():
    mod = load_guard()
    rel = "line1\nline2.mp4"
    assert mod._display_path(rel) == "line1\\nline2.mp4"
    assert "\n" not in mod._display_path(rel)
    assert mod._quote_path(rel) == "$'line1\\nline2.mp4'"


def test_control_free_paths_keep_standard_shell_quoting():
    mod = load_guard()
    rel = "dir with space/proof video.mp4"
    assert mod._display_path(rel) == rel
    assert mod._quote_path(rel) == "'dir with space/proof video.mp4'"


def cacheinfo(repo, mode, sha, path):
    git(repo, "update-index", "--add", "--cacheinfo", f"{mode},{sha},{path}")


def test_submodule_gitlink_is_not_treated_as_blob_artifact(tmp_path):
    repo = init_repo(tmp_path)
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    cacheinfo(repo, "160000", head, "vendor/sub")
    r = run_hook(payload("git commit -m submodule", repo), cwd=repo)
    assert r.returncode == 0


def test_symlink_entry_is_not_confused_with_target_size(tmp_path):
    repo = init_repo(tmp_path)
    target = git(repo, "hash-object", "-w", "--stdin").stdout.strip()
    # The default empty stdin blob models a tiny symlink payload. A symlink
    # must be judged by its repository object, never by target file size.
    cacheinfo(repo, "120000", target, "links/proof.mp4")
    r = run_hook(payload("git commit -m symlink", repo), cwd=repo)
    assert r.returncode == 0


def test_quoted_heredoc_like_text_does_not_mask_following_commit(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = 'echo "documentation uses <<EOF literally"\ngit commit -m x'
    mod = load_guard()
    hits = mod.find_commit_invocations(cmd, str(repo))
    assert len(hits) == 1
    r = run_hook(payload(cmd, repo), cwd=repo)
    assert r.returncode == 2


def test_allowance_backslash_normalization_is_platform_specific():
    mod = load_guard()
    rel = r"dir\proof.mp4"
    assert mod._normalize_allowance_path(rel, windows=True) == "dir/proof.mp4"
    assert mod._normalize_allowance_path(rel, windows=False) == rel


def test_git_dir_env_assignment_before_commit_is_honored(tmp_path):
    repo = init_repo(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = (f'GIT_DIR="{repo / ".git"}" GIT_WORK_TREE="{repo}" '
           'git commit -m x')
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2


def test_env_command_git_dir_assignment_is_honored(tmp_path):
    repo = init_repo(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    stage_bytes(repo, "proof.mp4", large_bytes())
    cmd = (f'env GIT_DIR="{repo / ".git"}" GIT_WORK_TREE="{repo}" '
           'git commit -m x')
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2


def test_dry_run_after_end_of_options_is_a_path_not_a_flag(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload('git commit -m x -- --dry-run', repo), cwd=repo)
    assert r.returncode == 2


def test_help_after_end_of_options_is_a_path_not_a_flag(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload('git commit -m x -- --help', repo), cwd=repo)
    assert r.returncode == 2


def test_git_index_backslash_is_not_collapsed_into_slash_for_allowance(monkeypatch):
    mod = load_guard()
    monkeypatch.setenv("BUNDLE_STAGED_ARTIFACT_ALLOW", "dir/proof.mp4")
    sizes = {r"dir\proof.mp4": mod.HARD_LIMIT_BYTES + 1}
    violations = mod._violations(sizes, "repo")
    assert [item[0] for item in violations] == [r"dir\proof.mp4"]


def test_same_worktree_with_distinct_git_dirs_is_scanned_once_per_index(monkeypatch, tmp_path):
    mod = load_guard()
    payload_json = json.dumps(payload("git commit -m x", tmp_path))
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(payload_json))
    invocations = [
        {"repo": str(tmp_path), "args": [], "git_dir": str(tmp_path / "one.git"), "work_tree": str(tmp_path)},
        {"repo": str(tmp_path), "args": [], "git_dir": str(tmp_path / "two.git"), "work_tree": str(tmp_path)},
    ]
    monkeypatch.setattr(mod, "find_commit_invocations", lambda command, workdir: invocations)
    calls = []
    monkeypatch.setattr(mod, "_staged_entries",
                        lambda repo, invocation: calls.append(invocation["git_dir"]) or [])
    monkeypatch.setattr(mod, "_sizes", lambda repo, entries, invocation: {})
    mod.main()
    assert calls == [str(tmp_path / "one.git"), str(tmp_path / "two.git")]


def test_surrogateescape_bytes_are_hex_escaped_for_json_and_shell():
    mod = load_guard()
    rel = "bad-\udcff.mp4"
    assert mod._display_path(rel) == "bad-\\xff.mp4"
    assert mod._quote_path(rel) == "$'bad-\\xff.mp4'"
    json.dumps({"reason": mod._display_path(rel)}, ensure_ascii=False)


def test_write_to_process_normalized_commit_scans_staged_index(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("git commit -m x", tool="write_to_process"), cwd=repo)
    assert r.returncode == 2
    assert "proof.mp4" in r.stdout


def test_write_to_process_normalized_dry_run_stays_silent(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("git commit --dry-run", tool="write_to_process"), cwd=repo)
    assert r.returncode == 0
    assert r.stdout == ""


def test_wtp_leading_cd_target_common_and_conservative_shapes(tmp_path):
    mod = load_guard()
    repo = tmp_path / "repo"
    repo.mkdir()
    base = str(tmp_path)
    assert mod._leading_cd_target("cd repo", base) == str(repo)
    assert mod._leading_cd_target('cd "repo" && git status', base) is None
    assert mod._leading_cd_target("cd missing", base) is None
    assert mod._leading_cd_target("cd repo | cat", base) is None
    assert mod._leading_cd_target("(cd repo)", base) is None
    assert mod._leading_cd_target("cd repo extra", base) is None
    assert mod._leading_cd_target("cd $WHERE", base) is None


def test_wtp_cwd_state_is_scoped_by_shell_id(tmp_path, monkeypatch):
    mod = load_guard()
    state = tmp_path / "state"
    monkeypatch.setenv("DEVIN_STATE_DIR", str(state))
    repo = tmp_path / "repo"
    repo.mkdir()
    base_payload = {"session_id": "s", "tool_name": "write_to_process"}

    def tracked(shell, command):
        payload = dict(base_payload)
        payload["tool_input"] = {"shell_id": shell, "command": command}
        return mod._track_wtp_cwd(payload, command, str(tmp_path))

    assert tracked("a", "cd repo") == str(repo)
    assert tracked("a", "git status") == str(repo)
    assert tracked("b", "git status") == str(tmp_path)


def test_wtp_cwd_state_ignores_pipeline_and_missing_directory(tmp_path, monkeypatch):
    mod = load_guard()
    state = tmp_path / "state"
    monkeypatch.setenv("DEVIN_STATE_DIR", str(state))
    repo = tmp_path / "repo"
    repo.mkdir()
    payload = {
        "session_id": "s", "tool_name": "write_to_process",
        "tool_input": {"shell_id": "shell", "command": "cd repo | cat"},
    }
    assert mod._track_wtp_cwd(payload, "cd repo | cat", str(tmp_path)) == str(tmp_path)
    payload["tool_input"]["command"] = "cd missing"
    assert mod._track_wtp_cwd(payload, "cd missing", str(tmp_path)) == str(tmp_path)


def test_trailing_comment_dry_run_does_not_disable_guard(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("git commit -m x # --dry-run", repo), cwd=repo)
    assert r.returncode == 2
    assert "proof.mp4" in r.stdout


def test_midword_hash_dry_run_text_remains_message_data(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("git commit -m x#--dry-run", repo), cwd=repo)
    assert r.returncode == 2


def test_quoted_hash_dry_run_text_remains_message_data(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload('git commit -m "# --dry-run"', repo), cwd=repo)
    assert r.returncode == 2


def test_full_line_comment_does_not_create_commit_invocation(tmp_path):
    mod = load_guard()
    assert mod.find_commit_invocations("# git commit -m x", str(tmp_path)) == []


def test_env_ignore_environment_commit_scans_staged_index(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("env -i git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    assert "proof.mp4" in r.stdout


def test_time_portable_option_commit_scans_staged_index(tmp_path):
    repo = init_repo(tmp_path)
    stage_bytes(repo, "proof.mp4", large_bytes())
    r = run_hook(payload("time -p git commit -m x", repo), cwd=repo)
    assert r.returncode == 2
    assert "proof.mp4" in r.stdout


def msys_drive_form(path):
    text = str(path)
    return "/" + text[0].lower() + text[2:].replace("\\", "/")


@pytest.mark.skipif(os.name != "nt", reason="MSYS drive translation requires ntpath semantics")
def test_msys_cd_then_git_commit_uses_translated_drive(tmp_path):
    repo = init_repo(tmp_path / "repo")
    stage_bytes(repo, "proof.mp4", large_bytes())
    outside = tmp_path / "outside"
    outside.mkdir()
    cmd = f'cd "{msys_drive_form(repo)}" && git commit -m x'
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2
    assert "proof.mp4" in r.stdout


@pytest.mark.skipif(os.name != "nt", reason="MSYS drive translation requires ntpath semantics")
def test_msys_git_c_uses_translated_drive(tmp_path):
    repo = init_repo(tmp_path / "repo")
    stage_bytes(repo, "proof.mp4", large_bytes())
    outside = tmp_path / "outside"
    outside.mkdir()
    cmd = f'git -C "{msys_drive_form(repo)}" commit -m x'
    r = run_hook(payload(cmd, outside), cwd=outside)
    assert r.returncode == 2
    assert "proof.mp4" in r.stdout


def test_msys_drive_translation_is_guarded_off_posix(tmp_path):
    mod = load_guard()
    saved = os.name
    try:
        os.name = "posix"
        assert mod._resolve_cd(str(tmp_path), "/d/work/x") != r"D:\work\x"
    finally:
        os.name = saved
