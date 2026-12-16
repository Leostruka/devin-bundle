#!/usr/bin/env python3
"""PreToolUse guard against accidentally committing large generated artifacts.

The guard activates only for git commit commands. It inspects the index,
never the post-stage working tree, and blocks staged blobs that cross a hard
size ceiling or a lower generated-media ceiling. For write_to_process it
uses normalized submitted text plus conservative per-shell cwd tracking for
bare `cd` submissions. Fail-open outside git repos, when git cannot answer,
or when shell state is uncertain; this is an agent-error guard, not a
security boundary.
"""
import json
import os
import re
import sys

HARD_LIMIT_BYTES = 1024 * 1024
GENERATED_LIMIT_BYTES = 256 * 1024
GIT_TIMEOUT_SECONDS = 2
MAX_ALLOWANCES = 128
MAX_ALLOWANCE_CHARS = 4096
GENERATED_EXTENSIONS = {
    ".mp4", ".mov", ".mkv", ".webm", ".avi", ".wav", ".mp3", ".flac",
    ".zip", ".whl", ".dll", ".so", ".pyd", ".exe", ".onnx",
    ".safetensors", ".pt", ".pth", ".ckpt",
}

def block(reason):
    import _hookrun

    _hookrun.write_json_line(
        {"decision": "block", "reason": reason}, ensure_ascii=False)
    sys.exit(2)

_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_MSYS_DRIVE_RE = re.compile(r"^/([a-zA-Z])[/\\](.*)")
_WRAPPERS = {"command", "builtin", "exec", "noglob"}
_ENV_FLAG_OPTIONS = {"-i", "--ignore-environment", "-0", "--null"}
_ENV_VALUE_OPTIONS = {"-u", "--unset"}
_SHELL_PREFIXES = {"if", "then", "do", "else", "elif", "while", "until", "!"}
_SEPARATORS = {"&&", "||", ";", "|", "&", "(", ")"}
_VALUE_OPTIONS = {
    "--git-dir", "--work-tree", "--namespace", "--exec-path",
    "--config-env", "-c",
}


def _is_quoted_or_escaped(text, position):
    quote = ""
    escaped = False
    for ch in text[:position]:
        if escaped:
            escaped = False
            continue
        if ch == "\\" and quote != "'":
            escaped = True
            continue
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in ("'", '"'):
            quote = ch
    return bool(quote or escaped)


def _mask_heredocs(command):
    """Blank heredoc bodies while preserving shell line structure."""
    if "<<" not in command:
        return command
    lines = command.splitlines(keepends=True)
    out = []
    pending = []
    op_re = re.compile(
        r"<<(-?)\s*(['\"]?)([A-Za-z0-9_./-]+)\2")
    for line in lines:
        if pending:
            delim, dash = pending[0]
            end = line.rstrip("\r\n")
            if end == delim or (dash and end.lstrip("\t") == delim):
                pending.pop(0)
                out.append(line)
            else:
                out.append("\n" if line.endswith("\n") else "")
            continue
        out.append(line)
        for match in op_re.finditer(line):
            if not _is_quoted_or_escaped(line, match.start()):
                pending.append((match.group(3), bool(match.group(1))))
    return "".join(out)

def _mask_comments(command):
    """Blank shell comments while preserving newlines and quoted hash text."""
    if "#" not in command:
        return command
    out = []
    quote = ""
    escaped = False
    word_start = True
    i = 0
    while i < len(command):
        ch = command[i]
        if escaped:
            out.append(ch)
            escaped = False
            word_start = False
            i += 1
            continue
        if ch == "\\" and quote != "'":
            out.append(ch)
            escaped = True
            word_start = False
            i += 1
            continue
        if quote:
            out.append(ch)
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            word_start = False
            i += 1
            continue
        if ch == "#" and word_start:
            while i < len(command) and command[i] not in "\r\n":
                out.append(" ")
                i += 1
            word_start = True
            continue
        out.append(ch)
        if ch in " \t\r\n;&|()<>":
            word_start = True
        else:
            word_start = False
        i += 1
    return "".join(out)


def _newlines_as_separators(command):
    if "\n" not in command:
        return command
    out = []
    quote = ""
    escaped = False
    for ch in command:
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\" and quote != "'":
            out.append(ch)
            escaped = True
            continue
        if quote:
            out.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
        elif ch == "\n":
            out.append(" ; ")
        else:
            out.append(ch)
    return "".join(out)

