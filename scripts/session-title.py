#!/usr/bin/env python3
"""SessionTitle hook: workspace-prefix titles for automation-owned sessions.

Issue #764 requirement 1: ephemeral sessions spawned by bundle automation
must start their title with `[devin-{workspace}]` so ownership is visible in
`devin ls` and session triage. Ownership signal: the spawning automation
exports DEVIN_BUNDLE_SESSION_MARK; the CLI inherits the spawner environment
and hooks inherit it in turn (verified empirically 2026-12-21 on CLI
3000.17.27 - probe capture showed the mark present in every lifecycle event
payload environment). Interactive user sessions never carry the mark and are
never retitled, satisfying requirement 4/7 by construction rather than by
prompt-shape heuristics.

Contract notes (docs.devin.ai/cli/extensibility/hooks/lifecycle-hooks):
- print hookSpecificOutput.sessionTitle on stdout to replace the title;
  printing nothing leaves the generated title unchanged
- titles set with /rename never reach replacement and this hook never fires
  on resume, so idempotency here only guards re-prefixing within chaining
- the CLI trims and cuts replacement titles at 80 characters; we pre-cap so
  the workspace prefix always survives the cut
- any hook failure leaves the title unchanged, so every error path exits 0
  silently - a broken marker must never break a session
"""
import json
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookrun

MAX_TITLE = 80


def workspace_name():
    root = os.environ.get("DEVIN_PROJECT_DIR") or os.getcwd()
    base = os.path.basename(root.rstrip("/\\")) or "workspace"
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-.") or "workspace"
    return cleaned.lower()


def main():
    try:
        _hookrun.pin_stdio_utf8(sys.stdin)
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except (ValueError, OSError):
        return 0
    if not isinstance(payload, dict):
        return 0
    if not os.environ.get("DEVIN_BUNDLE_SESSION_MARK"):
        return 0
    title = str(payload.get("title") or "").strip()
    if not title:
        return 0
    prefix = f"[devin-{workspace_name()}] "
    if title.startswith("[devin-"):
        return 0
    budget = MAX_TITLE - len(prefix)
    combined = prefix + title[:max(1, budget)].rstrip()
    sys.stdout.write(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "SessionTitle",
            "sessionTitle": combined[:MAX_TITLE],
        }
    }) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
