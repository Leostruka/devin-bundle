"""camera_blocking — orchestrate a low-poly blockout + keyframed camera
playblast into MP4/camera.json/PNG, then validate and ingest via
media-tools into a local handoff job descriptor.

Spawns its own isolated `blender -b --factory-startup` server process on a
dedicated port (default 19713), drives it through the presets via the
existing JSONL exec protocol, then shuts down ONLY the process it spawned.
User scenes and other blender servers are never touched: factory startup,
no --blend, kills restricted to the owned PID + its own port.

Usage:
    camera_blocking.py --out DIR [--name shot] [--fps 24] [--frames 48]
        [--width 640 --height 360] [--path orbit|dolly] [--radius 12]
        [--cam-height 5] [--lens 35] [--engine BLENDER_WORKBENCH]
        [--port 19713] [--exe PATH] [--force] [--keep-server]
    camera_blocking.py --out DIR --shotlist shots.json [--force]
"""
import argparse
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_BUNDLE_VERSION_CACHE = None


def _bundle_version():
    """Nearest ancestor manifest.json with a "name" marker, else ""."""
    global _BUNDLE_VERSION_CACHE
    if _BUNDLE_VERSION_CACHE is not None:
        return _BUNDLE_VERSION_CACHE
    import json as _json
    for parent in Path(__file__).absolute().parents:
        manifest = parent / "manifest.json"
        if manifest.is_file():
            try:
                data = _json.loads(
                    manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                break
            if isinstance(data, dict) and data.get("name"):
                _BUNDLE_VERSION_CACHE = str(data.get("version") or "")
            else:
                _BUNDLE_VERSION_CACHE = ""
            return _BUNDLE_VERSION_CACHE
    _BUNDLE_VERSION_CACHE = ""
    return _BUNDLE_VERSION_CACHE


def _answered_by():
    return {"bundle": _bundle_version(), "wrapper": "blender-operator"}


def _stamp(payload):
    if not isinstance(payload, dict):
        return payload
    payload["api_version"] = 2
    if not isinstance(payload.get("meta"), dict):
        payload["meta"] = {}
    payload["meta"].setdefault("answered_by", _answered_by())
    return payload


def _dumps(payload, **kw):
    if isinstance(payload, list):
        payload = {"ok": True, "items": payload}
    return json.dumps(_stamp(payload), **kw)


HERE = os.path.dirname(os.path.abspath(__file__))
PRESETS = os.path.join(HERE, "presets")
SERVER = os.path.join(HERE, "blender_server.py")
MEDIA_TOOLS = os.path.join(HERE, os.pardir, "media-tools")
DEFAULT_PORT = 19713

LIMITS = {
    "fps": (1, 120),
    "frames": (2, 480),
    "width": (16, 4096),
    "height": (16, 4096),
    "radius": (0.5, 500.0),
    "cam_height": (0.1, 500.0),
    "lens": (1.0, 300.0),
    "port": (1024, 65535),
}
INT_LIMIT_KEYS = {"fps", "frames", "width", "height", "port"}
BPS_RANGE = (0.05, 60.0)
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PATHS = ("orbit", "dolly")
ENGINES = ("BLENDER_WORKBENCH", "BLENDER_EEVEE_NEXT")
SHOTLIST_MAX_BYTES = 1024 * 1024
SHOTLIST_MAX_JSON_DEPTH = 128
SHOTLIST_MAX_SHOTS = 32
SHOTLIST_SUMMARY = "shotlist.summary.json"
SHOTLIST_TOP_KEYS = {"version", "shots"}
SHOT_OVERRIDE_KEYS = {
    "fps", "frames", "width", "height", "path", "radius", "cam_height",
    "lens", "engine", "beats_per_second",
}
SHOT_KEYS = SHOT_OVERRIDE_KEYS | {"name"}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    d = os.path.dirname(os.path.abspath(path))
    if d not in sys.path:
        sys.path.append(d)
    spec.loader.exec_module(mod)
    return mod


wrapper = _load("blender_operator_wrapper", os.path.join(HERE, "wrapper.py"))
ingest = _load("playblast_ingest",
               os.path.join(MEDIA_TOOLS, "playblast_ingest.py"))


def _num_ok(v):
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v))


