"""Structured trigger metadata and noise suppression for skill-picker."""
import importlib.util
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
PICKER_PATH = os.path.join(ROOT, "scripts", "skill-picker.py")


def _load_picker():
    spec = importlib.util.spec_from_file_location("skill_picker_triggers", PICKER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


picker = _load_picker()


def test_exact_trigger_phrase_outranks_plain_lexical_collision():
    skills = [
        {"name": "api-design", "purpose": "Use when the user wants to design an API"},
        {"name": "visual-lint", "purpose": "Use when checking interfaces",
         "trigger_phrases": ["browser rendered design lint"]},
    ]
    hits = picker.pick_skill_details("browser rendered design lint", skills)
    assert hits[0]["name"] == "visual-lint"
    assert hits[0]["score"] >= 20


def test_negative_trigger_phrase_suppresses_collision():
    skills = [
        {"name": "api-design", "purpose": "Use when the user wants to design an API",
         "negative_triggers": ["browser rendered design lint"]},
        {"name": "visual-lint", "purpose": "Use when checking interfaces",
         "trigger_phrases": ["browser rendered design lint"]},
    ]
    names = [hit["name"] for hit in picker.pick_skill_details(
        "browser rendered design lint", skills)]
    assert names == ["visual-lint"]


def test_weak_trailing_collision_is_suppressed_below_strong_top_hit():
    skills = [
        {"name": "media-osint", "purpose": "Use when extracting media evidence",
         "trigger_phrases": ["validate media source"]},
        {"name": "api-design", "purpose": "Use when the user wants to design an API"},
        {"name": "codebase-design", "purpose": "Use when designing modules"},
    ]
    hits = picker.pick_skill_details("validate media source for a design post", skills)
    assert [hit["name"] for hit in hits] == ["media-osint"]


def test_close_relevant_hits_are_not_suppressed():
    skills = [
        {"name": "api-design", "purpose": "Use when designing REST OpenAPI authentication error models"},
        {"name": "api-spec", "purpose": "Use when writing REST OpenAPI authentication error models"},
    ]
    names = [hit["name"] for hit in picker.pick_skill_details(
        "review REST OpenAPI authentication error models", skills)]
    assert names[:2] == ["api-design", "api-spec"]


def test_malformed_trigger_metadata_fails_open():
    skills = [
        {"name": "safe-skill", "purpose": "Use when deploying",
         "trigger_phrases": "deploying services",
         "negative_triggers": [None, 7]},
        {"name": "other-skill", "purpose": "Use when deploying"},
    ]
    names = [hit["name"] for hit in picker.pick_skill_details("deploying services", skills)]
    assert "safe-skill" in names
    assert len(names) <= 3


def test_accented_prompt_words_tokenize_whole():
    # Reproduced 2026-12-17: [a-z0-9]+ fragmented accented Portuguese words,
    # 'código' became the spurious token 'digo' and 'segurança' became
    # 'seguran', breaking recall and inviting collisions.
    assert "seguranca" in picker._tokens("revisão de segurança")
    assert "codigo" in picker._tokens("código")
    assert "digo" not in picker._tokens("código")


def test_accented_prompt_matches_unaccented_trigger():
    skills = [
        {"name": "security", "purpose": "Use when auditing code",
         "trigger_phrases": ["seguranca"]},
        {"name": "unrelated", "purpose": "Use when painting fences"},
    ]
    hits = picker.pick_skill_details("faz uma revisão de segurança", skills)
    assert hits and hits[0]["name"] == "security"


def test_unaccented_prompt_matches_accented_trigger():
    skills = [
        {"name": "security", "purpose": "Use when auditing code",
         "trigger_phrases": ["revisão de segurança"]},
    ]
    hits = picker.pick_skill_details("revisao de seguranca no diff", skills)
    assert hits and hits[0]["name"] == "security"


def test_fold_skips_unicodedata_for_pure_ascii(monkeypatch):
    # Measured hot-path regression 2026-12-17: NFKD folding cost 7.3us per
    # operation across 199 skills per prompt, raising picker latency 2.1ms
    # to 5.0ms. ASCII folding is identity beyond lowercasing, so the
    # unicodedata machinery must not run for pure-ASCII text.
    calls = []
    real_normalize = picker.unicodedata.normalize

    def counting_normalize(form, text):
        calls.append(text)
        return real_normalize(form, text)

    monkeypatch.setattr(picker.unicodedata, "normalize", counting_normalize)
    assert picker._fold("PLAIN ASCII Text") == "plain ascii text"
    assert calls == []
    picker._fold("segurança")
    assert calls == ["segurança"]


def test_exact_trigger_wins_explicit_score_tie():
    collision_name = "browser-rendered-design-lint-alpha-beta-gamma-delta"
    skills = [
        {"name": collision_name,
         "purpose": "Use when browser rendered design lint alpha beta"},
        {"name": "visual-lint", "purpose": "Use when checking interfaces",
         "trigger_phrases": ["browser rendered design lint"]},
    ]
    prompt = "browser rendered design lint alpha beta gamma delta"
    hits = picker.pick_skill_details(prompt, skills)
    assert len(hits) >= 2
    assert hits[0]["score"] == hits[1]["score"]
    assert hits[0]["name"] == "visual-lint"
