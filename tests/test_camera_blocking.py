"""camera-blocking contract tests — validation, clobber policy, exec flow
(mocked bpy transport), and playblast ingest with fake ffprobe. No real
Blender render is claimed here; real smoke evidence is produced
separately via camera_blocking.py CLI."""
import importlib.util
import json
import os
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BO = ROOT / "extensions" / "blender-operator"
MT = ROOT / "extensions" / "media-tools"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cb = _load("camera_blocking", BO / "camera_blocking.py")
ingest = _load("playblast_ingest", MT / "playblast_ingest.py")


def _load_server():
    sys.modules.setdefault("bpy", types.SimpleNamespace(
        app=types.SimpleNamespace(version_string="4.3.0"),
        context=types.SimpleNamespace(scene=None),
        ops=types.SimpleNamespace(
            wm=types.SimpleNamespace(quit_blender=lambda: None))))
    return _load("blender_server_test", BO / "blender_server.py")


def test_server_rejects_non_dict_envelopes():
    srv = _load_server()
    for junk in ("[1,2]", '"str"', "42", "null", "true"):
        resp = srv._handle(json.loads(junk))
        assert resp["ok"] is False
        assert "object" in resp["error"]


def test_server_dict_envelope_still_works():
    srv = _load_server()
    resp = srv._handle({"op": "ping"})
    assert resp["ok"] is True and resp["blender"] == "4.3.0"


def test_server_exec_requires_nonce():
    srv = _load_server()
    for bad in ({}, {"nonce": None}, {"nonce": "wrong"}):
        resp = srv._handle(dict(bad, op="exec", code="1+1"))
        assert resp["ok"] is False
        assert "nonce" in resp["error"]


def test_server_shutdown_requires_nonce():
    srv = _load_server()
    resp = srv._handle({"op": "shutdown"})
    assert resp["ok"] is False
    resp = srv._handle({"op": "shutdown", "nonce": srv.NONCE})
    assert resp["ok"] is True


def test_server_exec_accepts_valid_nonce():
    srv = _load_server()
    resp = srv._handle({"op": "exec", "code": "1+1", "nonce": srv.NONCE})
    assert resp["ok"] is True and resp["result"] == "2"


def test_server_nonce_not_echoed_over_socket(tmp_path):
    """End-to-end: ping/exec replies must not leak the nonce, and an
    unauthenticated exec is rejected (issue: nonce optional + leaked)."""
    import socket as _sock
    import threading

    srv = _load_server()
    nonce_file = tmp_path / "n.nonce"
    probe = _sock.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()

    t = threading.Thread(target=srv.serve,
                         args=(port,), kwargs={"nonce_file": str(nonce_file)},
                         daemon=True)
    t.start()
    deadline = time.time() + 10
    while not nonce_file.exists() and time.time() < deadline:
        time.sleep(0.05)
    assert nonce_file.exists()
    if os.name != "nt":
        assert (nonce_file.stat().st_mode & 0o777) == 0o600

    def call(payload, retries=25):
        last = None
        for _ in range(retries):
            try:
                return _call(payload)
            except (ConnectionRefusedError, OSError) as exc:
                last = exc
                time.sleep(0.2)
        raise last

    def _call(payload):
        with _sock.create_connection(("127.0.0.1", port), timeout=5) as s:
            f = s.makefile("rw", encoding="utf-8", newline="\n")
            f.write(json.dumps(payload) + "\n")
            f.flush()
            return json.loads(f.readline())

    try:
        r = call({"id": "p", "op": "ping"})
        assert r["ok"] is True
        assert "nonce" not in r and r.get("pid")
        r = call({"id": "e", "op": "exec", "code": "1+1"})
        assert r["ok"] is False and "nonce" not in r
        nonce = nonce_file.read_text(encoding="utf-8").strip()
        r = call({"id": "e2", "op": "exec", "code": "1+1", "nonce": nonce})
        assert r["ok"] is True and r["result"] == "2" and "nonce" not in r
    finally:
        nonce = nonce_file.read_text(encoding="utf-8").strip()
        try:
            call({"id": "s", "op": "shutdown", "nonce": nonce})
        except OSError:
            pass
        t.join(timeout=5)


def _params(**over):
    p = {"out": "out", "name": "shot", "fps": 24, "frames": 48,
         "width": 640, "height": 360, "path": "orbit", "radius": 12.0,
         "cam_height": 5.0, "lens": 35.0, "engine": "BLENDER_WORKBENCH",
         "port": 19713, "exe": None, "force": False, "keep_server": False,
         "beats_per_second": 1}
    p.update(over)
    return p


def test_valid_params_pass():
    assert cb.validate_params(_params()) == []


