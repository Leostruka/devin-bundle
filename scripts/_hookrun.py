#!/usr/bin/env python3
"""In-process hook runner — executes several hook scripts in one spawn.

Each bundle hook script pays ~50-80ms of Python interpreter startup while its
real work takes <10ms. `_hookrun.run()` loads sibling scripts as modules with
faked stdin/stdout, calls their `main()`, and merges their hook-protocol
output — one interpreter for N checks.

Merge semantics:
  - any `decision: block` wins (first blocker's reason kept); exit code 2
    propagates
  - `hookSpecificOutput.additionalContext` strings concatenate
  - `hookSpecificOutput.updatedInput` objects shallow-merge
  - non-JSON stdout is routed to stderr (hook stdout stays clean JSON)
  - a crashing script fails open (logged to stderr, does not block)

Sub-script contract (issue #408): scripts run in-process and MUST be
non-blocking - bounded CPU/regex work only, no network calls or unbounded
disk scans. A hung script hangs the whole consolidated phase until the
outer hook timeout kills everything; hooks.v1.json `timeout` is the only
bound. Keep each script well under its phase budget.
"""
import importlib.util
import io
import json
import os
import re
import sys
import time

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
# Cost attribution adds per-script records (~2.5KB per consolidated row).
# 2MiB keeps hundreds of rows instead of rotating away a multi-day baseline
# after only ~200 rows, while remaining a small local diagnostic file.
METRICS_MAX_BYTES = 2 * 1024 * 1024
SLOW_SCRIPT_MS = 5000
_RUN_DEPTH = 0


def write_json_line(obj, ensure_ascii=True):
    print(json.dumps(obj, ensure_ascii=ensure_ascii))


