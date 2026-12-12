"""intent — Laya-assisted media workflow/preset suggestion.

Exact aliases and explicit names always win; the model only classifies
textual description + declared media kind against the existing catalog.
The result references an existing preset/workflow for PREVIEW — output
files, parameters, camera, overwrite and delete stay outside the model.
`brag`, `impeccable`, diagrams are workflow destinations, not renderer
variants.
"""
from __future__ import annotations

import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                    / "laya-tools"))
import decision_contract as dc  # noqa: E402

INTENT_PROFILE = "media-intent-v1"
PRESET_PROFILE = "media-preset-v1"
PRESET_INTENTS = {"stylize_image", "stylize_video"}

# Consumer-side residual-risk guard for media-intent-v1. The model routes
# only work requests; observations, complaints, questions and bare aesthetic
# wishes are outside its decision space. The positive lexicon names concrete
# media artifacts, media surfaces, styles, or artifact-producing verbs.
_MEDIA_WORK_SIGNAL = re.compile(r"""
\b(?:
    photos?|images?|pictures?|headshots?|shots?|footage|clips?|videos?|
    films?|cinema|animations?|anime|diagrams?|graphs?|flowcharts?|
    wireframes?|mockups?|screens?|ui|layouts?|dashboards?|panels?|
    promos?|trailers?|teasers?|intros?|paintings?|drawings?|sketches?|
    prints?|posters?|aesthetics?|effects?|terminal\s+look|
    pixel\s+art|comic\s+books?|data\s+flow|state\s+machines?|
    navigation\s+bars?|landing\s+pages?|tree\s+diagrams?|
    restyle|restyled|stylize|stylised|stylized|visualize|visualise|
    wireframe|prototypes?|mock(?:s|ed)?|sketch(?:es|ed)?
)\b
""", re.I | re.X)

_OBSERVATION_OPENING = re.compile(
    r"^\s*(?:the|this|that|my)\s+"
    r"(?:video|export|render|footage|clip|image|photo|screen|ui)\s+"
    r"(?:is|looks?|seems?|feels?)\b", re.I)

_COMPLAINT_MARKER = re.compile(
    r"\b(?:looks?\s+(?:weird|off|strange|broken|wrong|glitchy)|"
    r"render(?:ed|ing)?\s+fail(?:ed|s|ure)?|"
    r"(?:taking|takes)\s+forever|"
    r"(?:is|seems?|feels?)\s+(?:broken|slow|stuck|wrong|glitchy))\b",
    re.I)

_WH_QUESTION = re.compile(r"^\s*(?:why|how|what|when|where)\b", re.I)

_VAGUE_STYLE_WISH = re.compile(
    r"\bmake\s+(?:it|this|that|the\s+\w+)\s+"
    r"(?:pop|look\s+(?:cooler|better|nicer))\b", re.I)


def request_shaped(goal):
    """True when text is shaped like a concrete media-work request.

    This deterministic pre-filter is intentionally lexical: it does not
    understand images or choose a workflow. It only keeps observations,
    complaints, vague questions, and underspecified aesthetic wishes out of
    the model's decision space while preserving imperative and noun-phrase
    media requests.
    """
    if not isinstance(goal, str):
        return False
    text = goal.strip()
    if not text:
        return False
    if _OBSERVATION_OPENING.search(text) \
            or _COMPLAINT_MARKER.search(text) \
            or _WH_QUESTION.search(text) \
            or _VAGUE_STYLE_WISH.search(text):
        return False
    return bool(_MEDIA_WORK_SIGNAL.search(text))


def resolve_explicit(name, available):
    """Membership check only — no inference. Returns the name when it
    exists in the catalog, else None."""
    if isinstance(name, str) and name in (available or ()):
        return name
    return None


def _explicit_in_text(text, available):
    """Exact preset id appearing as a whole token wins outright."""
    if not isinstance(text, str):
        return None
    for name in available or []:
        if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])",
                     text, re.I):
            return name
    return None


def _request(profile, goal, candidates, mode):
    return {"version": dc.VERSION,
            "request_id": f"d-{secrets.token_hex(6)}",
            "profile": profile, "mode": mode, "context": {},
            "state": {"goal": str(goal)},
            "candidates": candidates,
            "deadline_ms": 1000}


def _abstain(request, reason):
    rec = dc.make_abstention(request["request_id"], reason)
    rec["mode"] = request["mode"]
    rec["profile_version"] = request["profile"]
    return rec


def suggest(client, text, presets, media_kind=None, mode="shadow"):
    """explicit -> intent -> preset. Suggestion only: the result names
    a workflow destination or an existing preset id. It never carries
    params, output paths, camera, overwrite or delete decisions."""
    presets = [p for p in (presets or []) if isinstance(p, str) and p]

    hit = _explicit_in_text(text, presets)
    if hit:
        rec = dc.make_abstention("", "explicit_name")
        rec.update({"outcome": "suggestion", "candidate_id": hit,
                    "reason": "explicit_name", "mode": mode,
                    "profile_version": PRESET_PROFILE})
        return rec

    i_labels = dc._PROFILES[INTENT_PROFILE][2]
    i_req = _request(INTENT_PROFILE, text,
                     [{"id": l, "role": "intent", "name": l,
                       "scope": "media"} for l in i_labels], mode)
    if not request_shaped(text):
        return _abstain(i_req, "non_request_goal")
    i_reply = client.recommend(i_req)
    if not isinstance(i_reply, dict) \
            or dc.validate_recommendation(i_reply, i_req) \
            or i_reply.get("outcome") != "suggestion":
        return _abstain(i_req, "intent_abstained")
    intent = i_reply["candidate_id"]

    if intent not in PRESET_INTENTS:
        i_reply["intent"] = intent     # workflow destination, done
        return i_reply

    names = presets[:dc.MAX_CANDIDATES]
    if not names:
        return _abstain(i_req, "no_presets_available")
    p_req = _request(PRESET_PROFILE, text,
                     [{"id": n, "role": "preset", "name": n,
                       "scope": str(media_kind or "")}
                      for n in names], mode)
    p_reply = client.recommend(p_req)
    if not isinstance(p_reply, dict) \
            or dc.validate_recommendation(p_reply, p_req):
        return _abstain(p_req, "invalid_reply")
    if p_reply.get("outcome") == "suggestion":
        if p_reply["candidate_id"] not in presets:
            return _abstain(p_req, "preset_not_in_catalog")
        p_reply["intent"] = intent
    return p_reply