@pytest.mark.parametrize("key,val", [
    ("fps", 0), ("fps", 121), ("frames", 1), ("frames", 481),
    ("width", 8), ("height", 5000), ("radius", 0.0),
    ("cam_height", 0.0), ("lens", 0.5), ("lens", 400.0),
    ("port", 80), ("port", 70000)])
def test_numeric_limits_rejected(key, val):
    bad = cb.validate_params(_params(**{key: val}))
    assert bad and key in bad[0]


@pytest.mark.parametrize("name", ["", "../x", "a/b", "a b", "x" * 65, "a;b"])
def test_bad_names_rejected(name):
    bad = cb.validate_params(_params(name=name))
    assert bad and "name" in bad[0]


def test_bad_path_and_engine_rejected():
    assert cb.validate_params(_params(path="spiral"))
    assert cb.validate_params(_params(engine="CYCLES"))


def test_missing_out_rejected():
    assert cb.validate_params(_params(out=""))


def test_clobber_refused(tmp_path):
    (tmp_path / "shot.mp4").write_bytes(b"x")
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"] is False
    assert r["stage"] == "clobber"
    assert "shot.mp4" in r["errors"][0]


def test_clobber_each_artifact(tmp_path):
    for f in ("shot.camera.json", "shot.preview.png", "shot.handoff.json"):
        (tmp_path / f).write_text("{}", encoding="utf-8")
        r = cb.run(_params(out=str(tmp_path)))
        assert r["stage"] == "clobber"
        (tmp_path / f).unlink()


def test_force_allows_past_clobber(tmp_path, monkeypatch):
    (tmp_path / "shot.mp4").write_bytes(b"x")
    monkeypatch.setattr(cb.wrapper, "find_blender", lambda e: None)
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["stage"] == "launch"
    assert "blender" in r["errors"][0]


def _fake_run_env(monkeypatch, tmp_path, preset_results=None):
    """Mock blender + transport; capture exec payloads."""
    sent = []
    monkeypatch.setattr(cb.wrapper, "find_blender", lambda e: "/bin/blender")

    class P:
        pid = 4242

        def poll(self):
            return None

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(cb.subprocess, "Popen", lambda *a, **k: P())

    calls = {"n": 0}

    def fake_alive(port):
        calls["n"] += 1
        return (calls["n"] > 1, {"blender": "test"})

    monkeypatch.setattr(cb.wrapper, "_alive", fake_alive)
    monkeypatch.setattr(cb.wrapper, "_load_nonce", lambda port: "n1")

    def fake_request(port, payload, timeout=30):
        sent.append(payload)
        base = {"ok": True, "pid": 4242, "nonce": "n1"}
        if payload["op"] == "ping":
            return base
        if payload["op"] == "shutdown":
            return base
        for preset, resp in (preset_results or {}).items():
            if preset in payload.get("code", ""):
                out = dict(base)
                out.update(resp)
                return out
        return dict(base, result_json="{}")

    monkeypatch.setattr(cb.wrapper, "_request", fake_request)
    monkeypatch.setattr(cb.ingest, "ingest_playblast",
                        lambda *a, **k: {"video": {"fps": 24},
                                         "prompt_template": {"beats": [1]}})
    monkeypatch.setattr(cb.ingest, "write_contact_sheet",
                        lambda *a, **k: {"status": "unavailable",
                                         "reason": "ffmpeg missing"})
    return sent


def test_run_executes_presets_in_order(monkeypatch, tmp_path):
    sent = _fake_run_env(monkeypatch, tmp_path)
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"], r
    codes = [p.get("code", "") for p in sent if p["op"] == "exec"]
    assert len(codes) == 3
    assert codes[0].index("blockout.py") >= 0
    assert codes[1].index("camera_rig.py") >= 0
    assert codes[2].index("playblast.py") >= 0
    assert "PARAMS" in codes[0]
    assert any(p["op"] == "shutdown" for p in sent)


def test_run_aborts_on_preset_error(monkeypatch, tmp_path):
    sent = _fake_run_env(monkeypatch, tmp_path, preset_results={
        "camera_rig.py": {"ok": False, "error": "boom"}})
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"] is False
    assert r["stage"] == "camera_rig.py"
    codes = [p.get("code", "") for p in sent if p["op"] == "exec"]
    assert not any("playblast.py" in c for c in codes)