def pin_stdio_utf8(stream):
    """Reconfigure a stdio stream to UTF-8 with replace errors.

    Windows consoles default to cp1252; hook stdin/stdout carrying
    non-ASCII payloads would corrupt or crash. No-op when the stream
    lacks reconfigure (redirected pipes on some platforms).
    """
    recfg = getattr(stream, "reconfigure", None)
    if recfg:
        try:
            recfg(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass


def metrics_sink_path():
    """Append-only JSONL metric sink (gitignored via '.devin/ledgers/*').

    Anchors to the project root by walking up from cwd looking for `.devin/`
    or `manifest.json` — a hook spawned with cwd=scripts/ must not create a
    stray `scripts/.devin/` tree."""
    explicit = os.environ.get("DEVIN_PROJECT_DIR")
    if explicit:
        return os.path.join(explicit, ".devin", "ledgers", "metrics.jsonl")
    start = os.getcwd()
    cur = os.path.abspath(start)
    # Walk well past any realistic subtree depth: 4 hops missed
    # tests/held-out/mutation/x (5 levels) and created a stray
    # <deep>/.devin/ledgers tree (same class as the Temp\.devin leak).
    for _ in range(10):
        if os.path.isdir(os.path.join(cur, ".devin")):
            return os.path.join(cur, ".devin", "ledgers", "metrics.jsonl")
        man = os.path.join(cur, "manifest.json")
        if os.path.isfile(man):
            try:
                import json as _json
                with open(man, encoding="utf-8") as f:
                    d = _json.load(f)
                if isinstance(d, dict) and d.get("name") == "devin-bundle":
                    return os.path.join(
                        cur, ".devin", "ledgers", "metrics.jsonl")
            except (OSError, ValueError):
                pass
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.path.join(start, ".devin", "ledgers", "metrics.jsonl")


def emit_metric(event, **fields):
    """Append one JSON line to the metrics sink. Never raises.
    Rotates at METRICS_MAX_BYTES keeping the newest half (issue #408 -
    the sink grew unbounded, ~10k lines / 2.2MB on one machine)."""
    try:
        path = metrics_sink_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        rec = {"t": int(time.time()), "event": event}
        if os.environ.get("PYTEST_CURRENT_TEST"):
            rec["test"] = True
        rec.update(fields)
        line = json.dumps(rec, default=str) + "\n"
        try:
            if os.path.getsize(path) > METRICS_MAX_BYTES:
                with open(path, "rb") as f:
                    f.seek(-METRICS_MAX_BYTES // 2, os.SEEK_END)
                    tail = f.read()
                nl = tail.find(b"\n")
                if nl >= 0:
                    tail = tail[nl + 1:]
                with open(path, "wb") as f:
                    f.write(tail)
        except OSError:
            pass
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass  # fail-soft: cleanup; preserve primary error


_WTP_SPECIAL = re.compile(r"<[^>]*>")
_WTP_CLEAR = re.compile(r"(?i)<C-c>|<C-u>")
# Line-editing controls the pending model cannot replicate inject a \x1e
# sentinel - a submit carrying it means "executing text the gate cannot
# inspect": history recall (<UP>/<C-r>...) sources unseen HISTFILE text;
# cursor moves/edits (<LEFT>/<C-a>/<C-w>/<TAB>) change the line in ways
# the append-model cannot reproduce (an insert at a moved cursor position
# can shift a pattern boundary - under-detection).
_WTP_RECALL = re.compile(
    r"(?i)<UP>|<DOWN>|<LEFT>|<RIGHT>|<HOME>|<END>|<INSERT>|<DELETE>|"
    r"<BS>|<BACKSPACE>|<TAB>|<ESC>|"
    # C-a/C-b/C-d/C-e/C-f/C-k/C-n/C-p/C-r/C-t/C-w/C-y/C-_: edit/recall.
    # C-l (clear screen) is line-neutral; C-m IS carriage-return.
    # Deletes count too: a deleted char can complete a pattern boundary
    # (git push --forceX<BS> submits git push --force) - under-detection.
    r"<C-[abdefhknprtwy_]>")
# Literal control bytes carry the same edit semantics as their tokens
# in raw text_input and post-decode bytes_input: \x10 is C-p (history
# recall), \x05 C-e (end-of-line), \x09 a real TAB (completion oracle),
# \x1b an ESC prefix - all unmodelable -> sentinel. Excluded on purpose:
# \x03 is the clear byte (per-segment reset), \x0a/\x0d are the submit
# terminators handled by the line split.
_WTP_LIT_EDIT = re.compile(r"[\x00-\x02\x04-\x09\x0b\x0c\x0e-\x1f\x7f]")
# Keep the HEAD of an oversized line: gated verbs/flags lead the command,
# so tail-truncation preserves detection. A >4KB single line still scans
# only its first 4KB (paste-size residual).
_WTP_BUF_CAP = 4096


def _devin_home():
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        return os.path.join(appdata, "devin")
    return os.path.join(os.path.expanduser("~"), ".config", "devin")


def _wtp_buf_path(payload, tool_input):
    """Per-shell pending-line buffer for write_to_process (split-write
    bypass: dangerous text can arrive in one call and the CR in the next,
    so the gate must model the shell's current input line across calls)."""
    try:
        key = "|".join([
            str(payload.get("session_id", "")),
            # prompt_id rotates per user prompt while the shell's input
            # line persists - including it would re-open the split-write
            # bypass across prompt boundaries.
            # Pre- and post-event hooks each see the same stdin stream and
            # must model the pending line independently - sharing one
            # buffer would double-count the text.
            str(payload.get("hook_event_name", "")),
            str(tool_input.get("shell_id", ""))])
        import hashlib
        h = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
        d = os.environ.get("DEVIN_STATE_DIR") or os.path.join(
            _devin_home(), "state")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "wtp-" + h + ".txt")
    except Exception:
        return None


# Same-payload re-extraction window (seconds): _normalize_wtp consumes
# the stdin stream once, then every downstream gate re-extracts the SAME
# payload. The buffer file records the last input hash so a repeat call
# inside this window returns the prior output without double-consuming.
# Outside the window an identical payload is a genuinely new keystroke
# and must consume normally (legit repeated input appends again).
_WTP_DEDUP_S = 30.0


def _wtp_input_key(payload, tool_input, is_bytes, raw):
    """sha256 of the raw stdin inputs - the dedup anchor. Derives from
    attacker-visible fields only, but lives in the gated buffer file so
    a forged '_wtp_normalized'/'command' pair cannot fake it."""
    key = "|".join([
        str(payload.get("session_id", "")),
        str(payload.get("hook_event_name", "")),
        str(tool_input.get("shell_id", "")),
        "b" if is_bytes else "t", raw])
    import hashlib
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


def wtp_submitted_text(payload):
    """Return the lines a write_to_process call actually submits to the
    target shell.

    A line runs only when followed by CR/LF - trailing text stays on the
    shell's input line and is buffered per shell across calls. C-c/C-u
    clear-controls discard the pending line. bytes_input uses
    angle-bracket notation (<CR>, <C-c>) decoded to real chars first.

    Idempotent within _WTP_DEDUP_S for the same inputs: downstream gates
    always call this on wtp payloads (a 'command' or '_wtp_normalized'
    key supplied by the caller is untrusted and ignored) - the dedup
    record in the gated buffer file proves whether this input was
    already consumed, so re-extraction cannot corrupt the pending model.
    """
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return ""
    is_bytes = False
    text = tool_input.get("text_input")
    if isinstance(text, str) and text and \
            isinstance(tool_input.get("bytes_input"), str) and \
            tool_input["bytes_input"]:
        # Both stdin channels populated: which one the shell honors is
        # tool-implementation-defined - the gate cannot pick safely, so
        # the submitted line is uninspectable by definition.
        return "\x1e"
    if not isinstance(text, str) or not text:
        text = tool_input.get("bytes_input")
        is_bytes = True
        if not isinstance(text, str) or not text:
            return ""
    raw = text
    if is_bytes:
        text = re.sub(r"(?i)<CR>|<LF>|<C-m>|<C-j>|\r\n?", "\n", text)
        # Control-byte equivalents: C-g aborts the line like C-c;
        # C-i is TAB (line-edit oracle).
        text = re.sub(r"(?i)<C-g>", "\x03", text)
        text = re.sub(r"(?i)<C-i>", "\x1e", text)
        text = _WTP_CLEAR.sub("\x03", text)
        text = _WTP_RECALL.sub("\x1e", text)
        text = _WTP_SPECIAL.sub("", text)
    # Literal BS/DEL bytes are the same unmodelable edits as their tokens.
    text = _WTP_LIT_EDIT.sub("\x1e", text)
    in_key = _wtp_input_key(payload, tool_input, is_bytes, raw)
    pending = ""
    dedup_i = ""
    buf = _wtp_buf_path(payload, tool_input)

    def _join_conts(out):
        # Shell continuations splice submitted lines into one command:
        # backslash-EOL joins with NO space (`-\` + `f` -> `-f`, a flag
        # split the gate reads as fragments), &&/||/|-EOL join with a
        # space (`cd state &&` + `rm x` -> `cd state && rm x`). Without
        # this each line scans alone and the joined command is missed.
        out = re.sub(r"\\[ \t]*\n[ \t]*", "", out)
        return re.sub(r"(&&|\|\||\|)[ \t]*\n[ \t]*", r"\1 ", out)
    if buf:
        try:
            rec = ""
            fresh = False
            if os.path.isfile(buf):
                fresh = time.time() - os.path.getmtime(buf) < _WTP_DEDUP_S
                with open(buf, encoding="utf-8", errors="replace") as fh:
                    rec = fh.read()
            try:
                obj = json.loads(rec)
            except ValueError:
                obj = None
            if isinstance(obj, dict):
                pending = str(obj.get("p", ""))[:_WTP_BUF_CAP]
                dedup_i = str(obj.get("i", "")) if fresh else ""
                if str(obj.get("r", "")) == in_key:
                    # This input was denied and its submitted text is
                    # already re-pended into 'p'. Re-extraction by the
                    # sibling gates still queued in this run is a pure
                    # read - consuming again would append the re-pended
                    # text to 'o' once per gate (reject replay bug).
                    return _join_conts(str(obj.get("o", "")))
            elif rec:
                # Legacy plain-text pending line (pre-JSON buffers).
                pending = rec[:_WTP_BUF_CAP]
            if dedup_i == in_key:
                # Same stdin input already consumed. Two cases are
                # indistinguishable: (a) a downstream gate re-extracting
                # this same hook invocation, (b) a genuinely new call
                # repeating identical keystrokes. For (b) the pending
                # model MUST advance (the real shell appended too); for
                # (a) the extra append only over-detects (model superset).
                # Output is the union of the prior result and the lines
                # this appended text completes - a forged/stale 'o'
                # cannot hide the input's own submitted lines.
                combined = pending + text
                lines = [seg.rsplit("\x03", 1)[-1]
                         for seg in re.split(r"\r\n|\r|\n", combined)]
                tail = lines[-1]
                dsub = lines[:-1]
                if dsub:
                    cm = re.search(
                        r"(\\|&&|\|\||\||\b(?:do|then|elif|else|if|"
                        r"while|until|for|case)\b|\{|\()[ \t]*$",
                        dsub[-1])
                    if cm:
                        tok = cm.group(1)
                        core = dsub[-1][:cm.start()]
                        if tok != "\\":
                            core += tok + " "
                        tail = core + tail
                        dsub.pop()
                if len(tail) > _WTP_BUF_CAP:
                    tail = "\x1e" + tail[:_WTP_BUF_CAP]
                out = str(obj.get("o", ""))
                extra = "\n".join(dsub)
                if extra:
                    out = out + "\n" + extra if out else extra
                try:
                    with open(buf, "w", encoding="utf-8") as fh:
                        fh.write(json.dumps(
                            {"p": tail, "i": in_key, "o": out}))
                except OSError:
                    pass
                return _join_conts(out)
        except OSError:
            pending = ""
    combined = pending + text
    # C-c / C-u discards the CURRENT input line only - a submitted line
    # (before its newline) already ran and must stay in the model, so
    # clear applies per segment, never across a newline boundary.
    lines = [seg.rsplit("\x03", 1)[-1]
             for seg in re.split(r"\r\n|\r|\n", combined)]
    tail = lines[-1]
    submitted = lines[:-1]
    # A submitted line ending in a continuation token never ran - the
    # shell is still collecting the command at the secondary prompt:
    # \-EOL splices with no space (`-\` + `f` -> `-f`), &&/||/|-EOL and
    # compound openers join with a space (`cd state &&` + `rm x` ->
    # `cd state && rm x`). Move it into pending so the NEXT submit scans
    # the joined command - scanning the two fragments separately misses
    # the cross-call command entirely.
    if submitted:
        cm = re.search(
            r"(\\|&&|\|\||\||\b(?:do|then|elif|else|if|while|until|for|"
            r"case)\b|\{|\()[ \t]*$", submitted[-1])
        if cm:
            tok = cm.group(1)
            core = submitted[-1][:cm.start()]
            if tok != "\\":
                core += tok + " "
            tail = core + tail
            submitted.pop()
    if len(tail) > _WTP_BUF_CAP:
        # Truncated tail is uninspectable - mark it tainted so a submit
        # carrying it blocks instead of under-scanning.
        tail = "\x1e" + tail[:_WTP_BUF_CAP]
    out = "\n".join(submitted)
    if buf:
        try:
            with open(buf, "w", encoding="utf-8") as fh:
                fh.write(json.dumps({"p": tail, "i": in_key, "o": out}))
        except OSError:
            pass
    return _join_conts(out)


def wtp_reject(payload):
    """A denied wtp submit never reached the shell - the typed text is
    STILL on the real input line. Re-pend the submitted lines so the
    next submit re-scans them instead of letting a bare <CR> execute
    what the model now thinks is an empty line (blocked-call desync).
    A clear-control (C-c/C-u) clears the model like the real buffer."""
    try:
        tool_input = payload.get("tool_input")
        if not isinstance(tool_input, dict):
            return
        buf = _wtp_buf_path(payload, tool_input)
        if not buf or not os.path.isfile(buf):
            return
        try:
            with open(buf, encoding="utf-8", errors="replace") as fh:
                obj = json.loads(fh.read() or "null")
        except (OSError, ValueError):
            return
        if not isinstance(obj, dict):
            return
        out = str(obj.get("o", ""))
        if not out:
            return
        # Idempotent: a deny fires this twice - once inside the blocking
        # child's own block() and again here in run(). The 'r' record marks
        # the call already re-pended; the next extraction overwrites it,
        # so it only dedupes the immediate double-call.
        is_bytes = False
        text = tool_input.get("text_input")
        if not isinstance(text, str) or not text:
            text = tool_input.get("bytes_input")
            is_bytes = True
            if not isinstance(text, str):
                text = ""
        in_key = _wtp_input_key(payload, tool_input, is_bytes, text)
        if str(obj.get("r", "")) == in_key:
            return
        p = str(obj.get("p", ""))
        # Pre-consume order: submitted lines led, trailing partial last.
        new_p = (out + "\n" + p if p else out)[:_WTP_BUF_CAP]
        # 'i' stays: a resubmitted identical payload dedups to 'o' - the
        # denied text itself - and re-blocks. Clearing it would let
        # sibling gates still queued in this run re-consume the buffer.
        fh_text = json.dumps(
            {"p": new_p, "i": str(obj.get("i", "")),
             "o": out, "r": in_key})
        with open(buf, "w", encoding="utf-8") as fh:
            fh.write(fh_text)
    except Exception:
        pass


def _normalize_wtp(payload):
    """write_to_process carries shell stdin, not a command field - inject
    the submitted lines as tool_input.command so every inner gate sees the
    real commands (C90/C91: otherwise each gate silently no-ops)."""
    try:
        if payload.get("tool_name") != "write_to_process":
            return
        ti = payload.get("tool_input")
        if not isinstance(ti, dict):
            return
        # Always overwrite: a 'command' key on a wtp payload is not part of
        # the tool schema - an injected one would defeat normalization.
        # No trust marker is written: any payload-visible flag could be
        # forged by the caller. Extraction is idempotent instead (dedup
        # record in the gated buffer file), so gates re-extract safely.
        ti["command"] = wtp_submitted_text(payload)
    except Exception:
        pass


def _utf8_len(text):
    """UTF-8 byte length without letting metric collection fail the hook."""
    try:
        return len(str(text).encode("utf-8", errors="replace"))
    except Exception:
        return 0


def _payload_cost_meta(payload, payload_state):
    """Small, non-sensitive payload shape metadata for cost attribution.

    Paths and commands are attacker-controlled and can be large or sensitive,
    so only type, extension, and sizes are recorded. The runner never writes
    the command or file path itself into metrics.
    """
    tool_input = payload.get("tool_input") if isinstance(payload, dict) else None
    file_ext = ""
    command_chars = 0
    if isinstance(tool_input, dict):
        file_path = tool_input.get("file_path")
        if not isinstance(file_path, str) or not file_path:
            file_path = tool_input.get("notebook_path")
        if isinstance(file_path, str) and file_path:
            file_ext = os.path.splitext(file_path)[1].lower()
        command = tool_input.get("command")
        if isinstance(command, str):
            command_chars = len(command)
    payload_event = ""
    if isinstance(payload, dict):
        payload_event = str(
            payload.get("hook_event_name")
            or payload.get("hookEventName") or "")
    return {
        "state": payload_state,
        "event": payload_event,
        "tool_name": (
            str(payload.get("tool_name", ""))
            if isinstance(payload, dict) else ""),
        "tool_input_type": type(tool_input).__name__,
        "file_ext": file_ext,
        "command_chars": command_chars,
    }


def _new_script_stat(ms, code, out, err):
    return {
        "ms": ms,
        "exit_code": code,
        "stdout_bytes": _utf8_len(out),
        "stderr_bytes": _utf8_len(err),
        "json_lines": 0,
        "context_chars": 0,
        "context_bytes": 0,
        "context_tokens_est": 0,
        "decision": "",
        "blocked": False,
        "updated_input": False,
        "fired": False,
        "quick_exit": True,
        "silent": not out and not err,
    }


def _run_one(script_name, payload, payload_text=None):
    """Run scripts/<script_name> main() in-process. Returns (exit_code, stdout, stderr)."""
    path = os.path.join(SCRIPTS_DIR, script_name)
    if SCRIPTS_DIR not in sys.path:
        sys.path.append(SCRIPTS_DIR)
    spec = importlib.util.spec_from_file_location('hookmod_' + script_name.replace('-', '_'), path)
    mod = importlib.util.module_from_spec(spec)
    if payload_text is None:
        payload_text = json.dumps(payload)
    stdin_buf = io.StringIO(payload_text)
    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    saved = (sys.stdin, sys.stdout, sys.stderr, sys.argv)
    sys.stdin, sys.stdout, sys.stderr = stdin_buf, stdout_buf, stderr_buf
    sys.argv = [script_name]
    code = 0
    global _RUN_DEPTH
    _RUN_DEPTH += 1
    try:
        spec.loader.exec_module(mod)
        if hasattr(mod, 'main'):
            mod.main()
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code in (None, '') else 1)
    except Exception:
        import traceback
        traceback.print_exc(file=sys.stderr)
        code = 0  # fail-open, same policy as the scripts themselves
    finally:
        _RUN_DEPTH -= 1
        sys.stdin, sys.stdout, sys.stderr, sys.argv = saved
    return code, stdout_buf.getvalue(), stderr_buf.getvalue()


