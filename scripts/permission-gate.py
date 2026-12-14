#!/usr/bin/env python3
"""permission-gate — PermissionRequest hook: auto-approve provably read-only
commands, stay silent on everything else.

Design: approve-only, never deny; deny-by-default shapes. A command is
approved only when its full argument list matches an explicit safe shape —
unknown verbs, write-capable flags, positional args outside the verb's
read-only grammar, and any shell composition all fall through to silence so
the human prompt proceeds. `block` is never emitted: an unexpected payload
is a bug in the gate, not a reason to hide a decision from the user.
"""
import json
import os
import posixpath
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookrun

# Shell composition: an approved command is ONE invocation.
UNSAFE_CHARS = re.compile(r"[;&|`$<>\\\r\n{}]|\(|\)")

# Binaries that can only read/print — every arg form is safe.
# `printenv` is deliberately absent: a bare `printenv`/`env` dumps EVERY
# env var (API keys, tokens) into the transcript with no prompt - the
# auto-approve path must not bypass the human check on whole-env reads.
SAFE_BINARIES = {
    "ls", "dir", "pwd", "cat", "head", "tail", "wc", "file", "which",
    "whereis", "uname", "whoami", "echo",
}

# Read tools approved above still must not auto-run on credential-shaped
# paths: `cat ~/.ssh/id_rsa` is read-only but exfiltrates a secret into the
# transcript. These names fall through to the human prompt instead.
SECRET_PATH = re.compile(
    r"(?:^|[\\/]|\s)(?:\.env(?:rc)?\b|\.netrc\b|\.npmrc\b|\.pypirc\b|"
    r"\.git-credentials\b|"
    r"\.(?:ssh|aws|gnupg|kube|docker)(?:[\\/]|$)|"
    r"etc[\\/]shadow\b|id_rsa|id_dsa|id_ecdsa|id_ed25519|"
    r"credentials(?:\.|_|$)|[^\\/]*secrets?(?:\.|_|$)|"
    r"[^\\/]*token\.json\b|"
    r"[^\\/]*\.(?:pem|key|pfx|p12|kdbx|keystore|jks|credentials)|"
    r"\.config[\\/]gcloud(?:[\\/]|$))",
    re.IGNORECASE,
)

# Whole-environment reads through the proc filesystem are the same leak the
# printenv/env exclusion documents: every env var (API keys, tokens) reaches
# the transcript with no human check. `/proc/<pid>/environ`,
# `/proc/self/environ` and `/proc/thread-self/environ` were measured
# auto-approved on 2026-12-14 (issue #747). The regex is applied to the
# posixpath-normalized token, so `//`, `/./` and `<x>/../` noise cannot
# launder the same target. Anchored at token start after normalization:
# a path like `tests/proc/self/environ` is not procfs and is not matched.
PROC_ENVIRON = re.compile(
    r"^/?proc/(?:\d+|self|thread-self)(?:/task/\d+)?/environ$"
)


def _norm_posix(arg):
    """Collapse POSIX path noise (`//`, `/./`, `<x>/../`) for matching only.

    posixpath.normpath mirrors kernel resolution order, so the normalized
    form is the path the read would actually hit. Windows drive paths and
    relative non-proc paths pass through unchanged in practice; the check
    only consumes the result for secret-shape matching, never for exec.
    """
    if "/" not in arg:
        return arg
    return posixpath.normpath(arg)


# git verbs that cannot mutate (given the arg rules below). Positionals are
# allowed unless flagged as creating refs.
GIT_READONLY = {
    "status", "diff", "log", "show", "blame", "grep", "shortlog",
    "whatchanged", "describe", "rev-parse", "rev-list", "check-ignore",
    "cat-file", "count-objects", "for-each-ref", "ls-files", "verify-commit",
    "verify-tag", "name-rev", "ls-remote",
}
# git verbs that mutate when given a positional ref name — list forms only.
GIT_LIST_ONLY = {
    # short opts as anchored bundles (no -u/-d/-m/-c: those mutate refs)
    "branch": re.compile(r"^-[avlrqf]+$|^--(list|all|show-current|remotes|"
                         r"contains|merged|no-merged|sort=|points-at|format=|"
                         r"column|no-column|omit-empty|ignore-case)"),
    "tag": re.compile(r"^-[lvn]+\d*$|^--(list|sort=|points-at|contains|"
                      r"merged|no-merged|format=|ignore-case|column|"
                      r"no-column)"),
}
# git verbs with mixed read/write subcommands.
GIT_SUBVERBS = {
    "remote": {"show", "get-url"},
    "stash": {"list", "show"},
    "reflog": {"show"},
}
# git arg shapes that turn a read verb into a side effect.
GIT_DANGEROUS_ARG = re.compile(
    r"^ext::|"                       # ext:: transport executes the payload
    r"^--output(=|$)|"               # arbitrary file write
    r"^(--exec(ute)?|--receive-pack|--upload-pack)(=|$)|"  # protocol exec
    r"^(--open-files-in-pager|--ext-diff|--textconv|--filters)(=|$)",  # exec helpers
    re.I)
# git grep -O<pager> executes the pager; case-sensitive (-o is --others).
GIT_GREP_PAGER = re.compile(r"^-O")
# -p/--prune only mutates under `git remote`; -u is --upload-pack on ls-remote.
GIT_REMOTE_DANGEROUS = re.compile(r"^(-p|--prune)$", re.I)
GIT_LSREMOTE_DANGEROUS = re.compile(r"^-u")  # -u<cmd> = --upload-pack exec
GIT_LSFILES_DANGEROUS = re.compile(r"^--resolve-undo$")  # clears index state