def validate_params(p):
    """Return list of problems (empty = ok)."""
    bad = []
    if not isinstance(p, dict):
        return ["params must be a dict"]
    for key, (lo, hi) in LIMITS.items():
        v = p.get(key)
        if key in INT_LIMIT_KEYS and (not isinstance(v, int)
                                      or isinstance(v, bool)):
            bad.append(f"{key}: expected integer in [{lo}, {hi}], got {v!r}")
        elif not _num_ok(v):
            bad.append(f"{key}: expected finite number in [{lo}, {hi}], "
                       f"got {v!r}")
        elif not lo <= v <= hi:
            bad.append(f"{key}={v} outside [{lo}, {hi}]")
    name = p.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        bad.append(f"name {name!r} must match {NAME_RE.pattern}")
    if p.get("path") not in PATHS:
        bad.append(f"path must be one of {PATHS}")
    if p.get("engine") not in ENGINES:
        bad.append(f"engine must be one of {ENGINES}")
    out = p.get("out")
    if not isinstance(out, str) or not out \
            or os.path.abspath(out) == os.path.abspath(os.sep):
        bad.append("out dir missing, not a string, or filesystem root")
    bps = p.get("beats_per_second")
    if bps is not None and (not _num_ok(bps)
                            or not BPS_RANGE[0] <= bps <= BPS_RANGE[1]):
        bad.append(f"beats_per_second: expected finite number in "
                   f"{BPS_RANGE}, got {bps!r}")
    return bad


def artifacts(out, name):
    return (os.path.join(out, f"{name}.mp4"),
            os.path.join(out, f"{name}.camera.json"),
            os.path.join(out, f"{name}.preview.png"),
            os.path.join(out, f"{name}.handoff.json"))


def contact_sheet_artifact(out, name):
    return os.path.join(out, f"{name}.contact.png")


def managed_artifacts(out, name):
    return artifacts(out, name) + (contact_sheet_artifact(out, name),)


def check_clobber(out, name, force):
    existing = [p for p in managed_artifacts(out, name) if os.path.exists(p)]
    if existing and not force:
        return existing
    return []


def _json_nesting_exceeds(text, limit):
    depth = 0
    in_string = False
    escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "[{":
            depth += 1
            if depth > limit:
                return True
        elif ch in "]}":
            depth = max(0, depth - 1)
    return False


def _read_shotlist(path):
    if not isinstance(path, str) or not path.lower().endswith(".json"):
        return None, ["shotlist must be a .json path"]
    if not os.path.isfile(path):
        return None, [f"shotlist not found: {path}"]
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        return None, [f"shotlist unreadable: {exc}"]
    if size > SHOTLIST_MAX_BYTES:
        return None, [f"shotlist exceeds {SHOTLIST_MAX_BYTES} bytes"]
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return None, [f"shotlist unreadable: {exc}"]
    if _json_nesting_exceeds(text, SHOTLIST_MAX_JSON_DEPTH):
        return None, ["shotlist invalid JSON: nesting exceeds "
                      f"{SHOTLIST_MAX_JSON_DEPTH} containers"]
    try:
        return json.loads(text), []
    except (json.JSONDecodeError, RecursionError) as exc:
        return None, [f"shotlist invalid JSON: {exc}"]


def validate_shotlist(document):
    """Validate shotlist document shape before any Blender process starts."""
    if not isinstance(document, dict):
        return ["shotlist root must be an object"]
    errors = []
    unknown_top = sorted(set(document) - SHOTLIST_TOP_KEYS)
    if unknown_top:
        errors.append("shotlist unknown keys: " + ",".join(unknown_top))
    version = document.get("version")
    if (not isinstance(version, int)
            or isinstance(version, bool) or version != 1):
        errors.append("shotlist version must be integer 1")
    shots = document.get("shots")
    if not isinstance(shots, list) or not shots:
        errors.append("shotlist shots must be a non-empty list")
        return errors
    if len(shots) > SHOTLIST_MAX_SHOTS:
        errors.append(f"shotlist shots exceeds {SHOTLIST_MAX_SHOTS}")
    seen = set()
    for index, shot in enumerate(shots):
        label = f"shots[{index}]"
        if not isinstance(shot, dict):
            errors.append(f"{label} must be an object")
            continue
        unknown = sorted(set(shot) - SHOT_KEYS)
        if unknown:
            errors.append(f"{label} unknown keys: " + ",".join(unknown))
        for key in sorted(set(shot) & SHOT_OVERRIDE_KEYS):
            if shot[key] is None:
                errors.append(f"{label}.{key} must not be null")
        name = shot.get("name")
        if not isinstance(name, str) or not NAME_RE.match(name):
            errors.append(f"{label}.name must match {NAME_RE.pattern}")
        elif name.casefold() in seen:
            errors.append(f"{label}.name duplicate: {name}")
        else:
            seen.add(name.casefold())
    return errors


