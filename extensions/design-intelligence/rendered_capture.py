#!/usr/bin/env python3
"""Owned-loopback Chromium capture for rendered design_lint rules.

Phase R1 launches a temporary headless Chromium instance with an isolated
profile, captures load-time script failures and computed clip-path values,
then always terminates the owned process. Only file:// and loopback HTTP(S)
targets are accepted; remote capture is deliberately out of scope.
"""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import shutil as _shutil
import time
import urllib.parse
import urllib.request

from rendered_snapshot_js import RENDERED_SNAPSHOT_JS

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def validate_local_target(url):
    parsed = urllib.parse.urlparse(str(url))
    if parsed.scheme in ("http", "https"):
        host = (parsed.hostname or "").lower()
        if host not in _LOOPBACK_HOSTS:
            raise ValueError(
                "rendered capture is restricted to file or loopback URLs")
    elif parsed.scheme not in ("file", ""):
        raise ValueError(f"unsupported rendered target scheme: {parsed.scheme}")
    return str(url)


def target_to_url(target):
    text = str(target)
    if text.startswith(("http://", "https://", "file://")):
        return validate_local_target(text)
    path = Path(text)
    if path.is_dir():
        path = path / "index.html"
    if not path.is_file():
        raise ValueError(f"rendered target not found: {target}")
    return path.resolve().as_uri()


def _venv_site_packages(extension_root=None):
    """Existing site-packages dirs in the extension's isolated venv.

    Both Windows (`Lib/site-packages`) and POSIX (`lib/pythonX.Y/site-packages`)
    layouts are accepted independent of the host running the linter so tests
    and cross-platform checkouts can inspect either shape.
    """
    root = Path(extension_root) if extension_root else Path(__file__).resolve().parent
    venv = root / ".venv"
    candidates = [venv / "Lib" / "site-packages"]
    candidates.extend(sorted((venv / "lib").glob("python*/site-packages")))
    return [path for path in candidates if path.is_dir()]


def _import_websocket(extension_root=None):
    """Import websocket-client, falling back to the extension venv.

    Installers intentionally isolate extension dependencies. The lint skill is
    nevertheless invoked with the ambient Python, so without this fallback the
    installed dependency is present but unreachable on a clean system Python.
    """
    try:
        import websocket
        return websocket
    except ImportError as first_error:
        for site in _venv_site_packages(extension_root):
            text = str(site)
            if text not in sys.path:
                sys.path.insert(0, text)
        if sys.modules.get("websocket") is None:
            sys.modules.pop("websocket", None)
        try:
            import websocket
            return websocket
        except ImportError:
            raise first_error


