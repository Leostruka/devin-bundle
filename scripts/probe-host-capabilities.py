#!/usr/bin/env python3
"""probe-host-capabilities - read-only host capability matrix for benchmarks.

Reports the local capabilities that decide whether a benchmark can run:
tool commands and versions, disk headroom, selected dependency directories,
GPU visibility, and network probe state. Network is not probed by default.
Licenses, privacy posture, and telemetry policy are never inferred; they
remain human declarations. Stdout is Envelope v2 JSON. --out refuses to
overwrite existing files.
"""
import argparse
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind  # noqa: E402

_stamp, _dumps = bind("probe-host-capabilities")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

COMMAND_PROBES = {
    "blender": ["--version"],
    "node": ["--version"],
    "npm": ["--version"],
    "npx": ["--version"],
    "ffmpeg": ["-version"],
    "ffprobe": ["-version"],
    "cargo": ["--version"],
    "rustc": ["--version"],
    "pyright": ["--version"],
    "git": ["--version"],
}

DEPENDENCY_PATHS = {
    "remotion_node_modules": os.path.join(
        "extensions", "remotion-render", "templates", "remotion-project",
        "node_modules"),
    "remotion_package_json": os.path.join(
        "extensions", "remotion-render", "templates", "remotion-project",
        "package.json"),
    "site_node_modules": os.path.join("site", "node_modules"),
}


def _first_line(text):
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line[:240]
    return ""


def probe_command(name, argv, timeout):
    path = shutil.which(name)
    if not path:
        return {"status": "missing", "path": "", "version": ""}
    try:
        proc = subprocess.run(
            [path, *argv], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "error", "path": path, "version": "",
                "error": str(exc)[:240]}
    row = {"status": "available" if proc.returncode == 0 else "error",
           "path": path,
           "version": _first_line(proc.stdout) or _first_line(proc.stderr),
           "returncode": proc.returncode}
    if proc.returncode != 0:
        row["error"] = (proc.stderr.strip() or "version probe failed")[:240]
    return row


def probe_commands(timeout):
    return {name: probe_command(name, argv, timeout)
            for name, argv in sorted(COMMAND_PROBES.items())}


def probe_disk(path):
    try:
        usage = shutil.disk_usage(path)
    except OSError as exc:
        return {"path": os.path.abspath(path), "status": "error",
                "error": str(exc)[:240]}
    return {"path": os.path.abspath(path), "status": "available",
            "total_bytes": usage.total, "used_bytes": usage.used,
            "free_bytes": usage.free}


def probe_dependencies(root):
    rows = {}
    for name, rel in sorted(DEPENDENCY_PATHS.items()):
        path = os.path.join(root, rel)
        rows[name] = {
            "status": "present" if os.path.exists(path) else "missing",
            "path": os.path.abspath(path),
        }
    return rows


