#!/usr/bin/env python3
"""Workflow pack manifest: linter, dry-run runner, gold validation,
progressive-trust state machine.

Ticket 06 of the visual-cited refinement program (Dossier F6): vertical
workflow packs are declarative manifests - system-of-record, state
machine, gold cases, progressive trust - instead of narrative ad-hoc
skills. The manifest is PARSED, NEVER EXECUTED: any executable-looking
key fails closed at lint time.

Gold validation at this layer is self-consistency evidence: the pack's
own example fixtures must satisfy the contracts the pack declares
(expected fields present, expected states reachable). Runtime execution
of a pack is out of scope for the manifest layer by design.

Verdict taxonomy mirrors the adversarial eval claim schema (ticket 02):
validated | inconclusive | infra_failure | rejected. infra_failure
never counts as a behavioral failure.

Subcommands: lint, dry-run, gold, promote, rollback, status.
All output is envelope v2 JSON on stdout.
"""

import argparse
import json
import sys
import time
from pathlib import Path

# ---- envelope v2 trio (CLI-CONTRACT.md) ----

_BUNDLE_VERSION_CACHE = None


def _bundle_version():
    global _BUNDLE_VERSION_CACHE
    if _BUNDLE_VERSION_CACHE is not None:
        return _BUNDLE_VERSION_CACHE
    for parent in Path(__file__).absolute().parents:
        manifest = parent / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            if isinstance(data, dict) and data.get("name"):
                _BUNDLE_VERSION_CACHE = str(data.get("version") or "")
            else:
                _BUNDLE_VERSION_CACHE = ""
            return _BUNDLE_VERSION_CACHE
    _BUNDLE_VERSION_CACHE = ""
    return _BUNDLE_VERSION_CACHE


def _stamp(payload):
    if not isinstance(payload, dict):
        return payload
    payload["api_version"] = 2
    if not isinstance(payload.get("meta"), dict):
        payload["meta"] = {}
    payload["meta"].setdefault(
        "answered_by",
        {"bundle": _bundle_version(), "wrapper": "workflow-packs"})
    return payload


def _emit(payload):
    sys.stdout.buffer.write(
        (json.dumps(_stamp(payload), ensure_ascii=False) + "\n")
        .encode("utf-8"))


VERDICTS = ("validated", "inconclusive", "infra_failure", "rejected")
GATES = ("auto", "human", "gold")
RECORD_FORMATS = ("json", "jsonl", "markdown")

# Keys that would make a manifest executable. Presence anywhere in the
# key tree fails lint closed: packs are declarative by construction.
FORBIDDEN_KEYS = frozenset((
    "command", "exec", "execute", "run", "script", "shell", "eval",
    "subprocess", "system", "popen", "code", "callable",
))


def _err(code, message, **extra):
    out = {"ok": False, "error": {"code": code, "message": message}}
    out.update(extra)
    return out


def _scan_forbidden(node, path=""):
    """Return first forbidden key path or None."""
    if isinstance(node, dict):
        for key, val in node.items():
            here = "%s.%s" % (path, key) if path else str(key)
            if str(key).lower() in FORBIDDEN_KEYS:
                return here
            found = _scan_forbidden(val, here)
            if found:
                return found
    elif isinstance(node, list):
        for i, val in enumerate(node):
            found = _scan_forbidden(val, "%s[%d]" % (path, i))
            if found:
                return found
    return None


def _safe_rel(pack_dir, rel):
    """Resolve rel inside pack_dir; None when traversal or absolute."""
    if not isinstance(rel, str) or not rel:
        return None
    if rel.startswith(("/", "\\")) or (len(rel) > 1 and rel[1] == ":"):
        return None
    parts = Path(rel).parts
    if ".." in parts:
        return None
    target = (pack_dir / rel).resolve()
    try:
        target.relative_to(pack_dir.resolve())
    except ValueError:
        return None
    return target