def test_run_uses_factory_startup_no_blend(monkeypatch, tmp_path):
    popen_argv = []

    class P:
        pid = 1

        def poll(self):
            return None

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    def fake_popen(argv, **kw):
        popen_argv.extend(argv)
        return P()

    monkeypatch.setattr(cb.wrapper, "find_blender", lambda e: "/bin/blender")
    monkeypatch.setattr(cb.subprocess, "Popen", fake_popen)
    calls = {"n": 0}

    def fake_alive(port):
        calls["n"] += 1
        return (calls["n"] > 1, {"blender": "test"})

    monkeypatch.setattr(cb.wrapper, "_alive", fake_alive)
    monkeypatch.setattr(cb.wrapper, "_load_nonce", lambda port: "n")
    monkeypatch.setattr(cb.wrapper, "_request",
                        lambda port, pl, timeout=30:
                        {"ok": True, "result_json": None,
                         "pid": 1, "nonce": "n"})
    monkeypatch.setattr(cb.ingest, "ingest_playblast",
                        lambda *a, **k: {"video": {},
                                         "prompt_template": {"beats": []}})
    cb.run(_params(out=str(tmp_path)))
    assert "--factory-startup" in popen_argv
    assert ".blend" not in " ".join(popen_argv)
    assert "blender_server.py" in " ".join(popen_argv)


def test_port_in_use_refused(monkeypatch, tmp_path):
    monkeypatch.setattr(cb.wrapper, "find_blender", lambda e: "/bin/blender")
    monkeypatch.setattr(cb.wrapper, "_alive",
                        lambda port: (True, {"blender": "x"}))
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"] is False and "port" in r["errors"][0]


@pytest.mark.parametrize("f", ["blockout.py", "camera_rig.py",
                               "playblast.py"])
def test_preset_compiles(f):
    src = (BO / "presets" / f).read_text(encoding="utf-8")
    compile(src, f, "exec")


def test_presets_do_not_wipe_scene():
    for f in ("blockout.py", "camera_rig.py", "playblast.py"):
        src = (BO / "presets" / f).read_text(encoding="utf-8")
        assert "read_homefile" not in src
        assert "bpy.ops.wm.open_mainfile" not in src
        assert "object.delete" not in src


def _camera_meta(fps=24, f0=1, f1=48, w=640, h=360):
    frames = [{"frame": f,
               "matrix_world": [[1 if i == j else 0 for j in range(4)]
                                for i in range(4)],
               "location": [0.0, 0.0, 5.0],
               "rotation_euler": [0.0, 0.0, 0.0],
               "lens": 35.0} for f in range(f0, f1 + 1)]
    return {"fps": fps, "frame_start": f0, "frame_end": f1,
            "camera": "CAM", "width": w, "height": h, "frames": frames}


def _ffprobe_json(fps="24/1", n=48, w=640, h=360, dur=2.0):
    return {"streams": [{"codec_type": "video", "codec_name": "h264",
                         "width": w, "height": h, "avg_frame_rate": fps,
                         "r_frame_rate": fps, "nb_frames": str(n),
                         "duration": str(dur)}],
            "format": {"duration": str(dur)}}


def _fake_ffprobe(payload):
    def fake(exe_args, **kw):
        class R:
            returncode = 0
            stdout = json.dumps(payload)
            stderr = ""
        return R()
    return fake


def test_ingest_happy_path(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"fake-mp4")
    cam = tmp_path / "shot.camera.json"
    cam.write_text(json.dumps(_camera_meta()), encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    desc = ingest.ingest_playblast(str(mp4))
    assert desc["kind"] == "camera-blocking-handoff"
    assert desc["target"]["external_call"] is False
    assert desc["video"]["fps"] == 24
    assert len(desc["prompt_template"]["beats"]) >= 2
    assert (tmp_path / "shot.handoff.json").exists()


def test_ingest_fps_mismatch(tmp_path, monkeypatch):
    mp4 = tmp_path / "s.mp4"
    mp4.write_bytes(b"x")
    (tmp_path / "s.camera.json").write_text(
        json.dumps(_camera_meta(fps=24)), encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json(fps="30/1", n=60)))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    with pytest.raises(ValueError, match="fps"):
        ingest.ingest_playblast(str(mp4))


def test_ingest_framecount_mismatch(tmp_path, monkeypatch):
    mp4 = tmp_path / "s.mp4"
    mp4.write_bytes(b"x")
    (tmp_path / "s.camera.json").write_text(json.dumps(_camera_meta()), encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json(n=200)))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    with pytest.raises(ValueError, match="frame count"):
        ingest.ingest_playblast(str(mp4))


