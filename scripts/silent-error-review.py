#!/usr/bin/env python3
"""PostToolUse hook: detects silent semantic errors in tool responses.

Stdin payload (per Devin CLI docs /cli/extensibility/hooks/lifecycle-hooks):
  {"hook_event_name": "PostToolUse", "tool_name": "exec",
   "tool_input": {...},
   "tool_response": {"success": true, "output": "...", "error": null,
                     "overflow_path": "..."},
   "session_id": "...", "prompt_id": "..."}

  `overflow_path` is present only when the runtime truncated the result
  (v3000.12.17+); it points at the complete output file. Verified
  empirically on 3000.12.43.

Never blocks. Emits findings via hookSpecificOutput.additionalContext, which
PostToolUse supports (per /cli/extensibility/hooks/overview#output-format), so
the agent actually sees the warning instead of it being lost on stderr.

Scope (ALTK, arXiv:2603.15473, ACM CAIS 2026):
  The ALTK Silent Error Review component is "best suited for tool responses
  that are verbose and/or based on tabular responses" (ALTK README). The hook
  matcher is therefore restricted to `^(exec|mcp_call_tool)$` — the tools that
  produce verbose/tabular output where silent errors actually hide. Empty
  reads, no-match searches, and short outputs are already visible to the agent
  and are NOT in ALTK's scope; flagging them is noise.

Problem citation (arXiv:2607.07405, KDD 2026 Workshop):
  "78% of observed failures are silent wrong-state failures with no tool
  error." This hook addresses the *detection* side of that finding. The
  paper's working *intervention* is pre-execution deterministic gates
  (implemented separately as `destructive-gate.py`); this hook is a
  complementary post-tool check, not a replication of the paper's mechanism.

Checks (only when success=true and tool is exec or mcp_call_tool):
  - error field is populated (silent failure)
  - output contains high-signal error indicators after noise removal

At most one finding is emitted per call to avoid multi-finding spam.
"""
import sys, json, re, os, bisect, hashlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _hookrun


class _LazyRegex:
    def __init__(self, pattern, flags=0):
        self.pattern = pattern
        self.flags = flags
        self._compiled = None

    def _compile(self):
        if self._compiled is None:
            self._compiled = re.compile(self.pattern, self.flags)
        return self._compiled

    def __getattr__(self, name):
        return getattr(self._compile(), name)


def _lazy_compile(pattern, flags=0):
    return _LazyRegex(pattern, flags)


_ERROR_HINTS = (
    "traceback", "fatal", "unhandled exception", "segmentation fault",
    "core dumped", "panic:", "error", "command not found",
    "no such file or directory", "permission denied", "fail", "exit",
    "errorlevel", "return code", "rc", "eacces", "econnrefused",
    "econnreset", "etimedout", "enoent", "npm err", "cargo",
    "build failed", "not recognized", "access is denied",
    "cannot find the file", "cannot find the path",
    "commandnotfoundexception", "running scripts is disabled",
    "error response from daemon", "authentication failed",
    "403 forbidden", "context deadline exceeded", "signal:",
)


def _possibly_has_error(text):
    lower = text.lower()
    return any(hint in lower for hint in _ERROR_HINTS)


_NON_ERROR_HINTS = tuple(hint for hint in _ERROR_HINTS if hint != "error")
_POWERSHELL_ERROR_HINTS = ("convertfrom-json", "invoke-webrequest", "get-childitem")


def _line_may_contain_error(line):
    """Cheap necessary-condition scan for ERROR_INDICATORS.

    Every indicator except the plain-error family carries a more specific
    literal hint. Plain-error indicators require a colon, a raise/traceback
    context, or a PowerShell cmdlet name, so prose such as "error handling"
    cannot match and need not fan out into dozens of regex searches.
    """
    lower = line.lower()
    has_error = "error" in lower
    has_other = any(hint in lower for hint in _NON_ERROR_HINTS)
    if not has_error and not has_other:
        return False
    if has_other:
        return True
    return (":" in lower or "raise" in lower or "traceback" in lower
            or any(hint in lower for hint in _POWERSHELL_ERROR_HINTS))


def _line_may_contain_noise(line):
    """Cheap necessary-condition scan for NOISE_PATTERNS."""
    lower = line.lower()
    return ("deprecat" in lower or "npm warn" in lower
            or "pip warn" in lower or "warning" in lower
            or "notice" in lower or "hint:" in lower
            or "advice" in lower or ("0" in lower and "fail" in lower))


