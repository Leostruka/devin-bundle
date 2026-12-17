"""Performance regression for silent-error-review's large-output scan."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_review_module():
    spec = importlib.util.spec_from_file_location(
        "silent_error_review", ROOT / "scripts" / "silent-error-review.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_error_indicator_hint_table_is_aligned():
    module = _load_review_module()
    assert len(module.ERROR_INDICATORS) == len(module._ERROR_INDICATOR_HINTS)


def _count_error_indicator_searches(module, output):
    counts = {}
    for pattern in module.ERROR_INDICATORS:
        original = pattern.search
        key = pattern.pattern
        counts[key] = 0

        def counting_search(text, original=original, key=key):
            counts[key] += 1
            return original(text)

        pattern.search = counting_search
    result = module.error_signal(output)
    return result, sum(counts.values())


def test_benign_error_keyword_large_output_scan_is_bounded():
    """A benign keyword must not cause regex fanout over every clean line."""
    line = (
        "2026-12-16T14:00:00 INFO worker completed step "
        "abcdefghijklmnopqrstuvwxyz 0123456789\n"
    )
    output = "error handling policy documented here\n" + (line * 15000)[:262144]
    module = _load_review_module()
    result, searches = _count_error_indicator_searches(module, output)
    assert result == ""
    line_count = len(output.splitlines())
    naive_fanout = line_count * len(module.ERROR_INDICATORS)
    assert searches * 10 < naive_fanout, (
        f"benign scan used {searches} indicator searches; naive fanout "
        f"would use {naive_fanout}")

    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "exec",
        "tool_input": {"command": "probe"},
        "tool_response": {"success": True, "output": output, "error": None},
        "session_id": "perf",
    }
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "silent-error-review.py")],
        input=json.dumps(payload),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == ""


def test_benign_hint_output_short_circuits_before_full_signal_scan():
    line = "worker completed step without diagnostic vocabulary\n"
    output = "error handling policy documented here\n" + line * 2000
    module = _load_review_module()
    calls = []
    original = module.signal_lines

    def counting_signal_lines(*args, **kwargs):
        calls.append((args, kwargs))
        return original(*args, **kwargs)

    module.signal_lines = counting_signal_lines
    try:
        result = module.error_signal(output)
    finally:
        module.signal_lines = original
    assert result == ""
    assert calls == []


def test_active_indicator_pairs_drop_impossible_error_families():
    module = _load_review_module()
    text = "worker log\n================ 1 failed, 2 passed ================\n"
    occurrences = module._error_hint_occurrences(text.lower())
    pairs = module._active_error_indicator_pairs(occurrences)
    assert 0 < len(pairs) < len(module.ERROR_INDICATORS)
    assert module._matching_error_indicators(
        "plain clean line", indicator_pairs=pairs) == []
    assert module._matching_error_indicators(
        "1 failed", indicator_pairs=pairs)
