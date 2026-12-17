"""Tests for extensions/ui-oracle/oracle.py (ticket 07).

Gate of record: `python -m pytest tests/test_ui_oracle.py -q`.
Contract pins: no eval-shaped CDP method passes the transport boundary,
dual-channel verdict logic, PNG decode correctness, golden visual suite
measuring FP/FN when a chromium endpoint is available (skip otherwise,
measurements recorded in the session ledger when run live).
"""

import json
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "extensions" / "ui-oracle" / "oracle.py"
FIXTURES = REPO / "tests" / "fixtures" / "ui-oracle"

sys.path.insert(0, str(REPO / "extensions" / "ui-oracle"))
import oracle  # noqa: E402


# ---- unit: PNG codec ----

def encode_png_rgb(width, height, pixels):
    """Minimal PNG encoder for roundtrip tests. pixels: rows of
    [(r,g,b), ...]."""
    raw = b""
    for row in pixels:
        raw += b"\x00"
        for r, g, b in row:
            raw += bytes((r, g, b))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)

    def chunk(ctype, data):
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data \
            + struct.pack(">I", crc)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


def test_png_roundtrip_unfiltered():
    px = [[(255, 0, 0), (0, 255, 0)], [(0, 0, 255), (255, 255, 255)]]
    data = encode_png_rgb(2, 2, px)
    w, h, ch, rows = oracle.decode_png(data)
    assert (w, h, ch) == (2, 2, 3)
    assert rows[0][0:3] == bytes((255, 0, 0))
    assert rows[0][3:6] == bytes((0, 255, 0))
    assert rows[1][0:3] == bytes((0, 0, 255))


def test_png_rejects_non_png():
    with pytest.raises(ValueError):
        oracle.decode_png(b"not a png at all")


def test_region_luminance_white_black():
    white = [[(255, 255, 255)] * 4 for _ in range(4)]
    black = [[(0, 0, 0)] * 4 for _ in range(4)]
    rows_w = oracle.decode_png(encode_png_rgb(4, 4, white))[3]
    rows_b = oracle.decode_png(encode_png_rgb(4, 4, black))[3]
    assert oracle.region_luminance(rows_w, 3, 0, 0, 4, 4) > 250
    assert oracle.region_luminance(rows_b, 3, 0, 0, 4, 4) < 5


# ---- unit: tree ----

def test_compact_tree_and_text():
    node = {
        "nodeType": 9, "nodeName": "#document",
        "children": [{
            "nodeType": 1, "nodeName": "BODY",
            "attributes": [],
            "children": [
                {"nodeType": 1, "nodeName": "H1",
                 "attributes": ["id", "headline"],
                 "children": [{"nodeType": 3,
                               "nodeValue": "Revenue grew"}]},
                {"nodeType": 3, "nodeValue": "   "},
            ]}]}
    tree = oracle.compact_tree(node)
    assert tree is not None
    body = tree["children"][0]
    assert body["tag"] == "body"
    h1 = body["children"][0]
    assert h1["tag"] == "h1"
    assert h1["attrs"]["id"] == "headline"
    flat = oracle.tree_text(tree)
    assert "Revenue grew" in flat
    # whitespace-only text node dropped
    assert len(body["children"]) == 1


# ---- unit: verdict logic ----

def test_verdict_dual_channel_requires_all():
    both_pass = [{"pass": True}, {"pass": True}]
    assert oracle.verdict_from(both_pass) == "pass"
    one_fails = [{"pass": True, "channel": "tree"},
                 {"pass": False, "channel": "pixels"}]
    assert oracle.verdict_from(one_fails) == "fail"
    assert oracle.verdict_from([]) == "inconclusive"


# ---- unit: transport refuses eval-shaped methods ----

def test_eval_shaped_methods_refused():
    client = oracle.CDPClient.__new__(oracle.CDPClient)
    for method in ("Runtime.evaluate", "Runtime.callFunctionOn",
                   "Runtime.getProperties",
                   "Page.addScriptToEvaluateOnNewDocument"):
        with pytest.raises(PermissionError):
            client.call(method, {})


def test_source_contains_no_eval_call():
    """Belt-and-braces: the adapter itself never calls typed-away
    surfaces. Docstring mentions are fine; .call usage is pinned."""
    src = CLI.read_text(encoding="utf-8")
    for line in src.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or "REFUSED" in stripped \
                or "forbid" in stripped.lower():
            continue
        if ".call(" in stripped and "Runtime." in stripped:
            raise AssertionError("eval-shaped call in source: " + line)