_SOURCE_STATEMENT_HINTS = ("import", "from", "except", "raise", "elif", "try", "finally", "def")
_SOURCE_CONTEXT_HINTS = _SOURCE_STATEMENT_HINTS + (
    "def", "class", "assert", "re.compile", "#", "@pytest", "if")
_SOURCE_PATH_HINTS = (".py:", ".js:", ".jsx:", ".ts:", ".tsx:", ".java:",
                      ".rs:", ".go:", ".rb:", ".sh:", ".ps1:")


def _line_may_be_source_statement(line):
    lower = line.lower()
    return any(hint in lower for hint in _SOURCE_STATEMENT_HINTS)


def _line_may_be_source_context(line):
    lower = line.lower()
    return any(hint in lower for hint in _SOURCE_CONTEXT_HINTS)


def _line_may_be_meta_finding(line):
    lower = line.lower()
    return ("silent-error review" in lower
            or "exec reported success" in lower)


def _line_may_have_markdown_path(line):
    return ".md:" in line.lower()


def _line_may_have_source_path(line):
    lower = line.lower()
    return any(hint in lower for hint in _SOURCE_PATH_HINTS)


try:
    from _hookrun import emit_metric
except Exception:
    emit_metric = None

# High-signal error indicators. Tightened to reduce false positives:
# - "error" requires a colon (avoids "error handling", "error recovery")
# - test-failure pattern requires a non-zero count (0 failures is noise)
TEST_FAILURE_COUNT_RE = _lazy_compile(
    r"\b[1-9]\d*\s+(?:tests?\s+)?fail(?:ed|ures?)?\b", re.IGNORECASE)
ERROR_INDICATORS = (
    _lazy_compile(r"(?<![\w./-])traceback(?=\s+\(most recent call last\):)(?![\w./-])", re.IGNORECASE),
    _lazy_compile(r"\bfatal(?:\s+error)?\b", re.IGNORECASE),
    _lazy_compile(r"\bunhandled exception\b", re.IGNORECASE),
    _lazy_compile(r"\bsegmentation fault\b", re.IGNORECASE),
    _lazy_compile(r"\bcore dumped\b", re.IGNORECASE),
    _lazy_compile(r"\bpanic:", re.IGNORECASE),
    _lazy_compile(r"^\s*error\s*:", re.IGNORECASE | re.MULTILINE),
    _lazy_compile(r"\b(?:command not found|no such file or directory)\b", re.IGNORECASE),
    _lazy_compile(r"\bpermission denied\b", re.IGNORECASE),
    TEST_FAILURE_COUNT_RE,
    # Non-zero exit codes — all common renderings (exit code 1,
    # exit_code=2, exitcode: 3, rc=4, errorlevel 5, return code 7).
    _lazy_compile(r"\bexit[\s_]?code\s*[:=]?\s*[1-9]\d*\b", re.IGNORECASE),
    _lazy_compile(r"\bexited\s+with\s+(?:code\s+)?[1-9]\d*\b", re.IGNORECASE),
    _lazy_compile(r"\berrorlevel\s*[:=]?\s*[1-9]\d*\b", re.IGNORECASE),
    _lazy_compile(r"\breturn\s+code\s*[:=]?\s*[1-9]\d*\b", re.IGNORECASE),
    _lazy_compile(r"\brc\s*=\s*[1-9]\d*\b", re.IGNORECASE),
    # Common errno names that indicate real failures
    _lazy_compile(r"\bEACCES\b|\bECONNREFUSED\b|\bECONNRESET\b|\bETIMEDOUT\b|\bENOENT\b"),
    # Python exception types — active error context only:
    #   - "ValueError: ..." (exception message with colon) = real error
    #   - "Traceback ... ValueError" / "raise ValueError" = real error
    #   - "fixed TypeError" / "resolved the KeyError issue" = past-tense fix description, NOT an error
    # The bare-name pattern caused false positives on log files and documentation.
    _lazy_compile(r"\b(?:ValueError|TypeError|KeyError|IndexError|AttributeError|RuntimeError|ImportError|ModuleNotFoundError|OSError|IOError|FileNotFoundError|NotImplementedError|ZeroDivisionError)\b\s*:", re.IGNORECASE),
    _lazy_compile(r"(?:Traceback|raise\s+)\b(?:ValueError|TypeError|KeyError|IndexError|AttributeError|RuntimeError|ImportError|ModuleNotFoundError|OSError|IOError|FileNotFoundError|NotImplementedError|ZeroDivisionError)\b", re.IGNORECASE),
    # PowerShell error patterns
    _lazy_compile(r"\b(?:ConvertFrom-Json|Invoke-WebRequest|Get-ChildItem)\b.*\berror\b", re.IGNORECASE),
    _lazy_compile(r"^\s*ConvertFrom-Json\s*:\s*error", re.IGNORECASE | re.MULTILINE),
    # npm/cargo/go specific failure indicators
    _lazy_compile(r"\bnpm\s+ERR!", re.IGNORECASE),
    _lazy_compile(r"\bcargo(?::[a-z]+)*\s+(?:error|FAILED)\b", re.IGNORECASE),
    _lazy_compile(r"\bBUILD\s+FAILED\b", re.IGNORECASE),
    _lazy_compile(r"\bFAIL\s+(?:github\.com|./)", re.IGNORECASE),
    # Windows-first failure strings (cmd.exe / PowerShell / native tools) —
    # the canonical error vocabulary on this bundle's primary platform.
    # Verified-miss list 2026-11-24: cmd "not recognized", "Access is
    # denied", "cannot find the file/path specified", PS "not recognized
    # as the name of a cmdlet", CommandNotFoundException, execution-
    # policy block, docker daemon errors, git auth, HTTP 403, go exec.
    _lazy_compile(r"is not recognized as (?:an internal or external command|"
               r"the name of a cmdlet)", re.IGNORECASE),
    _lazy_compile(r"\baccess is denied\b", re.IGNORECASE),
    _lazy_compile(r"the system cannot find the (?:file|path) specified",
               re.IGNORECASE),
    _lazy_compile(r"\bCommandNotFoundException\b", re.IGNORECASE),
    _lazy_compile(r"cannot be loaded because running scripts is disabled",
               re.IGNORECASE),
    _lazy_compile(r"\berror response from daemon\b", re.IGNORECASE),
    _lazy_compile(r"\bauthentication failed\b", re.IGNORECASE),
    _lazy_compile(r"\b403\s+forbidden\b", re.IGNORECASE),
    _lazy_compile(r"\bcontext deadline exceeded\b", re.IGNORECASE),
    _lazy_compile(r"\bsignal:\s*killed\b", re.IGNORECASE),
)

