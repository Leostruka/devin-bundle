#!/usr/bin/env python3
"""self_improvement_cloud - dry-run-first Devin Cloud launcher.

Builds or reads a continuous-improvement prompt, scans it for obvious
secret material, and either prints the planned cloud invocation or runs
`devin --cloud -p --prompt-file`. The default is dry-run; a real cloud
session requires the explicit `--execute` flag. Probe mode reports local
CLI and DRS capability without creating a cloud session.

Envelope v2: api_version=2 + meta.answered_by {bundle, wrapper} via
scripts/bundle_envelope.py (see .devin/docs/CLI-CONTRACT.md).
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind


_stamp, _dumps = bind("self-improvement-cloud")


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


SECRET_PATTERNS = {
    "devin_api_key": re.compile(r"\bcog_[A-Za-z0-9_-]{12,}"),
    "github_token": re.compile(
        r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{12,}"
        r"|\bgithub_pat_[A-Za-z0-9_]{12,}"),
    "openai_key": re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "assigned_secret": re.compile(
        r"(?i)\b(?:api[_-]?key|access[_-]?token|secret|password)"
        r"\s*[:=]\s*['\"]?[^\s'\"]{8,}"),
}


def _secret_hits(text):
    return sorted(name for name, pattern in SECRET_PATTERNS.items()
                  if pattern.search(text))


def _redact(text):
    out = text
    for name, pattern in SECRET_PATTERNS.items():
        out = pattern.sub("[REDACTED_%s]" % name, out)
    return out


def _sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tail(text, limit=4000):
    if len(text) <= limit:
        return text
    return text[-limit:]


def _as_text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def _run(argv, timeout):
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout)
    except FileNotFoundError:
        return {"ok": False, "error": "%s not found" % argv[0],
                "returncode": None, "stdout": "", "stderr": ""}
    except subprocess.TimeoutExpired as exc:
        return {"ok": False, "error": "timeout after %ss" % timeout,
                "returncode": None, "stdout": _as_text(exc.stdout),
                "stderr": _as_text(exc.stderr), "timeout": True}
    except OSError as exc:
        return {"ok": False, "error": str(exc), "returncode": None,
                "stdout": "", "stderr": ""}
    return {"ok": proc.returncode == 0, "returncode": proc.returncode,
            "stdout": proc.stdout, "stderr": proc.stderr,
            "error": proc.stderr.strip() if proc.returncode else ""}


def _infer_repo():
    res = _run(["git", "config", "--get", "remote.origin.url"], 5)
    if not res["ok"]:
        return None
    url = res["stdout"].strip()
    match = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?$", url)
    if not match:
        return None
    return "%s/%s" % (match.group(1), match.group(2))


def _default_ledger(date_text):
    return "ledgers/self-improvement-%s.md" % date_text.replace("-", "")


def build_prompt(objective, date_text, ledger, repo, max_minutes):
    repo_line = repo or "infer from the current repository; if absent, stop as blocked"
    return """# Continuous-improvement cloud task

Date: {date}
Repository expectation: {repo}
Ledger: {ledger}
Time budget: {minutes} minutes

Objective:
{objective}

Mandatory operating contract:

1. Follow `skills/continuous-improvement/SKILL.md` as a strict checklist.
2. Create or update the ledger before research or edits. Record DELEGATION,
   INPUT_REGISTER, SOURCE_REGISTER, VFS, and SCOPE.
3. Verify with tools. Do not infer repository, test, or cloud state.
4. Do not modify `tests/held-out/`.
5. Do not expose, print, copy, or commit secrets.
6. Do not push. Do not create a pull request. Commit only if the session
   instruction explicitly authorizes commits and cryptographic signing works.
7. Keep the smallest useful diff. Do not implement unrelated backlog lanes.
8. Validate behavior with scoped tests first, then run the repository gates
   required by `.devin/global_rules.md` when the change is ready.
9. If Devin DRS is unavailable, report that as evidence and use the verified
   `devin --cloud -p` lane instead of pretending blueprint automation exists.
10. Finish with a compact structured report: files changed, commands run,
    pass/fail counts, unresolved blockers, and exact next action.

Before claiming completion, independently rerun the verification command and
quote the decisive output line in the ledger.
""".format(date=date_text, repo=repo_line, ledger=ledger,
           minutes=max_minutes, objective=objective.strip())


def repository_guard(repo):
    expected = repo or "the repository explicitly selected for this cloud session"
    return """# Mandatory repository safety guard

Expected repository: {repo}