def test_ingest_camera_schema_enforced(tmp_path):
    bad = tmp_path / "bad.camera.json"
    bad.write_text(json.dumps({"fps": 24, "frames": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="missing"):
        ingest.load_camera(str(bad))


def test_ingest_ffprobe_timeout_typed(tmp_path, monkeypatch):
    mp4 = tmp_path / "s.mp4"
    mp4.write_bytes(b"x")
    (tmp_path / "s.camera.json").write_text(json.dumps(_camera_meta()), encoding="utf-8")

    def hang(*a, **k):
        raise ingest.subprocess.TimeoutExpired("ffprobe", 60)
    monkeypatch.setattr(ingest.subprocess, "run", hang)
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    with pytest.raises(ValueError, match="timed out"):
        ingest.ingest_playblast(str(mp4))


def test_memory_retrieval_skips_unreadable_note(tmp_path):
    mem = tmp_path / "mem"
    mem.mkdir()
    (mem / "good.md").write_text(
        "---\ntitle: T\ncategory: ops\nstatus: active\n"
        "  - keyword: compaction\n---\nbody line one\n",
        encoding="utf-8")
    (mem / "bad.md").write_bytes(b"\xff\xfe\x00bad")
    env = dict(os.environ, BUNDLE_MEMORY_DIR=str(mem))
    p = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "memory-retrieval.py")],
        input=json.dumps({"hook_event_name": "UserPromptSubmit",
                          "prompt": "compaction please"}),
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=30)
    assert p.returncode == 0
    assert "additionalContext" in p.stdout
    assert "skipping unreadable note" in p.stderr


def test_ingest_missing_mp4(tmp_path):
    with pytest.raises(FileNotFoundError):
        ingest.ingest_playblast(str(tmp_path / "nope.mp4"))


def test_ingest_no_clobber(tmp_path, monkeypatch):
    mp4 = tmp_path / "s.mp4"
    mp4.write_bytes(b"x")
    (tmp_path / "s.camera.json").write_text(json.dumps(_camera_meta()), encoding="utf-8")
    (tmp_path / "s.handoff.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    with pytest.raises(FileExistsError):
        ingest.ingest_playblast(str(mp4))


class _FakeProc:
    def __init__(self, pid=4242):
        self.pid = pid
        self.killed = False

    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed = True


def _ownership_env(monkeypatch, tmp_path, proc, responder):
    sent = []
    monkeypatch.setattr(cb.wrapper, "find_blender", lambda e: "/bin/blender")
    monkeypatch.setattr(cb.subprocess, "Popen", lambda *a, **k: proc)
    monkeypatch.setattr(cb.wrapper, "_alive", lambda port: (False, {}))
    monkeypatch.setattr(cb.wrapper, "_load_nonce", lambda port: "n1")

    def fake_request(port, payload, timeout=30):
        sent.append(payload)
        return responder(payload, len(sent))

    monkeypatch.setattr(cb.wrapper, "_request", fake_request)
    monkeypatch.setattr(cb.ingest, "ingest_playblast",
                        lambda *a, **k: {"video": {},
                                         "prompt_template": {"beats": []}})
    return sent


def test_foreign_pid_at_launch_no_exec(monkeypatch, tmp_path):
    proc = _FakeProc()
    sent = _ownership_env(
        monkeypatch, tmp_path, proc,
        lambda pl, n: {"ok": True, "pid": 9999, "nonce": "foreign"})
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"] is False and r["stage"] == "launch"
    assert "foreign" in r["errors"][0] or "not our spawned" in r["errors"][0]
    ops = [p["op"] for p in sent]
    assert "exec" not in ops and "shutdown" not in ops


def test_pid_swap_mid_run_aborts(monkeypatch, tmp_path):
    proc = _FakeProc()
    state = {"swapped": False}

    def responder(pl, n):
        if pl["op"] == "exec" and "camera_rig.py" in pl.get("code", ""):
            state["swapped"] = True
        if state["swapped"]:
            return {"ok": True, "pid": 7777, "nonce": "other"}
        return {"ok": True, "pid": proc.pid, "nonce": "n1",
                "result_json": "{}"}

    sent = _ownership_env(monkeypatch, tmp_path, proc, responder)
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"] is False
    assert "ownership" in r["errors"][0] or "foreign" in r["errors"][0]
    execs = [p for p in sent if p["op"] == "exec"]
    assert state["swapped"] and len(execs) == 2
    assert not any("playblast.py" in p.get("code", "") for p in execs)
    assert not any(p["op"] == "shutdown" for p in sent
                   if state["swapped"])


def test_exec_and_shutdown_carry_nonce(monkeypatch, tmp_path):
    proc = _FakeProc()
    sent = _ownership_env(
        monkeypatch, tmp_path, proc,
        lambda pl, n: {"ok": True, "pid": proc.pid, "nonce": "n1",
                       "result_json": "{}"})
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"], r
    for p in sent:
        if p["op"] in ("exec", "shutdown"):
            assert p.get("nonce") == "n1"


def test_responder_without_identity_rejected(monkeypatch, tmp_path):
    proc = _FakeProc()
    sent = _ownership_env(monkeypatch, tmp_path, proc,
                          lambda pl, n: {"ok": True})
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"] is False and r["stage"] == "launch"
    assert not any(p["op"] == "exec" for p in sent)


@pytest.mark.parametrize("key,val", [
    ("fps", "24"), ("fps", True), ("fps", float("nan")),
    ("fps", float("inf")), ("fps", None), ("frames", "48"),
    ("width", None), ("radius", "big"), ("lens", False),
    ("port", "19713"), ("beats_per_second", float("nan"))])
def test_wrong_type_params_typed_errors(key, val):
    p = _params()
    p.pop(key, None)
    p[key] = val
    bad = cb.validate_params(p)
    assert bad and any(key in b for b in bad)


def test_validate_params_missing_required():
    p = _params()
    for k in ("fps", "frames", "name", "out"):
        p.pop(k)
    bad = cb.validate_params(p)
    assert any("fps" in b for b in bad)
    assert any("frames" in b for b in bad)
    assert any("name" in b for b in bad)
    assert any("out" in b for b in bad)


def test_validate_params_non_dict():
    assert cb.validate_params("nope") == ["params must be a dict"]


def test_run_never_raises_on_junk(tmp_path):
    r = cb.run({"out": str(tmp_path), "name": None, "fps": "x"})
    assert r["ok"] is False and r["stage"] == "validate"


def test_ingest_rejects_nonfinite(tmp_path):
    import math
    for bad_val in (float("nan"), float("inf")):
        meta = _camera_meta()
        meta["frames"][0]["location"] = [bad_val, 0.0, 0.0]
        f = tmp_path / "c.json"
        f.write_text(json.dumps(meta), encoding="utf-8")
        with pytest.raises(ValueError, match="non-finite"):
            ingest.load_camera(str(f))


def test_ingest_rejects_bad_frame_types(tmp_path):
    meta = _camera_meta()
    meta["frames"][0]["location"] = "here"
    f = tmp_path / "c.json"
    f.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="3-vec"):
        ingest.load_camera(str(f))
    meta = _camera_meta()
    meta["fps"] = float("inf")
    f.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="fps"):
        ingest.load_camera(str(f))