# Necessary lowercase literals for each indicator, in ERROR_INDICATORS order.
# A regex is scanned only when its required literal exists in the input.
_ERROR_INDICATOR_HINTS = (
    "traceback",
    "fatal",
    "unhandled exception",
    "segmentation fault",
    "core dumped",
    "panic:",
    "error",
    ("command not found", "no such file or directory"),
    "permission denied",
    "fail",
    "exit",
    "exit",
    "errorlevel",
    "return code",
    "rc",
    ("eacces", "econnrefused", "econnreset", "etimedout", "enoent"),
    "error",
    "error",
    "error",
    "error",
    "npm err",
    "cargo",
    "fail",
    "fail",
    "not recognized",
    "access is denied",
    ("cannot find the file", "cannot find the path"),
    "commandnotfoundexception",
    "running scripts is disabled",
    "error response from daemon",
    "authentication failed",
    "403 forbidden",
    "context deadline exceeded",
    "signal:",
)


_ERROR_INDICATOR_PAIRS = tuple(
    (pattern, hints if isinstance(hints, tuple) else (hints,))
    for pattern, hints in zip(ERROR_INDICATORS, _ERROR_INDICATOR_HINTS))


def _error_hint_occurrences(lower):
    """Map each present lowercase hint to all offsets in the output."""
    occurrences = {}
    for hint in frozenset(_ERROR_HINTS):
        positions = []
        pos = lower.find(hint)
        while pos >= 0:
            positions.append(pos)
            pos = lower.find(hint, pos + 1)
        if positions:
            occurrences[hint] = positions
    return occurrences


def _active_error_indicator_pairs(occurrences):
    """Keep only indicator families whose required hints exist in output."""
    return tuple(
        (pattern, hints) for pattern, hints in _ERROR_INDICATOR_PAIRS
        if any(hint in occurrences for hint in hints))


def _matching_error_indicators(text, indicator_pairs=None):
    lower = text.lower()
    pairs = (_ERROR_INDICATOR_PAIRS if indicator_pairs is None
             else indicator_pairs)
    matched = []
    for pattern, hints in pairs:
        if any(hint in lower for hint in hints):
            matched.append(pattern)
    return matched


# Python source-statement lines (from read/grep/sed of .py files) are not
# runtime errors: `import traceback`, `except OSError:`, `raise ValueError`
# all shape-match error indicators when they are just code on screen.
SOURCE_LINE_RE = _lazy_compile(
    r"^\s*(?:\d+[-:]\s*)?[+-]*\s*(?:import\s+\w+|from\s+\w+\s+import|except\b"
    r"|raise\s+\w+|elif\s+.*:|try:|finally:|except\s+.*as\s+\w+"
    r"|(?:async\s+)?def\s+\w+\s*\()",
    re.IGNORECASE)

