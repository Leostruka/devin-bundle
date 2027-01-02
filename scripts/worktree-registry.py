#!/usr/bin/env python3
"""worktree-registry - machine-readable lifecycle state for worktree lanes.

State lives in `.devin/scratch/worktree-registry.json` under the target
project root. It is runtime state, not a distributable artifact.

Commands:
  record   upsert one lane and append a factory/orchestrator transition event
  inspect  correlate registry lanes with `git worktree list --porcelain`
  check    validate branch occupancy, dirty state, and lifecycle metadata

Compatibility form: `--check --strict --json` is accepted as a top-level
alias for `check --strict --json`.

Lane schema fields: path, branch, base, owner, contract, status, dirty,
handoff, cleanup_protection, restore_ref. Canonical statuses are
registered, active, in-progress, handoff, blocked, landed, and retired.
In-progress lanes are cleanup-protected by default; use
--no-cleanup-protection only when deliberately recording unprotected state.

JSON output uses the envelope-v2 stamp. Any `{"ok": false}` response exits
non-zero. Inspection is report-only; this tool never removes a worktree or
branch and never performs automatic cleanup.
"""
import argparse
import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("worktree-registry")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REGISTRY_REL = Path(".devin") / "scratch" / "worktree-registry.json"
REGISTRY_VERSION = 1
GIT_TIMEOUT_SECONDS = 15

STATUSES = (
    "registered",
    "active",
    "in-progress",
    "handoff",
    "blocked",
    "landed",
    "retired",
)
PROTECTED_STATUSES = frozenset(("in-progress", "handoff", "blocked"))
ACTIVE_WORKTREE_STATUSES = frozenset(
    ("active", "in-progress", "handoff", "blocked"))
STRING_FIELDS = (
    "path",
    "branch",
    "base",
    "owner",
    "contract",
    "status",
    "handoff",
    "restore_ref",
)
REQUIRED_FIELDS = STRING_FIELDS + ("dirty", "cleanup_protection")
FIELD_DEFAULTS = {
    "path": "",
    "branch": "",
    "base": "",
    "owner": "",
    "contract": "",
    "status": "",
    "dirty": None,
    "handoff": "",
    "cleanup_protection": False,
    "restore_ref": "",
}


# ---------------------------------------------------------------------------
# Output and basic filesystem helpers


def _emit(payload):
    print(_dumps(payload, indent=1, ensure_ascii=False))


def _error_payload(message, **extra):
    payload = {"ok": False, "status": "error", "error": message}
    payload.update(extra)
    return payload


def _emit_error(message, **extra):
    _emit(_error_payload(message, **extra))


def _run_git(root, args):
    try:
        proc = subprocess.run(
            ["git", "-C", str(root)] + list(args),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return None, "git command timed out after {} seconds".format(
            GIT_TIMEOUT_SECONDS)
    except OSError as exc:
        return None, "git command failed to start: " + str(exc)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        if not detail:
            detail = "git exited {}".format(proc.returncode)
        return None, detail
    return proc.stdout, ""


def _real_key(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(str(path))))


def _resolve_lane_path(root, raw_path):
    path = Path(raw_path)
    if not path.is_absolute():
        path = root / path
    return path


def _path_key(root, raw_path):
    if not raw_path:
        return ""
    return _real_key(_resolve_lane_path(root, raw_path))


def _short_branch(branch):
    if not isinstance(branch, str):
        return ""
    branch = branch.strip()
    prefix = "refs/heads/"
    if branch.startswith(prefix):
        branch = branch[len(prefix):]
    return branch


def _registry_path(root, raw):
    if raw:
        path = Path(raw)
    else:
        path = root / REGISTRY_REL
    if not path.is_absolute():
        path = root / path
    return path


# ---------------------------------------------------------------------------
# Registry persistence


def _empty_registry():
    return {"version": REGISTRY_VERSION, "lanes": []}


def _load_registry(path):
    if not path.exists():
        return _empty_registry(), ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, "registry unreadable or invalid JSON: " + str(exc)
    if not isinstance(data, dict):
        return None, "registry root must be a JSON object"
    if data.get("version") != REGISTRY_VERSION:
        return None, "registry version must be {}".format(REGISTRY_VERSION)
    if not isinstance(data.get("lanes"), list):
        return None, "registry lanes must be a list"
    return data, ""


