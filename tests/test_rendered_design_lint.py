"""Rendered design_lint R1: script-error + organic-clip-path."""
import os
import sys

EXT = os.path.join(os.path.dirname(__file__), "..", "extensions",
                   "design-intelligence")
sys.path.insert(0, EXT)


def test_rendered_script_error_reports_uncaught_exception():
    import rendered_checks
    snapshot = {"errors": [{
        "kind": "exception", "message": "ReferenceError: x is not defined",
        "url": "http://127.0.0.1/app.js", "line": 4, "column": 2}],
        "clip_paths": []}
    findings = rendered_checks.check_script_error(snapshot, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "script-error"
    assert "ReferenceError" in findings[0]["evidence"]


def test_rendered_script_error_ignores_empty_snapshot():
    import rendered_checks
    assert rendered_checks.check_script_error(
        {"errors": [], "clip_paths": []}, "index.html") == []


def test_organic_clip_path_flags_many_arbitrary_polygon_vertices():
    import rendered_checks
    polygon = "polygon(3% 8%, 19% 2%, 34% 13%, 48% 4%, 63% 17%, 77% 6%, 91% 20%, 84% 43%, 95% 66%, 72% 91%, 41% 82%, 18% 96%)"
    findings = rendered_checks.check_organic_clip_path({
        "clip_paths": [{"selector": ".blob", "clip_path": polygon}]}, "index.html")
    assert len(findings) == 1
    assert findings[0]["rule"] == "organic-clip-path"
    assert "12 vertices" in findings[0]["evidence"]


def test_organic_clip_path_ignores_common_geometry():
    import rendered_checks
    hexagon = "polygon(25% 0%, 75% 0%, 100% 50%, 75% 100%, 25% 100%, 0% 50%)"
    cut_corners = "polygon(20% 0%, 80% 0%, 100% 20%, 100% 80%, 80% 100%, 20% 100%, 0% 80%, 0% 20%)"
    snapshot = {"clip_paths": [
        {"selector": ".hex", "clip_path": hexagon},
        {"selector": ".cut", "clip_path": cut_corners}]}
    assert rendered_checks.check_organic_clip_path(snapshot, "index.html") == []


def test_organic_clip_path_flags_curved_path_but_not_straight_path():
    import rendered_checks
    curved = {"clip_paths": [{"selector": ".tear", "clip_path": "path('M0 0 C 20 10 30 40 50 50 L 0 50 Z')"}]}
    straight = {"clip_paths": [{"selector": ".angle", "clip_path": "path('M0 0 L100 0 L100 100 Z')"}]}
    assert rendered_checks.check_organic_clip_path(curved, "index.html")
    assert rendered_checks.check_organic_clip_path(straight, "index.html") == []


def test_design_lint_rendered_pipeline_uses_snapshot_and_ignores(monkeypatch, tmp_path):
    import design_lint
    import rendered_capture
    target = tmp_path / "index.html"
    target.write_text("<html><body>x</body></html>", encoding="utf-8")
    monkeypatch.setattr(rendered_capture, "capture", lambda url, timeout=10.0: {
        "url": url,
        "errors": [{"kind": "exception", "message": "boom", "url": url, "line": 1, "column": 1}],
        "clip_paths": [],
    })
    findings, meta = design_lint.run_rendered(str(target))
    assert [f["rule"] for f in findings] == ["script-error"]
    assert meta["rendered"] is True
    ignore = tmp_path / ".designlintignore"
    ignore.write_text('{"files": [], "rules": ["script-error"]}', encoding="utf-8")
    findings, _meta = design_lint.run_rendered(str(target), str(ignore))
    assert findings == []


def test_rendered_capture_rejects_remote_url():
    import rendered_capture
    try:
        rendered_capture.validate_local_target("https://example.com")
    except ValueError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("remote URL accepted")


def test_rendered_capture_finds_extension_venv_websocket(monkeypatch, tmp_path):
    """A clean system Python must still see websocket-client installed in
    the extension's isolated .venv; installer-created dependencies otherwise
    remain unreachable to `python design_lint.py --rendered`."""
    import rendered_capture
    site = tmp_path / ".venv" / "Lib" / "site-packages"
    site.mkdir(parents=True)
    (site / "websocket.py").write_text("MARKER = 'venv-websocket'\n", encoding="utf-8")
    monkeypatch.setitem(__import__("sys").modules, "websocket", None)
    module = rendered_capture._import_websocket(tmp_path)
    assert module.MARKER == "venv-websocket"


def test_rendered_capture_venv_candidates_cover_posix_layout(tmp_path):
    import rendered_capture
    site = tmp_path / ".venv" / "lib" / "python3.11" / "site-packages"
    site.mkdir(parents=True)
    candidates = rendered_capture._venv_site_packages(tmp_path)
    assert site in candidates