# Displayed source also carries error vocabulary inside comments, regex
# literals, docstring bullets, and string fixtures. Those lines are data, not
# process failures. Apply this wider filter only when several lines make the
# output look source-shaped or a source-path prefix explicitly marks displayed
# source, so JSON/runtime output keeps full sensitivity.
SOURCE_CONTEXT_RE = _lazy_compile(
    r"^\s*(?:\d+[-:]\s*)?[+-]*\s*(?:import\s+\w+|from\s+\w+\s+import|def\s+\w+"
    r"|class\s+\w+|assert\b|re\.compile\(|#|@pytest\b|if\s+__name__)",
    re.IGNORECASE)
SOURCE_LITERAL_LINE_RE = _lazy_compile(
    r"^\s*(?:\d+[-:]\s*)?[+-]*\s*(?:\w+\s*=\s*)?re\.compile\(.*$"
    r"|^\s*(?:\d+[-:]\s*)?[+-]*\s*#.*$"
    r"|^\s*(?:\d+[-:]\s*)?-\s+.*$"
    r"|^\s*(?:\d+[-:]\s*)?[+-]*\s*[}\]),]{0,2}\s*\w+\s*=\s*\d+\s*[}\]),]{0,2}\s*$"
    r"|^\s*(?:\d+[-:]\s*)?[+-]*\s*\w+(?:\.\w+)*\(.*\)\s*[,)]?\s*$"
    r"|^\s*(?:\d+[-:]\s*)?[+-]*\s*\w+\s*=\s*[^=].*$"
    r"|^\s*(?:\d+[-:]\s*)?[+-]*\s*[\"'].*[\"']\s*[,)]?\s*$",
    re.IGNORECASE)
ANNOTATED_ASSIGNMENT_RE = _lazy_compile(
    r"^\s*(?:\d+[-:]\s*)?[+-]*\s*\w+\s*:\s*[\w.\[\], |]+\s*=\s*.*$",
    re.IGNORECASE)
SOURCE_INSPECTION_COMMAND_RE = _lazy_compile(
    r"^\s*(?:rg|grep|sed|cat|head|tail|type|get-content)\b",
    re.IGNORECASE)

INLINE_CODE_RE = _lazy_compile(r"`[^`\n]*`")
DOUBLE_QUOTED_RE = _lazy_compile(r'"(?:\\.|[^"\\\n])*"')
SINGLE_QUOTED_RE = _lazy_compile(r"'(?:\\.|[^'\\\n])*'")
MARKDOWN_PATH_RE = _lazy_compile(r"(?:^|\s)\S+\.md:\d+:", re.IGNORECASE)
SOURCE_PATH_RE = _lazy_compile(
    r"(?:^|\s)\S+\.(?:py|js|jsx|ts|tsx|java|rs|go|rb|sh|ps1):\d+:",
    re.IGNORECASE)
SOURCE_PATH_PREFIX_RE = _lazy_compile(
    r"^\s*\S+\.(?:py|js|jsx|ts|tsx|java|rs|go|rb|sh|ps1):\d+:\s*",
    re.IGNORECASE)
RESOLVED_HISTORY_RE = _lazy_compile(
    r"\b(?:fixed|resolved|corrected|restored|passed|green|complete|closed"
    r"|confirmed\s+gone)\b", re.IGNORECASE)
META_FINDING_RE = _lazy_compile(
    r"silent-error review flagged this tool result"
    r"|(?:^|\s)exec reported success but the output contains error indicators:",
    re.IGNORECASE)
RESOLVED_TEST_HISTORY_RE = _lazy_compile(
    r"\bred proof\b.*\bpassed\b|\bfailed red\b.*\bpassed green\b",
    re.IGNORECASE)
# The runtime appends its own `Exit code: N` line after command output.
# That annotation is always visible in the tool result envelope, so it can
# never be silent evidence - yet it shape-matches the exit-code indicator
# family and fired on every nonzero exit (grep no-match, TDD red phases).
EXIT_ANNOTATION_RE = _lazy_compile(r"^Exit code: (\d+)\r?$")


def trailing_exit_code(text):
    match = EXIT_ANNOTATION_RE.match(text.rstrip("\n").split("\n")[-1])
    return int(match.group(1)) if match else None