def _write_cam(tmp_path, meta):
    f = tmp_path / "c.json"
    f.write_text(json.dumps(meta), encoding="utf-8")
    return str(f)


def test_camera_gap_duplicate_unordered_rejected(tmp_path):
    meta = _camera_meta(f1=4)
    del meta["frames"][2]
    with pytest.raises(ValueError, match="cover|expected"):
        ingest.load_camera(_write_cam(tmp_path, meta))
    meta = _camera_meta(f1=4)
    meta["frames"].insert(1, dict(meta["frames"][1]))
    with pytest.raises(ValueError):
        ingest.load_camera(_write_cam(tmp_path, meta))
    meta = _camera_meta(f1=4)
    meta["frames"][0], meta["frames"][1] = \
        meta["frames"][1], meta["frames"][0]
    with pytest.raises(ValueError, match="order|expected"):
        ingest.load_camera(_write_cam(tmp_path, meta))
    meta = _camera_meta(f1=4)
    meta["frames"][0]["frame"] = 1.5
    with pytest.raises(ValueError, match="int"):
        ingest.load_camera(_write_cam(tmp_path, meta))
    meta = _camera_meta(f1=4)
    meta["frames"] = meta["frames"][:-1]
    with pytest.raises(ValueError, match="cover"):
        ingest.load_camera(_write_cam(tmp_path, meta))


def test_camera_span_and_size_bounds(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "MAX_FRAMES", 10)
    meta = _camera_meta(f1=100)
    with pytest.raises(ValueError, match="span"):
        ingest.load_camera(_write_cam(tmp_path, meta))
    monkeypatch.setattr(ingest, "MAX_FRAMES", 200000)
    monkeypatch.setattr(ingest, "MAX_META_BYTES", 100)
    with pytest.raises(ValueError, match="too large"):
        ingest.load_camera(_write_cam(tmp_path, meta))


def test_camera_exact_coverage_accepted(tmp_path):
    meta = _camera_meta(f0=7, f1=10)
    got = ingest.load_camera(_write_cam(tmp_path, meta))
    assert [f["frame"] for f in got["frames"]] == [7, 8, 9, 10]


def test_beats_fractional_per_second():
    meta = _camera_meta(fps=24, f0=1, f1=48)
    beats = ingest._beats(meta, 0.5)
    assert [b["frame"] for b in beats] == [1, 48]
    beats = ingest._beats(meta, 2)
    ts = [b["t"] for b in beats]
    assert ts[0] == 0.0 and ts[-1] == round(47 / 24, 3)
    assert len(beats) == len({b["frame"] for b in beats})
    meta25 = _camera_meta(fps=24, f0=1, f1=25)
    beats = ingest._beats(meta25, 1)
    assert beats[-1]["frame"] == 25
    assert len(beats) == len({b["frame"] for b in beats})


