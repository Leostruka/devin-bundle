"""Contract tests for LEO's situation-aware quick-start menu."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[2]
MENU = ROOT / "skills" / "leo" / "scripts" / "leo_menu.py"


def run_menu(*args, cwd=ROOT):
    proc = subprocess.run(
        [sys.executable, str(MENU), *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError(
            f"stdout is not JSON: rc={proc.returncode} stdout={proc.stdout!r} stderr={proc.stderr!r}"
        ) from exc
    return proc.returncode, payload, proc.stderr


def init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=path, check=True, capture_output=True, text=True)
    return path


def test_menu_cli_exists_and_emits_contract_envelope(tmp_path):
    repo = init_repo(tmp_path / "repo")
    repo.mkdir(exist_ok=True)
    rc, payload, _ = run_menu("menu", "--root", str(repo))
    assert rc == 0
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "leo-menu"


def test_menu_surfaces_ready_afk_issues_with_numbered_descriptions(tmp_path):
    repo = init_repo(tmp_path / "repo")
    issues = repo / ".devin" / "scratch" / "demo" / "issues"
    issues.mkdir(parents=True)
    (issues / "01-first.md").write_text(
        "# Issue\n\nStatus: ready-for-agent\n\nBlocked by: None - can start immediately\n",
        encoding="utf-8",
    )
    rc, payload, _ = run_menu("menu", "--root", str(repo))
    assert rc == 0, payload
    options = payload["options"]
    assert [item["number"] for item in options] == list(range(1, len(options) + 1))
    assert all(item["label"] and item["description"] and item["skill"] for item in options)
    afk = next(item for item in options if item["id"] == "run-ready-afk-issues")
    assert "1 ready" in afk["description"]
    assert afk["evidence"] == ".devin/scratch/demo/issues/01-first.md"


def test_menu_prioritizes_in_progress_git_work(tmp_path):
    repo = init_repo(tmp_path / "repo")
    (repo / "dirty.txt").write_text("dirty\n", encoding="utf-8")
    rc, payload, _ = run_menu("menu", "--root", str(repo))
    assert rc == 0, payload
    first = payload["options"][0]
    assert first["id"] == "continue-in-progress-work"
    assert "untracked" in first["description"] or "modified" in first["description"]


def test_staged_modification_is_not_counted_as_unstaged(tmp_path):
    repo = init_repo(tmp_path / "repo")
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    tracked = repo / "tracked.txt"
    tracked.write_text("one\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=repo, check=True, capture_output=True)
    tracked.write_text("two\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=repo, check=True)

    rc, payload, _ = run_menu("menu", "--root", str(repo))
    assert rc == 0, payload
    git = payload["signals"]["git"]
    assert git["staged"] == 1
    assert git["modified"] == 0


def test_selector_is_compact_and_other_accepts_numbers(tmp_path):
    repo = init_repo(tmp_path / "repo")
    rc, payload, _ = run_menu("menu", "--root", str(repo))
    assert rc == 0, payload
    selector = payload["selector"]
    assert 2 <= len(selector["options"]) <= 4
    assert len(selector["options"]) <= len(payload["options"])
    assert "number" in selector["other_instructions"].lower()
    assert "other" in selector["other_instructions"].lower()


def test_menu_rejects_missing_root(tmp_path):
    missing = tmp_path / "missing"
    rc, payload, _ = run_menu("menu", "--root", str(missing))
    assert rc == 1
    assert payload["ok"] is False
    assert "root not found" in payload["error"]


def test_leo_skill_requires_observed_numbered_menu_before_question():
    text = (ROOT / "skills" / "leo" / "SKILL.md").read_text(encoding="utf-8")
    for token in (
        "leo_menu.py",
        "numbered list",
        "quick descriptions",
        "before calling `ask_user_question`",
        "Other",
        "typed number",
    ):
        assert token in text, f"leo SKILL.md missing dynamic-menu token: {token}"