def strip_exit_annotation(text):
    """Drop exactly one trailing runtime exit-code annotation line.

    Only the final non-empty line in the runtime's exact format qualifies.
    A program echoing the same shape keeps its own line as evidence once
    the runtime appends the real annotation after it.
    """
    lines = text.split("\n")
    index = len(lines) - 1
    while index >= 0 and not lines[index]:
        index -= 1
    if index >= 0 and EXIT_ANNOTATION_RE.match(lines[index]):
        del lines[index]
        return "\n".join(lines)
    return text


def strip_source_path_prefix(line):
    if not _line_may_have_source_path(line):
        return line
    return SOURCE_PATH_PREFIX_RE.sub("", line, count=1)


def is_source_inspection_command(command):
    if not isinstance(command, str):
        return False
    return bool(SOURCE_INSPECTION_COMMAND_RE.match(command))


def looks_like_source(text):
    lines = [ln for ln in text.split("\n") if ln.strip()]
    context_lines = sum(
        1 for ln in lines
        if _line_may_be_source_context(strip_source_path_prefix(ln))
        and SOURCE_CONTEXT_RE.match(strip_source_path_prefix(ln)))
    path_prefixed = sum(1 for ln in lines if SOURCE_PATH_PREFIX_RE.match(ln))
    return context_lines >= 2 or path_prefixed >= 2


def mask_document_literals(line):
    """Mask quoted examples inside Markdown evidence, not runtime output.

    Markdown ledgers quote historical failures in inline code/tables. The
    quotes/backticks are provenance markers there; terminal failure output is
    normally unquoted, so removing only those spans preserves live signals.
    """
    if "`" in line:
        line = INLINE_CODE_RE.sub(" ", line)
    if (line.lstrip().startswith("|")
            or (_line_may_have_markdown_path(line) and MARKDOWN_PATH_RE.search(line))
            or (_line_may_have_source_path(line) and SOURCE_PATH_RE.search(line))):
        line = DOUBLE_QUOTED_RE.sub(" ", line)
        line = SINGLE_QUOTED_RE.sub(" ", line)
    return line

# Lines to ignore (routine warnings, not failures)
NOISE_PATTERNS = (
    _lazy_compile(r"deprecat", re.IGNORECASE),
    _lazy_compile(r"\bnpm warn\b", re.IGNORECASE),
    _lazy_compile(r"\bpip warn\b", re.IGNORECASE),
    _lazy_compile(r"\bwarning\b", re.IGNORECASE),
    _lazy_compile(r"\bnotice\b", re.IGNORECASE),
    _lazy_compile(r"\bhint:", re.IGNORECASE),
    _lazy_compile(r"\badvice\b", re.IGNORECASE),
    _lazy_compile(r"\b0\s+(?:tests?\s+)?fail(?:ed|ures?)?\b", re.IGNORECASE),
    _lazy_compile(r"\berrors?\s*[:=]\s*0\b", re.IGNORECASE),
)