def _shot_params(base, shot):
    merged = dict(base)
    for key in SHOT_OVERRIDE_KEYS:
        if key in shot:
            merged[key] = shot[key]
    merged["name"] = shot.get("name")
    return merged


def _write_json_atomic(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".shotlist-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
            fh.write(chr(10))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def run_shotlist(base_params, shotlist_path):
    """Run a validated shotlist sequentially, fail fast, and write a summary."""
    errors = []
    if base_params.get("keep_server"):
        errors.append("keep_server cannot be used in shotlist mode")
    document, read_errors = _read_shotlist(shotlist_path)
    errors.extend(read_errors)
    if not read_errors:
        errors.extend(validate_shotlist(document))
    merged = []
    if not errors:
        for index, shot in enumerate(document["shots"]):
            params = _shot_params(base_params, shot)
            problems = validate_params(params)
            errors.extend(f"shots[{index}] {problem}" for problem in problems)
            merged.append(params)
    if errors:
        return {"ok": False, "stage": "shotlist_validate", "errors": errors}

    out = base_params["out"]
    force = bool(base_params.get("force"))
    clobber = []
    for params in merged:
        clobber.extend(check_clobber(out, params["name"], force))
    summary_path = os.path.join(out, SHOTLIST_SUMMARY)
    if os.path.exists(summary_path) and not force:
        clobber.append(summary_path)
    if clobber:
        return {"ok": False, "stage": "shotlist_clobber",
                "errors": ["exists: " + path for path in clobber],
                "hint": "pass force=true / --force to overwrite"}
    try:
        os.makedirs(out, exist_ok=True)
    except OSError as exc:
        return {"ok": False, "stage": "shotlist_validate",
                "errors": [f"out directory cannot be created: {exc}"]}
    if not os.path.isdir(out):
        return {"ok": False, "stage": "shotlist_validate",
                "errors": ["out exists but is not a directory"]}

    rows = [
        {"index": index, "name": params["name"],
         "status": "not_run", "result": None}
        for index, params in enumerate(merged)
    ]
    completed = 0
    failed_shot = None
    failed_stage = None
    for index, params in enumerate(merged):
        result = run(params)
        rows[index]["result"] = result
        if result.get("ok"):
            rows[index]["status"] = "ok"
            completed += 1
            continue
        rows[index]["status"] = "failed"
        failed_shot = params["name"]
        failed_stage = result.get("stage") or "unknown"
        break

    ok = failed_shot is None
    summary = {
        "version": 1,
        "kind": "camera-shotlist-summary",
        "shotlist": os.path.abspath(shotlist_path),
        "out": os.path.abspath(out),
        "ok": ok,
        "shots_total": len(merged),
        "shots_completed": completed,
        "failed_shot": failed_shot,
        "failed_stage": failed_stage,
        "shots": rows,
    }
    try:
        _write_json_atomic(summary_path, summary)
    except OSError as exc:
        return {"ok": False, "stage": "shotlist_summary",
                "errors": [f"cannot write shotlist summary: {exc}"],
                "summary": summary_path, "shots": rows}
    return {"ok": ok, "kind": "camera-shotlist",
            "stage": "shotlist" if ok else failed_stage,
            "summary": summary_path,
            "shots_total": len(merged),
            "shots_completed": completed,
            "failed_shot": failed_shot,
            "failed_stage": failed_stage,
            "shots": rows}


class OwnershipError(RuntimeError):
    pass


def _owned_request(port, proc, nonce_box, payload, timeout=30):
    """Send payload only to the responder proven to be our spawned proc.

    Identity = pid match on the Popen object plus the server nonce
    pinned from the owner-only nonce file the spawned server writes
    before it binds. Requests carry the pinned nonce so a foreign
    server that races onto the port rejects exec/shutdown.
    """
    if nonce_box[0] is None:
        nonce_box[0] = wrapper._load_nonce(port)
    if nonce_box[0] is not None:
        payload = dict(payload, nonce=nonce_box[0])
    resp = wrapper._request(port, payload, timeout=timeout)
    pid = (resp or {}).get("pid")
    if pid is None:
        raise OwnershipError("responder lacks identity fields")
    if pid != proc.pid:
        raise OwnershipError(
            f"foreign responder pid {pid} != owned pid {proc.pid}")
    if proc.poll() is not None:
        raise OwnershipError("owned blender process exited")
    return resp


def _exec_preset(port, proc, nonce_box, preset, params, timeout=900):
    path = os.path.join(PRESETS, preset)
    code = (f"PARAMS = {params!r}\n"
            f"exec(compile(open({json.dumps(path)}, encoding='utf-8')"
            f".read(), {json.dumps(path)}, 'exec'))")
    return _owned_request(port, proc, nonce_box,
                          {"id": preset, "op": "exec", "code": code},
                          timeout=timeout)


def _shutdown_owned(port, proc, nonce_box):
    """Shut down only the process we spawned (its own port + proc)."""
    try:
        _owned_request(port, proc, nonce_box,
                       {"id": "id", "op": "ping"}, timeout=3)
        _owned_request(port, proc, nonce_box,
                       {"id": "bye", "op": "shutdown"}, timeout=5)
    except (OSError, OwnershipError):
        pass
    try:
        proc.wait(timeout=10)
        return True
    except subprocess.TimeoutExpired:
        pass
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, timeout=10)
        else:
            proc.kill()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return False


