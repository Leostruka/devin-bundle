#!/usr/bin/env python3
"""ratchet-gate - opt-in monotonic budgets for legacy violation metrics.

Config: `.devin/ratchets.json` (see .devin/docs/RATCHET-GATE.md). Metrics
compare a current numeric measurement with a recorded baseline. `decrease`
means lower is better; `increase` means higher is better.

Modes:
  --check    compare only (default); never writes the config
  --update   write improved baselines only; never writes regressions
  --refresh  write current measurements as baselines, including regressions

Exit 0 pass, 1 ratchet failure or missing baseline, 2 config/collector/write
error. Stdout is an envelope-v2 JSON object; `{"ok": false}` never exits 0.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("ratchet-gate")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_CONFIG = Path(".devin") / "ratchets.json"
DEFAULT_LEDGER = Path(".devin") / "ledgers" / "ratchet-gate.jsonl"
NUMBER_RE = re.compile(r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)")
RESULT_KEYS = ("improved", "unchanged", "worsened", "missing_baseline", "error")


def _is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _clean_num(value):
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _error_payload(message, **extra):
    payload = {"ok": False, "status": "error", "error": message}
    payload.update(extra)
    return payload


def _emit(payload):
    print(_dumps(payload, indent=1, ensure_ascii=False))


def _load_config(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, ["config not found: " + str(path)]
    except (OSError, ValueError) as exc:
        return None, ["config unreadable or invalid JSON: " + str(exc)]
    if not isinstance(data, dict):
        return None, ["config root must be a JSON object"]
    errors = []
    if data.get("version") != 1:
        errors.append("config version must be 1")
    metrics = data.get("metrics")
    if not isinstance(metrics, list):
        errors.append("config metrics must be a list")
        return data, errors

    names = set()
    for index, metric in enumerate(metrics):
        label = "metrics[{}]".format(index)
        if not isinstance(metric, dict):
            errors.append(label + " must be an object")
            continue
        name = metric.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(label + ".name must be a non-empty string")
        elif name in names:
            errors.append(label + ".name duplicates another metric")
        else:
            names.add(name)

        direction = metric.get("direction")
        if direction not in ("decrease", "increase"):
            errors.append(label + ".direction must be decrease or increase")
        owner = metric.get("owner")
        if not isinstance(owner, str) or not owner.strip():
            errors.append(label + ".owner must be a non-empty string")
        baseline = metric.get("baseline")
        if baseline is not None and not _is_number(baseline):
            errors.append(label + ".baseline must be a finite number or null")

        collector = metric.get("collector")
        if collector == "file-lines":
            if not isinstance(metric.get("path"), str) or not metric.get("path"):
                errors.append(label + ".path is required for file-lines")
        elif collector == "command":
            command = metric.get("command")
            command_ok = isinstance(command, str) and bool(command.strip())
            if isinstance(command, list):
                command_ok = bool(command) and all(
                    isinstance(part, str) and part for part in command)
            if not command_ok:
                errors.append(label + ".command must be a non-empty string or string list")
            timeout = metric.get("timeout_seconds", 30)
            if not _is_number(timeout) or timeout <= 0:
                errors.append(label + ".timeout_seconds must be positive")
        else:
            errors.append(label + ".collector must be file-lines or command")
    return data, errors


def _measure_file_lines(root, metric):
    raw_path = metric["path"]
    path = Path(raw_path)
    if not path.is_absolute():
        path = root / path
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return sum(1 for _ in handle), ""
    except OSError as exc:
        return None, "file-lines failed for {}: {}".format(raw_path, exc)


def _parse_number(text):
    value = text.strip()
    if not NUMBER_RE.fullmatch(value):
        return None
    if "." in value:
        return float(value)
    return int(value)


def _measure_command(root, metric):
    command = metric["command"]
    timeout = metric.get("timeout_seconds", 30)
    try:
        proc = subprocess.run(
            command,
            shell=isinstance(command, str),
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "command timed out after {} seconds".format(timeout)
    except OSError as exc:
        return None, "command failed to start: " + str(exc)
    if proc.returncode != 0:
        return None, "command exited {}".format(proc.returncode)
    value = _parse_number(proc.stdout)
    if value is None:
        return None, "command stdout must be one numeric literal"
    return value, ""


def _compare(direction, current, baseline):
    if baseline is None:
        return "missing_baseline"
    if direction == "decrease":
        if current > baseline:
            return "worsened"
        if current < baseline:
            return "improved"
        return "unchanged"
    if current < baseline:
        return "worsened"
    if current > baseline:
        return "improved"
    return "unchanged"


def _measure_metrics(config, root):
    rows = []
    for index, metric in enumerate(config.get("metrics", [])):
        if not isinstance(metric, dict):
            continue
        collector = metric.get("collector")
        if collector == "file-lines":
            current, error = _measure_file_lines(root, metric)
        elif collector == "command":
            current, error = _measure_command(root, metric)
        else:
            current, error = None, "unknown collector"

        baseline = metric.get("baseline")
        row = {
            "index": index,
            "name": metric.get("name", "metrics[{}]".format(index)),
            "owner": metric.get("owner", ""),
            "collector": collector,
            "direction": metric.get("direction", ""),
            "baseline": _clean_num(baseline) if _is_number(baseline) else None,
            "current": _clean_num(current) if current is not None else None,
            "delta": None,
            "result": "error" if error else "unchanged",
            "baseline_updated": False,
        }
        if _is_number(baseline) and current is not None:
            row["delta"] = _clean_num(current - baseline)
        if error:
            row["error"] = error
        else:
            row["result"] = _compare(row["direction"], current, baseline)
        rows.append(row)
    return rows


def _summary(rows):
    summary = {"total": len(rows), "baselines_updated": 0}
    for key in RESULT_KEYS:
        summary[key] = 0
    for row in rows:
        summary[row["result"]] += 1
        if row.get("baseline_updated"):
            summary["baselines_updated"] += 1
    return summary


def _write_config(path, data):
    temp = path.with_name(path.name + ".tmp")
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def _append_ledger(path, entry):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _ledger_row(row, old, new, changed):
    return {
        "metric": row["name"],
        "owner": row["owner"],
        "direction": row["direction"],
        "old_baseline": _clean_num(old) if _is_number(old) else None,
        "new_baseline": _clean_num(new) if _is_number(new) else None,
        "changed": changed,
    }


def _apply_mode(config, rows, mode):
    changed = False
    entries = []
    for row in rows:
        if row["result"] == "error":
            continue
        metric = config["metrics"][row["index"]]
        old = metric.get("baseline")
        current = row["current"]
        write = False
        if mode == "update" and row["result"] == "improved":
            write = True
        elif mode == "refresh" and old != current:
            write = True
        if write:
            metric["baseline"] = current
            row["baseline_updated"] = True
            row["new_baseline"] = _clean_num(current)
            changed = True
        if mode == "refresh" or write:
            entries.append(_ledger_row(row, old, current, write))
    return changed, entries


def _persist(config_path, ledger_path, config, mode, changed, entries):
    if mode == "update" and not entries:
        return ""
    try:
        original = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        return "baseline config unreadable before persistence: " + str(exc)
    try:
        if changed:
            _write_config(config_path, config)
        ledger_entry = {
            "event": "ratchet_baseline_update",
            "t": int(time.time()),
            "mode": mode,
            "config": str(config_path),
            "entries": entries,
        }
        _append_ledger(ledger_path, ledger_entry)
    except OSError as exc:
        if changed:
            try:
                config_path.write_text(original, encoding="utf-8")
            except OSError:
                return "baseline write/ledger failed; config rollback also failed: " + str(exc)
        return "baseline persistence failed: " + str(exc)
    return ""


def _payload(config_path, root, mode, rows, status, error=""):
    payload = {
        "ok": status == "pass",
        "status": status,
        "mode": mode,
        "config": str(config_path),
        "root": str(root),
        "summary": _summary(rows),
        "metrics": rows,
    }
    if error:
        payload["error"] = error
    for row in payload["metrics"]:
        row.pop("index", None)
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check or update monotonic legacy-violation baselines")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG),
                        help="ratchet config path (default: .devin/ratchets.json)")
    parser.add_argument("--root", default=".",
                        help="project root for relative paths and commands")
    parser.add_argument("--ledger", default=None,
                        help="audit ledger path (default: ROOT/.devin/ledgers/ratchet-gate.jsonl)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true",
                       help="compare only; never write (default)")
    modes.add_argument("--update", action="store_true",
                       help="write improved baselines only")
    modes.add_argument("--refresh", action="store_true",
                       help="re-baseline all metrics to current measurements")
    args = parser.parse_args(argv)

    mode = "check"
    if args.update:
        mode = "update"
    elif args.refresh:
        mode = "refresh"

    root = Path(args.root).resolve()
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = root / config_path
    ledger_path = (Path(args.ledger) if args.ledger else root / DEFAULT_LEDGER)
    if not ledger_path.is_absolute():
        ledger_path = root / ledger_path

    if not root.is_dir():
        payload = _error_payload("root is not a directory: " + str(root))
        _emit(payload)
        return 2

    config, errors = _load_config(config_path)
    if errors:
        payload = _error_payload("invalid ratchet config", errors=errors,
                                 config=str(config_path))
        _emit(payload)
        return 2

    rows = _measure_metrics(config, root)
    measurement_errors = any(row["result"] == "error" for row in rows)

    persist_error = ""
    if not measurement_errors and mode in ("update", "refresh"):
        changed, entries = _apply_mode(config, rows, mode)
        persist_error = _persist(
            config_path, ledger_path, config, mode, changed, entries)
        # Rows were compared against the pre-write baseline; that is the value
        # consumers need. new_baseline separately records any write.

    if persist_error or measurement_errors:
        status = "error"
        exit_code = 2
        error = persist_error
        if measurement_errors:
            error = "one or more collectors failed"
    elif mode == "refresh":
        status = "pass"
        exit_code = 0
        error = ""
    elif any(row["result"] in ("worsened", "missing_baseline") for row in rows):
        status = "fail"
        exit_code = 1
        error = "ratchet regression or missing baseline"
    else:
        status = "pass"
        exit_code = 0
        error = ""

    payload = _payload(config_path, root, mode, rows, status, error)
    _emit(payload)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
