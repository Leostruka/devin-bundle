#!/usr/bin/env python3
"""Deterministic media-OSINT extraction pipeline.

Canonical replacement for dated scratch drivers. The CLI owns only the
mechanical stages: input normalization, credential-free download, inventory,
captions digest, bounded contact-sheet extraction, OCR lane, local ASR batching,
language-mismatch audit, forced re-ASR, and artifact coverage. Research
judgment, source cards, and external
verification remain agent/model work.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from argparse import Namespace
from pathlib import Path

from media_envelope import _dumps, _stamp
from media_osint_common import (
    envelope, failure, metadata_language, sheet_name, source_id, write_json,
)
from media_osint_pipeline import (
    cmd_asr, cmd_coverage, cmd_language_audit, cmd_ocr, cmd_reasr,
)
from media_osint_stages import (
    cmd_captions, cmd_download, cmd_frames, cmd_inventory, cmd_prepare,
)


def cmd_chain(args):
    """Run the canonical mechanical sequence as one fail-closed command.

    Exists because the post-ASR stages (language-audit -> reasr ->
    language-audit -> coverage) were operator-dropped in practice: nine
    separate commands are nine omission points. Every stage is internally
    idempotent (download skips existing media, frames skips existing sheets,
    asr/reasr skip valid transcripts), so a rerun after fixing a failure
    resumes instead of restarting. Coverage here is mechanical only; final
    research coverage with --require-notes/--require-cards remains a
    separate operator step after model-written artifacts exist.

    Stages never stop the chain early: row-level failures are accounted
    evidence that coverage adjudicates, the first language-audit is
    DESIGNED to exit non-zero on needs-review rows because they trigger
    reasr, and heavy stages self-adapt to actually-present media so no
    wasted work accumulates. A green chain means every stage exited zero
    except possibly the first language-audit, plus green final coverage.
    """
    out = Path(args.out)
    prepared = (out / "source_map.json").is_file()
    if not prepared and not args.links:
        return failure(
            "chain requires --links when the batch directory has no "
            "source_map.json (nothing prepared to resume)",
            status="rejected")

    def stage_ns(**kw):
        return Namespace(**kw)

    steps = [
        ("prepare", cmd_prepare, stage_ns(
            links=args.links, out=args.out,
            research_root=".devin/research", force=False)),
        ("download", cmd_download, stage_ns(
            out=args.out, media_cache=args.media_cache, timeout=240,
            socket_timeout=30, format="worst[ext=mp4]/worst/best",
            dry_run=False)),
        ("inventory", cmd_inventory, stage_ns(
            out=args.out, media_cache=args.media_cache, expect_count=None)),
        ("captions", cmd_captions, stage_ns(
            out=args.out, media_cache=args.media_cache)),
        ("frames", cmd_frames, stage_ns(
            out=args.out, media_cache=args.media_cache, timeout=90,
            max_pages=40, fixed_rate=bool(getattr(args, "fixed_rate", False)))),
        ("ocr", cmd_ocr, stage_ns(
            out=args.out, timeout=60)),
        ("asr", cmd_asr, stage_ns(
            out=args.out, media_cache=args.media_cache, model=args.model,
            workers=args.workers, timeout=720, transcriber=None,
            captions_first=True)),
        ("language-audit", cmd_language_audit, stage_ns(
            out=args.out, lang_map=args.lang_map, write_plan=True)),
        ("reasr", cmd_reasr, stage_ns(
            out=args.out, media_cache=args.media_cache, model=args.model,
            workers=args.workers, timeout=420, transcriber=None)),
        ("language-audit-post-reasr", cmd_language_audit, stage_ns(
            out=args.out, lang_map=args.lang_map, write_plan=False)),
        ("coverage", cmd_coverage, stage_ns(
            out=args.out, require_notes=False, require_cards=False,
            detail="brief")),
    ]

    rows = []
    for name, func, ns in steps:
        if name == "prepare" and prepared:
            rows.append({"stage": name, "rc": 0, "ok": True, "skipped": True,
                         "wall_seconds": 0.0})
            continue
        started = time.monotonic()
        try:
            _payload, rc = func(ns)
        except Exception as exc:  # stage boundary: record, never silent
            rc = 1
            rows.append({
                "stage": name, "rc": rc, "ok": False, "skipped": False,
                "wall_seconds": round(time.monotonic() - started, 3),
                "error": f"{type(exc).__name__}: {exc}"})
            continue
        rows.append({
            "stage": name, "rc": rc, "ok": rc == 0, "skipped": False,
            "wall_seconds": round(time.monotonic() - started, 3)})

    # The first language-audit is allowed to exit non-zero: needs-review
    # rows are the designed reasr trigger. Every other non-zero stage is a
    # chain failure, as is red final coverage.
    failing = [
        row["stage"] for row in rows
        if row["rc"] != 0 and row["stage"] != "language-audit"]
    coverage_rows = [row for row in rows if row["stage"] == "coverage"]
    coverage_ok = bool(coverage_rows and coverage_rows[-1]["rc"] == 0)
    ok = not failing and coverage_ok
    wall_total = round(sum(row.get("wall_seconds", 0.0) for row in rows), 3)
    verified_tasks = 0
    coverage_report, _cov_err = (None, None)
    try:
        coverage_report = json.loads(
            (out / "coverage-report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        coverage_report = None
    if coverage_report:
        for crow in coverage_report.get("rows", []):
            acquired = crow.get("acquisition") == "acquired"
            visual = bool(crow.get("sheets")) or crow.get("media_kind") == "image"
            transcript = str(crow.get("transcript") or "")
            transcribed = transcript.endswith(".json") or transcript == "not-applicable"
            if acquired and visual and transcribed:
                verified_tasks += 1
    gpu_seconds = None
    try:
        asr_report = json.loads(
            (out / "asr-batch-report.json").read_text(encoding="utf-8"))
        gpu_seconds = asr_report.get("gpu_seconds_total")
    except (OSError, ValueError):
        asr_report = None
    machine = {
        "state": "known",
        "wall_seconds_total": wall_total,
        "basis": "time.monotonic measured at every stage boundary",
    }
    if gpu_seconds is not None:
        machine["gpu_seconds_total"] = gpu_seconds
    cost = {
        "machine": machine,
        "per_stage": [
            {"stage": row["stage"],
             "wall_seconds": row.get("wall_seconds", 0.0)}
            for row in rows
        ],
        "tokens": {
            "state": "unknown",
            "tokens_total": None,
            "reason": ("no session telemetry boundary in pipeline v1; "
                       "devin ls exposes no usage fields (verified "
                       "3000.17.27) and notes/cards are authored by "
                       "sessions outside this process"),
        },
        "per_verified_task": {
            "state": "known" if verified_tasks else "unknown",
            "verified_tasks": verified_tasks,
            "wall_seconds_per_task": (
                round(wall_total / verified_tasks, 3)
                if verified_tasks else None),
            "denominator": ("coverage rows acquired + visual evidence + "
                            "valid-or-na transcript (mechanical scope; "
                            "notes/cards are post-chain model work)"),
        },
    }
    payload = {
        "ok": ok,
        "stages": rows,
        "completed": sum(1 for row in rows if row["ok"]),
        "failing_stages": failing,
        "coverage_ok": coverage_ok,
        "cost": cost,
        "note": ("mechanical coverage only; run coverage --require-notes "
                 "--require-cards after model-written notes and cards exist"),
    }
    if prepared or (out / "source_map.json").is_file() or rows:
        try:
            out.mkdir(parents=True, exist_ok=True)
            write_json(out / "chain-report.json", payload)
        except OSError:
            pass
    return envelope(dict(payload), ok=ok), 0 if ok else 1

def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("prepare", help="normalize URLs, dedupe, detect prior cards")
    p.add_argument("--links", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--research-root", default=".devin/research")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_prepare)

    p = sub.add_parser("download", help="credential-free yt-dlp acquisition")
    p.add_argument("--out", required=True)
    p.add_argument("--media-cache", required=True)
    p.add_argument("--timeout", type=int, default=240)
    p.add_argument("--socket-timeout", type=int, default=30)
    p.add_argument("--format", default="worst[ext=mp4]/worst/best")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_download)

    p = sub.add_parser("inventory", help="inventory downloaded media and metadata")
    p.add_argument("--out", required=True)
    p.add_argument("--media-cache", required=True)
    p.add_argument("--expect-count", type=int, default=None)
    p.set_defaults(func=cmd_inventory)

    p = sub.add_parser("captions", help="build one local captions digest")
    p.add_argument("--out", required=True)
    p.add_argument("--media-cache", required=True)
    p.set_defaults(func=cmd_captions)

    p = sub.add_parser("frames", help="extract ffmpeg contact sheets")
    p.add_argument("--out", required=True)
    p.add_argument("--media-cache", required=True)
    p.add_argument("--timeout", type=int, default=90)
    p.add_argument("--max-pages", type=int, default=40,
                   help="maximum contact-sheet pages per source (default: 40)")
    p.add_argument("--fixed-rate", action="store_true",
                   help="opt out of adaptive sampling; legacy fixed-grid tiling")
    p.set_defaults(func=cmd_frames)

    p = sub.add_parser("asr", help="run bounded local auto-language ASR")
    p.add_argument("--out", required=True)
    p.add_argument("--media-cache", required=True)
    p.add_argument("--model", default="small")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--timeout", type=int, default=720)
    p.add_argument("--transcriber", default=None)
    p.add_argument("--no-captions-first", dest="captions_first",
                   action="store_false",
                   help="disable caption-derived transcripts for original tracks")
    p.set_defaults(func=cmd_asr, captions_first=True)

    p = sub.add_parser("language-audit", help="audit auto ASR language against metadata")
    p.add_argument("--out", required=True)
    p.add_argument("--lang-map", default=None)
    p.add_argument("--write-plan", action="store_true")
    p.set_defaults(func=cmd_language_audit)

    p = sub.add_parser("reasr", help="run forced-language ASR from language plan")
    p.add_argument("--out", required=True)
    p.add_argument("--media-cache", required=True)
    p.add_argument("--model", default="small")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--timeout", type=int, default=420)
    p.add_argument("--transcriber", default=None)
    p.set_defaults(func=cmd_reasr)

    p = sub.add_parser("coverage", help="validate artifact coverage and explicit failures")
    p.add_argument("--out", required=True)
    p.add_argument("--require-notes", action="store_true")
    p.add_argument("--require-cards", action="store_true")
    p.add_argument("--detail", choices=("brief", "compact", "full"),
                   default="brief",
                   help="stdout row detail; coverage-report.json always stays full")
    p.set_defaults(func=cmd_coverage)

    p = sub.add_parser(
        "ocr",
        help="full-res OCR second pass over adaptive manifest tiles")
    p.add_argument("--out", required=True)
    p.add_argument("--timeout", type=int, default=60)
    p.set_defaults(func=cmd_ocr)

    p = sub.add_parser(
        "chain",
        help="run the canonical mechanical sequence as one fail-closed command")
    p.add_argument("--out", required=True)
    p.add_argument("--media-cache", required=True)
    p.add_argument("--links", default=None,
                   help="links file for prepare; required only when the batch "
                        "directory has no source_map.json to resume")
    p.add_argument("--lang-map", default=None)
    p.add_argument("--model", default="small")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--fixed-rate", action="store_true",
                   help="opt out of adaptive frame sampling batch-wide")
    p.set_defaults(func=cmd_chain)
    return parser


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        payload, rc = args.func(args)
    except Exception as exc:  # CLI boundary: no traceback in agent-facing JSON
        payload, rc = failure(f"internal error: {type(exc).__name__}: {exc}")
    print(_dumps(_stamp(payload), ensure_ascii=False))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
