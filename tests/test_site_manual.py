import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_build():
    spec = importlib.util.spec_from_file_location("site_build", ROOT / "site" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_manual_has_twelve_axes_in_order():
    manual = load_build().collect_manual()
    assert [c["axis"] for c in manual] == list(range(1, 13))
    assert len({c["title"] for c in manual}) == 12


def test_manual_chapters_are_living_mapped_and_honest():
    manual = load_build().collect_manual()
    required = ["Instancia real", "Gap honesto", "Enderecamento", "Laboratorio"]
    for chapter in manual:
        html = chapter["html"]
        for marker in required:
            assert marker in html, (chapter["title"], marker)
    joined = "\n".join(c["html"] for c in manual)
    assert "distributed-systems" in joined or "distribu" in joined.lower()
    assert " destructive-gate" in joined


def test_manual_source_declares_validation():
    text = (ROOT / "site" / "src" / "manual.md").read_text(encoding="utf-8")
    assert "validated_by: tests/test_site_manual.py" in text.splitlines()[:5]


def test_manual_is_wired_into_atlas_navigation():
    index = (ROOT / "site" / "src" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "site" / "src" / "app.js").read_text(encoding="utf-8")
    assert 'id="view-manual"' in index
    assert '"boot","manual","skills"' in app
    assert 'openDoc("manual", 0)' in app
    assert 'D.manual' in app
    assert '#manual-index button' in app


def test_service_worker_cache_key_is_deploy_versioned():
    build = load_build()
    sw = build.versioned_sw('const CACHE = "atlas-v1";', 'abc1234')
    assert 'const CACHE = "atlas-abc1234";' in sw
    assert 'atlas-v1' not in sw


def test_manual_memory_provenance_is_current_not_stale():
    text = (ROOT / "site" / "src" / "manual.md").read_text(encoding="utf-8")
    assert "ausencia de provenance de ativacao" not in text
    assert "Memoria pode aprovar-se sem carimbo" not in text
    assert "activated_at" in text
    assert "actor declarado" in text
    assert "linhas legadas" in text.lower()


def test_manual_quiz_blocks_render_as_accessible_details():
    build = load_build()
    html = build.md_to_html("```quiz\nquestion: Pergunta?\nanswer: Resposta.\n```")

    assert '<details class="quiz">' in html
    assert "<summary>Pergunta?</summary>" in html
    assert "Resposta." in html


def test_every_manual_chapter_has_an_interactive_self_check():
    manual = load_build().collect_manual()
    assert len(manual) == 12
    for chapter in manual:
        assert chapter["html"].count('<details class="quiz">') == 1, chapter["title"]
        assert "<summary>" in chapter["html"]


def test_manual_quiz_fields_are_html_escaped():
    build = load_build()
    source = "```quiz\nquestion: <script>alert(1)</script>\nanswer: <img src=x onerror=alert(1)>\n```"
    html = build.md_to_html(source)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<img src=x onerror=alert(1)>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html


def test_every_manual_chapter_has_verifiable_artifact_trail():
    text = (ROOT / "site" / "src" / "manual.md").read_text(encoding="utf-8")
    assert text.count("**Trilha de evidencia.**") == 12
    for marker in [
        "scripts/managed-reconcile.py", "manifest.json", "scripts/sync-live.py",
        "data/bundle-models.json", "scripts/destructive-gate.py",
        "audit.py", "AGENTS.md", "extensions/devin-memory/wrapper.py",
        "site/build.py",
    ]:
        assert marker in text


def test_manual_artifact_trails_reference_existing_paths():
    text = (ROOT / "site" / "src" / "manual.md").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines()
             if line.startswith("**Trilha de evidencia.**")]
    assert len(lines) == 12
    for line in lines:
        for token in re.findall(r"`([^`]+)`", line):
            assert (ROOT / token).exists(), token