def _shell_tokens(command):
    import shlex

    command = _newlines_as_separators(_mask_comments(_mask_heredocs(command)))
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        return list(lexer)
    except ValueError:
        return None


def _segments(tokens):
    current = []
    for token in tokens:
        if token in _SEPARATORS:
            if current:
                yield current
            current = []
        else:
            current.append(token)
    if current:
        yield current


def _skip_env_options(segment, i):
    while i < len(segment):
        token = segment[i]
        if token == "--":
            return i + 1
        if token in _ENV_FLAG_OPTIONS:
            i += 1
            continue
        if token in _ENV_VALUE_OPTIONS:
            if i + 1 >= len(segment):
                return len(segment)
            i += 2
            continue
        if token.startswith("--unset="):
            i += 1
            continue
        break
    return i


def _command_start(segment):
    i = 0
    while i < len(segment):
        token = segment[i]
        if token == "env":
            i = _skip_env_options(segment, i + 1)
            continue
        if token == "time":
            i += 1
            while i < len(segment) and segment[i] == "-p":
                i += 1
            continue
        if (_ENV_ASSIGN_RE.match(token) or token in _WRAPPERS
                or token in _SHELL_PREFIXES):
            i += 1
            continue
        break
    return i


def _is_git_token(token):
    base = token.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return base in {"git", "git.exe", "git.cmd", "git.bat"}


def _resolve_cd(base, value):
    if not value:
        return base
    if os.name == "nt":
        msys = _MSYS_DRIVE_RE.match(value)
        if msys:
            return os.path.normpath(
                msys.group(1).upper() + ":\\" + msys.group(2))
    if os.path.isabs(value):
        return os.path.normpath(value)
    return os.path.normpath(os.path.join(base, value))


def _parse_git_segment(segment, start, cwd):
    if start >= len(segment) or not _is_git_token(segment[start]):
        return None
    cdirs = []
    git_dir = None
    work_tree = None
    for prefix in segment[:start]:
        if prefix.startswith("GIT_DIR="):
            git_dir = prefix.split("=", 1)[1]
        elif prefix.startswith("GIT_WORK_TREE="):
            work_tree = prefix.split("=", 1)[1]
    j = start + 1
    while j < len(segment):
        token = segment[j]
        if token == "commit":
            base = cwd
            for cdir in cdirs:
                base = _resolve_cd(base, cdir)
            resolved_git_dir = (_resolve_cd(base, git_dir)
                                if git_dir else None)
            resolved_work_tree = (_resolve_cd(base, work_tree)
                                  if work_tree else None)
            repo = resolved_work_tree or base
            return {
                "repo": repo,
                "args": segment[j + 1:],
                "git_dir": resolved_git_dir,
                "work_tree": resolved_work_tree,
            }
        if token == "-C":
            if j + 1 >= len(segment):
                return None
            cdirs.append(segment[j + 1])
            j += 2
            continue
        if token.startswith("-C") and len(token) > 2:
            cdirs.append(token[2:])
            j += 1
            continue
        if token in _VALUE_OPTIONS:
            if j + 1 >= len(segment):
                return None
            value = segment[j + 1]
            if token == "--git-dir":
                git_dir = value
            elif token == "--work-tree":
                work_tree = value
            j += 2
            continue
        if token.startswith("--git-dir="):
            git_dir = token.split("=", 1)[1]
            j += 1
            continue
        if token.startswith("--work-tree="):
            work_tree = token.split("=", 1)[1]
            j += 1
            continue
        if token.startswith("-c") and len(token) > 2:
            j += 1
            continue
        if token.startswith("--"):
            j += 1
            continue
        return None
    return None

def _assignment_pair(token):
    if not _ENV_ASSIGN_RE.match(token) or "=" not in token:
        return None
    return token.split("=", 1)


def _segment_prefix_assignments(segment, start):
    out = {}
    for token in segment[:start]:
        pair = _assignment_pair(token)
        if pair:
            out[pair[0]] = pair[1]
    return out


