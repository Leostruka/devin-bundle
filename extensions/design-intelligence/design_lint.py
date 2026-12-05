#!/usr/bin/env python3
"""design_lint.py - deterministic static linter for AI-UI antipatterns.

Usage: design_lint.py <dir|file> [--json] [--list-rules] [--ignore FILE]
       [--rendered] [--no-advisory]
exit 0 = clean or advisory-only, 1 = usage/error, 2 = primary findings.

Ignores: a JSON file {"files": [...], "rules": [...]} persisted via
--ignore FILE (default .designlintignore in linted dir).
"""
import json
import os
import sys
from html.parser import HTMLParser
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parent))
from rules_registry import ANTIPATTERNS  # noqa: E402
import checks  # noqa: E402
import rendered_capture  # noqa: E402
import rendered_checks  # noqa: E402

from design_envelope import _stamp, _dumps


TEXT_EXTS = {".html", ".htm", ".css", ".tsx", ".jsx", ".vue", ".svelte"}
_STYLE_RE = None


def _style_blocks(text):
    import re
    return "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", text or "",
                                re.S | re.I))


def lint_file(path):
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    css = _style_blocks(text)
    if path.endswith(".css"):
        css = text + "\n" + css
    findings = []
    for rid, fn in checks.CHECKS.items():
        try:
            findings.extend(fn(text, css, path))
        except Exception:
            continue
    return findings


def _load_ignores(ignore_file):
    try:
        d = json.loads(Path(ignore_file).read_text(encoding="utf-8"))
        return set(d.get("files", [])), set(d.get("rules", []))
    except (OSError, json.JSONDecodeError):
        return set(), set()


def partition_advisory(findings):
    """Split automation-blocking findings from advisory-only notes."""
    primary = []
    advisory = []
    for finding in findings:
        if finding.get("severity") == "advisory" or finding.get("advisory") is True:
            advisory.append(finding)
        else:
            primary.append(finding)
    return primary, advisory


def run(target, ignore_file=None):
    target = Path(target)
    if ignore_file is None:
        ignore_file = (target if target.is_dir()
                       else target.parent) / ".designlintignore"
    ig_files, ig_rules = _load_ignores(ignore_file)

    files = []
    if target.is_dir():
        for p in sorted(target.rglob("*")):
            if p.is_file() and p.suffix in TEXT_EXTS \
                    and "__pycache__" not in p.parts:
                files.append(str(p))
    elif target.is_file():
        files.append(str(target))

    findings = []
    for f in files:
        try:
            rel = os.path.relpath(f)
        except ValueError:
            rel = f
        if rel in ig_files or f in ig_files:
            continue
        findings.extend(f for f in lint_file(f) if f["rule"] not in ig_rules)

    skipped = {"browser": sum(1 for r in ANTIPATTERNS
                              if r["scope"] == "browser"),
                   "designsys": sum(1 for r in ANTIPATTERNS
                                    if r["scope"] == "designsys"),
                   "unported": sum(1 for r in ANTIPATTERNS
                                   if r["scope"] == "static"
                                   and r["id"] not in checks.CHECKS)}
    return findings, skipped


def run_rendered(target, ignore_file=None, timeout=10.0):
    """Capture one local/file target and run the implemented browser rules."""
    url = rendered_capture.target_to_url(target)
    snapshot = rendered_capture.capture(url, timeout=timeout)
    ig_files, ig_rules = _load_ignores(ignore_file) if ignore_file else (set(), set())
    display = str(target)
    try:
        rel = os.path.relpath(display) if Path(display).exists() else display
    except ValueError:
        rel = display
    if rel in ig_files or display in ig_files:
        return [], {"rendered": True, "url": url, "rules": []}
    findings = []
    for rule_id, fn in rendered_checks.RENDERED_CHECKS.items():
        if rule_id in ig_rules:
            continue
        findings.extend(fn(snapshot, display))
    return findings, {
        "rendered": True,
        "url": snapshot.get("url") or url,
        "rules": sorted(rendered_checks.RENDERED_CHECKS),
    }


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = {a for a in argv[1:] if a.startswith("--")}
    if "--list-rules" in flags:
        for r in ANTIPATTERNS:
            impl = "yes" if r["id"] in checks.CHECKS else r["scope"]
            print(f"{r['id']}\t{r['category']}\t{impl}\t{r['name']}")
        print(f"{len(ANTIPATTERNS)} rules "
              f"({len(checks.CHECKS)} implemented static)")
        return 0
    if not args:
        print(__doc__.strip())
        return 1
    ignore = None
    if "--ignore" in flags:
        i = argv.index("--ignore")
        ignore = Path(argv[i + 1])
    findings, skipped = run(args[0], ignore)
    rendered_meta = None
    if "--rendered" in flags:
        try:
            rendered_findings, rendered_meta = run_rendered(args[0], ignore)
        except (ValueError, RuntimeError, OSError) as exc:
            if "--json" in flags:
                print(_dumps({"ok": False, "error": "rendered_unavailable",
                              "message": str(exc)}, indent=1,
                             ensure_ascii=False))
            else:
                print(f"rendered_unavailable: {exc}")
            return 1
        findings.extend(rendered_findings)
        skipped["browser"] = max(
            0, skipped["browser"] - len(rendered_checks.RENDERED_CHECKS))
    primary_findings, advisory_findings = partition_advisory(findings)
    if "--no-advisory" in flags:
        advisory_findings = []
    if "--json" in flags:
        payload = {"findings": primary_findings, "skipped": skipped,
                   "count": len(primary_findings)}
        if advisory_findings:
            payload["advisory"] = advisory_findings
            payload["advisory_count"] = len(advisory_findings)
        if rendered_meta is not None:
            payload["rendered"] = rendered_meta
        print(_dumps(payload, indent=1, ensure_ascii=False))
    else:
        for f in primary_findings:
            print(f"{f['file']}:{f['line']}: {f['rule']}: {f['evidence']}")
        for f in advisory_findings:
            print(f"{f['file']}:{f['line']}: advisory {f['rule']}: {f['evidence']}")
        summary = f"{len(primary_findings)} finding(s)"
        if advisory_findings:
            summary += f", {len(advisory_findings)} advisory note(s)"
        print(f"{summary}; skipped: {skipped}")
    return 2 if primary_findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
