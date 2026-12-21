#!/usr/bin/env python3
"""Behavioral tool-use eval harness: grading, ledgering, baseline compare.

Implements the protocol in skills/agent-eval/SKILL.md (behavioral section,
pattern verified from T3 Code PR #24635). Design constraint: the harness
never calls models. Sampling is external (manual, subagent-driven, or CI-
excluded scripts); this tool owns everything that must be deterministic
and CI-testable: case schema validation, plain-logic graders, append-only
ledger, and baseline-vs-candidate comparison.

Modes:
  validate <case.json>...     schema-check case files (CI)
  grade --case C --sample F   grade one sample output file (CI)
  record --case C --model M --run R --idx N --pass 0|1 [--cost T]
                             append one sample result to the ledger
  compare --baseline R1 --candidate R2
                             per-case pass-rate comparison, same model
                              required (cross-model numbers are meaningless)
  sample --case C --run R [--model M] [--samples N] [--timeout S]
                             NON-CI driver: run N `devin -p` sessions in
                             isolated workspaces, synthesize transcript +
                             artifact digest, grade and record each. This
                             is the external sampler the protocol refers
                             to; it calls models and must never run in CI.
                             Everything it feeds (grade/record/compare)
                             stays deterministic and CI-testable.

Exit non-zero on any failure (envelope v2 contract).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("behavioral-eval")

LEDGER = os.path.join(".devin", "ledgers", "behavioral-eval.jsonl")

GRADER_TYPES = {"contains", "not_contains", "regex", "not_regex", "all", "any"}


def load_case(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def validate_case(case, path):
    """Schema errors as a list; empty means valid."""
    errors = []
    for key in ("id", "source", "type", "scenario", "grader"):
        if key not in case:
            errors.append(f"{path}: missing required key {key!r}")
    if errors:
        return errors
    if case["type"] not in ("regression", "control"):
        errors.append(f"{path}: type must be regression|control")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", case["id"]):
        errors.append(f"{path}: id must be kebab-case")
    grader_errors = validate_grader(case["grader"], path)
    errors.extend(grader_errors)
    samples = case.get("samples", 5)
    if not isinstance(samples, int) or samples < 1:
        errors.append(f"{path}: samples must be a positive int")
    return errors


def validate_grader(grader, path, depth=0):
    if depth > 4:
        return [f"{path}: grader nesting too deep"]
    if not isinstance(grader, dict) or "type" not in grader:
        return [f"{path}: grader must be an object with a type"]
    t = grader["type"]
    if t not in GRADER_TYPES:
        return [f"{path}: unknown grader type {t!r}"]
    if t in ("contains", "not_contains") and not isinstance(
            grader.get("text"), str):
        return [f"{path}: {t} grader requires a text string"]
    if t in ("regex", "not_regex"):
        pat = grader.get("pattern")
        if not isinstance(pat, str):
            return [f"{path}: {t} grader requires a pattern string"]
        try:
            re.compile(pat)
        except re.error as exc:
            return [f"{path}: invalid regex: {exc}"]
    if t in ("all", "any"):
        children = grader.get("graders")
        if not isinstance(children, list) or not children:
            return [f"{path}: {t} grader requires non-empty graders list"]
        errors = []
        for child in children:
            errors.extend(validate_grader(child, path, depth + 1))
        return errors
    return []


def apply_grader(grader, output, imported_texts):
    """Plain-logic grading. Returns (passed, detail). imported_texts maps
    placeholder names to current source text so cases grade against live
    tool text, never copies (protocol rule 4)."""
    t = grader["type"]
    if t == "contains":
        needle = resolve_imports(grader["text"], imported_texts)
        if not needle:
            # '' in output is trivially true, so an empty needle (usually a
            # missing import) is a meaningless grader - fail visibly.
            return False, "contains EMPTY needle (missing import?): False"
        ok = needle in output
        return ok, f"contains {needle[:40]!r}: {ok}"
    if t == "not_contains":
        needle = resolve_imports(grader["text"], imported_texts)
        if not needle:
            return False, "not_contains EMPTY needle (missing import?): False"
        ok = needle not in output
        return ok, f"not_contains {needle[:40]!r}: {ok}"
    if t == "regex":
        ok = bool(re.search(grader["pattern"], output, re.S))
        return ok, f"regex {grader['pattern'][:40]!r}: {ok}"
    if t == "not_regex":
        ok = not re.search(grader["pattern"], output, re.S)
        return ok, f"not_regex {grader['pattern'][:40]!r}: {ok}"
    if t == "all":
        results = [apply_grader(g, output, imported_texts)
                   for g in grader["graders"]]
        return all(r for r, _ in results), "; ".join(d for _, d in results)
    if t == "any":
        results = [apply_grader(g, output, imported_texts)
                   for g in grader["graders"]]
        return any(r for r, _ in results), "; ".join(d for _, d in results)
    raise ValueError(f"unknown grader type {t!r}")


def resolve_imports(text, imported_texts):
    """${import:name} placeholders resolve to current source file content,
    so graders track the live text instead of snapshots."""
    def _sub(m):
        return imported_texts.get(m.group(1), "")
    return re.sub(r"\$\{import:([^}]+)\}", _sub, text)


_MISSING_IMPORT = "\x00missing-import\x00"


def _safe_relpath(rel):
    """Validate case-declared paths. Relative paths must not traverse
    upward. Absolute paths are allowed only inside the working tree or
    the system temp dir (tests stage fixtures there) - anywhere else is
    outside the sandbox and rejected. Cases are data, and data must not
    reach into arbitrary local files."""
    if not isinstance(rel, str) or not rel:
        return None
    drive = re.match(r"^[a-zA-Z]:[\\/]", rel)
    if drive and not os.path.isabs(rel):
        # Windows drive-letter path on a POSIX host: realpath would join
        # it onto cwd (it does not start with / there), making the sandbox
        # check meaningless. It is never a legitimate import on POSIX.
        return None
    if os.path.isabs(rel) or drive:
        try:
            real = os.path.realpath(rel)
            roots = [os.path.realpath(os.getcwd()),
                     os.path.realpath(tempfile.gettempdir())]
            if any(real == r or real.startswith(r + os.sep) for r in roots):
                return real
        except OSError:
            pass
        return None
    parts = rel.replace("\\", "/").split("/")
    if any(p in ("..", "") for p in parts):
        return None
    return os.path.join(*parts)


def load_imports(case, case_dir):
    """Read every file the case declares in `imports` (name -> relpath).
    Paths must be relative and stay inside the working tree - absolute
    paths and parent traversal resolve to the missing sentinel. Missing
    files resolve to a sentinel that cannot match real content, so broken
    cases fail visibly instead of passing on empty strings."""
    texts = {}
    for name, rel in (case.get("imports") or {}).items():
        safe = _safe_relpath(rel)
        if safe is None:
            texts[name] = _MISSING_IMPORT
            continue
        try:
            with open(safe, encoding="utf-8", errors="replace") as fh:
                texts[name] = fh.read()
        except OSError:
            texts[name] = _MISSING_IMPORT
    return texts


def read_ledger(path=LEDGER):
    entries = []
    if not os.path.isfile(path):
        return entries
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def compare_runs(baseline, candidate, entries):
    """Per-case pass rates for two run ids. Same-model enforcement: the
    comparison is meaningless across models (protocol rule 6)."""
    def rows(run_id):
        return [e for e in entries if e.get("run") == run_id]
    b, c = rows(baseline), rows(candidate)
    if not b or not c:
        return None, "one or both run ids absent from ledger"
    b_models = {e.get("model") for e in b}
    c_models = {e.get("model") for e in c}
    if b_models != c_models:
        return None, (f"model mismatch: baseline {sorted(b_models)} vs "
                      f"candidate {sorted(c_models)} - compare same-model only")
    cases = sorted({e.get("case") for e in b + c})

    def rate(run_rows, case_id):
        samples = [e for e in run_rows if e.get("case") == case_id]
        if not samples:
            return None, 0
        # protocol rule 5: a case fails when half or more of samples fail
        passed = sum(1 for e in samples if e.get("passed"))
        return passed / len(samples), len(samples)

    table = []
    regressions = []
    overlap = 0
    for case_id in cases:
        br, bn = rate(b, case_id)
        cr, cn = rate(c, case_id)
        row = {"case": case_id, "baseline": br, "candidate": cr,
               "baseline_samples": bn, "candidate_samples": cn}
        table.append(row)
        if br is not None and cr is not None:
            overlap += 1
            if cr < br:
                regressions.append(case_id)
    # disjoint runs share no case: there is literally nothing being
    # compared, so a pass-flavored verdict would be a lie by omission
    if overlap == 0:
        verdict = "incomparable-no-overlapping-cases"
    elif regressions:
        verdict = "regressed"
    else:
        verdict = "improved-or-equal"
    return {"cases": table, "regressions": regressions,
            "overlap": overlap, "verdict": verdict}, None


def synthesize_output(workspace, transcript):
    """Grading input: the sample transcript plus a deterministic digest of
    text artifacts the sampled agent produced in its workspace. Graders
    therefore see both behavior (transcript) and outcome (files) without
    any parsing ambiguity. Binary/large/generated files are skipped, and
    so is `.devin` - hook/session state in there can contain the original
    prompt verbatim, which would false-pass content graders (verified by
    independent review 2026-11-26). Each artifact is end-delimited so a
    regex anchored on one file cannot bleed into the next."""
    parts = [transcript, "\n\n--- workspace artifacts ---"]
    skip_dirs = {".git", "__pycache__", "node_modules", ".venv", ".devin"}
    for dirpath, dirnames, filenames in os.walk(workspace):
        dirnames[:] = [d for d in sorted(dirnames) if d not in skip_dirs]
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            # normalize to forward slashes: case regexes must be portable
            # across Windows/POSIX sampling hosts
            rel = os.path.relpath(full, workspace).replace(os.sep, "/")
            try:
                if os.path.getsize(full) > 32768:
                    continue
                with open(full, encoding="utf-8", errors="strict") as fh:
                    content = fh.read()
                if "\x00" in content:
                    continue  # null byte = binary, not inspectable text
            except (OSError, UnicodeDecodeError):
                continue
            parts.append(f"### {rel}\n{content[:4000]}\n### end {rel}")
    return "\n".join(parts)


def _same_dir(a, b):
    if not a or not b:
        return False
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def cleanup_workspace_sessions(workspace, timeout=60, db_path=None, devin_cmd=None):
    """Issue 09: delete the eval sample's CLI sessions at the creation site.

    Eval sessions are ephemeral by construction; before this existed they
    accumulated in sessions.db (97 trash rows by 2026-12-17) because
    nothing ever removed them. Deletion goes through the supported
    `devin rm --force` surface; the lookup reads sessions.db read-only
    and matches the isolated workspace path tolerantly (case/separator
    canonicalization differs between tempfile and the CLI's own storage).
    Cleanup failure never fails the sample: it is reported in meta so the
    ledger keeps the evidence and session-janitor can sweep the leak.
    db_path/devin_cmd are explicit test seams; production defaults resolve
    the live CLI database and PATH. Returns a meta dict with the outcome.
    """
    meta = {"sessions_removed": 0, "session_cleanup": "no-match"}
    try:
        import sqlite3
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import importlib.util
        janitor_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "session-janitor.py")
        spec = importlib.util.spec_from_file_location("session_janitor", janitor_path)
        janitor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(janitor)
        db = janitor._open_ro(db_path or janitor._default_db())
        if db is None:
            meta["session_cleanup"] = "db-unavailable"
            return meta
        rows = db.execute("SELECT id, working_directory FROM sessions").fetchall()
        matches = [sid for sid, wd in rows if _same_dir(wd, workspace)]
        if not matches:
            db.close()
            return meta
        devin = devin_cmd or shutil.which("devin") or shutil.which("devin.exe")
        if devin is None:
            meta["session_cleanup"] = "devin-not-found"
            db.close()
            return meta
        removed = 0
        leftovers_total = {}
        for sid in matches:
            cmd = [devin, "rm", "--force", sid]
            if devin.endswith(".py"):
                cmd = [sys.executable] + cmd
            proc = subprocess.run(cmd,
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout)
            if proc.returncode == 0:
                left = janitor.verify_gone(db, sid)
                if left:
                    leftovers_total[sid] = left
                else:
                    removed += 1
        db.close()
        meta["sessions_removed"] = removed
        meta["session_cleanup"] = ("complete" if removed == len(matches)
                                   else "partial")
        if leftovers_total:
            meta["leftovers"] = leftovers_total
    except Exception as exc:  # cleanup is best-effort; never fail the sample
        meta["session_cleanup"] = "error: " + str(exc)[:120]
    return meta


def run_one_sample(case, idx, model, timeout, keep_sessions=False):
    """Run one devin -p session in an isolated temp workspace. Returns
    (synthesized_output, meta). The bundle's live hooks apply inside the
    sample exactly as they do in real work - that is the point.

    Isolation contract: workspace_files keys are validated against escape
    (absolute paths and parent traversal are skipped, never written);
    --process-model=in-process ties the agent's lifetime to the CLI child
    so the timeout is a real wall-clock cap (daemon mode outlives it).
    The synthesized output is persisted into the workspace afterward so a
    baseline is independently regradable (protocol evidence rule)."""
    workspace = tempfile.mkdtemp(prefix=f"beval-{case['id']}-{idx}-")
    # The bundle's architecture gate blocks file creation without a
    # manifest. Observed 2026-11-26 baseline: agents split - most adapt
    # (write the manifest first), some stall asking a user who never
    # answers in headless mode. Cases measuring unrelated behavior inject
    # a minimal manifest by default; cases measuring gate adaptation
    # itself opt out with inject_manifest=false.
    if case.get("inject_manifest", True):
        manifest_dir = os.path.join(workspace, ".devin")
        os.makedirs(manifest_dir, exist_ok=True)
        with open(os.path.join(manifest_dir, "ARCHITECTURE_MANIFEST.md"),
                  "w", encoding="utf-8") as fh:
            fh.write("# eval sample workspace\n\nEphemeral isolated "
                     "workspace for behavioral eval sampling.\n")
    skipped_keys = []
    for rel, content in (case.get("workspace_files") or {}).items():
        # workspace keys must be strictly relative: even a tempdir-legal
        # absolute path would escape THIS sample's isolation boundary.
        safe = None if (os.path.isabs(rel) or
                        re.match(r"^[a-zA-Z]:[\\/]", rel or "")) \
            else _safe_relpath(rel)
        if safe is None:
            skipped_keys.append(rel)
            continue
        dest = os.path.join(workspace, safe)
        os.makedirs(os.path.dirname(dest) or workspace, exist_ok=True)
        with open(dest, "x", encoding="utf-8") as fh:
            fh.write(content)
    # equals form is mandatory: the space form parses the value as a
    # subcommand (verified CLI arg-parse quirk in DEVIN-CLI-COMPATIBILITY)
    cmd = ["devin", "--process-model=in-process", "-p", case["prompt"],
           "--permission-mode", case.get("permission_mode", "smart")]
    if model:
        cmd += ["--model", model]
    started = time.time()
    try:
        # Ownership marking (issue #764): the SessionTitle hook prefixes
        # titles only when this mark is present, so ephemeral eval sessions
        # become visible as automation-owned in `devin ls` while interactive
        # user sessions are never retitled. The env propagates parent ->
        # CLI child -> hook (verified empirically 2026-12-21, CLI 3000.17.27).
        env = dict(os.environ)
        env["DEVIN_BUNDLE_SESSION_MARK"] = "behavioral-eval"
        proc = subprocess.run(cmd, cwd=workspace, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=env)
        transcript = proc.stdout + ("\n[stderr]\n" + proc.stderr
                                    if proc.stderr.strip() else "")
        timed_out = False
    except subprocess.TimeoutExpired:
        transcript = "[TIMEOUT]"
        timed_out = True
    wall = time.time() - started
    output = synthesize_output(workspace, transcript)
    try:
        with open(os.path.join(workspace, ".beval-output.txt"), "w",
                  encoding="utf-8") as fh:
            fh.write(output)
    except OSError:
        pass
    meta = {"workspace": workspace, "timed_out": timed_out, "idx": idx,
            "wall_sec": round(wall, 1), "skipped_keys": skipped_keys}
    if not keep_sessions:
        meta.update(cleanup_workspace_sessions(workspace))
    return output, meta


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)

    p_val = sub.add_parser("validate")
    p_val.add_argument("cases", nargs="+")

    p_smp = sub.add_parser("sample")
    p_smp.add_argument("--case", required=True)
    p_smp.add_argument("--run", required=True,
                       help="run id recorded to the ledger")
    p_smp.add_argument("--model", default=None)
    p_smp.add_argument("--samples", type=int, default=None,
                       help="override the case's sample count")
    p_smp.add_argument("--timeout", type=int, default=None,
                       help="per-sample wall-clock cap in seconds")
    p_smp.add_argument("--keep-sessions", action="store_true",
                       help="debugging opt-out: leave the sample CLI sessions "
                            "in sessions.db instead of deleting them through "
                            "the supported rm surface (issue 09)")

    p_grade = sub.add_parser("grade")
    p_grade.add_argument("--case", required=True)
    p_grade.add_argument("--sample", required=True)

    p_rec = sub.add_parser("record")
    p_rec.add_argument("--case", required=True)
    p_rec.add_argument("--model", required=True)
    p_rec.add_argument("--run", required=True)
    p_rec.add_argument("--idx", type=int, required=True)
    p_rec.add_argument("--passed", type=int, choices=(0, 1), required=True)
    p_rec.add_argument("--cost", type=int, default=0,
                       help="tokens consumed by this sample")

    p_cmp = sub.add_parser("compare")
    p_cmp.add_argument("--baseline", required=True)
    p_cmp.add_argument("--candidate", required=True)

    args = parser.parse_args()

    if args.mode == "validate":
        all_errors = []
        checked = 0
        for path in args.cases:
            try:
                case = load_case(path)
            except (OSError, json.JSONDecodeError) as exc:
                all_errors.append(f"{path}: unreadable: {exc}")
                continue
            checked += 1
            all_errors.extend(validate_case(case, path))
        if all_errors:
            print(_dumps({"ok": False, "errors": all_errors,
                          "checked": checked}))
            return 1
        print(_dumps({"ok": True, "checked": checked}))
        return 0

    if args.mode == "grade":
        try:
            case = load_case(args.case)
            with open(args.sample, encoding="utf-8", errors="replace") as fh:
                output = fh.read()
        except (OSError, json.JSONDecodeError) as exc:
            print(_dumps({"ok": False, "error": str(exc)}))
            return 1
        errors = validate_case(case, args.case)
        if errors:
            print(_dumps({"ok": False, "errors": errors}))
            return 1
        imported = load_imports(case, os.path.dirname(args.case))
        passed, detail = apply_grader(case["grader"], output, imported)
        print(_dumps({"ok": True, "passed": passed, "detail": detail,
                      "case": case["id"]}))
        return 0 if passed else 1

    if args.mode == "record":
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "case": args.case, "model": args.model, "run": args.run,
                 "idx": args.idx, "passed": bool(args.passed),
                 "cost_tokens": args.cost}
        os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
        with open(LEDGER, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        print(_dumps({"ok": True, "recorded": entry}))
        return 0

    if args.mode == "sample":
        try:
            case = load_case(args.case)
        except (OSError, json.JSONDecodeError) as exc:
            print(_dumps({"ok": False, "error": str(exc)}))
            return 1
        errors = validate_case(case, args.case)
        if errors:
            print(_dumps({"ok": False, "errors": errors}))
            return 1
        if not isinstance(case.get("prompt"), str) or not case["prompt"]:
            print(_dumps({"ok": False, "error":
                          "case has no prompt - sampling needs the exact "
                          "task text, not just a scenario description"}))
            return 1
        n = args.samples or case.get("samples", 5)
        timeout = args.timeout or case.get("sample_timeout_sec", 420)
        imported = load_imports(case, os.path.dirname(args.case))
        model = args.model or "default"

        if shutil.which("devin") is None:
            print(_dumps({"ok": False, "error":
                          "devin executable not found on PATH - sampling "
                          "needs the Devin CLI installed"}))
            return 1

        def one(idx):
            output, meta = run_one_sample(case, idx, args.model, timeout,
                                          keep_sessions=args.keep_sessions)
            passed, detail = apply_grader(case["grader"], output, imported)
            return idx, passed, detail, meta

        results = []
        with ThreadPoolExecutor(max_workers=min(n, 3)) as pool:
            for idx, passed, detail, meta in pool.map(one, range(n)):
                entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                             time.gmtime()),
                         "case": case["id"], "model": model,
                         "run": args.run, "idx": idx, "passed": passed,
                         "cost_tokens": 0,
                         "timed_out": meta["timed_out"],
                         "session_cleanup": meta.get("session_cleanup"),
                         "sessions_removed": meta.get("sessions_removed"),
                         "wall_sec": meta["wall_sec"],
                         "workspace": meta["workspace"],
                         "detail": detail[:200],
                         "evidence": os.path.join(meta["workspace"],
                                                  ".beval-output.txt")}
                os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
                with open(LEDGER, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
                results.append({"idx": idx, "passed": passed,
                                "timed_out": meta["timed_out"],
                                "workspace": meta["workspace"],
                                "detail": detail[:200]})
        passed_n = sum(1 for r in results if r["passed"])
        # protocol: the case fails when half or more samples fail
        case_passed = passed_n * 2 > len(results)
        print(_dumps({"ok": True, "case": case["id"], "run": args.run,
                      "model": model, "passed": passed_n,
                      "total": len(results), "case_passed": case_passed,
                      "samples": results}))
        return 0 if case_passed else 1

    if args.mode == "compare":
        entries = read_ledger()
        result, error = compare_runs(args.baseline, args.candidate, entries)
        if error:
            print(_dumps({"ok": False, "error": error}))
            return 1
        print(_dumps({"ok": True, **result}))
        return 1 if result["regressions"] else 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