def probe_gpu(timeout):
    path = shutil.which("nvidia-smi")
    if not path:
        return {"status": "unknown",
                "detail": "nvidia-smi absent; no portable GPU probe assumed"}
    try:
        proc = subprocess.run(
            [path, "-L"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "error", "detail": str(exc)[:240]}
    devices = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    return {"status": "available" if proc.returncode == 0 else "error",
            "devices": devices[:16],
            "detail": "nvidia-smi -L",
            "returncode": proc.returncode}


def parse_hostport(raw):
    if not raw or ":" not in raw:
        return None, "expected HOST:PORT"
    host, port_text = raw.rsplit(":", 1)
    try:
        port = int(port_text)
    except ValueError:
        return None, "port must be an integer"
    if not host or not 1 <= port <= 65535:
        return None, "host must be non-empty and port must be 1..65535"
    return (host, port), ""


def probe_network(raw, timeout):
    if not raw:
        return {"status": "not_probed",
                "detail": "network is not probed without explicit --probe-network"}
    target, error = parse_hostport(raw)
    if target is None:
        return {"status": "error", "detail": error}
    host, port = target
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
    except OSError as exc:
        return {"status": "unreachable", "target": raw,
                "detail": str(exc)[:240]}
    return {"status": "reachable", "target": raw,
            "detail": "single TCP connect probe"}


def _missing_commands(commands, names):
    return [name for name in names
            if commands.get(name, {}).get("status") != "available"]


def _implication(missing, notes):
    return {"status": "ready" if not missing else "blocked",
            "missing": missing,
            "notes": notes}


def benchmark_implications(commands, dependencies):
    camera_missing = _missing_commands(commands, ["blender", "ffmpeg", "ffprobe"])
    video_missing = _missing_commands(commands, ["node", "npm"])
    if dependencies.get("remotion_node_modules", {}).get("status") != "present":
        video_missing.append("remotion_node_modules")
    rust_missing = _missing_commands(commands, ["cargo", "rustc"])
    lsp_missing = _missing_commands(commands, ["pyright"])
    media_missing = _missing_commands(commands, ["blender"])
    return {
        "camera-blocking": _implication(
            camera_missing,
            ["real playblast rendering requires Blender plus ffmpeg/ffprobe"]),
        "video-render": _implication(
            video_missing,
            ["Remotion rendering requires Node/npm and installed project dependencies"]),
        "media-3d": _implication(
            media_missing,
            ["Blender benchmark lane requires a local Blender executable"]),
        "rust-extensions": _implication(
            rust_missing,
            ["Rust extension builds require cargo and rustc"]),
        "codegraph-lsp": _implication(
            lsp_missing,
            ["Trail-Code LSP lane requires pyright"]),
    }


def build_report(root, timeout, network_target):
    root = os.path.abspath(root)
    commands = probe_commands(timeout)
    dependencies = probe_dependencies(root)
    return {
        "schema_version": 1,
        "kind": "host-capability-matrix",
        "host": {
            "platform": sys.platform,
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
        },
        "disk": {
            "repo": probe_disk(root),
            "temp": probe_disk(tempfile.gettempdir()),
        },
        "commands": commands,
        "dependencies": dependencies,
        "gpu": probe_gpu(timeout),
        "network": probe_network(network_target, timeout),
        "policy": {
            "licenses": {"status": "requires_human_declaration",
                         "detail": "tool licenses are not inferred by this probe"},
            "telemetry": {"status": "requires_human_declaration",
                          "detail": "telemetry posture is not inferred by this probe"},
        },
        "benchmark_implications": benchmark_implications(commands, dependencies),
    }


def write_report(path, report):
    if os.path.exists(path):
        return "refusing to overwrite existing file: " + path
    try:
        with open(path, "x", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, indent=1, ensure_ascii=False, sort_keys=True)
            fh.write("\n")
    except OSError as exc:
        return "cannot write report: " + str(exc)
    return ""


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="probe read-only host capabilities for benchmark planning")
    parser.add_argument("--json", action="store_true",
                        help="emit Envelope v2 JSON on stdout")
    parser.add_argument("--out", help="write report JSON here; refuses overwrite")
    parser.add_argument("--root", default=".",
                        help="repository root for dependency probes")
    parser.add_argument("--timeout", type=float, default=5.0,
                        help="per-probe timeout in seconds, clamped to 1..10")
    parser.add_argument("--probe-network", default="",
                        metavar="HOST:PORT",
                        help="opt-in single TCP connectivity probe")
    args = parser.parse_args(argv)

    timeout = min(10.0, max(1.0, args.timeout))
    report = build_report(args.root, timeout, args.probe_network)
    write_error = write_report(args.out, report) if args.out else ""
    if write_error:
        payload = {"ok": False, "error": write_error}
        if args.json:
            sys.stdout.write(_dumps(payload) + "\n")
        else:
            sys.stderr.write("ERROR " + write_error + "\n")
        return 2

    if args.json or not args.out:
        sys.stdout.write(_dumps({"ok": True, "result": report}) + "\n")
    else:
        sys.stdout.write("OK wrote host capability matrix to %s\n" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