# gh: commands are `gh <noun> <verb>`.
GH_NOUN_READS = {
    "pr": {"view", "list", "diff", "checks", "status"},
    "issue": {"view", "list", "status"},
    "repo": {"view", "list"},
    "run": {"view", "list"},
    "workflow": {"view", "list"},
    "release": {"view", "list"},
    "gist": {"view", "list"},
    "search": {"prs", "issues", "repos", "commits", "code"},
    "auth": {"status"},
    "label": {"list"},
}
# gh api is read-only only without a body/method/header-override.
GH_API_SAFE_FLAG = re.compile(
    r"^(-q|--jq|--paginate|--slurp|--template=|--cache|--include$|-i$|"
    r"--verbose$)")
GH_API_WRITE = re.compile(
    r"^(-X|--method|-f|--field|-F|--raw-field|--input|-H|--header)=?|"
    r"method-override", re.I)

FD_DANGEROUS = re.compile(r"^(-x|--exec|--exec-batch)", re.I)
# --pre/--hostname-bin exec helpers; -z/--search-zip execs PATH decompressors
RG_DANGEROUS = re.compile(r"^--pre(=|$)|^--hostname-bin|^(-z|--search-zip)",
                          re.I)
DATE_DANGEROUS = re.compile(r"^(-s|--set)")


def _git_ok(parts):
    if len(parts) < 2:
        return True  # bare `git` prints help
    verb = parts[1].lower()
    args = parts[2:]
    if verb in GIT_LIST_ONLY:
        pat = GIT_LIST_ONLY[verb]
        return all(pat.match(a) for a in args)
    if verb == "remote":
        if not args or args[0] in ("-v", "--verbose"):
            return len(args) <= 1  # `git remote` / `remote -v` list only
        return args[0].lower() in GIT_SUBVERBS["remote"] and \
            all(not GIT_REMOTE_DANGEROUS.match(a)
                and not GIT_DANGEROUS_ARG.match(a) for a in args[1:])
    if verb in GIT_SUBVERBS:
        subs = GIT_SUBVERBS[verb]
        # `git reflog` bare defaults to `show`; `git stash` bare mutates.
        if verb == "reflog" and not args:
            return True
        return bool(args) and args[0].lower() in subs and \
            all(not GIT_DANGEROUS_ARG.match(a) for a in args[1:])
    if verb not in GIT_READONLY:
        return False
    extra = {"ls-remote": GIT_LSREMOTE_DANGEROUS,
             "ls-files": GIT_LSFILES_DANGEROUS}.get(verb)
    return all(not GIT_DANGEROUS_ARG.match(a)
               and not GIT_GREP_PAGER.match(a)
               and not (extra and extra.match(a)) for a in args)


def _gh_ok(parts):
    if len(parts) < 2:
        return True  # bare `gh` prints help
    noun = parts[1].lower()
    args = parts[2:]
    if noun == "api":
        return bool(args) and all(
            (not a.startswith("-")) or GH_API_SAFE_FLAG.match(a)
            for a in args
        ) and not any(GH_API_WRITE.match(a) for a in args)
    verbs = GH_NOUN_READS.get(noun)
    if verbs is None:
        return False
    if not (args and args[0].lower() in verbs):
        return False
    if noun == "auth":  # `auth status -t/--show-token` prints the credential
        return all(a not in ("-t", "--show-token") for a in args)
    return all(not a.startswith("-X")
               and not re.match(r"^(-w|--web)", a) for a in args)


def _exec_verdict(command):
    cmd = command.strip()
    if not cmd or UNSAFE_CHARS.search(cmd):
        return False
    # Quote removal: the shell strips ALL quotes after tokenization, so
    # `--out""put` runs as `--output`. Normalize the same way per token.
    parts = [p.replace("'", "").replace('"', "") for p in cmd.split()]
    # Auto-approve only bare PATH-resolved names. A pathed executable
    # (./cat, bin\cat, D:\ws\cat.exe) may be a workspace-local fake whose
    # basename matches a SAFE_BINARIES entry - it must face the human
    # prompt instead of the read-only fast path.
    if "/" in parts[0] or "\\" in parts[0]:
        return False
    exe = parts[0].lower()
    exe = re.sub(r"\.exe$", "", exe)
    if exe in SAFE_BINARIES:
        # Credential-shaped paths and env-var expansion still need the
        # human prompt (secret -> transcript leak).
        if any(SECRET_PATH.search(a) or re.search(r"%\w+%", a)
               or PROC_ENVIRON.match(_norm_posix(a))
               for a in parts[1:]):
            return False
        return True
    if exe == "git":
        return _git_ok(parts)
    if exe == "gh":
        return _gh_ok(parts)
    if exe == "fd":
        return not any(FD_DANGEROUS.match(a) for a in parts[1:])
    if exe == "rg":
        return not any(RG_DANGEROUS.match(a) for a in parts[1:])
    if exe == "date":
        # args must be flags or +format; a bare MMDDhhmm positional sets time.
        return all(a.startswith("-") or a.startswith("+") for a in parts[1:]) \
            and not any(DATE_DANGEROUS.match(a) for a in parts[1:])
    if exe == "hostname":
        # positional or -F/--file (any attached form) sets the name.
        return all(a.startswith("-")
                   and not re.match(r"^(-F|--file)", a) for a in parts[1:])
    return False


def main():
    _hookrun.pin_stdio_utf8(sys.stdin)
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):
        return  # fail-open: no opinion
    if not isinstance(data, dict):
        return
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}
    if tool == "exec":
        cmd = inp.get("command", "") if isinstance(inp, dict) else ""
        if cmd and _exec_verdict(cmd):
            print(json.dumps({"decision": "approve",
                              "reason": "permission-gate: read-only command"}))
    # every other tool: no opinion -> user prompt proceeds


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass  # fail-open always
    sys.exit(0)
