#!/usr/bin/env python3
"""cli-release-probe - capture bounded Devin CLI release-surface evidence.

Runs the fixed read-only/compatibility-edge probe set required by
cli-compatibility-alignment and writes raw stdout, stderr, return code,
hashes, byte counts, and timeout status under an explicit artifact
directory. Stdout stays small: it is an Envelope v2 summary pointing at
the artifact files, never the probed output itself.

The hook-session/model probes remain a separate explicit step. This
runner automates the mechanical surface capture only. --out artifact
files refuse to overwrite unless --overwrite is passed.
"""
import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("cli-release-probe")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

LABEL_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")

PROBES = [
    ("version", ["version"]),
    ("doctor", ["doctor"]),
    ("models-list", ["models", "list"]),
    ("ls-json", ["ls", "--format", "json"]),
    ("skills-list", ["skills", "list"]),
    ("rules-list", ["rules", "list"]),
    ("mcp-list-json", ["mcp", "list", "--json"]),
    ("completion-help", ["completion", "--help"]),
    ("help", ["--help"]),
    ("auto-version", ["--permission-mode", "auto", "version"]),
    ("autonomous-no-sandbox", [
        "--permission-mode", "autonomous", "-p", "Reply exactly: OK"]),
    ("sandbox-setup", ["sandbox", "setup"]),
]


class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        print(_dumps({"ok": False, "status": "error",
                      "result": {"error": message}}, ensure_ascii=False))
        raise SystemExit(2)


def emit(payload, **kw):
    print(_dumps(payload, ensure_ascii=False, **kw))


def fail(message):
    emit({"ok": False, "status": "error", "result": {"error": message}})
    return 2


def split_command(raw):
    """Split a command string without eating Windows path backslashes."""
    lex = shlex.shlex(raw, posix=False)
    lex.whitespace_split = True
    lex.commenters = ""
    parts = []
    for token in lex:
        if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'":
            token = token[1:-1]
        if token:
            parts.append(token)
    return parts


def valid_label(label):
    return bool(label) and all(c in LABEL_CHARS for c in label)


def artifact_paths(out, label):
    files = {"summary": out / "surface-probe-summary.json"}
    for name, _argv in PROBES:
        base = "%s-%s" % (label, name)
        files[name] = {
            "stdout": out / (base + ".stdout.txt"),
            "stderr": out / (base + ".stderr.txt"),
            "rc": out / (base + ".rc.txt"),
        }
    return files


def atomic_write(path, data, overwrite=False):
    tmp = path.with_name(path.name + ".tmp-%d" % os.getpid())
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        if not overwrite and path.exists():
            raise FileExistsError("refusing to overwrite existing file: %s" % path)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def resolve_command(raw):
    parts = split_command(raw)
    if not parts:
        return None, "devin command must not be empty"
    exe = parts[0]
    has_sep = os.sep in exe or "/" in exe or "\\" in exe
    if has_sep:
        if not os.path.exists(exe):
            return None, "devin executable not found: %s" % exe
    else:
        resolved = shutil.which(exe)
        if not resolved:
            return None, "devin executable not found: %s" % exe
        parts[0] = resolved
    return parts, ""


def run_one(command, name, argv, timeout, paths, overwrite):
    started = time.monotonic()
    stdout = b""
    stderr = b""
    returncode = None
    timed_out = False
    error = ""
    try:
        proc = subprocess.run(
            [*command, *argv], input=b"", capture_output=True,
            timeout=timeout)
        stdout = proc.stdout or b""
        stderr = proc.stderr or b""
        returncode = proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout or b""
        stderr = exc.stderr or b""
        error = "timeout after %.3fs" % timeout
    except OSError as exc:
        error = str(exc)
    duration_ms = int((time.monotonic() - started) * 1000)

    atomic_write(paths["stdout"], stdout, overwrite=overwrite)
    atomic_write(paths["stderr"], stderr, overwrite=overwrite)
    rc_text = "timeout" if timed_out else (
        "error" if returncode is None else str(returncode))
    atomic_write(paths["rc"], (rc_text + "\n").encode("utf-8"),
                 overwrite=overwrite)
    return {
        "name": name,
        "argv": argv,
        "returncode": returncode,
        "timeout": timed_out,
        "error": error,
        "duration_ms": duration_ms,
        "stdout_bytes": len(stdout),
        "stderr_bytes": len(stderr),
        "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
        "files": {
            "stdout": str(paths["stdout"]),
            "stderr": str(paths["stderr"]),
            "rc": str(paths["rc"]),
        },
    }


def build_parser():
    parser = JsonParser(
        description="capture Devin CLI release-surface probe artifacts")
    parser.add_argument("--out", required=True,
                        help="artifact directory; existing probe files are not overwritten")
    parser.add_argument("--version-label", required=True,
                        help="safe artifact label such as 3000.17.20")
    parser.add_argument("--devin", default="devin",
                        help="devin command string; extra wrapper arguments may be quoted")
    parser.add_argument("--timeout", type=float, default=20.0,
                        help="per-probe timeout in seconds, default 20")
    parser.add_argument("--overwrite", action="store_true",
                        help="explicitly replace existing probe artifacts")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.timeout <= 0:
        return fail("--timeout must be positive")
    if not valid_label(args.version_label):
        return fail("version label must contain only letters, digits, dot, underscore, or dash")
    command, error = resolve_command(args.devin)
    if command is None:
        return fail(error)

    out = Path(args.out)
    paths = artifact_paths(out, args.version_label)
    targets = [paths["summary"]]
    for name, _argv in PROBES:
        targets.extend(paths[name].values())
    if not args.overwrite and (out / "surface-probe-summary.json").exists():
        return fail("refusing to overwrite existing probe artifacts: %s"
                    % str(out / "surface-probe-summary.json"))
    if not args.overwrite:
        existing = [str(p) for p in targets if p.exists()]
        if existing:
            return fail("refusing to overwrite existing probe artifacts: %s"
                        % ", ".join(existing[:4]))
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return fail("cannot create artifact directory: %s" % exc)

    rows = []
    try:
        for name, probe_argv in PROBES:
            rows.append(run_one(command, name, probe_argv, args.timeout,
                                paths[name], args.overwrite))
        summary = {
            "schema_version": 1,
            "kind": "devin-cli-surface-probe",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "version_label": args.version_label,
            "devin_command": command,
            "timeout_seconds": args.timeout,
            "probe_count": len(rows),
            "probes": rows,
        }
        payload = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
        atomic_write(paths["summary"], payload.encode("utf-8"),
                     overwrite=args.overwrite)
    except (OSError, FileExistsError) as exc:
        return fail("cannot write probe artifacts: %s" % exc)

    failed = [r["name"] for r in rows
              if not r["timeout"] and r["returncode"] not in (0, None)]
    timeouts = [r["name"] for r in rows if r["timeout"]]
    errors = [r["name"] for r in rows if r["error"] and not r["timeout"]]
    emit({"ok": True, "status": "ok", "result": {
        "out": str(out),
        "summary": str(paths["summary"]),
        "probe_count": len(rows),
        "failed": failed,
        "timeouts": timeouts,
        "errors": errors,
    }})
    return 0


if __name__ == "__main__":
    sys.exit(main())
