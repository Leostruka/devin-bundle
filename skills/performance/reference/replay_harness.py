#!/usr/bin/env python3
"""Minimal record/replay verification harness for deterministic functions.

The harness records JSON-plain input/output pairs to JSONL, replays them
through a candidate implementation, and optionally times candidate and
control implementations in interleaved rounds. It is stdlib-only and scoped
to deterministic functions whose inputs, outputs, and kwargs are JSON data
(null, booleans, numbers, strings, arrays, and objects with string keys).
Tuples, sets, byte strings, non-finite floats, state, randomness, and side
effects are intentionally out of scope.

Library use:

    from replay_harness import capture

    @capture("calls.jsonl")
    def baseline(values):
        ...

CLI use:

    python replay_harness.py record mymod:baseline calls.jsonl \
        --case '{"args": [[1, 2]], "kwargs": {}}'
    python replay_harness.py replay mymod:candidate calls.jsonl \
        --control mymod:baseline --runs 7 --report replay-report.json

Replay exits 0 when behavior matches and timing evidence is sensitive enough
to exclude the material slowdown margin, 1 for behavior mismatches, timing
errors, or genuine slowdowns, and 3 when timing evidence is inconclusive.
"""

import argparse
import copy
import functools
import hashlib
import importlib
import importlib.util
import json
import math
import operator
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

FORMAT = "replay-harness-v1"
REPORT_FORMAT = "replay-harness-report-v1"
SLOWER_RATIO_MARGIN = 1.05
SLOWER_NOISE_MULTIPLIER = 2.0
MIN_NOISE_RUNS = 5
TIMER_RESOLUTION_MULTIPLIER = 2.0


class ReplayError(ValueError):
    """User-correctable record/replay harness error."""


def _plain(value, path="$"):
    """Return `value` normalized as strict JSON-plain data, or raise."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise TypeError(f"{path}: non-finite floats cannot be replayed")
        return value
    if isinstance(value, list):
        return [_plain(item, f"{path}[{idx}]")
                for idx, item in enumerate(value)]
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path}: object keys must be strings")
            out[key] = _plain(item, f"{path}.{key}")
        return out
    raise TypeError(
        f"{path}: unsupported type {type(value).__name__}; "
        "use JSON plain data")


def _canonical(value):
    """Type-sensitive canonical form for exact replay equality."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _function_name(fn):
    return "{}:{}".format(getattr(fn, "__module__", "unknown"),
                          getattr(fn, "__qualname__", getattr(
                              fn, "__name__", "unknown")))