def load_manifest(pack_dir):
    pack_dir = Path(pack_dir)
    path = pack_dir / "pack.json"
    if not path.is_file():
        return None, pack_dir, _err(
            "manifest_missing", "pack.json not found in %s" % pack_dir)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, pack_dir, _err(
            "manifest_unparseable", "pack.json invalid JSON: %s" % exc)
    if not isinstance(data, dict):
        return None, pack_dir, _err(
            "manifest_shape", "pack.json root must be an object")
    return data, pack_dir, None


def lint(data, pack_dir):
    """Structural validation. Returns list of problem strings."""
    problems = []

    bad = _scan_forbidden(data)
    if bad:
        problems.append(
            "forbidden executable key at %s: packs are declarative" % bad)

    if data.get("schema_version") != 1:
        problems.append("schema_version must be 1")
    name = data.get("name")
    if not isinstance(name, str) or not name \
            or not all(c.isalnum() or c in "-_" for c in name):
        problems.append("name must be a non-empty slug [A-Za-z0-9-_]")
    if not isinstance(data.get("version"), str):
        problems.append("version must be a string")

    sor = data.get("system_of_record")
    if not isinstance(sor, dict):
        problems.append("system_of_record must be an object")
    else:
        if sor.get("format") not in RECORD_FORMATS:
            problems.append(
                "system_of_record.format must be one of %s"
                % (RECORD_FORMATS,))
        target = _safe_rel(pack_dir, sor.get("path"))
        if target is None:
            problems.append(
                "system_of_record.path must stay inside the pack dir")

    states = data.get("states")
    if not isinstance(states, list) or not states \
            or not all(isinstance(s, str) for s in states):
        problems.append("states must be a non-empty list of strings")
        states = []
    elif len(set(states)) != len(states):
        problems.append("states must be unique")

    initial = data.get("initial_state")
    if initial not in states:
        problems.append("initial_state must be one of states")

    transitions = data.get("transitions")
    if not isinstance(transitions, list):
        problems.append("transitions must be a list")
        transitions = []
    edges = {}
    for i, tr in enumerate(transitions):
        if not isinstance(tr, dict):
            problems.append("transitions[%d] must be an object" % i)
            continue
        frm, to, gate = tr.get("from"), tr.get("to"), tr.get("gate")
        if frm not in states:
            problems.append("transitions[%d].from unknown state" % i)
        if to not in states:
            problems.append("transitions[%d].to unknown state" % i)
        if gate not in GATES:
            problems.append(
                "transitions[%d].gate must be one of %s" % (i, GATES))
        if frm in states and to in states:
            edges.setdefault(frm, []).append(tr)

    # reachability: every state reachable from initial
    if initial in states:
        seen, stack = set(), [initial]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            for tr in edges.get(cur, []):
                stack.append(tr["to"])
        for st in states:
            if st not in seen:
                problems.append("state %r unreachable from initial" % st)

    gold = data.get("gold_cases")
    if not isinstance(gold, list) or not gold:
        problems.append("gold_cases must be a non-empty list")
        gold = []
    ids = set()
    for i, case in enumerate(gold):
        if not isinstance(case, dict):
            problems.append("gold_cases[%d] must be an object" % i)
            continue
        cid = case.get("id")
        if not isinstance(cid, str) or not cid:
            problems.append("gold_cases[%d].id must be a string" % i)
        elif cid in ids:
            problems.append("gold_cases[%d].id duplicate" % i)
        ids.add(cid)
        expect = case.get("expect")
        if not isinstance(expect, dict):
            problems.append("gold_cases[%d].expect must be an object" % i)
        elif expect.get("state") not in states:
            problems.append(
                "gold_cases[%d].expect.state unknown state" % i)
        target = _safe_rel(pack_dir, case.get("fixture"))
        if target is None:
            problems.append(
                "gold_cases[%d].fixture must stay inside pack dir" % i)
        elif not target.is_file():
            problems.append(
                "gold_cases[%d].fixture missing: %s"
                % (i, case.get("fixture")))

    trust = data.get("progressive_trust")
    if not isinstance(trust, dict):
        problems.append("progressive_trust must be an object")
    else:
        levels = trust.get("levels")
        if not isinstance(levels, list) or len(levels) < 2 \
                or not all(isinstance(x, str) for x in levels):
            problems.append(
                "progressive_trust.levels must be 2+ ordered strings")
        elif trust.get("initial") not in levels:
            problems.append("progressive_trust.initial must be a level")

    return problems


