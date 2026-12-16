#!/usr/bin/env python3
"""pulse - drain due .devin/rts/intents/*.json into one afk-loop frontier step.

Near-loop trigger (liquid-software pattern): rl-resume-detect.py writes
intent files {"kind": "resume_at", "when": <epoch>, "auto": bool, ...}.
This script is the executor the intents never had:

- scans intents; finds those due (when <= now);
- REFUSES intents without exact auto:true (opt-in only, never implicit);
- for due auto-executing intents, computes the afk-loop frontier over
  .devin/scratch/*/issues/*.md and emits the next ready issue key;
- consumed intents get marked (consumed:true) so they drain once.

Usage: pulse.py [--dry-run] [--intents-dir DIR] [--issues-glob GLOB]
JSON to stdout. Exit 0 ok, 2 on misuse.
"""
import glob
import json
import os
import re
import sys
import time

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status_vocab  # noqa: E402
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("pulse")

STATUS_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?Status(?:\*\*)?\s*:\s*(?:\*\*)?\s*(\w+)",
    re.I | re.M)
BLOCKED_RE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?Blocked by(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.+)$",
    re.I | re.M)
KEY_RE = re.compile(r"([#\w-]*\d[\w-]*)")


def load_intents(d):
    out = []
    for path in sorted(glob.glob(os.path.join(d, "*.json"))):
        try:
            data = json.loads(open(path, encoding="utf-8",
                                   errors="replace").read())
            out.append({"path": path, **data})
        except (OSError, ValueError) as exc:
            out.append({"path": path, "kind": "invalid", "auto": False,
                        "error": str(exc)})
    return out


def issue_status(path):
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None, []
    m = STATUS_RE.search(text)
    status = (m.group(1).lower() if m else "open")
    b = BLOCKED_RE.search(text)
    blockers = KEY_RE.findall(b.group(1)) if b else []
    return status, blockers


def frontier(issues_glob):
    tickets = {}
    for path in sorted(glob.glob(issues_glob, recursive=True)):
        key = os.path.splitext(os.path.basename(path))[0]
        parts = path.replace("\\", "/").split("/")
        if "scratch" in parts:
            effort = parts[parts.index("scratch") + 1]
            if status_vocab.effort_archived(".", effort):
                continue
        status, blockers = issue_status(path)
        if status is None:
            continue
        tickets[key] = {"status": status, "blockers": blockers,
                        "path": path}
    resolved = {k for k, t in tickets.items()
                if status_vocab.is_terminal(t["status"])}
    ready = [k for k, t in tickets.items()
             if status_vocab.is_claimable(t["status"])
             and all(b in resolved or b not in tickets for b in t["blockers"])]
    def num(k):
        m = re.search(r"\d+", k)
        return int(m.group(0)) if m else 10 ** 9
    ready.sort(key=num)
    return ready[0] if ready else None, tickets


def mark_consumed(intent, now):
    """Atomically mark one intent consumed; partial writes never scan as JSON."""
    path = intent["path"]
    data = {k: v for k, v in intent.items() if k != "path"}
    data["consumed"] = True
    data["consumed_at"] = now
    tmp = path + ".tmp-%d" % os.getpid()
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
            f.write(chr(10))
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def main(argv=None):
    argv = argv if argv is not None else sys.argv
    dry = "--dry-run" in argv
    intents_dir = ".devin/rts/intents"
    issues_glob = ".devin/scratch/*/issues/*.md"
    for i, a in enumerate(argv):
        if a == "--intents-dir" and i + 1 < len(argv):
            intents_dir = argv[i + 1]
        if a == "--issues-glob" and i + 1 < len(argv):
            issues_glob = argv[i + 1]
    now = int(time.time())
    due, refused, pending, invalid = [], [], [], []
    for it in load_intents(intents_dir):
        if it.get("kind") == "invalid":
            invalid.append({"path": it["path"],
                            "reason": "invalid json: %s" % it.get("error", "parse error")})
            continue
        if it.get("kind") != "resume_at":
            continue
        if it.get("consumed"):
            continue
        when = it.get("when")
        if not isinstance(when, int) or isinstance(when, bool):
            invalid.append({"path": it["path"],
                            "reason": "invalid when: expected epoch integer"})
            continue
        if when > now:
            pending.append(it["path"])
            continue
        if it.get("auto") is not True:
            refused.append({"path": it["path"],
                            "reason": "exact auto:true required - opt-in only"})
            continue
        due.append(it)
    next_issue, tickets = frontier(issues_glob)
    consume_errors = []
    if due and not dry:
        for it in due:
            try:
                mark_consumed(it, now)
            except OSError as exc:
                consume_errors.append({"path": it["path"], "error": str(exc)})
    ok = not invalid and not consume_errors
    print(_dumps({
        "ok": ok, "dry_run": dry, "now": now,
        "due": [os.path.basename(x["path"]) for x in due],
        "refused": refused, "pending": [os.path.basename(p) for p in pending],
        "invalid": invalid, "consume_errors": consume_errors,
        "frontier_total": len(tickets),
        "next_issue": next_issue,
    }, indent=1))
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