def signal_lines(text, source_inspection=False, indicator_pairs=None):
    """Strip routine-noise lines, returning the remaining signal.

    A line is only stripped as noise if it does NOT also contain a real error
    indicator. This prevents false negatives where a warning line also carries
    a real error (e.g. "Warning: EACCES permission denied", "npm warn: npm ERR!").
    """
    kept = []
    strong_errors = {_lazy_compile(r"(?<![\w./-])traceback(?=\s+\(most recent call last\):)(?![\w./-])", re.IGNORECASE),
                     _lazy_compile(r"\bfatal(?:\s+error)?\b", re.IGNORECASE),
                     _lazy_compile(r"\bunhandled exception\b", re.IGNORECASE),
                     _lazy_compile(r"\bsegmentation fault\b", re.IGNORECASE),
                     _lazy_compile(r"\bcore dumped\b", re.IGNORECASE),
                     _lazy_compile(r"\bpanic:", re.IGNORECASE),
                     _lazy_compile(r"\bEACCES\b|\bECONNREFUSED\b|\bECONNRESET\b|\bETIMEDOUT\b|\bENOENT\b"),
                     _lazy_compile(r"\b(?:ValueError|TypeError|KeyError|IndexError|AttributeError|RuntimeError|ImportError|ModuleNotFoundError|OSError|IOError|FileNotFoundError|NotImplementedError|ZeroDivisionError)\b\s*:", re.IGNORECASE),
                     _lazy_compile(r"\b(?:command not found|no such file or directory)\b", re.IGNORECASE),
                     _lazy_compile(r"\bpermission denied\b", re.IGNORECASE),
                     _lazy_compile(r"\bnpm\s+ERR!", re.IGNORECASE),
                     # Non-zero failure counts and exit codes are strong even
                     # on lines that also match noise (e.g. "1 failed, 1 warning").
                     _lazy_compile(r"\b[1-9]\d*\s+(?:tests?\s+)?fail(?:ed|ures?)?\b", re.IGNORECASE),
                     _lazy_compile(r"\bexit[\s_]?code\s*[:=]?\s*[1-9]\d*\b",
                                re.IGNORECASE),
                     _lazy_compile(r"\bexited\s+with\s+(?:code\s+)?[1-9]\d*\b",
                                re.IGNORECASE),
                     _lazy_compile(r"\berrorlevel\s*[:=]?\s*[1-9]\d*\b",
                                re.IGNORECASE),
                     _lazy_compile(r"\breturn\s+code\s*[:=]?\s*[1-9]\d*\b",
                                re.IGNORECASE),
                     _lazy_compile(r"\brc\s*=\s*[1-9]\d*\b", re.IGNORECASE),
                     _lazy_compile(r"\bBUILD\s+FAILED\b", re.IGNORECASE),
                     # Windows/runner strings are unambiguous failures even
                     # on lines that also carry noise words.
                     _lazy_compile(r"is not recognized as (?:an internal or "
                                r"external command|the name of a cmdlet)",
                                re.IGNORECASE),
                     _lazy_compile(r"\baccess is denied\b", re.IGNORECASE),
                     _lazy_compile(r"the system cannot find the (?:file|path) "
                                r"specified", re.IGNORECASE),
                     _lazy_compile(r"\bCommandNotFoundException\b",
                                re.IGNORECASE),
                     _lazy_compile(r"cannot be loaded because running scripts "
                                r"is disabled", re.IGNORECASE),
                     _lazy_compile(r"\berror response from daemon\b",
                                re.IGNORECASE),
                     _lazy_compile(r"\bauthentication failed\b",
                                re.IGNORECASE)}
    sourceish = looks_like_source(text)
    for ln in text.split("\n"):
        if _line_may_be_meta_finding(ln) and META_FINDING_RE.search(ln):
            continue  # quoted review findings are telemetry, not a new failure
        ln = mask_document_literals(ln)
        scan_ln = strip_source_path_prefix(ln)
        path_prefixed = scan_ln != ln
        if (_line_may_have_markdown_path(ln) and MARKDOWN_PATH_RE.search(ln)
                and RESOLVED_HISTORY_RE.search(ln)):
            without_counts = TEST_FAILURE_COUNT_RE.sub(" ", ln)
            if not any(p.search(without_counts) for p in ERROR_INDICATORS):
                continue  # resolved ledger history, not a current failure
        if RESOLVED_TEST_HISTORY_RE.search(scan_ln):
            without_counts = TEST_FAILURE_COUNT_RE.sub(" ", scan_ln)
            if not any(p.search(without_counts)
                       for p in _matching_error_indicators(
                           without_counts, indicator_pairs)):
                continue
        if sourceish:
            ln = DOUBLE_QUOTED_RE.sub(" ", ln)
            ln = SINGLE_QUOTED_RE.sub(" ", ln)
            scan_ln = DOUBLE_QUOTED_RE.sub(" ", scan_ln)
            scan_ln = SINGLE_QUOTED_RE.sub(" ", scan_ln)
        if (_line_may_be_source_statement(scan_ln)
                and SOURCE_LINE_RE.match(scan_ln)):
            continue  # source code on screen, not a runtime error
        if ((sourceish or path_prefixed)
                and SOURCE_LITERAL_LINE_RE.match(scan_ln)):
            continue  # source literal/comment/docstring text, not a runtime error
        if (source_inspection and path_prefixed
                and ANNOTATED_ASSIGNMENT_RE.match(scan_ln)):
            continue
        may_have_noise = _line_may_contain_noise(scan_ln)
        may_have_error = _line_may_contain_error(scan_ln)
        is_noise = (may_have_noise
                    and any(n.search(scan_ln) for n in NOISE_PATTERNS))
        has_error = (may_have_error
                     and any(p.search(scan_ln)
                             for p in _matching_error_indicators(
                                 scan_ln, indicator_pairs)))
        # If a line is mostly a warning, 'error:' alone is too weak; require a
        # strong error indicator to avoid false positives from 'warning: error'.
        if (is_noise and has_error
                and not any(p.search(scan_ln) for p in strong_errors)):
            continue
        if is_noise and not has_error:
            continue  # pure noise line, strip it
        kept.append(ln)
    return "\n".join(kept).strip()