def find_browser():
    override = os.environ.get("DESIGN_LINT_BROWSER")
    candidates = []
    if override:
        candidates.append(override)
    candidates.extend(["chrome", "chromium", "chromium-browser", "msedge"])
    if sys.platform == "win32":
        roots = [os.environ.get("PROGRAMFILES", ""),
                 os.environ.get("PROGRAMFILES(X86)", ""),
                 os.environ.get("LOCALAPPDATA", "")]
        candidates.extend(str(Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe")
                          for root in roots if root)
        candidates.extend(str(Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
                          for root in roots if root)
    for candidate in candidates:
        found = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
        if found:
            return found
    return None


def _free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _http_json(url, timeout=1.0):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


class _MiniCDP:
    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0
        self.events = []

    def _recv(self):
        msg = json.loads(self.ws.recv())
        if msg.get("method"):
            self.events.append(msg)
        return msg

    def call(self, method, params=None, session_id=None):
        self.next_id += 1
        mid = self.next_id
        frame = {"id": mid, "method": method, "params": params or {}}
        if session_id:
            frame["sessionId"] = session_id
        self.ws.send(json.dumps(frame))
        while True:
            msg = self._recv()
            if msg.get("id") != mid:
                continue
            if "error" in msg:
                raise RuntimeError(f"cdp {method}: {msg['error']}")
            return msg.get("result") or {}

    def pump_until(self, method_name, deadline):
        while time.monotonic() < deadline:
            try:
                msg = self._recv()
            except Exception:
                return False
            if msg.get("method") == method_name:
                return True
        return False


def _load_error_events(events):
    errors = []
    for msg in events:
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "Runtime.exceptionThrown":
            detail = params.get("exceptionDetails") or {}
            exc = detail.get("exception") or {}
            text = detail.get("text") or ""
            description = exc.get("description") or exc.get("value") or ""
            message = description if text in ("", "Uncaught") and description else (text or description or "uncaught exception")
            errors.append({
                "kind": "exception", "message": message,
                "url": detail.get("url") or "",
                "line": detail.get("lineNumber") or 0,
                "column": detail.get("columnNumber") or 0,
            })
        elif method == "Log.entryAdded":
            entry = params.get("entry") or {}
            source = entry.get("source")
            if entry.get("level") == "error" and source in ("javascript", "other"):
                errors.append({
                    "kind": "log", "message": entry.get("text") or "script error",
                    "url": entry.get("url") or "",
                    "line": entry.get("lineNumber") or 0,
                    "column": 0,
                })
    return errors


def _terminate_owned_tree(proc):
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=5)
        return
    try:
        proc.terminate()
        proc.wait(timeout=2)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _cleanup_owned_browser(proc, profile):
    """Kill only browser processes carrying this capture's unique profile.

    On Windows the chrome.exe launcher often exits after spawning the real
    browser process, so taskkill on the launcher PID is insufficient. The
    temp profile path is unique to this capture and never appears in the
    user's normal browser command lines.
    """
    _terminate_owned_tree(proc)
    if sys.platform == "win32":
        escaped = str(profile).replace("'", "''")
        command = (
            "Get-CimInstance Win32_Process | Where-Object {"
            "($_.Name -in 'chrome.exe','msedge.exe') -and "
            f"$_.CommandLine -like '*{escaped}*'"
            "} | ForEach-Object { Stop-Process -Id $_.ProcessId -Force "
            "-ErrorAction SilentlyContinue }")
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", command],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=8)
        except Exception:
            pass


def _snapshot_payload(url, errors, snapshot):
    """Normalize the browser snapshot into the public capture payload."""
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    return {
        "url": url,
        "errors": errors,
        "clip_paths": snapshot.get("clip_paths") or [],
        "raster_candidates": snapshot.get("raster_candidates") or [],
        "line_blocks": snapshot.get("line_blocks") or [],
        "layout_columns": snapshot.get("layout_columns") or [],
        "edge_scrollers": snapshot.get("edge_scrollers") or [],
        "overflow_candidates": snapshot.get("overflow_candidates") or [],
        "text_blocks": snapshot.get("text_blocks") or [],
        "positioned_children": snapshot.get("positioned_children") or [],
        "rhythm_blocks": snapshot.get("rhythm_blocks") or [],
        "occlusion_probes": snapshot.get("occlusion_probes") or [],
        "occlusion_structures": snapshot.get("occlusion_structures") or [],
        "viewport": snapshot.get("viewport") or {},
    }


def capture(url, timeout=10.0):
    """Capture a local rendered page. Raises RuntimeError with typed prefix
    when the optional browser/dependency lane is unavailable."""
    url = validate_local_target(url)
    browser = find_browser()
    if not browser:
        raise RuntimeError("browser_unavailable: Chromium/Chrome/Edge executable not found")
    try:
        websocket = _import_websocket()
    except ImportError as exc:
        raise RuntimeError("dependency_unavailable: websocket-client is required for --rendered") from exc

    port = _free_port()
    profile = tempfile.mkdtemp(prefix="design-lint-browser-")
    try:
        cmd = [
            browser, "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--disable-extensions",
            "--disable-background-networking", "--mute-audio",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={profile}", "about:blank",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        ws = None
        try:
            version_url = f"http://127.0.0.1:{port}/json/version"
            deadline = time.monotonic() + timeout
            version = None
            while time.monotonic() < deadline:
                # The Windows launcher may exit after spawning the browser;
                # liveness is the loopback CDP endpoint, not this PID.
                try:
                    version = _http_json(version_url, timeout=0.5)
                    break
                except Exception:
                    time.sleep(0.05)
            if not version:
                raise RuntimeError("browser_unavailable: CDP endpoint did not start")
            ws = websocket.create_connection(
                version["webSocketDebuggerUrl"], timeout=timeout,
                suppress_origin=True)
            cdp = _MiniCDP(ws)
            target = cdp.call("Target.createTarget", {"url": "about:blank"})
            attached = cdp.call("Target.attachToTarget", {
                "targetId": target["targetId"], "flatten": True})
            session = attached["sessionId"]
            for method in ("Runtime.enable", "Log.enable", "Page.enable"):
                cdp.call(method, {}, session)
            cdp.call("Emulation.setDeviceMetricsOverride", {
                "width": 1280, "height": 800,
                "deviceScaleFactor": 1, "mobile": False}, session)
            cdp.call("Page.navigate", {"url": url}, session)
            cdp.pump_until("Page.loadEventFired", time.monotonic() + timeout)
            result = cdp.call("Runtime.evaluate", {
                "expression": RENDERED_SNAPSHOT_JS, "returnByValue": True}, session)
            snapshot = ((result.get("result") or {}).get("value")) or {}
            return _snapshot_payload(url, _load_error_events(cdp.events), snapshot)
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:
                    pass
            _cleanup_owned_browser(proc, profile)
    finally:
        # Windows browser children can take a moment to release profile files
        # after Stop-Process succeeds. Retry briefly, then leave cleanup as
        # best-effort rather than masking the lint result.
        for _attempt in range(25):
            _shutil.rmtree(profile, ignore_errors=True)
            if not Path(profile).exists():
                break
            time.sleep(0.2)
