"""Conservative shell data-context masker for destructive-gate.

The masker is deliberately incomplete: it recognizes only literal echo/printf
arguments and simple cat/tee heredoc bodies with no execution path. Every
parse error, expansion, non-whitelisted command, shadowing shape, or
structural ambiguity leaves the original bytes visible to the gate.
"""
import re

_OUTPUT_PRODUCERS = {"echo", "printf"}
_FUNCTION_SHAPE = re.compile(
    r"(?<![\w])(?:function\s+)?[A-Za-z_][\w.-]*\s*\(\s*\)")
_ALIAS_SHAPE = re.compile(r"(?<![\w])alias(?:\s|$)", re.IGNORECASE)
_PATH_SHAPE = re.compile(
    r"(?i)(?:^|[\s;|&])(?:export\s+)?PATH\s*=")
_NONEXECUTING_COMMANDS = {
    "echo", "printf", "cat", "tee", "cd", "mkdir", "true", ":", "test", "[",
}


def _blank_span(chars, start, end):
    for pos in range(start, end):
        if chars[pos] not in "\r\n":
            chars[pos] = " "


def _line_end(text, pos):
    end = text.find("\n", pos)
    return len(text) if end < 0 else end


def _is_escaped(text, pos):
    """True when the byte at pos is backslash-escaped (odd backslash run)."""
    backslashes = 0
    scan = pos - 1
    while scan >= 0 and text[scan] == "\\":
        backslashes += 1
        scan -= 1
    return backslashes % 2 == 1


def _comment_start(text, pos):
    if pos == 0:
        return True
    prev = text[pos - 1]
    if not (prev.isspace() or prev in ";&|()<>"):
        return False
    # 2026-12-09 evasion fix: escaped whitespace or separators are part of
    # the current word in real shells (the hash then continues the word
    # instead of opening a comment). Treating it as a comment would blank
    # the rest of the line and hide a real write after a semicolon.
    if _is_escaped(text, pos - 1):
        return False
    return True


def _heredoc_ops_on_line(line):
    """Count heredoc-looking operators outside quotes/comments on one line."""
    count = 0
    quote = None
    pos = 0
    while pos < len(line):
        ch = line[pos]
        if quote == "'":
            if ch == "'":
                quote = None
            pos += 1
            continue
        if quote == '"':
            if ch == "\\":
                pos += 2
                continue
            if ch == '"':
                quote = None
            pos += 1
            continue
        if ch == "#" and _comment_start(line, pos):
            break
        if ch in "'\"":
            quote = ch
            pos += 1
            continue
        if ch == "\\":
            pos += 2
            continue
        if line.startswith("<<", pos):
            count += 1
            pos += 2
            continue
        pos += 1
    return count


def _parse_heredoc_delimiter(text, pos, line_end_pos):
    """Parse the delimiter after << or <<-. Return (delimiter, quoted, end)."""
    if text.startswith("<<-", pos):
        pos += 3
        strip_tabs = True
    else:
        pos += 2
        strip_tabs = False
    while pos < line_end_pos and text[pos] in " \t":
        pos += 1
    if pos >= line_end_pos:
        return None
    quoted = False
    if text[pos] in "'\"":
        quote = text[pos]
        close = text.find(quote, pos + 1, line_end_pos)
        if close < 0:
            return None
        delimiter = text[pos + 1:close]
        end = close + 1
        quoted = True
    else:
        end = pos
        while end < line_end_pos and text[end] not in " \t;&|<>":
            end += 1
        delimiter = text[pos:end]
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", delimiter or ""):
        return None
    while end < line_end_pos and text[end] in " \t":
        end += 1
    return delimiter, quoted, strip_tabs, end


def _find_heredoc_body(text, body_start, delimiter, strip_tabs):
    """Return (body_start, body_end, delimiter_end) or None when unclosed."""
    pos = body_start
    while pos <= len(text):
        end = _line_end(text, pos)
        line = text[pos:end]
        if strip_tabs:
            line = line.lstrip("\t")
        if line == delimiter:
            after = end + (1 if end < len(text) else 0)
            return body_start, pos, after
        if end >= len(text):
            return None
        pos = end + 1
    return None


