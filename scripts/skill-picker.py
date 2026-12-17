#!/usr/bin/env python3
"""skill-picker — lexical manifest hints on UserPromptSubmit (JEV-2).

stdin: hook payload {hook_event_name, prompt, session_id}.
Matches the prompt against manifest.json skill name/purpose and emits
at most 3 candidates via hookSpecificOutput.additionalContext. Optional
maturity metadata demotes experimental ties, labels declared non-core
entries, and suppresses deprecated entries. When the matching on-disk
SKILL.md declares operational preflight metadata, heavy cache/token cost
or platform restrictions are surfaced as short tags. Output is a read
hint only — skills are never invoked, no laya call, no network, stdlib
only. Silent exit 0 on missing/malformed manifest, non-prompt events,
or no lexical match.
"""
import json
import os
import re
import sys
import unicodedata

MAX_HINTS = 3
MAX_MANIFEST_BYTES = 2_000_000
MAX_SKILLS = 2000
MAX_PROMPT_CHARS = 8000
SLUG = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
# Tokenization folds accents before matching: the plain ASCII class used to
# fragment accented words ('código' -> 'digo', 'segurança' -> 'seguran'),
# which broke multilingual recall and invented spurious collision tokens.
# Unicode letters survive folding so non-Latin scripts stay consistent too.
TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def _fold(text):
    # Hot path measured 2026-12-17: NFKD folding costs ~7.3us per operation,
    # multiplied across 199 skills per prompt that regressed picker latency
    # 2.1ms to 5.0ms. Pure-ASCII folding is identity beyond lowercasing, so
    # skip the unicodedata machinery entirely for the common case.
    if text.isascii():
        return text.lower()
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))



STOP = frozenset(
    "the and for are with this that from you your have has was were "
    "will would can could should not all any each into about over "
    "use when then them they its our out but been being".split())
MATURITY_VALUES = frozenset(
    ("core", "standard", "experimental", "deprecated"))
DEFAULT_MATURITY = "standard"
MATURITY_TIE_RANK = {"core": 0, "standard": 0, "experimental": 1}

# Structured trigger metadata is intentionally small and lexical: exact
# phrases carry strong domain evidence, while generic-only trailing hits are
# suppressed so scarce hint slots are not spent on collisions such as
# design/browser/review. Keep this cheap; the hook runs on every prompt.
MAX_TRIGGER_PHRASES = 24
MAX_TRIGGER_PHRASE_CHARS = 160
TRIGGER_EXACT_BASE = 12
TRIGGER_TOKEN_BONUS = 2
GENERIC_COLLISION_TOKENS = frozenset(
    "design browser implementation review memory security live script scripts "
    "before decide evaluate evaluation quality text extraction source evidence "
    "new product using use skills skill media".split())


def _devin_home():
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        return os.path.join(appdata, "devin")
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    if xdg:
        return os.path.join(xdg, "devin")
    return os.path.join(os.path.expanduser("~"), ".config", "devin")


def _manifest_path():
    cands = []
    env = os.environ.get("DEVIN_PROJECT_DIR")
    if env:
        cands.append(os.path.join(env, "manifest.json"))
    cands.append(os.path.join(os.getcwd(), "manifest.json"))
    cands.append(os.path.join(_devin_home(), "manifest.json"))
    cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "..", "manifest.json"))
    for c in cands:
        if os.path.isfile(c):
            return os.path.normpath(c)
    return None


def _tokens(text):
    return [t for t in TOKEN.findall(_fold(text))
            if len(t) >= 3 and t not in STOP]


def _normalized_words(text):
    return " ".join(TOKEN.findall(_fold(text)))


def _metadata_phrases(value):
    """Validated normalized phrase tuple; malformed metadata fails open."""
    if not isinstance(value, list):
        return ()
    phrases = []
    for item in value[:MAX_TRIGGER_PHRASES]:
        if not isinstance(item, str):
            continue
        normalized = _normalized_words(item[:MAX_TRIGGER_PHRASE_CHARS])
        if normalized:
            phrases.append(normalized)
    return tuple(phrases)


