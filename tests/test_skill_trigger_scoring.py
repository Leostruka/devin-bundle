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
def test_user_only_skill_ranks_below_model_invocable():
    # Measured 2026-12-17 on 287 real prompts from sessions.db: 32 percent
    # of hint budget went to skills deliberately marked non-model-invocable
    # (disable-model-invocation or triggers lacking model), which the CLI
    # does not even inject; 12 prompts had their entire budget consumed by
    # hints the model cannot autonomously use.
    # The user-only candidate must score strictly higher (extra purpose
    # token overlap), so without the rank-down rule it wins the top slot.
    skills = [
        {"name": "zzz-invocable-weak", "purpose": "browser automation"},
        {"name": "aaa-useronly-strong", "purpose": "browser camera automation hero",
         "user_only": True},
    ]
    hits = picker.pick_skill_details("browser camera automation", skills)
    names = [hit["name"] for hit in hits]
    assert names[0] == "zzz-invocable-weak", names
    assert "aaa-useronly-strong" in names  # discovery preserved, demoted


def test_user_only_skill_surfaces_when_no_invocable_match():
    skills = [
        {"name": "useronly-x", "purpose": "hero video camera direction",
         "user_only": True},
        {"name": "unrelated", "purpose": "database migration"},
    ]
    hits = picker.pick_skill_details("hero video camera direction", skills)
    assert hits and hits[0]["name"] == "useronly-x", hits


def test_invocable_skill_without_flag_is_unaffected():
    skills = [
        {"name": "zzz-plain", "purpose": "video editing"},
        {"name": "aaa-useronly-z", "purpose": "video editing pipeline",
         "user_only": True},
    ]
    hits = picker.pick_skill_details("video editing pipeline", skills)
    assert hits[0]["name"] == "zzz-plain", hits
def test_strong_user_only_outranks_weak_invocable_noise():
    # Fixture evidence 2026-12-17: user-approved labels expect the user-only
    # skill impeccable (score 16 via exact triggers) to surface for browser
    # design-lint prompts despite weak invocable design-name collisions.
    # Penalty demotion must not bury dominant evidence.
    skills = [
        {"name": "zzz-invocable-noise", "purpose": "design modules"},
        {"name": "aaa-useronly-dominant", "purpose": "x",
         "user_only": True,
         "trigger_phrases": ["browser camera automation"]},
    ]
    hits = picker.pick_skill_details("browser camera automation", skills)
    assert hits and hits[0]["name"] == "aaa-useronly-dominant", hits


def test_cdp_prompt_surfaces_phi_browser_with_real_manifest():
    # Regression evidence 2026-12-17: a compression batch removed CDP from
    # the phi-browser description, and every CDP prompt in the user's real
    # corpus (10/10 browser-automation intent) went hint-silent. Retrieval-
    # critical vocabulary belongs in trigger metadata so compression cannot
    # strip it.
    import json as _json
    manifest = _json.loads(open(
        os.path.join(ROOT, "manifest.json"), encoding="utf-8-sig").read())
    hits = picker.pick_skill_details(
        "faz um teste com cdp passando em todas as telas",
        manifest["skills"])
    names = [hit["name"] for hit in hits]
    assert "phi-browser" in names, names