def _scanworthy_commit(args):
    skipped = {"--dry-run", "--help", "-h"}
    value_options = {
        "-m", "--message", "-F", "--file", "-t", "--template",
        "-C", "--reuse-message", "-c", "--reedit-message", "--fixup",
        "--squash", "--author", "--date",
    }
    assigned_prefixes = (
        "--message=", "--file=", "--template=", "--reuse-message=",
        "--reedit-message=", "--fixup=", "--squash=", "--author=",
        "--date=",
    )
    skip_value = False
    end_options = False
    for arg in args:
        if arg == "--" and not end_options:
            end_options = True
            continue
        if end_options:
            continue
        if skip_value:
            skip_value = False
            continue
        if arg in value_options:
            skip_value = True
            continue
        if arg.startswith(assigned_prefixes):
            continue
        if (arg.startswith("-") and not arg.startswith("--")
                and "m" in arg[1:]):
            skip_value = True
            continue
        if arg in skipped:
            return False
    return True


def find_commit_invocations(command, workdir):
    """Return scan-worthy git commit invocations with effective repo cwd."""
    if "git" not in command.lower():
        return []
    tokens = _shell_tokens(command)
    if not tokens:
        return []
    cwd = os.path.abspath(workdir or os.getcwd())
    found = []
    shell_assignments = {}
    for segment in _segments(tokens):
        if segment and segment[0] == "export":
            exported = {}
            for token in segment[1:]:
                pair = _assignment_pair(token)
                if not pair:
                    break
                exported[pair[0]] = pair[1]
            shell_assignments.update(exported)
            continue
        start = _command_start(segment)
        if start >= len(segment):
            if segment and all(_assignment_pair(token) for token in segment):
                shell_assignments.update(
                    dict(_assignment_pair(token) for token in segment))
            continue
        if segment[start] == "cd":
            if len(segment) > start + 1:
                cwd = _resolve_cd(cwd, segment[start + 1])
            continue
        hit = _parse_git_segment(segment, start, cwd)
        if hit and _scanworthy_commit(hit["args"]):
            assignments = dict(shell_assignments)
            assignments.update(_segment_prefix_assignments(segment, start))
            hit["allowance"] = assignments.get(
                "BUNDLE_STAGED_ARTIFACT_ALLOW", "")
            found.append(hit)
    return found


def _payload_command(payload):
    if payload.get("tool_name") not in ("exec", "write_to_process"):
        return "", ""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return "", ""
    command = tool_input.get("command")
    if not isinstance(command, str):
        command = ""
    workdir = tool_input.get("workdir")
    if not isinstance(workdir, str) or not workdir:
        workdir = os.getcwd()
    return command, workdir


def _state_home():
    explicit = os.environ.get("DEVIN_STATE_DIR")
    if explicit:
        return explicit
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        return os.path.join(appdata, "devin", "state")
    return os.path.join(os.path.expanduser("~"), ".config", "devin", "state")


def _wtp_state_path(payload, tool_input):
    shell_id = tool_input.get("shell_id")
    if not isinstance(shell_id, str) or not shell_id:
        return None
    import hashlib

    key = "|".join((str(payload.get("session_id", "")), shell_id))
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return os.path.join(_state_home(), "sag-wtp-cwd-" + digest + ".json")


def _read_wtp_cwd(path):
    try:
        if os.path.getsize(path) > 4096:
            return None
        with open(path, encoding="utf-8", errors="replace") as fh:
            obj = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(obj, dict):
        return None
    cwd = obj.get("cwd")
    if not isinstance(cwd, str) or not cwd or len(cwd) > 4096:
        return None
    if not os.path.isabs(cwd):
        return None
    return os.path.normpath(cwd)


def _write_wtp_cwd(path, cwd):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"cwd": cwd}, fh)
    except OSError:
        pass


def _leading_cd_target(line, cwd):
    tokens = _shell_tokens(line)
    if not tokens or tokens[0] != "cd":
        return None
    rest = tokens[1:]
    if any(token in _SEPARATORS and token != ";" for token in rest):
        return None
    if ";" in rest:
        first_separator = rest.index(";")
        if any(token != ";" for token in rest[first_separator + 1:]):
            return None
    values = []
    for token in rest:
        if token in _SEPARATORS:
            break
        values.append(token)
    if len(values) > 1:
        return None
    value = os.path.expanduser(values[0]) if values else os.path.expanduser("~")
    if value == "-" or "$" in value or "`" in value or len(value) > 4096:
        return None
    target = _resolve_cd(cwd, value)
    return target if os.path.isdir(target) else None