# ---- live golden suite ----

def find_chrome():
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for c in candidates:
        if Path(c).is_file():
            return c
    for name in ("chrome", "chromium", "google-chrome", "msedge"):
        hit = shutil.which(name)
        if hit:
            return hit
    return None


@pytest.fixture(scope="module")
def browser_endpoint(tmp_path_factory):
    chrome = find_chrome()
    if not chrome:
        pytest.skip("no chromium-family browser found")
    try:
        import websocket
        if not hasattr(websocket, "create_connection"):
            raise ImportError("module present but lacks create_connection"
                              " (namespace shadow or wrong package)")
    except ImportError:
        pytest.skip("websocket-client not installed or shadowed "
                    "(extensions/ui-oracle/requirements.txt)")
    port = 9333
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            pytest.skip("port %d busy" % port)
    profile = tmp_path_factory.mktemp("oracle-profile")
    proc = subprocess.Popen(
        [chrome, "--headless=new", "--remote-debugging-port=%d" % port,
         "--user-data-dir=%s" % profile, "--no-first-run",
         "--window-size=800,600", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    endpoint = "127.0.0.1:%d" % port
    deadline = time.time() + 15
    up = False
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                    "http://%s/json/version" % endpoint, timeout=1) as r:
                if r.status == 200:
                    up = True
                    break
        except Exception:
            time.sleep(0.3)
    if not up:
        proc.kill()
        pytest.skip("browser endpoint did not come up")
    yield endpoint
    # process-tree kill: chrome detaches children, and a leaked
    # listener on the fixed port silently degrades later runs to
    # port-busy skips - a false-negative factory. taskkill /T takes
    # the whole tree on Windows; posix kill is process-group enough
    # for the spike.
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True)
        # chrome re-parents its real browser process OUT of the
        # launcher tree, so tree-killing the launcher misses it.
        # whoever owns the debug port afterwards IS the browser.
        import re as _re
        deadline = time.time() + 2
        listening = False
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port),
                                              timeout=0.1):
                    listening = True
            except OSError:
                listening = False
                break
            time.sleep(0.05)
        if listening:
            out = subprocess.run(["netstat", "-ano"], capture_output=True,
                                 text=True).stdout
            for line in out.splitlines():
                if "LISTENING" in line and _re.search(
                        r":%d\s" % port, line):
                    owner = line.split()[-1]
                    subprocess.run(["taskkill", "/F", "/T", "/PID", owner],
                                   capture_output=True)
                    break
    else:
        proc.kill()
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


@pytest.fixture(scope="module")
def fixture_server():
    import functools
    import http.server
    import threading
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(FIXTURES))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:%d" % port
    srv.shutdown()
    srv.server_close()