def _verdict(v, **extra):
    out = {"ok": v in ("validated", "inconclusive"), "verdict": v}
    out.update(extra)
    return out


def cmd_lint(args):
    data, pack_dir, err = load_manifest(args.pack_dir)
    if err:
        _emit(err)
        return 2
    problems = lint(data, pack_dir)
    if problems:
        _emit(_verdict("rejected", pack=data.get("name"),
                       problems=problems))
        return 1
    _emit(_verdict("validated", pack=data.get("name"), problems=[]))
    return 0


def _gold_check(data, pack_dir):
    """Run gold cases. Returns (verdict, results list)."""
    results = []
    worst = "validated"
    for case in data.get("gold_cases") or []:
        cid = case.get("id", "?")
        target = _safe_rel(pack_dir, case.get("fixture") or "")
        if target is None or not target.is_file():
            results.append({"id": cid, "verdict": "infra_failure",
                            "detail": "fixture unreadable"})
            worst = "infra_failure"
            continue
        try:
            fixture = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            results.append({"id": cid, "verdict": "infra_failure",
                            "detail": "fixture parse: %s" % exc})
            if worst == "validated":
                worst = "infra_failure"
            continue
        expect = case.get("expect") or {}
        fields = expect.get("fields") or {}
        missing = {k: v for k, v in fields.items()
                   if not isinstance(fixture, dict)
                   or fixture.get(k) != v}
        if missing:
            results.append({"id": cid, "verdict": "rejected",
                            "detail": "fields mismatch: %s"
                                      % sorted(missing)})
            if worst in ("validated",):
                worst = "rejected"
        else:
            results.append({"id": cid, "verdict": "validated"})
    if worst == "infra_failure" and any(
            r["verdict"] == "rejected" for r in results):
        worst = "rejected"
    return worst, results


def cmd_gold(args):
    data, pack_dir, err = load_manifest(args.pack_dir)
    if err:
        _emit(err)
        return 2
    problems = lint(data, pack_dir)
    if problems:
        _emit(_verdict("rejected", stage="lint", problems=problems))
        return 1
    verdict, results = _gold_check(data, pack_dir)
    _emit(_verdict(verdict, pack=data.get("name"), cases=results))
    return 0 if verdict == "validated" else 1


def cmd_dry_run(args):
    data, pack_dir, err = load_manifest(args.pack_dir)
    if err:
        _emit(err)
        return 2
    problems = lint(data, pack_dir)
    if problems:
        _emit(_verdict("rejected", stage="lint", problems=problems))
        return 1

    edges = {}
    for tr in data["transitions"]:
        edges.setdefault(tr["from"], []).append(tr)

    steps, visited = [], set()
    cur = data["initial_state"]
    verdict, reason = "inconclusive", "no terminal reached"
    while True:
        if cur in visited:
            verdict, reason = "inconclusive", "cycle at %s" % cur
            break
        visited.add(cur)
        outs = edges.get(cur, [])
        if not outs:
            verdict, reason = "validated", "terminal state %s" % cur
            break
        tr = outs[0]
        gate = tr["gate"]
        step = {"from": cur, "to": tr["to"], "gate": gate}
        if gate == "human":
            step["outcome"] = "pending-human"
            steps.append(step)
            verdict, reason = "inconclusive", \
                "human gate before %s" % tr["to"]
            break
        if gate == "gold":
            gv, _ = _gold_check(data, pack_dir)
            step["outcome"] = "gold:%s" % gv
            steps.append(step)
            if gv != "validated":
                verdict, reason = gv, "gold gate failed before %s" \
                    % tr["to"]
                break
        else:
            step["outcome"] = "auto"
            steps.append(step)
        cur = tr["to"]
    _emit(_verdict(verdict, pack=data.get("name"), steps=steps,
                   reason=reason))
    return 0 if verdict == "validated" else 1