Before any other action, inspect the current working directory and git remote
with read-only commands. If the expected repository is not already checked out,
do not edit, create, delete, commit, install, or run tests inside the wrong
repository. Clone the expected public repository into a separate empty directory
only when that clone is possible without exposing or embedding credentials. If
the clone is impossible, stop immediately and report `BLOCKED: wrong repository`.
After any successful clone, continue only inside that clone. Never treat the
wrong preselected cloud repository as the target.
""".format(repo=expected)


def _read_prompt(path_text):
    path = Path(path_text)
    if not path.is_file():
        return None, "prompt file not found: %s" % path
    try:
        return path.read_text(encoding="utf-8"), None
    except (OSError, UnicodeError) as exc:
        return None, "prompt file unreadable: %s" % exc


def _write_generated_prompt(text, scratch_dir):
    root = Path(scratch_dir)
    root.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = root / ("prompt-%s-%d-%d.md" % (stamp, os.getpid(), time.time_ns()))
    if path.exists():
        raise FileExistsError("generated prompt path already exists: %s" % path)
    path.write_text(text, encoding="utf-8")
    return path


def _output_path_error(path_text):
    if not path_text:
        return None
    path = Path(path_text)
    if path.exists():
        return "output path already exists: %s" % path
    return None


def _write_json_out(path_text, text):
    if not path_text:
        return
    path = Path(path_text)
    if path.exists():
        raise FileExistsError("output path already exists: %s" % path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8")


def _command(prompt_path, model=None, export_transcript=None):
    cmd = ["devin", "--cloud", "-p"]
    if model:
        cmd.extend(["--model", model])
    if export_transcript:
        cmd.extend(["--export", str(export_transcript)])
    cmd.extend(["--prompt-file", str(prompt_path)])
    return cmd


def probe(args):
    version = _run(["devin", "--version"], args.timeout)
    whoami = _run(["devin", "cloud", "drs", "whoami"], args.timeout)
    blueprints = _run(["devin", "cloud", "drs", "blueprint-list"],
                      args.timeout)

    whoami_json = {}
    if whoami["ok"]:
        try:
            whoami_json = json.loads(whoami["stdout"])
        except ValueError:
            whoami_json = {}

    drs_error = (blueprints.get("stderr") or blueprints.get("error") or "")
    if blueprints["ok"]:
        drs_status = "entitled"
    elif "Organization not found" in drs_error:
        drs_status = "organization_not_found"
    elif blueprints.get("timeout"):
        drs_status = "timeout"
    else:
        drs_status = "error"

    cli_ok = version["ok"]
    payload = {
        "ok": bool(cli_ok),
        "status": "ok" if cli_ok else "missing",
        "cli": {
            "available": bool(cli_ok),
            "version": version["stdout"].strip().splitlines()[0]
            if cli_ok and version["stdout"].strip() else None,
            "error": version.get("error") or None,
        },
        "cloud": {
            "whoami_ok": bool(whoami["ok"]),
            "api_key_set": bool(whoami_json.get("api_key_set")),
            "devin_api_url": whoami_json.get("devin_api_url"),
            "org_id_present": bool(whoami_json.get("org_id")),
        },
        "drs": {
            "status": drs_status,
            "entitled": drs_status == "entitled",
            "blueprint_list_rc": blueprints.get("returncode"),
            "error": _redact(drs_error.strip()) or None,
        },
        "verified_lane": {
            "cli_noninteractive": "devin --cloud -p --prompt-file <file>",
            "note": "DRS entitlement is independent of ordinary cloud sessions",
        },
    }
    return payload, 0 if payload["ok"] else 1


def run_improvement(args):
    if args.max_minutes <= 0:
        return {"ok": False, "status": "rejected",
                "error": "--max-minutes must be positive"}, 2
    if args.repo != "auto" and not re.fullmatch(
            r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo):
        return {"ok": False, "status": "rejected",
                "error": "--repo must have owner/repo form"}, 2
    repo = args.repo if args.repo != "auto" else _infer_repo()
    if not repo:
        return {
            "ok": False,
            "status": "rejected",
            "error": "repository could not be inferred; pass --repo owner/repo",
        }, 2
    source_prompt_path = None
    if args.prompt_file:
        base_prompt, error = _read_prompt(args.prompt_file)
        if error:
            return {"ok": False, "status": "missing", "error": error}, 1
        source_prompt_path = str(args.prompt_file)
        prompt_source = "file"
    else:
        ledger = args.ledger or _default_ledger(args.date)
        base_prompt = build_prompt(
            args.objective, args.date, ledger, repo, args.max_minutes)
        prompt_source = "generated"

    prompt_text = repository_guard(repo) + "\n\n" + base_prompt
    hits = _secret_hits(prompt_text)
    if hits:
        return {
            "ok": False,
            "status": "rejected",
            "error": "prompt contains secret-like material",
            "secret_patterns": hits,
        }, 2

    path_error = (_output_path_error(args.out)
                  or _output_path_error(args.export_transcript))
    if path_error:
        return {"ok": False, "status": "rejected", "error": path_error}, 2

    prompt_path = None
    if args.execute:
        try:
            prompt_path = _write_generated_prompt(
                prompt_text, args.scratch_dir)
        except OSError as exc:
            return {"ok": False, "status": "error",
                    "error": "could not write effective prompt: %s" % exc}, 1

    display_path = str(prompt_path) if prompt_path else "<effective-prompt-in-memory>"
    cmd = _command(prompt_path or display_path, model=args.model,
                   export_transcript=args.export_transcript)
    payload = {
        "ok": True,
        "status": "ok",
        "mode": "execute" if args.execute else "dry-run",
        "dry_run": not args.execute,
        "prompt_source": prompt_source,
        "source_prompt_path": source_prompt_path,
        "repo_expectation": repo,
        "repo_guard": True,
        "prompt_path": str(prompt_path) if prompt_path else None,
        "prompt_sha256": _sha256(prompt_text),
        "prompt_bytes": len(prompt_text.encode("utf-8")),
        "command": cmd,
        "cloud_cost_note": "no cloud session is created unless --execute is passed",
    }
    if args.show_prompt:
        payload["prompt"] = prompt_text
    else:
        payload["prompt_preview"] = prompt_text[:300]

    if not args.execute:
        return payload, 0

    started = time.time()
    result = _run(cmd, args.timeout)
    elapsed = round(time.time() - started, 2)
    export_observed = None
    if args.export_transcript:
        export_observed = Path(args.export_transcript).is_file()
    payload.update({
        "ok": bool(result["ok"]),
        "status": "ok" if result["ok"] else
        "timeout" if result.get("timeout") else "error",
        "returncode": result.get("returncode"),
        "elapsed_s": elapsed,
        "stdout": _redact(_tail(result.get("stdout") or "")),
        "stderr": _redact(_tail(result.get("stderr") or "")),
        "error": _redact(result.get("error") or "") or None,
    })
    if args.export_transcript:
        payload["export_transcript_path"] = args.export_transcript
        payload["export_transcript_observed"] = export_observed
        if result["ok"] and not export_observed:
            payload["ok"] = False
            payload["status"] = "degraded"
            payload["error"] = (
                "cloud run completed but requested transcript export "
                "was not created")
    return payload, 0 if payload["ok"] else 1


def main(argv=None):
    argv = argv if argv is not None else sys.argv
    parser = argparse.ArgumentParser(
        prog="self_improvement_cloud",
        description="Dry-run-first Devin Cloud launcher for the "
                    "continuous-improvement loop.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="render and validate the invocation without cloud cost")
    mode.add_argument("--execute", action="store_true",
                      help="create a real Devin Cloud session")
    parser.add_argument("--probe", action="store_true",
                        help="report CLI and DRS capability without a session")
    parser.add_argument("--prompt-file",
                        help="use an existing UTF-8 prompt file")
    parser.add_argument("--objective",
                        default="Run the continuous-improvement loop for this repository.",
                        help="objective used when generating a prompt")
    parser.add_argument("--date", default=time.strftime("%Y-%m-%d"),
                        help="date embedded in a generated prompt")
    parser.add_argument("--ledger",
                        help="ledger path embedded in a generated prompt")
    parser.add_argument("--repo", default="auto",
                        help="owner/repo embedded in a generated prompt, or auto")
    parser.add_argument("--max-minutes", type=int, default=45,
                        help="time budget embedded in a generated prompt")
    parser.add_argument("--model",
                        help="optional Devin model passed to the CLI")
    parser.add_argument("--export-transcript",
                        help="write the Devin CLI transcript export to this new path")
    parser.add_argument("--scratch-dir",
                        default=os.path.join(".devin", "scratch",
                                             "self-improvement-cloud"),
                        help="directory for effective prompt artifacts")
    parser.add_argument("--out",
                        help="write the result envelope to this new path")
    parser.add_argument("--show-prompt", action="store_true",
                        help="include the full prompt in dry-run output")
    parser.add_argument("--timeout", type=int, default=900,
                        help="subprocess timeout in seconds")
    args = parser.parse_args(argv[1:])

    out_path_error = _output_path_error(args.out)
    if args.timeout <= 0:
        payload = {"ok": False, "status": "rejected",
                   "error": "--timeout must be positive"}
        rc = 2
    elif out_path_error:
        payload = {"ok": False, "status": "rejected",
                   "error": out_path_error}
        rc = 2
    elif args.probe:
        payload, rc = probe(args)
    else:
        payload, rc = run_improvement(args)
    text = _dumps(payload, ensure_ascii=False)
    try:
        if args.out and not Path(args.out).exists():
            _write_json_out(args.out, text)
    except OSError as exc:
        print(_dumps({"ok": False, "status": "error",
                      "error": "could not write --out: %s" % exc},
                     ensure_ascii=False))
        return 1
    print(text)
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