def _contains_phrase(prompt_norm, phrase):
    return (" " + phrase + " ") in (" " + prompt_norm + " ")


def _trigger_score(prompt_norm, phrases):
    best = 0
    for phrase in phrases:
        if _contains_phrase(prompt_norm, phrase):
            best = max(best, TRIGGER_EXACT_BASE
                       + TRIGGER_TOKEN_BONUS * len(phrase.split()))
    return best


def _has_negative_trigger(prompt_norm, phrases):
    return any(_contains_phrase(prompt_norm, phrase) for phrase in phrases)


def maturity_of(skill):
    """Effective maturity; absent or invalid metadata means unrated/standard."""
    if not isinstance(skill, dict):
        return DEFAULT_MATURITY
    value = skill.get("maturity")
    if not isinstance(value, str):
        return DEFAULT_MATURITY
    value = value.strip().lower()
    if value in MATURITY_VALUES:
        return value
    return DEFAULT_MATURITY


def _declared_maturity(skill):
    value = skill.get("maturity") if isinstance(skill, dict) else None
    if not isinstance(value, str):
        return ""
    value = value.strip().lower()
    return value if value in MATURITY_VALUES else ""


FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
HEAVY_CACHE_MB = 100
PLATFORM_ONLY_TAGS = {
    "windows": "[win-only]",
    "linux": "[linux-only]",
    "macos": "[macos-only]",
}
ALL_PLATFORMS = frozenset(PLATFORM_ONLY_TAGS)
MAX_SKILL_FRONTMATTER_BYTES = 65536


def _clean_preflight_scalar(value):
    value = value.strip()
    if " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    if len(value) >= 2 and value[0] == value[-1] \
            and value[0] in ("'", '"'):
        value = value[1:-1]
    return value.strip()


def _dedent_preflight(lines):
    indents = [len(line) - len(line.lstrip(" "))
               for line in lines if line.strip()]
    if not indents:
        return []
    base = min(indents)
    return [line[base:] if line.strip() else line for line in lines]


def _split_flow_items(inner):
    parts, buf, quote, depth = [], [], None, 0
    for ch in inner:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            buf.append(ch)
        elif ch in "[{":
            depth += 1
            buf.append(ch)
        elif ch in "]}":
            depth -= 1
            buf.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf).strip())
    return parts


def _extract_preflight_block(frontmatter):
    lines = frontmatter.splitlines()
    for idx, line in enumerate(lines):
        if not line.strip() or line[0].isspace():
            continue
        match = re.match(r"^preflight:\s*(.*)$", line)
        if not match:
            continue
        inline = _clean_preflight_scalar(match.group(1))
        if inline:
            if inline.startswith("{") and inline.endswith("}"):
                return _split_flow_items(inline[1:-1])
            return [inline]
        block = []
        for child in lines[idx + 1:]:
            if child.strip() and not child[0].isspace():
                break
            block.append(child)
        return _dedent_preflight(block)
    return []


def _flow_list(value):
    value = _clean_preflight_scalar(value)
    if not (value.startswith("[") and value.endswith("]")):
        return []
    inner = value[1:-1].strip()
    if not inner:
        return []
    return [_clean_preflight_scalar(part) for part in inner.split(",")]


