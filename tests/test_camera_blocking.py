"""camera-blocking validation, clobber, orchestration, ownership, and wrapper tests."""
import json
import types

import pytest

from camera_blocking_support import BO, _fake_run_env, _load, _params, cb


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
    monkeypatch.setattr(cb.ingest, "verify_render_lock",
                        lambda path: {"ok": True,
                                      "kind": "render-lock-verification",
                                      "artifacts": []})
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
    monkeypatch.setattr(cb.ingest, "verify_render_lock",
                        lambda path: {"ok": True,
                                      "kind": "render-lock-verification",
                                      "artifacts": []})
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


def test_wrapper_status_tolerates_pid_inventory_timeout(monkeypatch):
    wr = _load("blender_wrapper_status_timeout", BO / "wrapper.py")

    class Args:
        port = 19693
        exe = None

    def timeout_find_pids(image=None, cmdline_contains=None):
        raise wr.subprocess.TimeoutExpired(["powershell"], 15)

    monkeypatch.setattr(wr, "_alive", lambda port: (False, {}))
    monkeypatch.setattr(wr, "_load_state", lambda: {})
    monkeypatch.setattr(wr, "find_blender", lambda explicit=None: None)
    monkeypatch.setattr(wr, "_find_pids", timeout_find_pids)
    out = wr.cmd_status(Args())
    assert out["ok"] is True
    assert out["blender_pids"] == []
    assert "blender_pids_error" in out


def test_alive_invalid_json_is_down_not_a_crash(monkeypatch):
    wr = _load("blender_wrapper_alive_json", BO / "wrapper.py")

    def bad_request(port, payload, timeout=30):
        raise json.JSONDecodeError("Expecting value", "not-json", 0)

    monkeypatch.setattr(wr, "_request", bad_request)
    assert wr._alive(19693) == (False, {})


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


