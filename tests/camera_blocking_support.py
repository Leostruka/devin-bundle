"""Shared helpers for camera-blocking and playblast-ingest tests."""
import importlib.util
import json
from pathlib import Path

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


def _params(**over):
    p = {"out": "out", "name": "shot", "fps": 24, "frames": 48,
         "width": 640, "height": 360, "path": "orbit", "radius": 12.0,
         "cam_height": 5.0, "lens": 35.0, "engine": "BLENDER_WORKBENCH",
         "port": 19713, "exe": None, "force": False, "keep_server": False,
         "beats_per_second": 1}
    p.update(over)
    return p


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
    monkeypatch.setattr(cb.ingest, "verify_render_lock",
                        lambda path: {"ok": True,
                                      "kind": "render-lock-verification",
                                      "artifacts": []})
    return sent


def _rgb_frame(luma, size=64, alternate=0):
    buf = bytearray()
    for i in range(size * size):
        v = luma + (alternate if i % 2 else -alternate)
        v = max(0, min(255, v))
        buf.extend((v, v, v))
    return bytes(buf)