def test_beats_per_second_out_of_range(tmp_path, monkeypatch):
    mp4 = tmp_path / "s.mp4"
    mp4.write_bytes(b"x")
    (tmp_path / "s.camera.json").write_text(json.dumps(_camera_meta()), encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    for bad in (0, -1, float("nan"), 61, "fast"):
        with pytest.raises((ValueError, TypeError)):
            ingest.ingest_playblast(str(mp4), beats_per_second=bad)


def test_run_without_optional_flags(tmp_path, monkeypatch):
    monkeypatch.setattr(cb.wrapper, "find_blender", lambda e: None)
    p = _params(out=str(tmp_path))
    for k in ("force", "keep_server", "exe", "beats_per_second"):
        p.pop(k, None)
    r = cb.run(p)
    assert r["ok"] is False and r["stage"] == "launch"


def test_run_ingest_oserror_structured(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    monkeypatch.setattr(cb.ingest, "ingest_playblast",
                        lambda *a, **k: (_ for _ in ()).throw(
                            FileExistsError("exists")))
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"] is False and r["stage"] == "ingest"
    assert "exists" in r["errors"][0]


def test_ingest_cli_structured_error(tmp_path, monkeypatch, capsys):
    mp4 = tmp_path / "s.mp4"
    mp4.write_bytes(b"x")
    (tmp_path / "s.camera.json").write_text(json.dumps(_camera_meta()), encoding="utf-8")
    (tmp_path / "s.handoff.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    rc = ingest.main([str(mp4)])
    out = json.loads(capsys.readouterr().out)
    assert rc == 1 and out["ok"] is False
    assert "overwrite" in out["error"]


def test_wrapper_kill_scopes_to_target_port_and_rejects_stale_pid(monkeypatch):
    wr = _load("blender_wrapper_test", BO / "wrapper.py")

    class Args:
        port = 19693

    captured = {}
    killed = []
    monkeypatch.setattr(wr, "_load_state", lambda: {"pid": 1111})
    monkeypatch.setattr(wr, "_alive", lambda port: (False, {}))

    def fake_find_pids(image=None, cmdline_contains=None):
        captured["image"] = image
        captured["cmdline_contains"] = cmdline_contains
        return [2222]

    monkeypatch.setattr(wr, "_find_pids", fake_find_pids)
    monkeypatch.setattr(wr, "_kill_pid", lambda pid: killed.append(pid))
    monkeypatch.setattr(wr.os, "kill", lambda pid, sig: None)
    out = wr.cmd_kill(Args())
    needles = captured["cmdline_contains"]
    assert captured["image"] in ("blender", "blender.exe")
    assert "blender_server.py" in needles
    assert "--port 19693" in needles
    assert killed == [2222]
    assert 1111 not in killed
    assert out["killed_pids"] == [2222]


def test_find_pids_posix_requires_image_and_all_cmdline_needles(monkeypatch):
    wr = _load("blender_wrapper_pids_posix", BO / "wrapper.py")
    monkeypatch.setattr(wr.os, "name", "posix")
    ps_out = """  PID COMM ARGS
  111 blender blender -b --python blender_server.py -- --port 100
  112 blender blender -b --python blender_server.py -- --port 200
  113 python python blender_server.py --port 100
"""
    monkeypatch.setattr(
        wr.subprocess, "run",
        lambda *a, **k: types.SimpleNamespace(stdout=ps_out))
    assert wr._find_pids(
        image="blender",
        cmdline_contains=("blender_server.py", "--port 100")) == [111]


def test_find_pids_windows_query_uses_image_and_all_needles(monkeypatch):
    wr = _load("blender_wrapper_pids_windows", BO / "wrapper.py")
    monkeypatch.setattr(wr.os, "name", "nt")
    captured = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        return types.SimpleNamespace(stdout="111\n")

    monkeypatch.setattr(wr.subprocess, "run", fake_run)
    assert wr._find_pids(
        image="blender.exe",
        cmdline_contains=("blender_server.py", "--port 100")) == [111]
    query = captured["argv"][-1]
    assert query.count("CommandLine -like") == 2
    assert "blender_server.py" in query
    assert "--port 100" in query
    assert " -and " in query


def _rgb_frame(luma, size=64, alternate=0):
    buf = bytearray()
    for i in range(size * size):
        v = luma + (alternate if i % 2 else -alternate)
        v = max(0, min(255, v))
        buf.extend((v, v, v))
    return bytes(buf)


def test_exposure_blank_black_video_is_detected(tmp_path, monkeypatch):
    mp4 = tmp_path / "black.mp4"
    mp4.write_bytes(b"mp4")
    captured = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        return types.SimpleNamespace(
            returncode=0, stdout=_rgb_frame(0) + _rgb_frame(1), stderr=b"")

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    report = ingest.sample_exposure(
        str(mp4), duration=2.0, samples=2, ffmpeg="/bin/ffmpeg")
    assert report["status"] == "blank"
    assert report["blank_kind"] == "black"
    assert report["sample_count"] == 2
    assert any("scale=64:64" in x for x in captured["argv"])


def test_exposure_normal_video_is_ok(tmp_path, monkeypatch):
    mp4 = tmp_path / "normal.mp4"
    mp4.write_bytes(b"mp4")
    monkeypatch.setattr(
        ingest.subprocess, "run",
        lambda *a, **k: types.SimpleNamespace(
            returncode=0, stdout=_rgb_frame(120, alternate=30), stderr=b""))
    report = ingest.sample_exposure(
        str(mp4), duration=2.0, samples=1, ffmpeg="/bin/ffmpeg")
    assert report["status"] == "ok"
    assert report["mean_luma"] == 120
    assert report["max_frame_variance"] > 100


def test_exposure_ffmpeg_missing_is_unavailable(tmp_path, monkeypatch):
    mp4 = tmp_path / "x.mp4"
    mp4.write_bytes(b"mp4")
    monkeypatch.delenv("FFMPEG_EXE", raising=False)
    monkeypatch.setattr(ingest.shutil, "which", lambda name: None)
    report = ingest.sample_exposure(str(mp4), duration=2.0)
    assert report["status"] == "unavailable"


def test_camera_run_aborts_blank_exposure_before_ingest(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"mp4")
    monkeypatch.setattr(
        cb.ingest, "sample_exposure",
        lambda *a, **k: {"status": "blank", "blank_kind": "black",
                         "sample_count": 2})
    called = {"ingest": False}

    def fail_ingest(*args, **kwargs):
        called["ingest"] = True
        raise AssertionError("ingest must not run after blank exposure")

    monkeypatch.setattr(cb.ingest, "ingest_playblast", fail_ingest)
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["ok"] is False
    assert r["stage"] == "exposure"
    assert "black" in r["errors"][0]
    assert called["ingest"] is False


def test_ingest_descriptor_preserves_exposure_report(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"fake-mp4")
    (tmp_path / "shot.camera.json").write_text(
        json.dumps(_camera_meta()), encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    exposure = {"status": "ok", "sample_count": 3, "mean_luma": 77.85}
    desc = ingest.ingest_playblast(str(mp4), exposure=exposure)
    assert desc["exposure"] == exposure
    saved = json.loads((tmp_path / "shot.handoff.json").read_text(encoding="utf-8"))
    assert saved["exposure"] == exposure


def test_camera_run_passes_exposure_report_to_ingest(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"mp4")
    exposure = {"status": "ok", "sample_count": 5, "mean_luma": 80.0}
    monkeypatch.setattr(cb.ingest, "sample_exposure",
                        lambda *a, **k: exposure)
    captured = {}

    def fake_ingest(*args, **kwargs):
        captured.update(kwargs)
        return {"video": {"fps": 24}, "prompt_template": {"beats": [1]}}

    monkeypatch.setattr(cb.ingest, "ingest_playblast", fake_ingest)
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["ok"] is True
    assert captured["exposure"] == exposure


def test_force_removes_stale_handoff_before_blank_exposure(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    (tmp_path / "shot.mp4").write_bytes(b"mp4")
    stale = tmp_path / "shot.handoff.json"
    stale.write_text('{"stale": true}', encoding="utf-8")
    stale_contact = tmp_path / "shot.contact.png"
    stale_contact.write_bytes(b"stale")
    monkeypatch.setattr(
        cb.ingest, "sample_exposure",
        lambda *a, **k: {"status": "blank", "blank_kind": "black",
                         "sample_count": 2})
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["ok"] is False and r["stage"] == "exposure"
    assert not stale.exists()
    assert not stale_contact.exists()


def test_exposure_blank_white_video_is_detected(tmp_path, monkeypatch):
    mp4 = tmp_path / "white.mp4"
    mp4.write_bytes(b"mp4")
    monkeypatch.setattr(
        ingest.subprocess, "run",
        lambda *a, **k: types.SimpleNamespace(
            returncode=0, stdout=_rgb_frame(255) + _rgb_frame(254), stderr=b""))
    report = ingest.sample_exposure(
        str(mp4), duration=2.0, samples=2, ffmpeg="/bin/ffmpeg")
    assert report["status"] == "blank"
    assert report["blank_kind"] == "white"
    assert report["max_white_ratio"] == 1.0


def test_camera_run_aborts_undecodable_exposure_before_ingest(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    (tmp_path / "shot.mp4").write_bytes(b"mp4")
    monkeypatch.setattr(
        cb.ingest, "sample_exposure",
        lambda *a, **k: {"status": "error", "reason": "ffmpeg decode failed"})
    called = {"ingest": False}

    def fail_ingest(*args, **kwargs):
        called["ingest"] = True
        raise AssertionError("ingest must not run after exposure decode error")

    monkeypatch.setattr(cb.ingest, "ingest_playblast", fail_ingest)
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["ok"] is False
    assert r["stage"] == "exposure"
    assert "cannot decode" in r["errors"][0]
    assert called["ingest"] is False


def test_contact_sheet_success_builds_tile_command(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"mp4")
    out = tmp_path / "shot.contact.png"
    captured = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        out.write_bytes(b"png")
        return types.SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    report = ingest.write_contact_sheet(
        str(mp4), str(out), duration=2.0, samples=5, ffmpeg="/bin/ffmpeg")
    assert report["status"] == "ok"
    assert report["tile"] == "3x2"
    assert report["size_bytes"] == 3
    assert "-nostdin" in captured["argv"]
    assert "-y" not in captured["argv"]
    vf = captured["argv"][captured["argv"].index("-vf") + 1]
    assert "scale=160:90" in vf
    assert "tile=3x2" in vf


def test_contact_sheet_refuses_existing_output(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"mp4")
    out = tmp_path / "shot.contact.png"
    out.write_bytes(b"old")
    called = {"run": False}

    def fake_run(*a, **k):
        called["run"] = True
        raise AssertionError("ffmpeg must not run for existing output")

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    report = ingest.write_contact_sheet(
        str(mp4), str(out), duration=2.0, samples=5, ffmpeg="/bin/ffmpeg")
    assert report["status"] == "error"
    assert "overwrite" in report["reason"]
    assert called["run"] is False
    assert out.read_bytes() == b"old"


def test_contact_sheet_missing_ffmpeg_is_unavailable(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"mp4")
    monkeypatch.delenv("FFMPEG_EXE", raising=False)
    monkeypatch.setattr(ingest.shutil, "which", lambda name: None)
    report = ingest.write_contact_sheet(
        str(mp4), str(tmp_path / "sheet.png"), duration=2.0)
    assert report["status"] == "unavailable"


def test_ingest_descriptor_preserves_contact_sheet(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"fake-mp4")
    (tmp_path / "shot.camera.json").write_text(
        json.dumps(_camera_meta()), encoding="utf-8")
    sheet = tmp_path / "shot.contact.png"
    sheet.write_bytes(b"png")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    contact = {"status": "ok", "path": str(sheet), "size_bytes": 3}
    desc = ingest.ingest_playblast(str(mp4), contact_sheet=contact)
    assert desc["contact_sheet"] == contact
    saved = json.loads((tmp_path / "shot.handoff.json").read_text(encoding="utf-8"))
    assert saved["contact_sheet"] == contact


def test_ingest_rejects_missing_contact_sheet(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"fake-mp4")
    (tmp_path / "shot.camera.json").write_text(
        json.dumps(_camera_meta()), encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    contact = {"status": "ok", "path": str(tmp_path / "missing.png")}
    with pytest.raises(ValueError, match="contact sheet"):
        ingest.ingest_playblast(str(mp4), contact_sheet=contact)


def test_contact_sheet_existing_artifact_blocks_clobber(tmp_path):
    (tmp_path / "shot.contact.png").write_bytes(b"png")
    r = cb.run(_params(out=str(tmp_path)))
    assert r["ok"] is False
    assert r["stage"] == "clobber"
    assert "shot.contact.png" in r["errors"][0]


def test_camera_run_passes_contact_sheet_to_ingest(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"mp4")
    monkeypatch.setattr(cb.ingest, "sample_exposure",
                        lambda *a, **k: {"status": "ok"})
    sheet = {"status": "ok", "path": str(tmp_path / "shot.contact.png")}
    monkeypatch.setattr(cb.ingest, "write_contact_sheet",
                        lambda *a, **k: sheet)
    captured = {}

    def fake_ingest(*args, **kwargs):
        captured.update(kwargs)
        return {"video": {"fps": 24}, "prompt_template": {"beats": [1]}}

    monkeypatch.setattr(cb.ingest, "ingest_playblast", fake_ingest)
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["ok"] is True
    assert captured["contact_sheet"] == sheet
    assert r["contact_sheet"] == sheet["path"]


def test_camera_run_aborts_contact_sheet_error_before_ingest(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    (tmp_path / "shot.mp4").write_bytes(b"mp4")
    monkeypatch.setattr(cb.ingest, "sample_exposure",
                        lambda *a, **k: {"status": "ok"})
    monkeypatch.setattr(
        cb.ingest, "write_contact_sheet",
        lambda *a, **k: {"status": "error", "reason": "tile failed"})
    called = {"ingest": False}

    def fail_ingest(*args, **kwargs):
        called["ingest"] = True
        raise AssertionError("ingest must not run after contact failure")

    monkeypatch.setattr(cb.ingest, "ingest_playblast", fail_ingest)
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["ok"] is False
    assert r["stage"] == "contact_sheet"
    assert "tile failed" in r["errors"][0]
    assert called["ingest"] is False