def preflight_tags_from_frontmatter(frontmatter):
    """Best-effort tags for conforming preflight metadata; fail-open.

    The picker is stdlib-only, so this is a small reader for the documented
    preflight subset rather than a YAML validator. Malformed or unusual YAML
    simply produces no tag; validate-skill-format.py owns correctness.
    """
    lines = _extract_preflight_block(frontmatter)
    if not lines:
        return []
    keys = {}
    current = None
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.strip().startswith("-") and current is not None:
            keys[current]["children"].append(line.strip())
        elif not line[0].isspace():
            match = re.match(r"^([A-Za-z][A-Za-z0-9_-]*):\s*(.*)$", line)
            if match:
                current = match.group(1)
                keys[current] = {"value": match.group(2), "children": []}
            else:
                current = None
        elif current is not None:
            keys[current]["children"].append(line.strip())

    tags = []
    platforms = []
    platform_data = keys.get("platforms")
    if platform_data:
        platforms = _flow_list(platform_data["value"])
        if not platforms:
            platforms = [
                _clean_preflight_scalar(child[1:])
                for child in platform_data["children"]
                if child.startswith("-")
            ]
    platforms = [p for p in platforms if p]
    if platforms:
        platform_set = set(platforms)
        if len(platform_set) == 1:
            only = next(iter(platform_set))
            if only in PLATFORM_ONLY_TAGS:
                tags.append(PLATFORM_ONLY_TAGS[only])
            else:
                tags.append("[platform-restricted]")
        elif not ALL_PLATFORMS.issubset(platform_set):
            tags.append("[platform-restricted]")

    cache_data = keys.get("cache_mb")
    if cache_data:
        try:
            cache_mb = float(_clean_preflight_scalar(cache_data["value"]))
            if cache_mb >= HEAVY_CACHE_MB:
                tags.append("[heavy-cache]")
        except (TypeError, ValueError):
            pass

    token_data = keys.get("token_cost")
    if token_data:
        value = _clean_preflight_scalar(token_data["value"])
        child_text = "\n".join(token_data["children"])
        heavy_level = r"level\s*:\s*['\"]?heavy['\"]?"
        if value == "heavy" or re.search(r"(?:^|\s)" + heavy_level + r"(?:\s|$)",
                                         child_text) \
                or re.search(r"(?:^|[{,]\s*)" + heavy_level + r"(?:\s|,|}|$)",
                             value):
            tags.append("[heavy-tokens]")
    return tags


def preflight_tags_from_skill_text(text):
    match = FRONTMATTER.match(text if isinstance(text, str) else "")
    if not match:
        return []
    return preflight_tags_from_frontmatter(match.group(1))


def _skill_preflight_tags(name, manifest_path):
    roots = []
    if manifest_path:
        roots.append(os.path.join(os.path.dirname(manifest_path), "skills"))
    roots.append(os.path.join(os.getcwd(), "skills"))
    for root in roots:
        path = os.path.join(root, name, "SKILL.md")
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "rb") as fh:
                text = fh.read(MAX_SKILL_FRONTMATTER_BYTES).decode(
                    "utf-8", errors="replace")
        except (OSError, UnicodeError):
            return []
        return preflight_tags_from_skill_text(text)
    return []