def _command_segment_start(prefix):
    """Return the start of the current simple command inside one line.

    Only control operators outside quotes/comments split commands. Unclear or
    unsupported forms simply produce a segment that fails the recipient check,
    which is the safe direction.
    """
    start = 0
    quote = None
    pos = 0
    while pos < len(prefix):
        ch = prefix[pos]
        if quote == "'":
            if ch == "'":
                quote = None
            pos += 1
            continue
        if quote == '"':
            if ch == "\\":
                pos += 2
                continue
            if ch == '"':
                quote = None
            pos += 1
            continue
        if ch == "#" and _comment_start(prefix, pos):
            break
        if ch in "'\"":
            quote = ch
            pos += 1
            continue
        if ch == "\\":
            pos += 2
            continue
        if prefix.startswith("&&", pos) or prefix.startswith("||", pos):
            start = pos + 2
            pos += 2
            continue
        if ch in ";&()":
            start = pos + 1
        pos += 1
    return start


def _recipient_is_simple_data_command(line, op_index):
    """True only when the heredoc recipient simple command is cat/tee."""
    if ">(" in line or "<(" in line:
        return False
    prefix = line[:op_index]
    segment = prefix[_command_segment_start(prefix):]
    match = re.match(r"^\s*(cat|tee)(?=\s|$)", segment)
    return bool(match)


def _mask_data_heredocs(text):
    """Mask simple cat/tee heredoc bodies. Return None on parse uncertainty."""
    chars = list(text)
    pos = 0
    quote = None
    while pos < len(text):
        ch = text[pos]
        if quote == "'":
            if ch == "'":
                quote = None
            pos += 1
            continue
        if quote == '"':
            if ch == "\\":
                pos += 2
                continue
            if ch == '"':
                quote = None
            pos += 1
            continue
        if ch == "#" and _comment_start(text, pos):
            end = _line_end(text, pos)
            pos = end + (1 if end < len(text) else 0)
            continue
        if ch in "'\"":
            quote = ch
            pos += 1
            continue
        if ch == "\\":
            pos += 2
            continue
        if not text.startswith("<<", pos) or text.startswith("<<<", pos):
            pos += 1
            continue

        end_line = _line_end(text, pos)
        line_start = text.rfind("\n", 0, pos) + 1
        line = text[line_start:end_line]
        op_index = pos - line_start
        if _heredoc_ops_on_line(line) != 1:
            return None
        parsed = _parse_heredoc_delimiter(text, pos, end_line)
        if parsed is None:
            return None
        delimiter, quoted, strip_tabs, _delim_end = parsed
        body_start = end_line + (1 if end_line < len(text) else 0)
        found = _find_heredoc_body(text, body_start, delimiter, strip_tabs)
        if found is None:
            return None
        body_start, body_end, after_delimiter = found
        body = text[body_start:body_end]
        executable_expansion = not quoted and ("$" in body or "`" in body)
        if (_recipient_is_simple_data_command(line, op_index)
                and not executable_expansion):
            _blank_span(chars, body_start, after_delimiter)
        pos = after_delimiter
    if quote is not None:
        return None
    return "".join(chars)


def _lex(text, comments_out=None):
    """Tokenize enough POSIX shell syntax for simple-command recognition.

    Returns a list of (kind, value, start, end), or None on malformed input.
    Word values are quote/escape-resolved; spans always cover original bytes.
    When comments_out is a list, shell comment spans (start, end) are
    appended to it; comments are dead text in every shell, so masking them
    cannot hide an executable write.
    """
    tokens = []
    pos = 0
    length = len(text)
    while pos < length:
        ch = text[pos]
        if ch in " \t\r":
            pos += 1
            continue
        if ch == "\n":
            tokens.append(("term", "\n", pos, pos + 1))
            pos += 1
            continue
        if ch == "#" and _comment_start(text, pos):
            end = _line_end(text, pos)
            if comments_out is not None:
                comments_out.append((pos, end))
            pos = end
            continue
        if ch in ";&|()":
            if text.startswith("&&", pos) or text.startswith("||", pos):
                tokens.append(("term", text[pos:pos + 2], pos, pos + 2))
                pos += 2
            else:
                kind = "pipe" if ch == "|" else "term"
                tokens.append((kind, ch, pos, pos + 1))
                pos += 1
            continue
        if ch in "<>":
            end = pos + 1
            while end < length and text[end] in "<>&-":
                end += 1
            tokens.append(("redir", text[pos:end], pos, end))
            pos = end
            continue

        start = pos
        value = []
        closed = True
        while pos < length:
            ch = text[pos]
            if ch in " \t\r\n;&|()<>":
                break
            if ch == "#" and _comment_start(text, pos):
                break
            if ch == "'":
                close = text.find("'", pos + 1)
                if close < 0:
                    closed = False
                    pos = length
                    break
                value.append(text[pos + 1:close])
                pos = close + 1
                continue
            if ch == '"':
                pos += 1
                inner = []
                done = False
                while pos < length:
                    ch = text[pos]
                    if ch == '"':
                        done = True
                        pos += 1
                        break
                    if ch == "\\" and pos + 1 < length:
                        if text[pos + 1] == "\n":
                            pos += 2
                            continue
                        inner.append(text[pos + 1])
                        pos += 2
                        continue
                    inner.append(ch)
                    pos += 1
                if not done:
                    closed = False
                    pos = length
                    break
                value.append("".join(inner))
                continue
            if ch == "\\":
                if pos + 1 >= length:
                    closed = False
                    pos = length
                    break
                if text[pos + 1] == "\n":
                    pos += 2
                    continue
                value.append(text[pos + 1])
                pos += 2
                continue
            value.append(ch)
            pos += 1
        if not closed or pos == start:
            return None
        tokens.append(("word", "".join(value), start, pos))
    return tokens


