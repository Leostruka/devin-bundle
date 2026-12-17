import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "skill-docs" / "scripts" / "skill_docs.py"


def _write_skill(root, name, body="Fixture body."):
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(
        "---\nname: " + name + "\n"
        "description: Use when testing progressive skill lookup.\n"
        "---\n\n" + body + "\n",
        encoding="utf-8")


def _progressive_home(tmp_path):
    home = tmp_path / "home"
    active_scripts = home / "devin" / "skills" / "skill-docs" / "scripts"
    active_scripts.mkdir(parents=True)
    script = active_scripts / "skill_docs.py"
    script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    _write_skill(home / "devin" / "skills", "skill-docs")
    _write_skill(home / "devin" / "skills-library", "skill-docs")
    _write_skill(home / "devin" / "skills-library", "alpha-skill",
                 body="Alpha progressive body.")
    return script


def _run(script, *args):
    return subprocess.run(
        [sys.executable, str(script), *args], capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=20)


def test_sibling_skills_library_is_the_corpus(tmp_path):
    script = _progressive_home(tmp_path)
    p = _run(script, "search", "alpha")
    assert p.returncode == 0, p.stderr + p.stdout
    data = json.loads(p.stdout)
    assert data["ok"] is True
    assert data["root"].replace("\\", "/").endswith("devin/skills-library")
    assert data["results"][0]["name"] == "alpha-skill"


def test_get_returns_library_base_dir_for_progressive_skills(tmp_path):
    script = _progressive_home(tmp_path)
    p = _run(script, "get", "alpha-skill")
    assert p.returncode == 0, p.stderr + p.stdout
    data = json.loads(p.stdout)
    assert data["ok"] is True
    assert "Alpha progressive body." in data["body"]
    assert data["base_dir"].replace("\\", "/").endswith(
        "devin/skills-library/alpha-skill")
    assert data["path"].replace("\\", "/").endswith(
        "devin/skills-library/alpha-skill/SKILL.md")


def test_resolve_returns_top_hit_body_in_one_command(tmp_path):
    script = _progressive_home(tmp_path)
    p = _run(script, "resolve", "alpha")
    assert p.returncode == 0, p.stderr + p.stdout
    data = json.loads(p.stdout)
    assert data["ok"] is True
    assert data["name"] == "alpha-skill"
    assert "Alpha progressive body." in data["body"]
    assert data["base_dir"].replace("\\", "/").endswith(
        "devin/skills-library/alpha-skill")
    assert data["alternatives"] == []


def test_active_skills_root_remains_default_without_library(tmp_path):
    home = tmp_path / "home"
    active_scripts = home / "devin" / "skills" / "skill-docs" / "scripts"
    active_scripts.mkdir(parents=True)
    script = active_scripts / "skill_docs.py"
    script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    _write_skill(home / "devin" / "skills", "skill-docs")
    _write_skill(home / "devin" / "skills", "active-only")
    p = _run(script, "search", "active-only")
    assert p.returncode == 0, p.stderr + p.stdout
    data = json.loads(p.stdout)
    assert data["root"].replace("\\", "/").endswith("devin/skills")
    assert data["results"][0]["name"] == "active-only"