def _raw_error_indicator_lines(text, occurrences, indicator_pairs=None):
    """Return raw lines that can possibly contain an error indicator.

    This is a necessary-condition prefilter, not a detection change: every
    downstream filter only removes or masks text, so a raw line with no
    indicator regex match can never become a finding after filtering.
    Whole-string `find` passes run in C and locate the few hint-bearing
    lines without iterating the full indicator table once per clean line.
    """
    hits = [pos for positions in occurrences.values() for pos in positions]
    if not hits:
        return []
    lines = text.split(chr(10))
    starts = []
    pos = 0
    for line in lines:
        starts.append(pos)
        pos += len(line) + 1
    candidate_indexes = set()
    for hit in hits:
        index = bisect.bisect_right(starts, hit) - 1
        if 0 <= index < len(lines):
            candidate_indexes.add(index)
    matched = []
    for index in sorted(candidate_indexes):
        line = lines[index]
        # Filters can remove prefixes and quoted literals before matching.
        # That removal can expose an anchored `error:` shape, so the raw
        # necessary-condition scan must include the same destructive
        # normalizations. These variants over-approximate only; the full
        # signal pipeline still makes the final decision.
        without_prefix = strip_source_path_prefix(line)
        without_doc_literals = mask_document_literals(line)
        without_quotes = DOUBLE_QUOTED_RE.sub(
            " ", SINGLE_QUOTED_RE.sub(" ", line))
        variants = {
            line,
            without_prefix,
            without_doc_literals,
            strip_source_path_prefix(without_doc_literals),
            without_quotes,
            strip_source_path_prefix(without_quotes),
        }
        if any(pattern.search(variant)
               for variant in variants
               for pattern in _matching_error_indicators(
                   variant, indicator_pairs)):
            matched.append(line)
    return matched


def error_signal(text, source_inspection=False, indicator_pairs=None,
                 hint_occurrences=None):
    """Return filtered signal only when it contains a genuine error."""
    if not text or not text.strip():
        return ""
    # Envelope normalization comes first: the runtime's trailing exit-code
    # annotation is caller-visible chrome, not program output evidence.
    # Hint occurrences computed upstream on unstripped text over-approximate
    # only, so passed-in indicator pairs stay correct (never under-active).
    explicit_nonzero_exit = trailing_exit_code(text) not in (None, 0)
    text = strip_exit_annotation(text)
    lower = text.lower()
    if hint_occurrences is None:
        hint_occurrences = _error_hint_occurrences(lower)
    if not hint_occurrences:
        return ""
    if indicator_pairs is None:
        indicator_pairs = _active_error_indicator_pairs(hint_occurrences)
    if explicit_nonzero_exit:
        indicator_pairs = tuple(
            (pattern, hints) for pattern, hints in indicator_pairs
            if getattr(pattern, "pattern", None) != TEST_FAILURE_COUNT_RE.pattern)
    if not _raw_error_indicator_lines(
            text, hint_occurrences, indicator_pairs):
        return ""
    signal = signal_lines(text, source_inspection=source_inspection,
                          indicator_pairs=indicator_pairs)
    if not signal:
        return ""
    for line in signal.split(chr(10)):
        scan_line = strip_source_path_prefix(line)
        if any(p.search(scan_line)
               for p in _matching_error_indicators(
                   scan_line, indicator_pairs)):
            return signal
    return ""


def has_real_error(text):
    """True when text contains a genuine error indicator after noise removal."""
    return bool(error_signal(text))


# Repeat-alert throttling. Measured noise 2026-12-17: 20 injections in one
# ~6h self-improvement session, almost all intentional TDD red-phase
# iterations whose pytest failure counts the agent reads directly. Standard
# alert-manager practice: the first fire per fingerprint is always emitted,
# repeats inside the cooldown stay silent but are recorded in metrics, and
# any corruption or write failure fails open (alert emitted, never hidden).
THROTTLE_COOLDOWN_SECONDS = 900
THROTTLE_MAX_ENTRIES = 200
_DIGITS_RE = re.compile(r"\d+")
_WS_RE = re.compile(r"\s+")


def _memory_dir():
    return (os.environ.get("BUNDLE_MEMORY_DIR")
            or os.environ.get("DEVIN_MEMORY_DIR")
            or os.path.join(os.environ.get("DEVIN_PROJECT_DIR")
                            or os.getcwd(), ".devin", "memory"))


def _throttle_fingerprint(tool_name, finding):
    # The finding prefix is fixed boilerplate, so truncating a normalized
    # rendering would collapse distinct failures onto one key; hash instead.
    normalized = _WS_RE.sub(" ", _DIGITS_RE.sub("", finding.lower())).strip()
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
    return tool_name + "|" + digest


