"""Shared envelope and sanitization helpers for transcript distillation."""

import json
from pathlib import Path

WRAPPER = "devin-memory-distill"
_BUNDLE_VERSION = None


def _bundle_version():
    global _BUNDLE_VERSION
    if _BUNDLE_VERSION is None:
        _BUNDLE_VERSION = ""
        for parent in Path(__file__).absolute().parents:
            manifest = parent / "manifest.json"
            if not manifest.is_file():
                continue
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            if isinstance(data, dict) and data.get("name"):
                _BUNDLE_VERSION = str(data.get("version") or "")
            break
    return _BUNDLE_VERSION


def _stamp(payload):
    return dict(payload, api_version=2,
                meta={"answered_by": {"bundle": _bundle_version(), "wrapper": WRAPPER}})


def _dumps(payload):
    return json.dumps(_stamp(payload))


def _strip_invisible(text):
    out = []
    for ch in text:
        cp = ord(ch)
        if ch in ("\n", "\t"):
            out.append(ch)
        elif cp < 32 or 0x7F <= cp <= 0x9F:
            continue  # C0/C1 control characters
        elif cp in (0x200B, 0x200C, 0x200D, 0xFEFF):
            continue  # zero-width space/non-joiner/joiner/BOM
        else:
            out.append(ch)
    return "".join(out)


def _sanitize(text, cap=1000):
    """Neutralize invisible-smuggling characters in distilled content.

    ADR-02 gap (adversarial review 2026-11-30): lessons carry raw transcript
    text - including content originating from untrusted web pages and tool
    output - into the memory store. Human reviewers cannot see control or
    zero-width characters, so those are stripped before anything is written.
    Newlines and tabs are legitimate formatting and survive. Length is
    capped: memory notes inject into future prompts and bloat is a cost.
    Injection-pattern detection is deliberately out of scope - the
    pending-only human review gate is the control for semantic payloads.
    """
    return _strip_invisible(text[:cap * 2])[:cap]


def _fail(code, message):
    print(_dumps({"ok": False, "status": "error",
                  "error": {"code": code, "message": message}}))
    return 1