def _track_wtp_cwd(payload, command, default_cwd):
    if payload.get("tool_name") != "write_to_process":
        return default_cwd
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return default_cwd
    path = _wtp_state_path(payload, tool_input)
    if path is None:
        return default_cwd
    base = _read_wtp_cwd(path) or os.path.abspath(default_cwd)
    cwd = base
    for line in command.splitlines():
        target = _leading_cd_target(line, cwd)
        if target is not None:
            cwd = target
    if cwd != base:
        _write_wtp_cwd(path, cwd)
    return cwd


def _run_git(repo, args, input_bytes=None, git_dir=None, work_tree=None):
    import subprocess

    env = os.environ.copy()
    env.pop("GIT_DIR", None)
    env.pop("GIT_WORK_TREE", None)
    if git_dir:
        env["GIT_DIR"] = git_dir
    if work_tree:
        env["GIT_WORK_TREE"] = work_tree
    return subprocess.run(
        ["git", "-C", repo, *args], input=input_bytes, env=env,
        capture_output=True, timeout=GIT_TIMEOUT_SECONDS, check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _surrogate_byte(ch):
    code = ord(ch)
    if 0xDC80 <= code <= 0xDCFF:
        return code - 0xDC00
    return None


def _has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127
               or _surrogate_byte(ch) is not None for ch in text)


def _display_path(path):
    out = []
    for ch in path:
        code = ord(ch)
        surrogate = _surrogate_byte(ch)
        if ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif surrogate is not None:
            out.append(f"\\x{surrogate:02x}")
        elif code < 32 or code == 127:
            out.append(f"\\x{code:02x}")
        else:
            out.append(ch)
    return "".join(out)


def _quote_path(path):
    if not _has_control_chars(path):
        import shlex

        return shlex.quote(path)
    out = []
    for ch in path:
        code = ord(ch)
        surrogate = _surrogate_byte(ch)
        if ch == "'":
            out.append("\\'")
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif surrogate is not None:
            out.append(f"\\x{surrogate:02x}")
        elif code < 32 or code == 127:
            out.append(f"\\x{code:02x}")
        else:
            out.append(ch)
    return "$'" + "".join(out) + "'"


def parse_raw_diff_z(raw):
    """Parse `git diff --raw -z --no-renames` bytes into staged entries."""
    parts = raw.split(b"\0")
    if parts and parts[-1] == b"":
        parts.pop()
    entries = []
    for i in range(0, len(parts) - 1, 2):
        try:
            meta = parts[i].decode("ascii", errors="strict").split()
            path = parts[i + 1].decode("utf-8", errors="surrogateescape")
        except (IndexError, UnicodeError):
            continue
        if len(meta) < 5:
            continue
        status = meta[4]
        new_sha = meta[3]
        if status.startswith("D") or not new_sha.strip("0"):
            continue
        entries.append({"path": path, "sha": new_sha, "status": status})
    return entries

def _staged_entries(repo, invocation):
    proc = _run_git(repo, [
        "diff", "--cached", "--raw", "-z", "--no-renames", "--abbrev=40"],
        git_dir=invocation.get("git_dir"),
        work_tree=invocation.get("work_tree"))
    if proc.returncode != 0:
        return None
    return parse_raw_diff_z(proc.stdout)