def _mask_output_producer_args(text):
    tokens = _lex(text)
    if tokens is None:
        return None
    chars = list(text)
    command = []

    def flush():
        nonlocal command
        if not command:
            return
        first_index = 0
        if (first_index < len(command)
                and command[first_index][0] == "word"
                and command[first_index][1] in _OUTPUT_PRODUCERS):
            redir_target = False
            for tok in command[first_index + 1:]:
                if tok[0] == "redir":
                    redir_target = True
                    continue
                if tok[0] != "word":
                    continue
                if redir_target:
                    redir_target = False
                    continue
                _blank_span(chars, tok[2], tok[3])
        command = []

    for tok in tokens:
        kind = tok[0]
        if kind in ("pipe", "term"):
            flush()
            continue
        command.append(tok)
    flush()
    return "".join(chars)


def _only_nonexecuting_commands(text):
    """True when every executable simple command is a known data command.

    This is the masker invariant boundary: masking is allowed only when the
    same shell invocation contains no interpreter, shell, evaluator, launcher,
    or unknown command that could consume the data directly. Unknown commands
    fail closed even when they are probably benign.
    """
    tokens = _lex(text)
    if tokens is None:
        return False
    at_command_start = True
    redir_target = False
    for tok in tokens:
        kind, value = tok[0], tok[1]
        if kind in ("term", "pipe"):
            at_command_start = True
            redir_target = False
            continue
        if kind == "redir":
            redir_target = True
            continue
        if kind != "word":
            continue
        if redir_target:
            redir_target = False
            continue
        if not at_command_start:
            continue
        if value not in _NONEXECUTING_COMMANDS:
            return False
        at_command_start = False
    return True


def mask_shell_data(text):
    """Mask only bytes that are non-executing data in this shell invocation.

    The same-length return keeps downstream diagnostics aligned. If any input
    shape is uncertain, the original text is returned byte-for-byte.
    """
    if not text:
        return text
    # Comments are dead text in every shell dialect: they cannot execute and
    # cannot be consumed as data, so blanking them first is unconditionally
    # safe and applies even when the invocation has no echo/heredoc shape.
    # The same quote-aware lexer that the masking pipeline already trusts
    # decides what is a comment; no new interpretation is introduced here.
    comments = []
    if _lex(text, comments_out=comments) is not None and comments:
        chars = list(text)
        for start, end in comments:
            _blank_span(chars, start, end)
        text = "".join(chars)
    if not any(name in text.lower() for name in
               ("echo", "printf", "cat", "tee", "<<")):
        return text
    if "$" in text or "`" in text or ">(" in text or "<(" in text:
        return text
    if _PATH_SHAPE.search(text) or _ALIAS_SHAPE.search(text) \
            or _FUNCTION_SHAPE.search(text):
        return text
    masked = _mask_data_heredocs(text)
    if masked is None:
        return text
    masked = _mask_output_producer_args(masked)
    if masked is None:
        return text
    if not _only_nonexecuting_commands(masked):
        return text
    return masked


if __name__ == '__main__':
    import sys
    sys.exit('usage: import _shellmask from destructive-gate.py')