def _load_throttle_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("fires"), dict):
            fires = {str(k): float(v) for k, v in data["fires"].items()
                     if isinstance(v, (int, float))}
            return {"fires": fires}
    except (OSError, ValueError, TypeError):
        pass
    return {"fires": {}}


def _save_throttle_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, separators=(",", ":"))
    os.replace(tmp, path)


def _throttled(findings, tool_name, now=None):
    """Split findings into (emit, suppressed) using the cooldown state file.

    Every failure mode fails open: unreadable or unwritable state means the
    finding is emitted, because a hidden failure costs more than noise.
    """
    if not findings:
        return [], []
    import time
    now = time.time() if now is None else now
    path = os.path.join(_memory_dir(), ".silent-error-review.json")
    state = _load_throttle_state(path)
    fires = state["fires"]
    horizon = now - THROTTLE_COOLDOWN_SECONDS
    fires = {key: ts for key, ts in fires.items() if ts >= horizon - THROTTLE_COOLDOWN_SECONDS}
    emit_out, suppressed = [], []
    changed = False
    for finding in findings:
        fp = _throttle_fingerprint(tool_name, finding)
        last = fires.get(fp)
        if last is not None and last >= horizon:
            suppressed.append(finding)
            continue
        fires[fp] = now
        changed = True
        emit_out.append(finding)
    if len(fires) > THROTTLE_MAX_ENTRIES:
        fires = dict(sorted(fires.items(), key=lambda kv: kv[1])
                     [-THROTTLE_MAX_ENTRIES:])
        changed = True
    if changed:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            _save_throttle_state(path, {"fires": fires})
        except OSError:
            pass  # fail-open: the finding is already emitted regardless
    return emit_out, suppressed


def emit(findings):
    """Emit at most one finding as additionalContext so the agent sees it."""
    if not findings:
        sys.exit(0)
    if emit_metric is not None:
        emit_metric("silent-error-review", findings=len(findings),
                    first=findings[0][:200])
    body = "Silent-error review flagged this tool result:\n- " + findings[0]
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": body,
        }
    }))
    sys.exit(0)


def main():
    try:
        _hookrun.pin_stdio_utf8(sys.stdin)
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("payload not a dict")
    except (json.JSONDecodeError, EOFError, ValueError):
        sys.exit(0)  # fail-open

    tool_name = data.get("tool_name", "") or ""
    tool_input = data.get("tool_input") or {}
    response = data.get("tool_response") or {}

    if not isinstance(response, dict):
        sys.exit(0)

    success = response.get("success", True)
    output = response.get("output") or ""
    error = response.get("error") or ""

    # A truncated result hides its tail — where errors usually sit. The
    # runtime ships the complete output at overflow_path; scan that instead.
    overflow = response.get("overflow_path")
    if isinstance(overflow, str) and overflow:
        try:
            if os.path.getsize(overflow) <= 8 * 1024 * 1024:
                with open(overflow, encoding="utf-8", errors="replace") as fh:
                    output = fh.read()
        except OSError:
            pass  # fail-soft: keep the truncated inline copy

    if not isinstance(output, str):
        output = str(output)
    if not isinstance(error, str):
        error = str(error)

    findings = []

    # A reported failure is already visible to the agent; only silent ones matter.
    if success:
        if error.strip():
            findings.append(
                f"{tool_name} reported success but populated the error field: "
                f"{error.strip()[:200]}"
            )
        else:
            command = (tool_input.get("command", "")
                       if isinstance(tool_input, dict) else "")
            output_lower = output.lower()
            output_hint_occurrences = _error_hint_occurrences(output_lower)
            indicator_pairs = _active_error_indicator_pairs(
                output_hint_occurrences)
            signal = error_signal(
                output,
                source_inspection=is_source_inspection_command(command),
                indicator_pairs=indicator_pairs,
                hint_occurrences=output_hint_occurrences)
            if signal:
                err_lines = [
                    ln for ln in signal.split(chr(10))
                    if any(p.search(ln) for p in _matching_error_indicators(
                        ln, indicator_pairs))]
                snippet = ("\n".join(err_lines) or signal)[:200]
                findings.append(
                    f"{tool_name} reported success but the output contains error "
                    f"indicators: {snippet}"
                )

    findings, suppressed = _throttled(findings, tool_name)
    if suppressed and emit_metric is not None:
        emit_metric("silent-error-review", findings=0,
                    suppressed=len(suppressed),
                    first=suppressed[0][:200])
    emit(findings)


if __name__ == "__main__":
    main()