def run(script_names, payload, event=None, payload_state=None):
    """Run scripts in order, merge hook output, print result. Returns exit code.

    `event` is the runner's statically registered hook event (e.g.
    'PreToolUse'); used as fallback when the payload omits
    hook_event_name, so a synthesized hookSpecificOutput still carries a
    valid hookEventName (the CLI rejects it otherwise)."""
    _normalize_wtp(payload)
    merged = {}
    contexts = []
    updated_input = {}
    blocked = None
    final_code = 0
    t0 = time.time()
    timings = {}
    script_stats = {}
    entry_point = os.path.basename(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    if payload_state is None:
        payload_state = "empty_or_invalid" if not payload else "ok"
    payload_meta = _payload_cost_meta(payload, payload_state)
    # Every child still executes as a fresh module with its own stdin stream,
    # but the immutable payload only needs one serialization per batch. Large
    # PostToolUse outputs previously paid this cost once per child.
    payload_text = json.dumps(payload)
    payload_meta["payload_chars"] = len(payload_text)
    for name in script_names:
        ts = time.time()
        code, out, err = _run_one(name, payload, payload_text)
        ms = int((time.time() - ts) * 1000)
        timings[name] = ms
        stat = _new_script_stat(ms, code, out, err)
        script_stats[name] = stat
        # Slow scripts are observable via the timings_ms metric below. Do NOT
        # warn on stderr: under `fail_closed: true` the CLI treats hook stderr
        # as failure and rejects the tool call (audit-2026-11-12 #544).
        if ms > SLOW_SCRIPT_MS and os.environ.get("DEVIN_HOOKRUN_DEBUG"):
            sys.stderr.write(
                f"[hookrun] slow script {name}: {ms}ms\n")
        # Same rule as the slow-script note above: child stderr (incl.
        # crash tracebacks) must not reach the hook's stderr under
        # fail_closed, or the CLI rejects the tool call.
        if err and os.environ.get("DEVIN_HOOKRUN_DEBUG"):
            sys.stderr.write(err)
        if code == 2 and final_code != 2:
            final_code = 2
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                if os.environ.get("DEVIN_HOOKRUN_DEBUG"):
                    sys.stderr.write('[{}] {}\n'.format(name, line))
                continue
            if not isinstance(obj, dict):
                continue
            stat['json_lines'] += 1
            if 'decision' in obj:
                stat['decision'] = str(obj.get('decision') or '')
                stat['blocked'] = (
                    stat['blocked'] or obj.get('decision') == 'block')
                stat['fired'] = True
            if obj.get('decision') == 'block' and blocked is None:
                blocked = obj
            elif 'decision' in obj and 'decision' not in merged:
                merged['decision'] = obj['decision']
                if 'reason' in obj:
                    merged['reason'] = obj.get('reason', '')
            hso = obj.get('hookSpecificOutput')
            if isinstance(hso, dict):
                stat['fired'] = True
                ctx = hso.get('additionalContext')
                if ctx:
                    ctx_text = str(ctx)
                    contexts.append(ctx_text)
                    stat['context_chars'] += len(ctx_text)
                    stat['context_bytes'] += _utf8_len(ctx_text)
                ui = hso.get('updatedInput')
                if isinstance(ui, dict):
                    stat['updated_input'] = True
                    updated_input.update(ui)
                for k, v in hso.items():
                    if k not in ('additionalContext', 'updatedInput'):
                        merged.setdefault('hookSpecificOutput', {})[k] = v
        if code == 2:
            stat['blocked'] = True
            stat['fired'] = True
        if stat['context_chars']:
            stat['context_tokens_est'] = (stat['context_chars'] + 3) // 4
        stat['quick_exit'] = not stat['fired']
    if (blocked is not None or final_code == 2) and \
            payload.get('tool_name') == 'write_to_process':
        # The denied keystrokes are still on the real input line.
        wtp_reject(payload)
    result = {}
    if blocked is not None:
        result = blocked
    elif merged.get('decision'):
        result['decision'] = merged['decision']
        if merged.get('reason'):
            result['reason'] = merged['reason']
    hso_out = dict(merged.get('hookSpecificOutput', {}))
    if contexts:
        hso_out['additionalContext'] = '\n\n'.join(contexts)
    if updated_input:
        hso_out['updatedInput'] = updated_input
    if hso_out:
        # The CLI rejects hookSpecificOutput without hookEventName (parse
        # fail -> the whole hook call "fails" -> fail_closed blocks the
        # tool call with an opaque error). Synthesize it from the payload
        # when no child emitted one (C84).
        if 'hookEventName' not in hso_out:
            ev = (payload.get('hook_event_name')
                  or payload.get('hookEventName') or event)
            if ev:
                hso_out['hookEventName'] = ev
        result['hookSpecificOutput'] = hso_out
    if result:
        print(json.dumps(result))
    rc = 2 if blocked is not None or final_code == 2 else 0
    emit_metric(
        'hookrun',
        cost_schema=1,
        entry_point=entry_point,
        nested=_RUN_DEPTH > 0,
        runner_event=event or '',
        hook_event=payload.get('hook_event_name') or event or '',
        scripts=','.join(script_names),
        duration_ms=int((time.time() - t0) * 1000),
        exit_code=rc,
        timings_ms=timings,
        script_stats=script_stats,
        payload_meta=payload_meta,
        context_chars=sum(s['context_chars'] for s in script_stats.values()),
        context_bytes=sum(s['context_bytes'] for s in script_stats.values()),
        context_tokens_est=sum(
            s['context_tokens_est'] for s in script_stats.values()),
        active_scripts=sum(1 for s in script_stats.values() if s['fired']),
        quick_exit_scripts=sum(
            1 for s in script_stats.values() if s['quick_exit']),
        entry_quick_exit=all(
            s['quick_exit'] for s in script_stats.values()) if script_stats else True,
    )
    return rc


def main(script_names, event=None):
    payload_state = "ok"
    try:
        _recfg = getattr(sys.stdin, "reconfigure", None)
        if _recfg:
            try:
                _recfg(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError, ValueError):
        payload = {}
        payload_state = "invalid_json"
    if not isinstance(payload, dict):
        payload = {}
        payload_state = "non_dict_payload"
    elif not payload and payload_state == "ok":
        payload_state = "empty"
    sys.exit(run(script_names, payload, event=event,
                 payload_state=payload_state))


if __name__ == '__main__':
    sys.exit('usage: import _hookrun from a consolidated hook script (see pre-exec-guard.py)')