def run(p):
    """Full orchestration. Returns result dict (raises nothing; 'ok' key)."""
    problems = validate_params(p)
    if problems:
        return {"ok": False, "stage": "validate", "errors": problems}
    out, name = p["out"], p["name"]
    force = bool(p.get("force"))
    clobber = check_clobber(out, name, force)
    if clobber:
        return {"ok": False, "stage": "clobber",
                "errors": ["exists: " + c for c in clobber],
                "hint": "pass force=true / --force to overwrite"}

    blender = wrapper.find_blender(p.get("exe"))
    if not blender:
        return {"ok": False, "stage": "launch",
                "errors": ["blender executable not found; set BLENDER_EXE "
                           "or --exe"]}
    alive, _ = wrapper._alive(p["port"])
    if alive:
        return {"ok": False, "stage": "launch",
                "errors": [f"port {p['port']} already serves a blender; "
                           "refusing to share — pick another --port"]}

    try:
        os.remove(wrapper.nonce_file_for(p["port"]))
    except OSError:
        pass
    argv = [blender, "-b", "--factory-startup", "--python", SERVER,
            "--", "--port", str(p["port"]),
            "--nonce-file", wrapper.nonce_file_for(p["port"])]
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
          "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = (subprocess.CREATE_NEW_PROCESS_GROUP
                               | subprocess.DETACHED_PROCESS)
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(argv, **kw)
    owned_pid = proc.pid
    nonce_box = [None]

    try:
        deadline = time.time() + 90
        ready = False
        while time.time() < deadline:
            try:
                _owned_request(p["port"], proc, nonce_box,
                               {"id": "hb", "op": "ping"}, timeout=3)
                ready = True
                break
            except OwnershipError as e:
                return {"ok": False, "stage": "launch",
                        "errors": [f"port responder is not our spawned "
                                   f"process: {e}"]}
            except OSError:
                pass
            if proc.poll() is not None:
                return {"ok": False, "stage": "launch",
                        "errors": ["blender exited during startup"],
                        "exit_code": proc.returncode}
            time.sleep(0.3)
        if not ready:
            return {"ok": False, "stage": "launch",
                    "errors": ["server not ready within 90s"]}

        steps = [
            ("blockout.py", {"seed": 7}),
            ("camera_rig.py", {
                "frame_start": 1, "frame_end": p["frames"], "fps": p["fps"],
                "path": p["path"], "radius": p["radius"],
                "height": p["cam_height"], "lens": p["lens"]}),
            ("playblast.py", {
                "out_dir": os.path.abspath(out), "name": name,
                "width": p["width"], "height": p["height"],
                "engine": p["engine"], "force": force}),
        ]
        for preset, params in steps:
            try:
                r = _exec_preset(p["port"], proc, nonce_box, preset, params)
            except OwnershipError as e:
                return {"ok": False, "stage": preset,
                        "errors": [f"ownership lost: {e}"]}
            if not r.get("ok"):
                return {"ok": False, "stage": preset,
                        "errors": [r.get("error") or "exec failed"],
                        "stderr": r.get("stderr")}
            if preset == "playblast.py":
                try:
                    last = json.loads(r["result_json"])
                except (TypeError, json.JSONDecodeError):
                    return {"ok": False, "stage": "playblast",
                            "errors": ["no result_json from playblast"]}
        mp4, cam_json, preview, handoff = artifacts(out, name)
        contact_png = contact_sheet_artifact(out, name)
        if force and os.path.exists(handoff):
            os.remove(handoff)
        if force and os.path.exists(contact_png):
            os.remove(contact_png)
        exposure = None
        contact_sheet = None
        if os.path.exists(mp4):
            duration = float(p["frames"]) / float(p["fps"])
            exposure = ingest.sample_exposure(mp4, duration, samples=5)
            if exposure.get("status") == "blank":
                return {"ok": False, "stage": "exposure",
                        "errors": ["playblast is blank "
                                   + str(exposure.get("blank_kind"))],
                        "exposure": exposure}
            if exposure.get("status") == "error":
                return {"ok": False, "stage": "exposure",
                        "errors": ["cannot decode playblast for exposure validation: "
                                   + str(exposure.get("reason"))],
                        "exposure": exposure}
            contact_report = ingest.write_contact_sheet(
                mp4, contact_png, duration, samples=5)
            if contact_report.get("status") == "error":
                return {"ok": False, "stage": "contact_sheet",
                        "errors": ["cannot write playblast contact sheet: "
                                   + str(contact_report.get("reason"))],
                        "contact_sheet": contact_report}
            if contact_report.get("status") == "ok":
                contact_sheet = contact_report
        try:
            desc = ingest.ingest_playblast(
                mp4, camera_json=cam_json, preview=preview,
                beats_per_second=p.get("beats_per_second", 1),
                exposure=exposure, contact_sheet=contact_sheet)
        except (OSError, ValueError) as e:
            return {"ok": False, "stage": "ingest", "errors": [str(e)],
                    "mp4": mp4, "camera_json": cam_json, "preview": preview}
        handoff_path = mp4[:-4] + ".handoff.json"
        try:
            render_lock = ingest.verify_render_lock(handoff_path)
        except (OSError, ValueError) as e:
            return {"ok": False, "stage": "render_lock",
                    "errors": [f"cannot verify render lock: {e}"],
                    "handoff": handoff_path}
        if not render_lock.get("ok"):
            bad = [
                f"{row.get('artifact')}:{row.get('status')}"
                for row in render_lock.get("artifacts", [])
                if row.get("status") != "ok"
            ]
            return {"ok": False, "stage": "render_lock",
                    "errors": ["render lock verification failed: "
                               + ",".join(bad or ["unknown"])],
                    "handoff": handoff_path,
                    "render_lock": render_lock}
        return {"ok": True, "mp4": mp4, "camera_json": cam_json,
                "preview": preview,
                "contact_sheet": (contact_sheet or {}).get("path"),
                "handoff": handoff_path,
                "render_lock": render_lock,
                "video": desc["video"], "beats": len(
                    desc["prompt_template"]["beats"]),
                "pid": owned_pid, "port": p["port"]}
    finally:
        if not p.get("keep_server"):
            _shutdown_owned(p["port"], proc, nonce_box)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Camera blocking playblast")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="shot")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--frames", type=int, default=48)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=360)
    ap.add_argument("--path", default="orbit", choices=PATHS)
    ap.add_argument("--radius", type=float, default=12.0)
    ap.add_argument("--cam-height", type=float, default=5.0)
    ap.add_argument("--lens", type=float, default=35.0)
    ap.add_argument("--engine", default="BLENDER_WORKBENCH",
                    choices=ENGINES)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--exe", default=None)
    ap.add_argument("--beats-per-second", type=float, default=1)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--keep-server", action="store_true")
    ap.add_argument("--shotlist", default=None,
                    help="JSON shotlist with per-shot overrides")
    args = ap.parse_args(argv)
    p = {"out": args.out, "name": args.name, "fps": args.fps,
         "frames": args.frames, "width": args.width,
         "height": args.height, "path": args.path, "radius": args.radius,
         "cam_height": args.cam_height, "lens": args.lens,
         "engine": args.engine, "port": args.port, "exe": args.exe,
         "beats_per_second": args.beats_per_second,
         "force": args.force, "keep_server": args.keep_server}
    result = run_shotlist(p, args.shotlist) if args.shotlist else run(p)
    print(_dumps(result, indent=1))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