def _sizes(repo, entries, invocation):
    if not entries:
        return {}
    unique_shas = list(dict.fromkeys(e["sha"] for e in entries))
    stdin = ("\n".join(unique_shas) + "\n").encode("ascii")
    proc = _run_git(repo, [
        "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
        input_bytes=stdin, git_dir=invocation.get("git_dir"),
        work_tree=invocation.get("work_tree"))
    if proc.returncode != 0:
        return None
    sizes = {}
    lines = proc.stdout.decode("utf-8", errors="replace").splitlines()
    by_sha = {}
    for entry in entries:
        by_sha.setdefault(entry["sha"], []).append(entry)
    for line in lines:
        fields = line.rsplit(" ", 2)
        if len(fields) != 3:
            continue
        sha, objtype, size_text = fields
        if objtype != "blob":
            continue
        try:
            size = int(size_text)
        except ValueError:
            continue
        for entry in by_sha.get(sha, []):
            sizes[entry["path"]] = size
    return sizes


def _absolute_allowance(repo, item):
    try:
        repo_abs = os.path.abspath(repo)
        item_abs = os.path.abspath(item)
        rel = os.path.relpath(item_abs, repo_abs)
    except (OSError, ValueError):
        return None
    if rel == ".." or rel.startswith(".." + os.sep) or os.path.isabs(rel):
        return None
    return rel.replace(os.sep, "/")


def _normalize_allowance_path(path, windows=None):
    if windows is None:
        windows = os.sep == "\\"
    return path.replace("\\", "/") if windows else path


def _allowance_forms(path):
    """Exact host form plus the foreign-separator spelling users often paste."""
    return {_normalize_allowance_path(path), path.replace("\\", "/")}


def _allowances(repo, raw=None):
    if raw is None:
        raw = os.environ.get("BUNDLE_STAGED_ARTIFACT_ALLOW", "")
    out = set()
    for item in raw.split(",")[:MAX_ALLOWANCES]:
        item = item.strip()
        if not item or len(item) > MAX_ALLOWANCE_CHARS:
            continue
        if os.path.isabs(item):
            rel = _absolute_allowance(repo, item)
            if rel is not None:
                out.update(_allowance_forms(rel))
        else:
            out.update(_allowance_forms(item))
    return out


def _violations(sizes, repo, command_allowance=""):
    out = []
    raw = os.environ.get("BUNDLE_STAGED_ARTIFACT_ALLOW", "")
    if command_allowance:
        raw = raw + "," + command_allowance if raw else command_allowance
    allowed = _allowances(repo, raw)
    for path, size in sorted(sizes.items()):
        norm = path
        if norm in allowed:
            continue
        ext = os.path.splitext(norm)[1].lower()
        if size > HARD_LIMIT_BYTES:
            out.append((path, size, HARD_LIMIT_BYTES, "large artifact"))
        elif ext in GENERATED_EXTENSIONS and size > GENERATED_LIMIT_BYTES:
            out.append((path, size, GENERATED_LIMIT_BYTES,
                        "generated media/runtime artifact"))
    return out


def main():
    try:
        for stream in (sys.stdin, sys.stdout):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError, OSError):
        return
    if not isinstance(payload, dict):
        return
    command, workdir = _payload_command(payload)
    if command:
        workdir = _track_wtp_cwd(payload, command, workdir)
    invocations = find_commit_invocations(command, workdir)
    if not invocations:
        return
    hits = []
    try:
        import subprocess

        scanned_repos = set()
        for invocation in invocations:
            repo = invocation["repo"]
            git_dir = invocation.get("git_dir") or ""
            git_dir_key = (os.path.normcase(os.path.abspath(git_dir))
                           if git_dir else "")
            repo_key = (os.path.normcase(os.path.abspath(repo)), git_dir_key)
            if repo_key in scanned_repos:
                continue
            scanned_repos.add(repo_key)
            entries = _staged_entries(repo, invocation)
            if entries is None:
                continue
            sizes = _sizes(repo, entries, invocation)
            if sizes is None:
                continue
            for path, size, limit, kind in _violations(
                    sizes, repo, invocation.get("allowance", "")):
                hits.append((repo, path, size, limit, kind))
    except (OSError, subprocess.SubprocessError, ValueError):
        return
    if not hits:
        return
    lines = [
        "staged-artifact-guard: commit blocked because the index contains "
        "artifact(s) that look generated or oversized:",
    ]
    for repo, path, size, limit, kind in hits[:10]:
        lines.append(
            f"- {_display_path(path)}: {size} bytes, {kind}, limit {limit} bytes, repo {repo}")
        lines.append(
            "  corrective: git restore --staged -- " + _quote_path(path))
    if len(hits) > 10:
        lines.append(f"- ... {len(hits) - 10} more")
    lines.append(
        "Fix with `git restore --staged <path>` and move generated output "
        "outside the repo. For a deliberate exception, put "
        "BUNDLE_STAGED_ARTIFACT_ALLOW=<exact comma-separated repo path> "
        "before git commit, or export it in the same command."
    )
    block("\n".join(lines))


if __name__ == "__main__":
    main()