def append_call(log_path, fn, args, kwargs, output):
    """Append one successful call to `log_path` as canonical JSONL."""
    record = {
        "format": FORMAT,
        "function": _function_name(fn),
        "args": _plain(list(args), "$.args"),
        "kwargs": _plain(dict(kwargs), "$.kwargs"),
        "output": _plain(output, "$.output"),
    }
    line = json.dumps(record, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    return record


def capture(log_path):
    """Decorator recording each successful call to JSONL.

    Exceptions are deliberately not recorded: the gate compares successful
    deterministic input/output pairs, not exception or state machine behavior.
    """
    def decorate(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            # Normalize inputs before invocation so an in-place mutation cannot
            # rewrite the recorded input. Unsupported non-JSON data fails fast.
            recorded_args = _plain(list(args), "$.args")
            recorded_kwargs = _plain(dict(kwargs), "$.kwargs")
            output = fn(*args, **kwargs)
            append_call(log_path, fn, recorded_args, recorded_kwargs, output)
            return output
        return wrapper
    return decorate


def _validate_record(record, source):
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise ReplayError(f"{source}: not a {FORMAT} record")
    if "args" not in record or "kwargs" not in record or "output" not in record:
        raise ReplayError(f"{source}: record missing args, kwargs, or output")
    try:
        args = _plain(record["args"], "$.args")
        kwargs = _plain(record["kwargs"], "$.kwargs")
        output = _plain(record["output"], "$.output")
    except TypeError as exc:
        raise ReplayError(f"{source}: {exc}") from exc
    if not isinstance(args, list) or not isinstance(kwargs, dict):
        raise ReplayError(f"{source}: args must be an array and kwargs an object")
    return {
        "format": FORMAT,
        "function": str(record.get("function", "unknown")),
        "args": args,
        "kwargs": kwargs,
        "output": output,
    }


def read_records(log_path):
    """Read and validate a JSONL call log."""
    records = []
    path = Path(log_path)
    with open(path, "r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, 1):
            if not line.strip():
                continue
            source = f"{path}:{lineno}"
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ReplayError(f"{source}: invalid JSON: {exc}") from exc
            records.append(_validate_record(raw, source))
    if not records:
        raise ReplayError(f"{path}: no recorded calls")
    return records


def time_interleaved(control, candidate, args, kwargs, *, runs=5, warmup=1,
                     clock=None):
    """Median timing with control and candidate interleaved every round.

    Round order alternates to reduce ordering bias. Each invocation receives
    a deep copy of the recorded plain-data inputs. The paired residual is
    `candidate_ms - control_ms` within the same round.
    """
    clock = clock or time.perf_counter
    runs = operator.index(runs)
    warmup = operator.index(warmup)
    if runs < 1 or warmup < 0:
        raise ReplayError("runs must be >= 1 and warmup must be >= 0")

    implementations = (("control", control), ("candidate", candidate))

    def invoke(fn):
        local_args = copy.deepcopy(args)
        local_kwargs = copy.deepcopy(kwargs)
        start = clock()
        fn(*local_args, **local_kwargs)
        stop = clock()
        return max(0.0, (stop - start) * 1000.0)

    for round_index in range(warmup):
        ordered = implementations if round_index % 2 == 0 else tuple(
            reversed(implementations))
        for _, fn in ordered:
            invoke(fn)

    rounds = []
    for round_index in range(runs):
        ordered = implementations if round_index % 2 == 0 else tuple(
            reversed(implementations))
        elapsed = {}
        for name, fn in ordered:
            elapsed[name] = invoke(fn)
        rounds.append({
            "round": round_index + 1,
            "control_ms": elapsed["control"],
            "candidate_ms": elapsed["candidate"],
            "residual_ms": elapsed["candidate"] - elapsed["control"],
        })

    control_samples = [row["control_ms"] for row in rounds]
    candidate_samples = [row["candidate_ms"] for row in rounds]
    residuals = [row["residual_ms"] for row in rounds]
    control_median = statistics.median(control_samples)
    candidate_median = statistics.median(candidate_samples)
    speedup = (control_median / candidate_median
               if candidate_median > 0 else None)
    return {
        "runs": runs,
        "warmup": warmup,
        "control_median_ms": control_median,
        "candidate_median_ms": candidate_median,
        "median_residual_ms": statistics.median(residuals),
        "speedup": speedup,
        "rounds": rounds,
    }


def _assess_timing_regressions(timings, *, clock_resolution_ms=0.0):
    """Classify per-case timing evidence as pass, slower, or inconclusive.

    A slowdown verdict requires a material excess (five percent) that is also
    resolvable above paired-residual noise and the timer floor. A measurement
    unable to resolve that material effect is inconclusive rather than pass:
    nanosecond-scale functions otherwise turn clock quantization into false
    slowdown verdicts.
    """
    regressions = []
    inconclusive = []
    evaluated_cases = 0
    resolution_floor = max(0.0, float(clock_resolution_ms or 0.0)) \
        * TIMER_RESOLUTION_MULTIPLIER
    for timing in timings:
        rounds = timing.get("rounds")
        if not isinstance(rounds, list) or not rounds:
            continue
        control = [float(row["control_ms"]) for row in rounds]
        candidate = [float(row["candidate_ms"]) for row in rounds]
        residuals = [float(row["residual_ms"]) for row in rounds]
        if not control or not candidate or not residuals:
            continue
        evaluated_cases += 1

        control_mean = statistics.fmean(control)
        candidate_mean = statistics.fmean(candidate)
        center = statistics.median(residuals)
        mean_deviation = statistics.fmean(
            abs(value - center) for value in residuals)
        noise_estimate = 1.2533 * mean_deviation
        noise_threshold = noise_estimate * SLOWER_NOISE_MULTIPLIER
        measurement_floor = max(noise_threshold, resolution_floor)
        material_threshold = control_mean * (SLOWER_RATIO_MARGIN - 1.0)
        excess = candidate_mean - control_mean
        ratio = (candidate_mean / control_mean) if control_mean > 0 else None
        detail = {
            "case": timing.get("case"),
            "control_mean_ms": control_mean,
            "candidate_mean_ms": candidate_mean,
            "mean_ratio": ratio,
            "excess_ms": excess,
            "noise_estimate_ms": noise_estimate,
            "noise_threshold_ms": noise_threshold,
            "measurement_floor_ms": measurement_floor,
            "material_threshold_ms": material_threshold,
            "ratio_threshold_ms": control_mean * SLOWER_RATIO_MARGIN,
        }

        verdict = "pass"
        reason = "no-material-slowdown-detected"
        if len(residuals) < MIN_NOISE_RUNS:
            verdict = "inconclusive"
            reason = "insufficient-runs"
        elif control_mean <= 0:
            verdict = "inconclusive"
            reason = "control-mean-zero"
        elif excess > material_threshold and excess > measurement_floor:
            # slower is evaluated before the floor guard: a large excess
            # resolvable above noise is a genuine slowdown even when the
            # five percent margin itself is below the measurement floor
            # (CI run 47100048969: 700% excess reported inconclusive because
            # the guard fired first - the criterion defines slower exactly
            # by these two conditions, and noise adds variance, not bias)
            verdict = "slower"
            reason = "material-slowdown-above-noise"
        elif material_threshold <= measurement_floor:
            verdict = "inconclusive"
            reason = "material-effect-below-measurement-floor"
        elif excess + measurement_floor >= material_threshold:
            verdict = "inconclusive"
            reason = "noise-or-resolution-overlaps-material-margin"

        if verdict == "slower":
            regressions.append(dict(detail, reason=reason))
        elif verdict == "inconclusive":
            inconclusive.append(dict(detail, reason=reason))

    if regressions:
        status = "fail"
    elif inconclusive:
        status = "inconclusive"
    else:
        status = "pass"
    return {
        "status": status,
        "evaluated_cases": evaluated_cases,
        "regressions": regressions,
        "inconclusive": inconclusive,
        "criterion": {
            "description": (
                "slower only when the candidate excess is material (5%) and "
                "above both twice the paired-residual noise estimate and "
                "twice the timer resolution; timing evidence is inconclusive "
                "when too few rounds, a zero/unusable control scale, or noise/"
                "resolution prevents resolving that material effect"),
            "ratio_margin": SLOWER_RATIO_MARGIN,
            "noise_multiplier": SLOWER_NOISE_MULTIPLIER,
            "min_noise_runs": MIN_NOISE_RUNS,
            "timer_resolution_multiplier": TIMER_RESOLUTION_MULTIPLIER,
            "noise_estimator": (
                "1.2533 * mean absolute deviation of paired per-round "
                "residuals within each case"),
        },
    }


def evaluate_records(candidate, records, *, control=None, runs=5, warmup=1,
                     clock=None, clock_resolution_ms=None):
    """Replay records and return a JSON-serializable report dict."""
    if clock_resolution_ms is None:
        clock_resolution_ms = (
            time.get_clock_info("perf_counter").resolution * 1000.0
            if clock is None else 0.0)
    mismatches = []
    matched = 0
    timings = []
    timing_errors = 0
    for index, record in enumerate(records, 1):
        args = copy.deepcopy(record["args"])
        kwargs = copy.deepcopy(record["kwargs"])
        actual = None
        error = None
        try:
            actual = _plain(candidate(*args, **kwargs), "$.output")
        except Exception as exc:  # Candidate failure is a behavior mismatch.
            error = f"{type(exc).__name__}: {exc}"

        if error is None and _canonical(actual) == _canonical(record["output"]):
            matched += 1
        else:
            mismatch = {"case": index}
            if error is not None:
                mismatch["error"] = error
            else:
                mismatch["expected"] = record["output"]
                mismatch["actual"] = actual
            mismatches.append(mismatch)

        if control is not None and error is None:
            try:
                timing = time_interleaved(
                    control, candidate, record["args"], record["kwargs"],
                    runs=runs, warmup=warmup, clock=clock)
                timing["case"] = index
                timings.append(timing)
            except Exception as exc:
                timing_errors += 1
                timings.append({"case": index,
                                "error": f"{type(exc).__name__}: {exc}"})

    residuals = []
    speedups = []
    for timing in timings:
        if "rounds" not in timing:
            continue
        residuals.extend(row["residual_ms"] for row in timing["rounds"])
        if timing.get("speedup") is not None:
            speedups.append(timing["speedup"])

    summary = {
        "cases": len(records),
        "matched": matched,
        "mismatches": len(mismatches),
        "timing_errors": timing_errors,
    }
    report = {
        "format": REPORT_FORMAT,
        "summary": summary,
        "mismatches": mismatches,
        "semantic_divergences": [],
        "residuals_ms": residuals,
    }
    if control is not None:
        regression_check = _assess_timing_regressions(
            timings, clock_resolution_ms=clock_resolution_ms)
        summary["timing_regressions"] = len(regression_check["regressions"])
        summary["timing_inconclusive"] = len(regression_check["inconclusive"])
        timing_summary = {
            "runs": runs,
            "warmup": warmup,
            "clock_resolution_ms": clock_resolution_ms,
            "per_case": timings,
            "regression_check": regression_check,
        }
        if residuals:
            timing_summary["median_residual_ms"] = statistics.median(residuals)
        if speedups:
            timing_summary["median_speedup"] = statistics.median(speedups)
        report["timing"] = timing_summary
    return report


def write_report(path, report):
    """Write a report artifact, atomically refusing to overwrite existing files."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError as exc:
        raise ReplayError(f"report path already exists: {target}") from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(report, ensure_ascii=False, indent=2,
                                    sort_keys=True, allow_nan=False) + "\n")
    except Exception:
        try:
            target.unlink()
        except OSError:
            pass
        raise


def parse_case(text):
    """Parse a CLI case object: {"args": [...], "kwargs": {...}}."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ReplayError(f"invalid --case JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ReplayError('--case must be an object with "args" and "kwargs"')
    args = payload.get("args", [])
    kwargs = payload.get("kwargs", {})
    try:
        args = _plain(args, "$.args")
        kwargs = _plain(kwargs, "$.kwargs")
    except TypeError as exc:
        raise ReplayError(str(exc)) from exc
    if not isinstance(args, list) or not isinstance(kwargs, dict):
        raise ReplayError('--case "args" must be an array and "kwargs" an object')
    return args, kwargs


def load_function(spec):
    """Load `module:function` or `path/to/file.py:function`."""
    target, sep, qualname = spec.rpartition(":")
    if not sep or not target or not qualname:
        raise ReplayError("function spec must be module:function or file.py:function")
    try:
        if target.endswith(".py") or Path(target).is_file():
            path = Path(target).resolve()
            if not path.is_file():
                raise ReplayError(f"module file not found: {target}")
            digest = hashlib.sha256(
                str(path).encode("utf-8")).hexdigest()[:16]
            module_name = f"replay_harness_target_{digest}"
            module_spec = importlib.util.spec_from_file_location(
                module_name, str(path))
            if module_spec is None or module_spec.loader is None:
                raise ReplayError(f"cannot import module file: {target}")
            module = importlib.util.module_from_spec(module_spec)
            sys.modules[module_name] = module
            module_spec.loader.exec_module(module)
        else:
            module = importlib.import_module(target)
        obj = module
        for part in qualname.split("."):
            if not part or part == "<locals>":
                raise ReplayError(f"invalid function qualname in {spec!r}")
            obj = getattr(obj, part)
    except ReplayError:
        raise
    except Exception as exc:
        raise ReplayError(f"cannot load {spec!r}: {exc}") from exc
    if not callable(obj):
        raise ReplayError(f"{spec!r} does not resolve to a callable")
    return obj


def cmd_record(args):
    fn = load_function(args.target)
    count = 0
    for case_text in args.case:
        call_args, call_kwargs = parse_case(case_text)
        output = fn(*copy.deepcopy(call_args), **copy.deepcopy(call_kwargs))
        append_call(args.log, fn, call_args, call_kwargs, output)
        count += 1
    print(f"recorded {count} call(s) to {args.log}")
    return 0


def cmd_replay(args):
    candidate = load_function(args.target)
    records = read_records(args.log)
    control = load_function(args.control) if args.control else None
    report = evaluate_records(candidate, records, control=control,
                              runs=args.runs, warmup=args.warmup)
    report["log"] = str(args.log)
    report["target"] = args.target
    report["control"] = args.control
    if args.report:
        write_report(args.report, report)

    summary = report["summary"]
    print("replayed {cases} case(s): {matched} matched, {mismatches} mismatch(es)".format(
        **summary))
    if "timing" in report and "median_residual_ms" in report["timing"]:
        speedup = report["timing"].get("median_speedup")
        speedup_text = "n/a" if speedup is None else f"{speedup:.3f}x"
        print("median residual: {:.6f} ms; median speedup: {}".format(
            report["timing"]["median_residual_ms"], speedup_text))
    if summary["timing_errors"]:
        print("timing errors: {}".format(summary["timing_errors"]))
    if summary.get("timing_regressions"):
        print("slower candidate case(s): {}".format(
            summary["timing_regressions"]))
    if summary.get("timing_inconclusive"):
        print("inconclusive timing case(s): {}".format(
            summary["timing_inconclusive"]))
    if args.report:
        print(f"report artifact: {args.report}")
    if (summary["mismatches"] or summary["timing_errors"]
            or summary.get("timing_regressions")):
        return 1
    if summary.get("timing_inconclusive"):
        return 3
    return 0


def _demo_scores(values):
    ordered = sorted(values)
    return {
        "count": len(values),
        "total": sum(values),
        "maximum": ordered[-1] if ordered else None,
        "ordered": ordered,
    }


def _demo_scores_injected(values):
    result = _demo_scores(values)
    if values:
        result["total"] += 1
    return result


def _selftest(inject_diff=False):
    """Exercise recording, clean replay, and injected-diff detection."""
    cases = [[], [0], [-2, 7, 7, 3], [1.5, 2.5], list(range(10))]
    with tempfile.TemporaryDirectory(prefix="replay-harness-") as tmp:
        log = Path(tmp) / "calls.jsonl"
        for values in cases:
            append_call(log, _demo_scores, [values], {}, _demo_scores(values))
        records = read_records(log)
        candidate = _demo_scores_injected if inject_diff else _demo_scores
        report = evaluate_records(candidate, records, control=_demo_scores,
                                  runs=3, warmup=1)
        clean_path = Path(tmp) / "clean-report.json"
        write_report(clean_path, report)
        mismatches = report["summary"]["mismatches"]

        if inject_diff:
            if mismatches:
                print(f"selftest injected diff: detected {mismatches} mismatch(es)")
                return 1
            print("selftest injected diff: not detected")
            return 0

        if mismatches:
            print(f"selftest clean replay: unexpected {mismatches} mismatch(es)")
            return 1
        injected_report = evaluate_records(
            _demo_scores_injected, records, control=_demo_scores,
            runs=3, warmup=1)
        injected_path = Path(tmp) / "injected-report.json"
        write_report(injected_path, injected_report)
        injected_mismatches = injected_report["summary"]["mismatches"]
        if not injected_mismatches:
            print("selftest injected-diff probe: not detected")
            return 1
        print("selftest clean replay: ok")
        print(f"selftest injected-diff probe: detected {injected_mismatches} mismatch(es)")
        print("selftest ok")
        return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Record/replay behavior gate for deterministic JSON-data functions.")
    parser.add_argument("--selftest", action="store_true",
                        help="run the bundled clean-replay and diff-detection selftest")
    parser.add_argument("--inject-diff", action="store_true",
                        help="with --selftest, replay the mutated demo and exit non-zero")
    parser.add_argument("--selftest-inject-diff", action="store_true",
                        help="alias for --selftest --inject-diff")
    subparsers = parser.add_subparsers(dest="command")

    record = subparsers.add_parser(
        "record", help="invoke a function and append captured calls to JSONL")
    record.add_argument("target", help="module:function or file.py:function")
    record.add_argument("log", help="JSONL call log to append")
    record.add_argument(
        "--case", action="append", required=True,
        help='JSON object like {"args": [1], "kwargs": {}}; repeatable')
    record.set_defaults(handler=cmd_record)

    replay = subparsers.add_parser(
        "replay", help="diff recorded outputs against a candidate implementation")
    replay.add_argument("target", help="candidate module:function or file.py:function")
    replay.add_argument("log", help="JSONL call log to replay")
    replay.add_argument("--control",
                        help="control module:function or file.py:function for interleaved timing")
    replay.add_argument("--runs", type=int, default=5,
                        help="timed rounds per case (default: 5)")
    replay.add_argument("--warmup", type=int, default=1,
                        help="warmup rounds per case (default: 1)")
    replay.add_argument("--report", help="write report artifact JSON; must not exist")
    replay.set_defaults(handler=cmd_replay)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.selftest_inject_diff:
        args.selftest = True
        args.inject_diff = True
    if args.inject_diff and not args.selftest:
        parser.error("--inject-diff requires --selftest")
    if args.selftest:
        return _selftest(inject_diff=args.inject_diff)
    if not hasattr(args, "handler"):
        parser.error("a command is required unless --selftest is used")
    try:
        return args.handler(args)
    except (OSError, TypeError, ReplayError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
