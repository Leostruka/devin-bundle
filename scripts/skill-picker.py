#!/usr/bin/env python3
"""skill-picker — lexical manifest hints on UserPromptSubmit (JEV-2).

stdin: hook payload {hook_event_name, prompt, session_id}.
Matches the prompt against manifest.json skill name/purpose and emits
at most 3 candidates via hookSpecificOutput.additionalContext. Optional
maturity metadata demotes experimental ties, labels declared non-core
entries, and suppresses deprecated entries. Output is a read hint only —
skills are never invoked, no laya call, no network, stdlib only. Silent
exit 0 on missing/malformed manifest, non-prompt events, or no lexical
match.
"""
import json
import os
import re
import sys

MAX_HINTS = 3
MAX_MANIFEST_BYTES = 2_000_000
MAX_SKILLS = 2000
MAX_PROMPT_CHARS = 8000
SLUG = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
TOKEN = re.compile(r"[a-z0-9]+")
STOP = frozenset(
    "the and for are with this that from you your have has was were "
    "will would can could should not all any each into about over "
    "use when then them they its our out but been being".split())
MATURITY_VALUES = frozenset(
    ("core", "standard", "experimental", "deprecated"))
DEFAULT_MATURITY = "standard"
MATURITY_TIE_RANK = {"core": 0, "standard": 0, "experimental": 1}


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
    return [t for t in TOKEN.findall(text.lower())
            if len(t) >= 3 and t not in STOP]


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


def pick_skill_details(prompt, skills, max_hints=MAX_HINTS):
    """Maturity-aware hit dicts; deprecated entries are not suggestions.

    Only canonical slug names are eligible — anything else could carry
    injected text into additionalContext. Names deduped; the cap is
    absolute: callers cannot exceed MAX_HINTS. Experimental entries sort
    below maintained entries only when their lexical scores are equal.
    """
    try:
        cap = int(max_hints)
    except (TypeError, ValueError):
        cap = MAX_HINTS
    cap = max(0, min(cap, MAX_HINTS))
    if cap == 0:
        return []
    ptok = set(_tokens(prompt if isinstance(prompt, str) else ""))
    if not ptok:
        return []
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
        purpose = s.get("purpose")
        if not isinstance(purpose, str):
            purpose = ""
        name_tokens = set(_tokens(name.replace("-", " ").replace("_", " ")))
        purpose_tokens = set(_tokens(purpose))
        score = 2 * len(ptok & name_tokens) + len(ptok & purpose_tokens)
        if score > 0:
            scored.append({
                "name": name,
                "score": score,
                "maturity": maturity,
                "declared_maturity": _declared_maturity(s),
            })
    scored.sort(key=lambda x: (-x["score"],
                               MATURITY_TIE_RANK.get(x["maturity"], 0),
                               x["name"]))
    return scored[:cap]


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