def _write_registry(path, data):
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name("{}.{}.{}.tmp".format(
            path.name, os.getpid(), time.time_ns()))
        temp.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        temp.replace(path)
    except OSError as exc:
        if temp is not None:
            try:
                temp.unlink()
            except OSError:
                pass
        return "registry write failed: " + str(exc)
    return ""


LOCK_STALE_SECONDS = 30.0
LOCK_POLL_SECONDS = 0.02
LOCK_PERMISSION_TIMEOUT = 10.0


def _registry_lock_path(path):
    return path.with_name(path.name + ".lock")


class _RegistryLock:
    """Small cross-platform advisory lock using atomic lockfile creation."""

    def __init__(self, registry_path):
        self.registry_path = Path(registry_path)
        self.lock_path = _registry_lock_path(registry_path)
        self.token = "{}-{}".format(os.getpid(), time.time_ns())
        self.fd = None

    def _lock_matches(self):
        try:
            return self.lock_path.read_text(
                encoding="utf-8", errors="replace").strip() == self.token
        except OSError:
            return False

    def _remove_stale_lock(self):
        try:
            before = self.lock_path.stat()
        except FileNotFoundError:
            return True
        except OSError:
            return False
        age = time.time() - before.st_mtime
        if age < LOCK_STALE_SECONDS:
            return False
        try:
            after = self.lock_path.stat()
            if (after.st_mtime_ns, after.st_size) != (
                    before.st_mtime_ns, before.st_size):
                return False
            self.lock_path.unlink()
            return True
        except FileNotFoundError:
            return True
        except OSError:
            return False

    def acquire(self):
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        permission_error_since = None
        while True:
            try:
                self.fd = os.open(
                    str(self.lock_path),
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            except FileExistsError:
                permission_error_since = None
                self._remove_stale_lock()
                time.sleep(LOCK_POLL_SECONDS)
                continue
            except PermissionError:
                # Windows transient: a lockfile in delete-pending state, or
                # briefly held without share-delete by a concurrent reader,
                # reports EACCES instead of FileExistsError. The window is
                # milliseconds, so treat it as contention. A persistent
                # permission problem does not clear; bound the retry and
                # re-raise instead of spinning forever.
                now = time.monotonic()
                if permission_error_since is None:
                    permission_error_since = now
                if now - permission_error_since > LOCK_PERMISSION_TIMEOUT:
                    raise
                time.sleep(LOCK_POLL_SECONDS)
                continue
            try:
                os.write(self.fd, self.token.encode("utf-8"))
            except OSError:
                os.close(self.fd)
                self.fd = None
                try:
                    self.lock_path.unlink()
                except OSError:
                    pass
                raise
            return self

    def release(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        if self._lock_matches():
            for _attempt in range(5):
                try:
                    self.lock_path.unlink()
                    return
                except FileNotFoundError:
                    return
                except PermissionError:
                    # Same Windows transient as in acquire: a concurrent
                    # reader can briefly hold the lockfile without
                    # share-delete. Retry for a moment, then leave the file
                    # for the stale-lock sweeper; mutual exclusion is never
                    # weakened by a leftover lockfile.
                    time.sleep(LOCK_POLL_SECONDS)

    def __enter__(self):
        return self.acquire()

    def __exit__(self, exc_type, exc, tb):
        self.release()
        return False


@contextlib.contextmanager
def _registry_lock(registry_path):
    lock = _RegistryLock(registry_path)
    lock.acquire()
    try:
        yield lock
    finally:
        lock.release()


# ---------------------------------------------------------------------------
# Git inspection


def _parse_worktree_lines(lines):
    entries = []
    current = None

    def finish():
        nonlocal current
        if current is not None:
            entries.append(current)
            current = None

    for line in lines:
        if line == "":
            finish()
            continue
        if line.startswith("worktree "):
            finish()
            current = {
                "path": os.path.normpath(line[len("worktree "):]),
                "head": "",
                "branch": "",
                "detached": False,
                "locked": False,
                "locked_reason": "",
                "prunable": False,
                "prunable_reason": "",
            }
            continue
        if current is None:
            continue
        if line.startswith("HEAD "):
            current["head"] = line[len("HEAD "):].strip()
        elif line.startswith("branch "):
            current["branch"] = _short_branch(line[len("branch "):])
        elif line == "detached":
            current["detached"] = True
        elif line.startswith("locked"):
            current["locked"] = True
            if len(line) > len("locked"):
                current["locked_reason"] = line[len("locked"):].strip()
        elif line.startswith("prunable"):
            current["prunable"] = True
            if len(line) > len("prunable"):
                current["prunable_reason"] = line[len("prunable"):].strip()
    finish()
    return entries


def _parse_worktree_porcelain_z(data):
    """Parse NUL-terminated `git worktree list --porcelain -z` output."""
    if isinstance(data, bytes):
        text = data.decode("utf-8", errors="surrogateescape")
    else:
        text = str(data)
    return _parse_worktree_lines(text.split("\0"))


def _parse_worktree_porcelain(text):
    """Parse newline porcelain retained for compatibility with captured data."""
    return _parse_worktree_lines(str(text).splitlines())


def _dirty_state(path):
    if not Path(path).is_dir():
        return None, "worktree path is not a directory"
    stdout, error = _run_git(
        path, ["status", "--porcelain=v1", "--untracked-files=normal"])
    if error:
        return None, error
    return bool(stdout.strip()), ""


def _discover_worktrees(root):
    stdout, error = _run_git(root, ["worktree", "list", "--porcelain", "-z"])
    if error:
        return None, error
    entries = _parse_worktree_porcelain_z(stdout)
    root_key = _real_key(root)
    for index, entry in enumerate(entries):
        dirty, dirty_error = _dirty_state(entry["path"])
        entry["dirty"] = dirty
        entry["dirty_error"] = dirty_error
        entry["is_main_worktree"] = index == 0
        entry["is_requested_root"] = _real_key(entry["path"]) == root_key
    return entries, ""


# ---------------------------------------------------------------------------
# Correlation and validation


def _record_errors(record, index):
    label = "lanes[{}]".format(index)
    if not isinstance(record, dict):
        return [label + " must be an object"]
    errors = []
    for field in REQUIRED_FIELDS:
        if field not in record:
            errors.append(label + "." + field + " is required")
    for field in STRING_FIELDS:
        if field in record and not isinstance(record.get(field), str):
            errors.append(label + "." + field + " must be a string")
    for field in ("path", "branch"):
        if isinstance(record.get(field), str) and not record[field].strip():
            errors.append(label + "." + field + " must be non-empty")
    if "status" in record and isinstance(record.get("status"), str):
        if record["status"] not in STATUSES:
            errors.append(label + ".status is not a canonical lifecycle status")
    if "dirty" in record and record.get("dirty") is not None \
            and not isinstance(record.get("dirty"), bool):
        errors.append(label + ".dirty must be true, false, or null")
    if "cleanup_protection" in record \
            and not isinstance(record.get("cleanup_protection"), bool):
        errors.append(label + ".cleanup_protection must be a boolean")
    if "events" in record and not isinstance(record.get("events"), list):
        errors.append(label + ".events must be a list when present")
    return errors


def _lane_defaults(path):
    lane = dict(FIELD_DEFAULTS)
    lane["path"] = path
    lane["events"] = []
    return lane


def _record_info(root, record, index):
    info = {
        "index": index,
        "record": record,
        "path_key": "",
        "branch": "",
    }
    if isinstance(record, dict):
        raw_path = record.get("path")
        if isinstance(raw_path, str) and raw_path:
            info["path_key"] = _path_key(root, raw_path)
        info["branch"] = _short_branch(record.get("branch", ""))
    return info


def _lane_from_record(root, record, actual, correlation, index):
    lane = _lane_defaults("")
    if isinstance(record, dict):
        for field in FIELD_DEFAULTS:
            if field in record:
                lane[field] = record.get(field)
        lane["events"] = list(record.get("events") or []) \
            if isinstance(record.get("events"), list) else []
        for key in ("created_at", "updated_at"):
            if key in record:
                lane[key] = record[key]
    lane["registry_present"] = True
    lane["record_index"] = index
    lane["correlation"] = correlation
    if actual is None:
        lane["actual"] = {"present": False}
    else:
        lane["actual"] = dict(actual)
        lane["actual"]["present"] = True
    return lane


def _lane_from_actual(actual, correlation):
    lane = _lane_defaults(actual.get("path", ""))
    lane["status"] = "unregistered"
    lane["branch"] = _short_branch(actual.get("branch", ""))
    lane["dirty"] = actual.get("dirty")
    lane["registry_present"] = False
    lane["record_index"] = None
    lane["correlation"] = correlation
    lane["actual"] = dict(actual)
    lane["actual"]["present"] = True
    return lane


def _build_lanes(root, registry, actual_entries):
    records = registry.get("lanes", []) if isinstance(registry, dict) else []
    infos = [_record_info(root, record, index)
             for index, record in enumerate(records)]
    path_map = {}
    branch_map = {}
    for info in infos:
        if info["path_key"]:
            path_map.setdefault(info["path_key"], []).append(info)
        if info["branch"]:
            branch_map.setdefault(info["branch"], []).append(info)

    used = set()
    lanes = []
    for actual in actual_entries:
        actual_key = _real_key(actual.get("path", ""))
        selected = None
        correlation = ""
        candidates = [info for info in path_map.get(actual_key, [])
                      if info["index"] not in used]
        if candidates:
            selected = candidates[0]
            correlation = "path"
        else:
            branch = _short_branch(actual.get("branch", ""))
            candidates = [info for info in branch_map.get(branch, [])
                          if info["index"] not in used] if branch else []
            if len(candidates) == 1:
                selected = candidates[0]
                correlation = "branch"

        if selected is not None:
            used.add(selected["index"])
            lanes.append(_lane_from_record(
                root, selected["record"], actual, correlation,
                selected["index"]))
        else:
            if actual.get("is_main_worktree") or actual.get("is_requested_root"):
                correlation = "unregistered-root"
            else:
                correlation = "unregistered"
            lanes.append(_lane_from_actual(actual, correlation))

    for info in infos:
        if info["index"] in used:
            continue
        lanes.append(_lane_from_record(
            root, info["record"], None, "missing", info["index"]))
    return lanes


def _add_violation(violations, code, severity, message, path="", branch="",
                   lane_index=None):
    row = {
        "code": code,
        "severity": severity,
        "path": path,
        "branch": branch,
        "message": message,
    }
    if lane_index is not None:
        row["record_index"] = lane_index
    violations.append(row)


def _validate_records(root, registry):
    violations = []
    records = registry.get("lanes", []) if isinstance(registry, dict) else []
    typed_records = []
    for index, record in enumerate(records):
        errors = _record_errors(record, index)
        path = record.get("path", "") if isinstance(record, dict) else ""
        branch = _short_branch(record.get("branch", "")) \
            if isinstance(record, dict) else ""
        if errors:
            _add_violation(
                violations, "record-invalid", "error",
                "; ".join(errors), path=path, branch=branch, lane_index=index)
        if isinstance(record, dict):
            typed_records.append((index, record, errors))

    path_groups = {}
    for index, record, errors in typed_records:
        raw_path = record.get("path", "")
        key = _path_key(root, raw_path) if isinstance(raw_path, str) else ""
        if key:
            path_groups.setdefault(key, []).append((index, record))
    for group in path_groups.values():
        if len(group) > 1:
            first = group[0][1]
            _add_violation(
                violations, "duplicate-lane-path", "error",
                "multiple registry records claim the same lane path",
                path=first.get("path", ""), branch=_short_branch(
                    first.get("branch", "")))

    branch_groups = {}
    for index, record, errors in typed_records:
        branch = _short_branch(record.get("branch", ""))
        if branch and record.get("status") != "retired":
            branch_groups.setdefault(branch, []).append((index, record))
    for branch, group in branch_groups.items():
        if len(group) > 1:
            _add_violation(
                violations, "duplicate-branch", "error",
                "branch is claimed by multiple non-retired registry lanes",
                path=group[0][1].get("path", ""), branch=branch)
    return violations


def _validate_git_occupancy(actual_entries):
    violations = []
    branches = {}
    for actual in actual_entries:
        branch = _short_branch(actual.get("branch", ""))
        if branch:
            branches.setdefault(branch, []).append(actual)
    for branch, entries in branches.items():
        if len(entries) > 1:
            _add_violation(
                violations, "duplicate-branch", "error",
                "branch is checked out in multiple actual worktrees",
                path=entries[0].get("path", ""), branch=branch)
    return violations


def _validate_cross_occupancy(root, registry, actual_entries, lanes):
    violations = []
    actual_by_branch = {}
    correlated_actual = {}
    for lane in lanes:
        if lane.get("correlation") in ("path", "branch") \
                and isinstance(lane.get("actual"), dict):
            correlated_actual[lane.get("record_index")] = _real_key(
                lane["actual"].get("path", ""))
    for actual in actual_entries:
        branch = _short_branch(actual.get("branch", ""))
        if branch:
            actual_by_branch.setdefault(branch, []).append(actual)
    records = registry.get("lanes", []) if isinstance(registry, dict) else []
    for index, record in enumerate(records):
        if not isinstance(record, dict) or record.get("status") == "retired":
            continue
        branch = _short_branch(record.get("branch", ""))
        if not branch:
            continue
        record_key = _path_key(root, record.get("path", ""))
        for actual in actual_by_branch.get(branch, []):
            actual_key = _real_key(actual.get("path", ""))
            if correlated_actual.get(index) == actual_key:
                continue
            if record_key and actual_key != record_key:
                _add_violation(
                    violations, "duplicate-branch", "error",
                    "registry branch is already checked out in another worktree",
                    path=record.get("path", ""), branch=branch,
                    lane_index=index)
                break
    return violations


def _validate_lanes(lanes):
    violations = []
    for lane in lanes:
        path = lane.get("path", "")
        branch = _short_branch(lane.get("branch", ""))
        actual = lane.get("actual") if isinstance(lane.get("actual"), dict) else {}
        actual_present = bool(actual.get("present"))
        status = lane.get("status", "")
        correlation = lane.get("correlation", "")
        index = lane.get("record_index")

        if correlation == "unregistered":
            _add_violation(
                violations, "unregistered-worktree", "warning",
                "actual non-root worktree has no registry record",
                path=path, branch=branch)
        if correlation == "branch":
            _add_violation(
                violations, "path-mismatch", "warning",
                "registry record correlated by branch but its path differs",
                path=path, branch=branch, lane_index=index)

        if lane.get("registry_present") and actual_present:
            actual_branch = _short_branch(actual.get("branch", ""))
            if branch and actual_branch != branch:
                _add_violation(
                    violations, "branch-mismatch", "error",
                    "registry branch does not match the actual worktree branch",
                    path=path, branch=branch, lane_index=index)
            recorded_dirty = lane.get("dirty")
            actual_dirty = actual.get("dirty")
            if isinstance(recorded_dirty, bool) and isinstance(actual_dirty, bool) \
                    and recorded_dirty != actual_dirty:
                _add_violation(
                    violations, "dirty-mismatch", "error",
                    "registry dirty state does not match git status",
                    path=path, branch=branch, lane_index=index)
            if recorded_dirty is None:
                _add_violation(
                    violations, "dirty-unknown", "warning",
                    "registry has no dirty observation for an existing worktree",
                    path=path, branch=branch, lane_index=index)
            if actual.get("dirty_error"):
                _add_violation(
                    violations, "dirty-unavailable", "warning",
                    "git status could not be read for this worktree",
                    path=path, branch=branch, lane_index=index)

        if lane.get("registry_present") and not actual_present:
            if status in ACTIVE_WORKTREE_STATUSES:
                _add_violation(
                    violations, "missing-worktree", "error",
                    "active lifecycle status has no actual git worktree",
                    path=path, branch=branch, lane_index=index)
            elif status == "landed":
                _add_violation(
                    violations, "missing-worktree", "warning",
                    "landed lane no longer has an actual git worktree",
                    path=path, branch=branch, lane_index=index)

        if status == "retired" and actual_present:
            _add_violation(
                violations, "retired-worktree-present", "error",
                "retired lane still exists as an actual git worktree",
                path=path, branch=branch, lane_index=index)

        cleanup = lane.get("cleanup_protection")
        if status == "in-progress" and cleanup is not True:
            _add_violation(
                violations, "cleanup-protection-missing", "error",
                "in-progress lanes must be cleanup-protected",
                path=path, branch=branch, lane_index=index)
        elif status in ("handoff", "blocked") and cleanup is not True:
            _add_violation(
                violations, "cleanup-protection-missing", "warning",
                "handoff/blocked lanes should remain cleanup-protected",
                path=path, branch=branch, lane_index=index)

        if status == "handoff" and not lane.get("handoff"):
            _add_violation(
                violations, "handoff-missing", "error",
                "handoff status requires a handoff reference",
                path=path, branch=branch, lane_index=index)

        if status in ("active", "in-progress", "handoff", "blocked"):
            missing = [field for field in ("base", "owner", "contract")
                       if not lane.get(field)]
            if missing:
                _add_violation(
                    violations, "lifecycle-metadata-missing", "warning",
                    "active lane is missing required metadata: " + ", ".join(missing),
                    path=path, branch=branch, lane_index=index)

        if status == "retired" and not lane.get("restore_ref"):
            _add_violation(
                violations, "restore-ref-missing", "warning",
                "retired lane has no restore reference",
                path=path, branch=branch, lane_index=index)

        events = lane.get("events")
        if lane.get("registry_present") and isinstance(events, list):
            for event_index, event in enumerate(events):
                event_ok = isinstance(event, dict) \
                    and isinstance(event.get("ts"), int) \
                    and event.get("actor") in ("factory", "orchestrator") \
                    and isinstance(event.get("event"), str) \
                    and bool(event.get("event")) \
                    and event.get("status") in STATUSES
                if not event_ok:
                    _add_violation(
                        violations, "transition-record-invalid", "warning",
                        "events[{}] is not a valid factory/orchestrator transition".format(
                            event_index),
                        path=path, branch=branch, lane_index=index)
    return violations


def _attach_violations(lanes, violations):
    by_index = {}
    by_path = {}
    for violation in violations:
        if "record_index" in violation:
            by_index.setdefault(violation["record_index"], []).append(violation)
        if violation.get("path"):
            by_path.setdefault(violation["path"], []).append(violation)
    for lane in lanes:
        rows = []
        index = lane.get("record_index")
        if index in by_index:
            rows.extend(by_index[index])
        for row in by_path.get(lane.get("path", ""), []):
            if row not in rows:
                rows.append(row)
        lane["violations"] = rows


def _summary(registry, actual_entries, lanes, violations):
    errors = sum(1 for row in violations if row.get("severity") == "error")
    warnings = sum(1 for row in violations if row.get("severity") == "warning")
    return {
        "actual_worktrees": len(actual_entries),
        "registry_lanes": len(registry.get("lanes", []))
        if isinstance(registry, dict) else 0,
        "correlated": sum(1 for lane in lanes
                          if lane.get("correlation") in ("path", "branch")),
        "unregistered": sum(1 for lane in lanes
                            if lane.get("correlation") == "unregistered"),
        "missing": sum(1 for lane in lanes
                       if lane.get("correlation") == "missing"),
        "dirty": sum(1 for entry in actual_entries if entry.get("dirty") is True),
        "violations": len(violations),
        "errors": errors,
        "warnings": warnings,
    }


def _inspect_state(root, registry_path):
    registry, error = _load_registry(registry_path)
    if error:
        return None, error
    actual, error = _discover_worktrees(root)
    if error:
        return None, "git worktree discovery failed: " + error
    lanes = _build_lanes(root, registry, actual)
    violations = _validate_records(root, registry)
    violations.extend(_validate_git_occupancy(actual))
    violations.extend(_validate_cross_occupancy(root, registry, actual, lanes))
    violations.extend(_validate_lanes(lanes))
    _attach_violations(lanes, violations)
    state = {
        "registry": registry,
        "actual": actual,
        "lanes": lanes,
        "violations": violations,
        "summary": _summary(registry, actual, lanes, violations),
    }
    return state, ""


# ---------------------------------------------------------------------------
# Commands


def _cmd_inspect(args):
    root = Path(args.root).resolve()
    if not root.is_dir():
        _emit_error("root is not a directory: " + str(root), root=str(root))
        return 2
    registry_path = _registry_path(root, args.registry)
    state, error = _inspect_state(root, registry_path)
    if error:
        _emit_error(error, root=str(root), registry=str(registry_path))
        return 2
    payload = {
        "ok": True,
        "status": "ok",
        "root": str(root),
        "registry": str(registry_path),
        "registry_present": registry_path.exists(),
        "summary": state["summary"],
        "lanes": state["lanes"],
        "violations": state["violations"],
    }
    if args.json:
        _emit(payload)
    else:
        print("lanes={} actual={} registered={} violations={}".format(
            len(state["lanes"]), state["summary"]["actual_worktrees"],
            state["summary"]["registry_lanes"], len(state["violations"])))
    return 0


def _failure_status(violations, strict):
    if any(row.get("severity") == "error" for row in violations):
        return True
    return bool(strict and violations)


def _cmd_check(args):
    root = Path(args.root).resolve()
    if not root.is_dir():
        _emit_error("root is not a directory: " + str(root), root=str(root))
        return 2
    registry_path = _registry_path(root, args.registry)
    state, error = _inspect_state(root, registry_path)
    if error:
        _emit_error(error, root=str(root), registry=str(registry_path))
        return 2
    failed = _failure_status(state["violations"], args.strict)
    payload = {
        "ok": not failed,
        "status": "fail" if failed else "pass",
        "strict": bool(args.strict),
        "root": str(root),
        "registry": str(registry_path),
        "registry_present": registry_path.exists(),
        "summary": state["summary"],
        "violations": state["violations"],
        "lanes": state["lanes"],
    }
    if failed:
        payload["error"] = "worktree registry invariant violations"
    if args.json:
        _emit(payload)
    else:
        print("{}: errors={} warnings={}".format(
            payload["status"], state["summary"]["errors"],
            state["summary"]["warnings"]))
    return 1 if failed else 0


def _optional_text(value):
    return value if isinstance(value, str) else ""


def _find_record(root, lanes, path):
    key = _path_key(root, path)
    for index, record in enumerate(lanes):
        if not isinstance(record, dict):
            continue
        if _path_key(root, record.get("path", "")) == key:
            return index, record
    return None, None


def _observed_dirty(root, raw_path):
    path = _resolve_lane_path(root, raw_path)
    return _dirty_state(path)


def _cmd_record(args):
    root = Path(args.root).resolve()
    if not root.is_dir():
        _emit_error("root is not a directory: " + str(root), root=str(root))
        return 2
    registry_path = _registry_path(root, args.registry)

    if not args.path or not args.path.strip():
        _emit_error("record requires --path")
        return 2
    if args.status is not None and args.status not in STATUSES:
        _emit_error(
            "invalid status: " + args.status,
            valid_statuses=list(STATUSES))
        return 2
    if args.actor not in ("factory", "orchestrator"):
        _emit_error("actor must be factory or orchestrator", actor=args.actor)
        return 2

    try:
        with _registry_lock(registry_path):
            registry, error = _load_registry(registry_path)
            if error:
                _emit_error(error, root=str(root), registry=str(registry_path))
                return 2

            lanes = registry["lanes"]
            index, existing = _find_record(root, lanes, args.path)
            if existing is None:
                existing = {}
            if not args.branch and not existing.get("branch"):
                _emit_error("record requires --branch when creating a lane")
                return 2
            branch = _short_branch(args.branch or existing.get("branch", ""))
            if not branch:
                _emit_error("record branch must be non-empty", path=args.path)
                return 2

            status = args.status or existing.get("status") or "registered"
            if status not in STATUSES:
                _emit_error(
                    "existing registry lane has invalid status: " + str(status),
                    path=args.path)
                return 2

            if args.cleanup_protection is None:
                if isinstance(existing.get("cleanup_protection"), bool):
                    cleanup = existing["cleanup_protection"]
                else:
                    cleanup = status in PROTECTED_STATUSES
            else:
                cleanup = args.cleanup_protection

            if args.dirty is not None:
                dirty = args.dirty
            else:
                observed, observe_error = _observed_dirty(root, args.path)
                lane_path = _resolve_lane_path(root, args.path)
                if observed is not None:
                    dirty = observed
                elif (lane_path / ".git").exists():
                    _emit_error(
                        "dirty observation failed: " + observe_error,
                        path=args.path)
                    return 2
                elif isinstance(existing.get("dirty"), bool) \
                        or existing.get("dirty") is None:
                    dirty = existing.get("dirty")
                else:
                    dirty = None

            now = int(time.time())
            lane = {
                "path": args.path,
                "branch": branch,
                "base": _optional_text(args.base if args.base is not None
                                       else existing.get("base", "")),
                "owner": _optional_text(args.owner if args.owner is not None
                                        else existing.get("owner", "")),
                "contract": _optional_text(
                    args.contract if args.contract is not None
                    else existing.get("contract", "")),
                "status": status,
                "dirty": dirty,
                "handoff": _optional_text(
                    args.handoff if args.handoff is not None
                    else existing.get("handoff", "")),
                "cleanup_protection": cleanup,
                "restore_ref": _optional_text(
                    args.restore_ref if args.restore_ref is not None
                    else existing.get("restore_ref", "")),
                "created_at": existing.get("created_at", now),
                "updated_at": now,
            }
            events = list(existing.get("events") or []) \
                if isinstance(existing.get("events"), list) else []
            event = {
                "ts": now,
                "actor": args.actor,
                "event": args.event or "status:" + status,
                "status": status,
            }
            if args.note:
                event["note"] = args.note
            events.append(event)
            lane["events"] = events

            if index is None:
                lanes.append(lane)
            else:
                lanes[index] = lane
            error = _write_registry(registry_path, registry)
            if error:
                _emit_error(error, registry=str(registry_path))
                return 2
    except OSError as exc:
        _emit_error("registry lock failed: " + str(exc),
                    registry=str(registry_path))
        return 2

    payload = {
        "ok": True,
        "status": "ok",
        "action": "recorded",
        "root": str(root),
        "registry": str(registry_path),
        "lane": lane,
    }
    if args.json:
        _emit(payload)
    else:
        print("recorded {} status={} branch={}".format(
            lane["path"], lane["status"], lane["branch"]))
    return 0


# ---------------------------------------------------------------------------
# CLI


def _parser():
    parser = argparse.ArgumentParser(
        description="Inspect, record, and check worktree lane lifecycle state")
    sub = parser.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--root", default=".", help="project root")
        p.add_argument("--registry", default=None,
                       help="registry path (default: ROOT/.devin/scratch/worktree-registry.json)")
        p.add_argument("--json", action="store_true", help="emit JSON")

    inspect_p = sub.add_parser("inspect", help="report correlated lane state")
    common(inspect_p)
    inspect_p.set_defaults(func=_cmd_inspect)

    check_p = sub.add_parser("check", help="validate registry invariants")
    common(check_p)
    check_p.add_argument("--strict", action="store_true",
                         help="treat warnings as check failures")
    check_p.set_defaults(func=_cmd_check)

    record_p = sub.add_parser("record", help="upsert a lane transition")
    common(record_p)
    record_p.add_argument("--path", required=True, help="lane path")
    record_p.add_argument("--branch", default="", help="lane branch")
    record_p.add_argument("--base", default=None, help="base branch or ref")
    record_p.add_argument("--owner", default=None, help="lane owner")
    record_p.add_argument("--contract", default=None, help="contract reference")
    record_p.add_argument("--status", default=None,
                          help="lifecycle status: " + ", ".join(STATUSES))
    record_p.add_argument("--handoff", default=None, help="handoff reference")
    protection = record_p.add_mutually_exclusive_group()
    protection.add_argument("--cleanup-protection", dest="cleanup_protection",
                            action="store_true", default=None,
                            help="mark lane protected from cleanup")
    protection.add_argument("--no-cleanup-protection", dest="cleanup_protection",
                            action="store_false", default=None,
                            help="mark lane eligible for cleanup")
    dirty = record_p.add_mutually_exclusive_group()
    dirty.add_argument("--dirty", dest="dirty", action="store_true",
                       default=None, help="record dirty=true")
    dirty.add_argument("--clean", dest="dirty", action="store_false",
                       default=None, help="record dirty=false")
    record_p.add_argument("--restore-ref", default=None,
                          help="snapshot or ref needed to restore the lane")
    record_p.add_argument("--actor", default="orchestrator",
                          help="transition actor: factory or orchestrator")
    record_p.add_argument("--event", default="", help="transition event name")
    record_p.add_argument("--note", default="", help="optional transition note")
    record_p.set_defaults(func=_cmd_record)
    return parser


def _normalize_argv(argv):
    argv = list(argv)
    commands = ("inspect", "check", "record")
    if argv and argv[0] not in commands and "--check" in argv:
        return ["check"] + [arg for arg in argv if arg != "--check"]
    return argv


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    parser = _parser()
    args = parser.parse_args(_normalize_argv(argv))
    if not hasattr(args, "func"):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except Exception as exc:  # top-level boundary: JSON error, never traceback
        _emit_error("unhandled worktree-registry error: " + str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