def pick_skill_details(prompt, skills, max_hints=MAX_HINTS):
    """Maturity-aware hit dicts; deprecated entries are not suggestions.

    Only canonical slug names are eligible — anything else could carry
    injected text into additionalContext. Names deduped; the cap is
    absolute: callers cannot exceed MAX_HINTS. Experimental entries sort
    below maintained entries only when their lexical scores are equal.
    Optional exact ``trigger_phrases`` provide strong domain evidence;
    exact ``negative_triggers`` suppress known collision contexts. Trailing
    weak or generic-only hits are filtered so one broad token collision does
    not consume the scarce hint budget.
    """
    try:
        cap = int(max_hints)
    except (TypeError, ValueError):
        cap = MAX_HINTS
    cap = max(0, min(cap, MAX_HINTS))
    if cap == 0:
        return []
    prompt_text = prompt if isinstance(prompt, str) else ""
    ptok = set(_tokens(prompt_text))
    if not ptok:
        return []
    prompt_norm = _normalized_words(prompt_text)
    scored = []
    seen = set()
    for s in (skills if isinstance(skills, list) else [])[:MAX_SKILLS]:
        if not isinstance(s, dict):
            continue
        maturity = maturity_of(s)
        if maturity == "deprecated":
            continue
        name = s.get("name")
        if not isinstance(name, str) or not SLUG.fullmatch(name) \
                or name in seen:
            continue
        seen.add(name)
        if _has_negative_trigger(
                prompt_norm, _metadata_phrases(s.get("negative_triggers"))):
            continue
        purpose = s.get("purpose")
        if not isinstance(purpose, str):
            purpose = ""
        name_tokens = set(_tokens(name.replace("-", " ").replace("_", " ")))
        purpose_tokens = set(_tokens(purpose))
        matched_tokens = ptok & (name_tokens | purpose_tokens)
        trigger_score = _trigger_score(
            prompt_norm, _metadata_phrases(s.get("trigger_phrases")))
        score = 2 * len(ptok & name_tokens) + len(ptok & purpose_tokens) \
            + trigger_score
        if score > 0:
            scored.append({
                "name": name,
                "score": score,
                "maturity": maturity,
                "declared_maturity": _declared_maturity(s),
                "_generic_only": bool(matched_tokens)
                and matched_tokens <= GENERIC_COLLISION_TOKENS
                and not trigger_score,
                "_trigger_exact": bool(trigger_score),
                "_user_only": bool(s.get("user_only")),
            })
    # user_only penalty demotion: non-invocable hits (disable-model-invocation
    # or triggers without model) halve their score instead of strict
    # rank-down. Evidence both ways: 32 percent of real-corpus hint budget
    # went to non-invocable skills the CLI does not inject (measured
    # 2026-12-17 over 287 prompts), yet the user-approved fixture expects a
    # strongly matching user-only skill (impeccable, score 16) to outrank
    # weak invocable collisions. Halving preserves dominant-evidence
    # surfacing while yielding marginal collisions to invocable alternatives.
    for hit in scored:
        if hit["_user_only"]:
            hit["score"] = hit["score"] * 0.5
    scored.sort(key=lambda x: (-x["score"],
                               0 if x["_trigger_exact"] else 1,
                               MATURITY_TIE_RANK.get(x["maturity"], 0),
                               x["name"]))
    if not scored:
        return []
    top_score = scored[0]["score"]
    weak_floor = top_score * 0.30
    filtered = []
    for index, hit in enumerate(scored):
        weak = hit["score"] < weak_floor
        generic_weak = hit["_generic_only"] and hit["score"] < top_score * 0.65
        if index == 0 or (not weak and not generic_weak):
            hit = dict(hit)
            hit.pop("_generic_only", None)
            hit.pop("_trigger_exact", None)
            hit.pop("_user_only", None)
            filtered.append(hit)
    return filtered[:cap]


def pick_skills(prompt, skills, max_hints=MAX_HINTS):
    """[(name, score)] compatibility wrapper over pick_skill_details."""
    return [(hit["name"], hit["score"])
            for hit in pick_skill_details(prompt, skills, max_hints)]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        _recfg = getattr(sys.stdin, "reconfigure", None)
        if _recfg:
            try:
                _recfg(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError, UnicodeError):
        sys.exit(0)
    if not isinstance(payload, dict) \
            or payload.get("hook_event_name") != "UserPromptSubmit":
        sys.exit(0)
    prompt = (payload.get("prompt") or payload.get("user_prompt")
              or payload.get("text") or "")
    if not isinstance(prompt, str) or not prompt.strip():
        sys.exit(0)
    prompt = prompt[:MAX_PROMPT_CHARS]
    path = _manifest_path()
    if not path:
        sys.exit(0)
    try:
        if os.path.getsize(path) > MAX_MANIFEST_BYTES:
            sys.exit(0)
        with open(path, "rb") as f:
            data = json.loads(f.read().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        sys.exit(0)
    skills = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(skills, list):
        sys.exit(0)
    hits = pick_skill_details(prompt, skills)
    if not hits:
        sys.exit(0)
    labels = []
    for hit in hits:
        label = hit["name"]
        for tag in _skill_preflight_tags(hit["name"], path):
            label += " " + tag
        declared = hit.get("declared_maturity", "")
        if declared in ("standard", "experimental"):
            label += " [" + declared + "]"
        labels.append(label)
    names = ", ".join(labels)
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext":
                      "SKILL-HINTS (lexical match — read before use; "
                      "never auto-invoked): " + names}}))
    sys.exit(0)


if __name__ == "__main__":
    main()