def run_cli(*argv, timeout=30):
    proc = subprocess.run(
        [sys.executable, str(CLI)] + [str(a) for a in argv],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", cwd=str(REPO), timeout=timeout)
    out = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return proc.returncode, out


def test_golden_suite_fp_fn(browser_endpoint, fixture_server, tmp_path):
    """Positive controls must pass, negative controls must fail.
    FP rate = negatives passing; FN rate = positives failing.
    The ticket budget: FP <= 5% or the gap is recorded."""
    url = fixture_server + "/positive.html"
    ep = browser_endpoint

    rc, out = run_cli("navigate", url, "--endpoint", ep, "--settle", 2)
    assert rc == 0, out

    positives = [
        ["--expect-selector", "#headline"],
        ["--expect-selector", "#cta"],
        ["--expect-text", "Revenue grew forty percent"],
        # lit-box: white interior, high luminance region
        ["--expect-region-lit", "25,125,70,70,200,255"],
        # dark-box: black, low luminance
        ["--expect-region-lit", "25,225,70,70,0,40"],
    ]
    negatives = [
        ["--expect-selector", "#nonexistent-element"],
        ["--expect-text", "this text is not on the page"],
        # lit region claimed dark: must fail
        ["--expect-region-lit", "25,125,70,70,0,40"],
        # dark region claimed lit: must fail
        ["--expect-region-lit", "25,225,70,70,200,255"],
    ]

    pos_args = [item for spec in positives for item in spec]
    neg_args = [item for spec in negatives for item in spec]
    pos_rc, pos_out = run_cli("assert", "--endpoint", ep, *pos_args)
    neg_rc, neg_out = run_cli("assert", "--endpoint", ep, *neg_args)
    pos_results = pos_out.get("results") or []
    neg_results = neg_out.get("results") or []
    pos_total = len(pos_results)
    pos_pass = sum(1 for r in pos_results if r.get("pass") is True)
    neg_total = len(neg_results)
    neg_pass = sum(1 for r in neg_results if r.get("pass") is True)
    assert pos_total == len(positives), pos_out
    assert neg_total == len(negatives), neg_out
    assert pos_rc == 0, pos_out
    details = {"positive": {"rc": pos_rc, "verdict": pos_out.get("verdict"),
                            "results": pos_results},
               "negative": {"rc": neg_rc, "verdict": neg_out.get("verdict"),
                            "results": neg_results}}

    fp_rate = neg_pass / neg_total if neg_total else 0.0
    fn_rate = 1 - pos_pass / pos_total if pos_total else 0.0
    # measurement always reported, even when failing the budget
    print("\nGOLDEN-MEASUREMENT fp_rate=%.3f fn_rate=%.3f "
          "pos=%d/%d neg_falsepass=%d/%d" % (
              fp_rate, fn_rate, pos_pass, pos_total,
              neg_pass, neg_total))
    assert fp_rate <= 0.05, \
        "FP budget breached: %s" % json.dumps(details)
    assert fn_rate == 0.0, \
        "positive control failures: %s" % json.dumps(details)


def test_dual_channel_assert_combines(browser_endpoint, fixture_server):
    """One assertion spanning both channels: tree says the element
    exists, pixels say its region is lit. Both must pass."""
    url = fixture_server + "/positive.html"
    ep = browser_endpoint
    run_cli("navigate", url, "--endpoint", ep, "--settle", 2)
    rc, out = run_cli(
        "assert", "--endpoint", ep,
        "--expect-selector", "#lit-box",
        "--expect-region-lit", "25,125,70,70,200,255")
    assert rc == 0, out
    assert sorted(out["channels"]) == ["pixels", "tree"]

    # same but pixel channel wrong: dual verdict must fail even though
    # the tree channel passes
    rc, out = run_cli(
        "assert", "--endpoint", ep,
        "--expect-selector", "#lit-box",
        "--expect-region-lit", "25,125,70,70,0,40")
    assert rc == 1
    assert out["verdict"] == "fail"


def test_capture_hashed_artifact(browser_endpoint, fixture_server,
                                 tmp_path):
    url = fixture_server + "/positive.html"
    ep = browser_endpoint
    run_cli("navigate", url, "--endpoint", ep, "--settle", 2)
    target = tmp_path / "shot.png"
    rc, out = run_cli("capture", "--endpoint", ep, "--out", target)
    assert rc == 0, out
    import hashlib
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    assert out["sha256"] == digest
    # overwrite refusal
    rc, out = run_cli("capture", "--endpoint", ep, "--out", target)
    assert rc == 2
    assert out["error"]["code"] == "overwrite_refused"


def test_report_writes_hashed_artifacts(browser_endpoint,
                                        fixture_server, tmp_path):
    url = fixture_server + "/positive.html"
    ep = browser_endpoint
    run_cli("navigate", url, "--endpoint", ep, "--settle", 2)
    rc, out = run_cli(
        "report", "--endpoint", ep, "--out-dir", tmp_path,
        "--expect-selector", "#headline")
    assert rc == 0, out
    assert out["verdict"] == "pass"
    arts = out["artifacts"]
    assert Path(arts["pixels"]["path"]).is_file()
    assert arts["pixels"]["sha256"][:12] in arts["pixels"]["path"]
    assert Path(arts["tree"]["path"]).is_file()


def test_unreachable_endpoint_typed_error():
    rc, out = run_cli("capture", "--endpoint", "127.0.0.1:9",
                      timeout=20)
    assert rc == 1
    assert out["error"]["code"] == "endpoint_unreachable"
    assert out["api_version"] == 2

def test_out_of_bounds_region_is_not_a_silent_zero():
    """Oracle integrity: a region outside the image (or degenerate)
    must never evaluate as luminance 0.0 - that false-passes dark
    assertions on typos. Adversarial review catch."""
    white = [[(255, 255, 255)] * 4 for _ in range(4)]
    rows = oracle.decode_png(oracle_encode := encode_png_rgb(4, 4, white))[3]
    # fully outside the 4x4 image
    lum = oracle.region_luminance(rows, 3, 100, 100, 10, 10)
    assert lum != 0.0 or lum is None,         "out-of-bounds region must not produce a confident zero"
