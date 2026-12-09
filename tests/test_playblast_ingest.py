"""playblast ingest, exposure, camera metadata, and contact-sheet tests."""
import hashlib
import json
import types

import pytest

from camera_blocking_support import (
    _camera_meta, _fake_ffprobe, _ffprobe_json, _rgb_frame, ingest)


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


def test_ingest_render_lock_records_exact_artifact_hashes(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"fake-mp4")
    cam = tmp_path / "shot.camera.json"
    cam.write_text(json.dumps(_camera_meta()), encoding="utf-8")
    preview = tmp_path / "shot.preview.png"
    preview.write_bytes(b"preview")
    sheet = tmp_path / "shot.contact.png"
    sheet.write_bytes(b"sheet")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    contact = {"status": "ok", "path": str(sheet), "size_bytes": 5}
    desc = ingest.ingest_playblast(
        str(mp4), preview=str(preview), contact_sheet=contact)
    lock = desc["render_lock"]
    assert lock["algorithm"] == "sha256"
    artifacts = lock["artifacts"]
    assert artifacts["mp4"]["bytes"] == 8
    assert artifacts["mp4"]["sha256"] == hashlib.sha256(b"fake-mp4").hexdigest()
    assert artifacts["camera_json"]["sha256"] == hashlib.sha256(
        cam.read_bytes()).hexdigest()
    assert artifacts["preview_png"]["sha256"] == hashlib.sha256(b"preview").hexdigest()
    assert artifacts["preview_png"]["bytes"] == 7
    assert artifacts["contact_png"]["sha256"] == hashlib.sha256(b"sheet").hexdigest()
    assert artifacts["contact_png"]["bytes"] == 5
    saved = json.loads((tmp_path / "shot.handoff.json").read_text(encoding="utf-8"))
    assert saved["render_lock"] == lock


def test_ingest_rejects_missing_explicit_preview(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"fake-mp4")
    (tmp_path / "shot.camera.json").write_text(
        json.dumps(_camera_meta()), encoding="utf-8")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    with pytest.raises(ValueError, match="preview file missing"):
        ingest.ingest_playblast(
            str(mp4), preview=str(tmp_path / "missing.png"))


def _locked_handoff(tmp_path, monkeypatch):
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"fake-mp4")
    (tmp_path / "shot.camera.json").write_text(
        json.dumps(_camera_meta()), encoding="utf-8")
    preview = tmp_path / "shot.preview.png"
    preview.write_bytes(b"preview")
    sheet = tmp_path / "shot.contact.png"
    sheet.write_bytes(b"sheet")
    monkeypatch.setattr(ingest.subprocess, "run",
                        _fake_ffprobe(_ffprobe_json()))
    monkeypatch.setattr(ingest, "find_ffprobe", lambda: "/bin/ffprobe")
    contact = {"status": "ok", "path": str(sheet), "size_bytes": 5}
    desc = ingest.ingest_playblast(
        str(mp4), preview=str(preview), contact_sheet=contact)
    return tmp_path / "shot.handoff.json", desc, mp4, preview, sheet


def test_verify_render_lock_ok(tmp_path, monkeypatch):
    handoff, desc, mp4, preview, sheet = _locked_handoff(tmp_path, monkeypatch)
    report = ingest.verify_render_lock(str(handoff))
    assert report["ok"] is True
    rows = {r["artifact"]: r for r in report["artifacts"]}
    assert rows["mp4"]["status"] == "ok"
    assert rows["camera_json"]["status"] == "ok"
    assert rows["preview_png"]["status"] == "ok"
    assert rows["contact_png"]["status"] == "ok"
    assert rows["mp4"]["path"] == str(mp4)


def test_verify_render_lock_detects_mutation_and_missing(tmp_path, monkeypatch):
    handoff, desc, mp4, preview, sheet = _locked_handoff(tmp_path, monkeypatch)
    preview.write_bytes(b"mutated")
    sheet.unlink()
    report = ingest.verify_render_lock(str(handoff))
    assert report["ok"] is False
    rows = {r["artifact"]: r for r in report["artifacts"]}
    assert rows["preview_png"]["status"] == "mismatch"
    assert rows["preview_png"]["actual_sha256"] == hashlib.sha256(b"mutated").hexdigest()
    assert rows["contact_png"]["status"] == "missing"


def test_verify_render_lock_cli_success_and_failure(tmp_path, monkeypatch, capsys):
    handoff, desc, mp4, preview, sheet = _locked_handoff(tmp_path, monkeypatch)
    rc = ingest.main(["--verify-lock", str(handoff)])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["ok"] is True
    assert out["api_version"] == 2
    assert out["meta"]["answered_by"]["wrapper"] == "media-tools"
    assert out["verification"]["ok"] is True
    preview.write_bytes(b"mutated")
    rc = ingest.main(["--verify-lock", str(handoff)])
    out = json.loads(capsys.readouterr().out)
    assert rc == 1 and out["ok"] is False
    assert out["api_version"] == 2
    assert out["verification"]["ok"] is False


def test_verify_render_lock_rejects_unlocked_handoff(tmp_path):
    handoff = tmp_path / "bad.handoff.json"
    handoff.write_text(json.dumps({"kind": "camera-blocking-handoff"}), encoding="utf-8")
    with pytest.raises(ValueError, match="render_lock"):
        ingest.verify_render_lock(str(handoff))