def test_camera_run_verifies_render_lock_after_ingest(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    mp4 = tmp_path / "shot.mp4"
    mp4.write_bytes(b"mp4")
    monkeypatch.setattr(cb.ingest, "sample_exposure",
                        lambda *a, **k: {"status": "ok"})
    report = {"ok": True, "kind": "render-lock-verification",
              "artifacts": [{"artifact": "mp4", "status": "ok"}]}
    captured = {}

    def fake_verify(path):
        captured["path"] = path
        return report

    monkeypatch.setattr(cb.ingest, "verify_render_lock", fake_verify)
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["ok"] is True
    assert captured["path"] == str(tmp_path / "shot.handoff.json")
    assert r["render_lock"] == report


def test_camera_run_aborts_on_render_lock_mismatch(tmp_path, monkeypatch):
    _fake_run_env(monkeypatch, tmp_path)
    (tmp_path / "shot.mp4").write_bytes(b"mp4")
    monkeypatch.setattr(cb.ingest, "sample_exposure",
                        lambda *a, **k: {"status": "ok"})
    report = {"ok": False, "kind": "render-lock-verification",
              "artifacts": [
                  {"artifact": "mp4", "status": "ok"},
                  {"artifact": "preview_png", "status": "mismatch"}]}
    monkeypatch.setattr(cb.ingest, "verify_render_lock", lambda path: report)
    r = cb.run(_params(out=str(tmp_path), force=True))
    assert r["ok"] is False
    assert r["stage"] == "render_lock"
    assert "preview_png:mismatch" in r["errors"][0]
    assert r["render_lock"] == report


def _write_shotlist(tmp_path, shots, version=1):
    path = tmp_path / "shots.json"
    path.write_text(json.dumps({"version": version, "shots": shots}),
                    encoding="utf-8")
    return path


def test_shotlist_runs_sequentially_with_merged_overrides(tmp_path, monkeypatch):
    shotlist = _write_shotlist(tmp_path, [
        {"name": "one", "frames": 24},
        {"name": "two", "path": "dolly", "lens": 50},
    ])
    calls = []

    def fake_run(p):
        calls.append(dict(p))
        return {"ok": True, "handoff": str(tmp_path / f"{p['name']}.handoff.json"),
                "render_lock": {"ok": True}}

    monkeypatch.setattr(cb, "run", fake_run)
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is True
    assert result["shots_total"] == 2
    assert result["shots_completed"] == 2
    assert [p["name"] for p in calls] == ["one", "two"]
    assert calls[0]["frames"] == 24
    assert calls[1]["frames"] == 48
    assert calls[1]["path"] == "dolly"
    assert calls[1]["lens"] == 50
    summary = json.loads((tmp_path / "shotlist.summary.json").read_text(encoding="utf-8"))
    assert summary["kind"] == "camera-shotlist-summary"
    assert [row["status"] for row in summary["shots"]] == ["ok", "ok"]


def test_shotlist_preflight_detects_later_clobber_before_first_run(tmp_path, monkeypatch):
    shotlist = _write_shotlist(tmp_path, [{"name": "one"}, {"name": "two"}])
    (tmp_path / "two.mp4").write_bytes(b"existing")
    called = []
    monkeypatch.setattr(cb, "run", lambda p: called.append(p) or {"ok": True})
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_clobber"
    assert "two.mp4" in result["errors"][0]
    assert called == []


def test_shotlist_fail_fast_writes_partial_summary(tmp_path, monkeypatch):
    shotlist = _write_shotlist(tmp_path, [
        {"name": "one"}, {"name": "two"}, {"name": "three"}])
    calls = []

    def fake_run(p):
        calls.append(p["name"])
        if p["name"] == "two":
            return {"ok": False, "stage": "ingest", "errors": ["bad ingest"]}
        return {"ok": True, "handoff": str(tmp_path / f"{p['name']}.handoff.json")}

    monkeypatch.setattr(cb, "run", fake_run)
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "ingest"
    assert result["failed_shot"] == "two"
    assert calls == ["one", "two"]
    summary = json.loads((tmp_path / "shotlist.summary.json").read_text(encoding="utf-8"))
    assert [row["status"] for row in summary["shots"]] == ["ok", "failed", "not_run"]
    assert summary["shots_completed"] == 1


def test_shotlist_rejects_duplicate_names_and_unknown_overrides(tmp_path, monkeypatch):
    shotlist = _write_shotlist(tmp_path, [
        {"name": "one"}, {"name": "one", "port": 20000}])
    monkeypatch.setattr(cb, "run", lambda p: {"ok": True})
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_validate"
    assert any("duplicate" in error for error in result["errors"])
    assert any("unknown" in error and "port" in error for error in result["errors"])


def test_shotlist_rejects_keep_server(tmp_path):
    shotlist = _write_shotlist(tmp_path, [{"name": "one"}])
    result = cb.run_shotlist(
        _params(out=str(tmp_path), keep_server=True), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_validate"
    assert any("keep_server" in error for error in result["errors"])


def test_shotlist_cli_envelope_success(tmp_path, monkeypatch, capsys):
    shotlist = _write_shotlist(tmp_path, [{"name": "one"}])
    monkeypatch.setattr(cb, "run", lambda p: {"ok": True, "handoff": "h"})
    rc = cb.main(["--out", str(tmp_path), "--shotlist", str(shotlist)])
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert payload["ok"] is True
    assert payload["api_version"] == 2
    assert payload["meta"]["answered_by"]["wrapper"] == "blender-operator"
    assert payload["shots_completed"] == 1


def test_shotlist_rejects_casefold_duplicate_names_for_windows(tmp_path):
    shotlist = _write_shotlist(tmp_path, [{"name": "One"}, {"name": "one"}])
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_validate"
    assert any("duplicate" in error for error in result["errors"])


def test_shotlist_creates_out_so_failure_summary_is_not_lost(tmp_path, monkeypatch):
    out = tmp_path / "new-out"
    shotlist = _write_shotlist(tmp_path, [{"name": "one"}])
    monkeypatch.setattr(cb, "run", lambda p: {
        "ok": False, "stage": "ingest", "errors": ["bad ingest"]})
    result = cb.run_shotlist(_params(out=str(out)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "ingest"
    assert (out / "shotlist.summary.json").is_file()


def test_shotlist_rejects_invalid_override_before_run(tmp_path, monkeypatch):
    shotlist = _write_shotlist(tmp_path, [{"name": "one", "frames": 999}])
    called = []
    monkeypatch.setattr(cb, "run", lambda p: called.append(p) or {"ok": True})
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_validate"
    assert any("frames" in error for error in result["errors"])
    assert called == []


def test_shotlist_existing_summary_blocks_without_force(tmp_path, monkeypatch):
    shotlist = _write_shotlist(tmp_path, [{"name": "one"}])
    (tmp_path / "shotlist.summary.json").write_text("{}", encoding="utf-8")
    called = []
    monkeypatch.setattr(cb, "run", lambda p: called.append(p) or {"ok": True})
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_clobber"
    assert "shotlist.summary.json" in result["errors"][0]
    assert called == []


def test_shotlist_rejects_deeply_nested_json_without_crash(tmp_path):
    depth = 20000
    path = tmp_path / "shots.json"
    path.write_text("[" * depth + "0" + "]" * depth, encoding="utf-8")
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(path))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_validate"
    assert any("invalid JSON" in error for error in result["errors"])


@pytest.mark.parametrize("version", [True, 1.0])
def test_shotlist_rejects_non_integer_version(tmp_path, monkeypatch, version):
    shotlist = _write_shotlist(tmp_path, [{"name": "one"}], version=version)
    monkeypatch.setattr(cb, "run", lambda p: {"ok": True})
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_validate"
    assert any("version" in error for error in result["errors"])


def test_shotlist_rejects_null_override_instead_of_failing_later(tmp_path, monkeypatch):
    shotlist = _write_shotlist(
        tmp_path, [{"name": "one", "beats_per_second": None}])
    called = []
    monkeypatch.setattr(cb, "run", lambda p: called.append(p) or {"ok": True})
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_validate"
    assert any("null" in error and "beats_per_second" in error
               for error in result["errors"])
    assert called == []


@pytest.mark.parametrize("key", ["fps", "frames", "width", "height", "port"])
def test_integer_fields_reject_fractional_values(key):
    bad = cb.validate_params(_params(**{key: 1.5}))
    assert bad and key in bad[0] and "integer" in bad[0]


def test_shotlist_rejects_fractional_width_before_run(tmp_path, monkeypatch):
    shotlist = _write_shotlist(tmp_path, [{"name": "one", "width": 640.5}])
    called = []
    monkeypatch.setattr(cb, "run", lambda p: called.append(p) or {"ok": True})
    result = cb.run_shotlist(_params(out=str(tmp_path)), str(shotlist))
    assert result["ok"] is False
    assert result["stage"] == "shotlist_validate"
    assert any("width" in error and "integer" in error
               for error in result["errors"])
    assert called == []
