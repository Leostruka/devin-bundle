"""Regression: memory store must accept source files beneath symlinked
ancestor directories.

On macOS the system temp dir lives under /var/folders where /var is a
symlink to /private/var. distill.py writes its ingest temp file there, so
`propose --file` on macOS always walked a symlinked ancestor in
_local_directory and died with E_IO - the store was unusable for any file
under a symlinked ancestor (CI macos-latest red, distilled ingest broken).
The kernel follows ancestor symlinks on open() regardless; refusing them
never protected anything. The fix resolves the directory chain before
walking it. The file itself is still opened O_NOFOLLOW and race-checked.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WRAPPER = ROOT / "extensions" / "devin-memory" / "wrapper.py"


def _propose(file_path, key, state_dir):
    env = dict(os.environ, LOCALAPPDATA=str(state_dir), XDG_STATE_HOME=str(state_dir))
    return subprocess.run(
        [sys.executable, str(WRAPPER), "propose", "--key", key,
         "--file", str(file_path), "--scope", "project"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=30)


def _make_link(link, target):
    """Create a directory link without needing privileges where possible.

    POSIX: symlink. Windows: junction (reparse point, no admin needed) -
    exercises the same FILE_ATTRIBUTE_REPARSE_POINT rejection path."""
    if os.name == "nt":
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            pytest.skip(f"cannot create junction: {r.stderr.strip()}")
    else:
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError as exc:
            pytest.skip(f"cannot create symlink: {exc}")


def test_propose_accepts_file_beneath_symlinked_ancestor(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    lesson = real / "lesson.md"
    lesson.write_text("symlinked ancestor lesson body", encoding="utf-8")
    link = tmp_path / "link"
    _make_link(link, real)

    state = tmp_path / "memstate"
    proc = _propose(link / "lesson.md", "symlink-ancestor-test", state)
    assert proc.returncode == 0, proc.stdout + proc.stderr

    # the proposal really landed in the isolated store
    env = dict(os.environ, LOCALAPPDATA=str(state), XDG_STATE_HOME=str(state))
    status = subprocess.run(
        [sys.executable, str(WRAPPER), "--json", "status"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=30)
    payload = json.loads(status.stdout)
    result = payload.get("result", payload)
    assert result.get("pending", 0) >= 1, f"no pending proposal: {status.stdout}"


def test_propose_still_rejects_symlinked_file_itself(tmp_path):
    """The fix resolves ancestor directories only. A symlinked final file
    must still be refused - O_NOFOLLOW protection is unchanged."""
    real = tmp_path / "real.md"
    real.write_text("real file body", encoding="utf-8")
    link = tmp_path / "link.md"
    if os.name == "nt":
        pytest.skip("file symlinks need privilege on Windows; covered on POSIX CI")
    try:
        link.symlink_to(real)
    except OSError as exc:
        pytest.skip(f"cannot create symlink: {exc}")

    state = tmp_path / "memstate"
    proc = _propose(link, "symlinked-file-test", state)
    assert proc.returncode != 0
    assert "E_IO" in proc.stdout + proc.stderr