# ---- progressive trust state ----

def _state_path(args, name):
    if getattr(args, "state_file", None):
        return Path(args.state_file)
    return Path(".devin/workflow-packs") / ("%s.json" % name)


STATE_SHAPE_ERROR = (
    "state file exists but is not valid pack state - refusing to "
    "clobber; remove it explicitly if a fresh start is intended")


def _load_state(path, data):
    """Returns (state, error). A missing file means fresh initial
    state. An existing file that does not parse as our shape is NEVER
    silently overwritten: silent fallback would clobber foreign files
    and erase the trust record progressive trust exists to keep."""
    if path.is_file():
        try:
            st = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None, STATE_SHAPE_ERROR
        if not isinstance(st, dict) or not st.get("level")                 or "history" not in st:
            return None, STATE_SHAPE_ERROR
        return st, None
    return {"level": data["progressive_trust"]["initial"],
            "history": []}, None


def _save_state(path, st):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def cmd_status(args):
    data, pack_dir, err = load_manifest(args.pack_dir)
    if err:
        _emit(err)
        return 2
    path = _state_path(args, data.get("name", "pack"))
    st, serr = _load_state(path, data)
    if serr:
        _emit(_err("state_invalid", serr))
        return 2
    _emit({"ok": True, "pack": data.get("name"), "level": st["level"],
           "levels": data["progressive_trust"]["levels"],
           "history_depth": len(st["history"]),
           "state_file": str(path)})
    return 0


def cmd_promote(args):
    data, pack_dir, err = load_manifest(args.pack_dir)
    if err:
        _emit(err)
        return 2
    problems = lint(data, pack_dir)
    if problems:
        _emit(_verdict("rejected", stage="lint", problems=problems))
        return 1
    verdict, results = _gold_check(data, pack_dir)
    if verdict != "validated":
        _emit(_verdict(verdict, action="promote",
                       detail="gold gate blocks promotion",
                       cases=results))
        return 1
    path = _state_path(args, data["name"])
    st, serr = _load_state(path, data)
    if serr:
        _emit(_err("state_invalid", serr))
        return 2
    levels = data["progressive_trust"]["levels"]
    idx = levels.index(st["level"]) if st["level"] in levels else 0
    if idx + 1 >= len(levels):
        _emit(_verdict("inconclusive", action="promote",
                       detail="already at max level",
                       level=st["level"]))
        return 1
    st["history"].append({"action": "promote", "from": st["level"],
                          "to": levels[idx + 1], "at": int(time.time())})
    st["level"] = levels[idx + 1]
    _save_state(path, st)
    _emit(_verdict("validated", action="promote", level=st["level"],
                   gold_cases=len(results)))
    return 0


def cmd_rollback(args):
    data, pack_dir, err = load_manifest(args.pack_dir)
    if err:
        _emit(err)
        return 2
    path = _state_path(args, data.get("name", "pack"))
    st, serr = _load_state(path, data)
    if serr:
        _emit(_err("state_invalid", serr))
        return 2
    if not st["history"]:
        _emit(_verdict("inconclusive", action="rollback",
                       detail="no history to restore",
                       level=st["level"]))
        return 1
    last = st["history"].pop()
    st["level"] = last["from"]
    st["rollback_count"] = st.get("rollback_count", 0) + 1
    _save_state(path, st)
    _emit(_verdict("validated", action="rollback", level=st["level"],
                   restored_from=last["to"]))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="workflow pack linter / dry-run / gold / trust")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("lint", cmd_lint), ("dry-run", cmd_dry_run),
                     ("gold", cmd_gold), ("promote", cmd_promote),
                     ("rollback", cmd_rollback), ("status", cmd_status)):
        sp = sub.add_parser(name)
        sp.add_argument("pack_dir")
        sp.add_argument("--state-file", default=None)
        sp.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
