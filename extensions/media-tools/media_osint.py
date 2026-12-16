#!/usr/bin/env python3
"""Deterministic media-OSINT extraction pipeline.

Canonical replacement for dated scratch drivers. The CLI owns only the
mechanical stages: input normalization, credential-free download, inventory,
captions digest, bounded contact-sheet extraction, local ASR batching,
language-mismatch audit, forced re-ASR, and artifact coverage. Research
judgment, source cards, and external
verification remain agent/model work.
"""
from __future__ import annotations

import argparse
import sys

from media_envelope import _dumps, _stamp
from media_osint_common import (
    failure, metadata_language, sheet_name, source_id,
)
from media_osint_pipeline import (
    cmd_asr, cmd_coverage, cmd_language_audit, cmd_reasr,
)
from media_osint_stages import (
    cmd_captions, cmd_download, cmd_frames, cmd_inventory, cmd_prepare,
)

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
    p.set_defaults(func=cmd_frames)

    p = sub.add_parser("asr", help="run bounded local auto-language ASR")
    p.add_argument("--out", required=True)
    p.add_argument("--media-cache", required=True)
    p.add_argument("--model", default="small")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--timeout", type=int, default=720)
    p.add_argument("--transcriber", default=None)
    p.set_defaults(func=cmd_asr)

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
