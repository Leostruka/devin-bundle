"""ASR, language-audit, and coverage stages for media-OSINT."""

import concurrent.futures
import math
import os
import subprocess
import tempfile
import sys
import time
from pathlib import Path

from media_osint_common import (
    default_transcriber, envelope, failure, find_media, is_low_signal,
    metadata_language, posix_rel, read_json, valid_language_code,
    valid_media_id, valid_transcript, write_json,
)
from media_osint_stages import original_caption_candidate
from media_osint_ocr import ocr_source

def transcribe_one(sid, media, target, err_target, transcriber, model, lang, timeout):
    if valid_transcript(target):
        return {"id": sid, "status": "skipped-existing", "seconds": 0.0, "rc": 0}
    started = time.monotonic()
    cmd = [sys.executable, str(transcriber), str(media), "--model", model,
           "--lang", lang]
    tmp_name = None

    def cleanup_tmp():
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        # A timeout/nonzero transcriber must never leave a zero-byte or partial
        # JSON at the canonical transcript path. Stream into a sibling temp
        # file and materialize the canonical artifact only after the process
        # exits zero AND the JSON validates. stderr stays direct: diagnostics
        # are useful even when transcription fails.
        with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="",
                dir=target.parent, prefix=target.name + ".tmp-",
                delete=False) as out, err_target.open(
                    "w", encoding="utf-8", newline="") as err:
            tmp_name = out.name
            proc = subprocess.run(
                cmd, stdout=out, stderr=err, timeout=timeout,
            )
        tmp_path = Path(tmp_name)
        if proc.returncode == 0 and valid_transcript(tmp_path):
            os.replace(str(tmp_path), str(target))
            tmp_name = None
            status = "ok"
            rc = 0
        elif proc.returncode == 0:
            cleanup_tmp()
            return {
                "id": sid, "status": "invalid-output",
                "error": "transcriber exited zero without valid transcript json",
                "seconds": round(time.monotonic() - started, 3), "rc": 1,
            }
        else:
            cleanup_tmp()
            status = "error"
            rc = proc.returncode
        return {
            "id": sid, "status": status,
            "seconds": round(time.monotonic() - started, 3), "rc": rc,
        }
    except subprocess.TimeoutExpired:
        cleanup_tmp()
        return {
            "id": sid, "status": "timeout",
            "seconds": round(time.monotonic() - started, 3), "rc": 124,
        }
    except OSError as exc:
        cleanup_tmp()
        return {
            "id": sid, "status": "os-error", "error": str(exc),
            "seconds": round(time.monotonic() - started, 3), "rc": 1,
        }


def inventory_media_rows(out):
    inventory, err = read_json(Path(out) / "inventory.json")
    if inventory is None:
        return None, err
    return [row for row in inventory.get("rows", []) if row.get("video_exists")], None


def cmd_asr(args):
    if args.timeout <= 0:
        return failure("timeout must be positive", status="rejected")
    out = Path(args.out)
    rows, err = inventory_media_rows(out)
    if rows is None:
        return failure(err, status="missing")
    if args.workers < 1 or args.workers > 8:
        return failure("workers must be between 1 and 8", status="rejected")
    inventory_data, _ = read_json(out / "inventory.json")
    inventory_rows = ((inventory_data or {}).get("rows", [])
                      if isinstance(inventory_data, dict) else [])
    no_download_needed = (
        not rows and isinstance(inventory_data, dict)
        and inventory_data.get("noop_reason") == "no-download-needed")
    image_only = bool(
        not rows and inventory_rows and all(
            row.get("media_exists") and row.get("media_kind") == "image"
            for row in inventory_rows))
    noop_reason = ("no-download-needed" if no_download_needed
                   else "no-audio-media" if image_only else None)
    transcriber = Path(args.transcriber) if args.transcriber else default_transcriber()
    jobs = []
    results = []
    for row in rows:
        sid = row["id"]
        media_value = row.get("media_path")
        media = Path(media_value) if media_value else find_media(args.media_cache, sid)
        try:
            media_usable = media is not None and media.is_file() and media.stat().st_size > 0
        except OSError:
            media_usable = False
        if not media_usable:
            results.append({
                "id": sid, "status": "missing-media", "seconds": 0.0, "rc": 1,
                "error": "inventory media path missing or empty",
            })
            continue
        target = out / "transcripts" / f"{sid}.json"
        if getattr(args, "captions_first", False) and not valid_transcript(target):
            candidate = original_caption_candidate(
                Path(args.media_cache), out / "meta", sid)
            if candidate is not None:
                transcript = {
                    "ok": True,
                    "backend": "captions-first",
                    "device": "none",
                    "gpu_seconds": 0.0,
                    "model": None,
                    "detected_lang": candidate["language"],
                    "language_provenance": (
                        f"caption-track:{candidate['track']}({candidate['kind']})"),
                    "caption_track": candidate["track"],
                    "caption_kind": candidate["kind"],
                    "caption_file": candidate["caption_file"],
                    "source": candidate["webpage_url"] or str(media),
                    "segments": candidate["cues"],
                    "text": " ".join(cue["text"] for cue in candidate["cues"]),
                }
                target.parent.mkdir(parents=True, exist_ok=True)
                write_json(target, transcript)
                results.append({
                    "id": sid, "status": "captions-first", "seconds": 0.0,
                    "rc": 0, "caption_track": candidate["track"],
                })
                continue
        jobs.append((sid, media, target,
                     out / "transcripts" / f"{sid}.stderr"))
    transcriber_needed = any(not valid_transcript(target) for _, _, target, _ in jobs)
    if transcriber_needed and not transcriber.is_file():
        return failure(f"missing transcriber: {transcriber}", status="missing")
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(transcribe_one, sid, media, target, err_target,
                        transcriber, args.model, "auto", args.timeout)
            for sid, media, target, err_target in jobs
        ]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())
    results.sort(key=lambda row: row["id"])
    ok = (no_download_needed or image_only
          or (bool(results) and all(row["rc"] == 0 for row in results)))
    gpu_statuses = {"ok", "error", "timeout", "invalid-output", "os-error"}
    payload = {
        "ok": ok,
        "count": len(results),
        "noop_reason": noop_reason,
        "ok_count": sum(1 for row in results if row["rc"] == 0),
        "skipped_count": sum(1 for row in results if row["status"] == "skipped-existing"),
        "timeout_count": sum(1 for row in results if row["status"] == "timeout"),
        "captions_first_count": sum(
            1 for row in results if row["status"] == "captions-first"),
        "gpu_seconds_total": round(sum(
            row.get("seconds", 0.0) for row in results
            if row["status"] in gpu_statuses), 3),
        "results": results,
    }
    write_json(out / "asr-batch-report.json", payload)
    return envelope(dict(payload), ok=ok), 0 if ok else 1


def load_lang_map(path_value):
    if not path_value:
        return {}, None
    data, err = read_json(path_value)
    if data is None:
        return None, err
    if not isinstance(data, dict):
        return None, "language map must be a JSON object"
    cleaned = {}
    for key, value in data.items():
        sid = str(key)
        lang = str(value).lower()
        if not valid_language_code(lang):
            return None, f"invalid language code for {sid}: {value}"
        cleaned[sid] = lang
    return cleaned, None


def transcript_excerpt(text, limit=120):
    return (text or "")[:limit]


def auto_language_trusted(data):
    confidence = data.get("lang_confidence")
    if (isinstance(confidence, (int, float)) and not isinstance(confidence, bool)
            and math.isfinite(confidence)):
        return True
    for key in ("language_provenance", "detection_provenance", "lang_provenance"):
        if data.get(key):
            return True
    detection = data.get("detection")
    if isinstance(detection, dict):
        confidence = detection.get("confidence")
        if (isinstance(confidence, (int, float)) and not isinstance(confidence, bool)
                and math.isfinite(confidence)):
            return True
        if detection.get("provenance"):
            return True
    return False


def base_language(value):
    return (value or "").lower().split("-", 1)[0]


def cmd_language_audit(args):
    out = Path(args.out)
    inventory, err = read_json(out / "inventory.json")
    if inventory is None:
        return failure(err, status="missing")
    overrides, err = load_lang_map(args.lang_map)
    if overrides is None:
        status = "rejected" if err and "invalid language code" in err else "error"
        return failure(err, status=status)
    rows = []
    needs_plan = []
    transcripts = out / "transcripts"
    for inv in inventory.get("rows", []):
        if not inv.get("video_exists"):
            continue
        sid = inv["id"]
        auto_path = transcripts / f"{sid}.json"
        auto, auto_err = read_json(auto_path)
        desc = inv.get("description") or ""
        title = inv.get("title") or ""
        heuristic, scores = metadata_language((title + " " + desc).strip())
        info_language = ""
        meta_path = out / "meta" / f"{sid}.info.json"
        if meta_path.is_file():
            meta_info, _meta_err = read_json(meta_path)
            if isinstance(meta_info, dict):
                info_language = str(
                    meta_info.get("language") or meta_info.get("audio_language") or "")
        expected = overrides.get(sid, heuristic)
        language_source = "override" if sid in overrides else "metadata-heuristic"
        if auto is None:
            transcript_status = (
                "invalid-transcript" if auto_err and auto_err.startswith("invalid json")
                else "no-transcript")
            row = {
                "id": sid, "status": transcript_status, "expected_lang": expected,
                "language_source": language_source, "scores": scores,
                "description_excerpt": transcript_excerpt(desc),
                "error": auto_err,
            }
            rows.append(row)
            continue
        detected = auto.get("detected_lang") or "unknown"
        text = auto.get("text") or ""
        forced_entries = []
        if transcripts.is_dir():
            for candidate in sorted(transcripts.glob(f"{sid}.*.json")):
                lang = candidate.name[len(sid) + 1:-len(".json")]
                if valid_language_code(lang):
                    forced_entries.append((lang, candidate))
        preferred = None
        if expected != "unknown":
            preferred = next(
                (entry for entry in forced_entries if entry[0] == expected), None)
        if preferred is None and forced_entries:
            differing = next(
                (entry for entry in forced_entries if entry[0] != detected), None)
            preferred = differing or forced_entries[0]
        forced_lang = preferred[0] if preferred else None
        forced_path = preferred[1] if preferred else None
        forced = None
        forced_error = None
        if forced_path and forced_path.exists():
            forced, forced_error = read_json(forced_path)
        forced_invalid = bool(forced_path and forced_path.exists() and forced is None)
        forced_valid = bool(
            forced and forced.get("ok") is True and
            (not forced.get("detected_lang") or forced.get("detected_lang") == forced_lang)
        )
        low_signal = is_low_signal(text)
        mismatch = expected != "unknown" and detected != expected
        language_gap = bool(
            forced_lang and detected != "unknown" and forced_lang != detected)
        if forced_valid and (language_gap or not mismatch):
            status = "corrected" if language_gap else "forced-present"
            canonical = posix_rel(forced_path, out)
        elif forced_invalid:
            status = "invalid-forced-transcript"
            canonical = posix_rel(auto_path, out)
            needs_plan.append({
                "id": sid, "lang": forced_lang, "reason":
                f"forced {forced_lang} transcript is invalid json",
            })
        elif low_signal:
            status = "low-signal"
            canonical = posix_rel(auto_path, out)
        elif not auto_language_trusted(auto):
            status = "untrusted-auto-language"
            canonical = posix_rel(auto_path, out)
        elif mismatch:
            if (info_language and detected != "unknown"
                    and base_language(info_language) == base_language(detected)):
                status = "dub-suspect"
                canonical = posix_rel(auto_path, out)
            else:
                status = "needs-review"
                canonical = posix_rel(auto_path, out)
                needs_plan.append({
                    "id": sid, "lang": expected, "reason":
                    f"metadata suggests {expected} but auto ASR detected {detected}",
                })
        else:
            status = "auto-ok"
            canonical = posix_rel(auto_path, out)
        rows.append({
            "id": sid,
            "status": status,
            "expected_lang": expected,
            "detected_lang": detected,
            "info_language": info_language,
            "language_source": language_source,
            "scores": scores,
            "description_excerpt": transcript_excerpt(desc),
            "auto_transcript": posix_rel(auto_path, out),
            "canonical_transcript": canonical,
            "forced_error": forced_error,
            "low_signal": low_signal,
            "auto_language_trusted": auto_language_trusted(auto),
        })
    needs_review_count = sum(1 for row in rows if row["status"] == "needs-review")
    invalid_transcript_count = sum(
        1 for row in rows if row["status"] == "invalid-transcript")
    invalid_forced_count = sum(
        1 for row in rows if row["status"] == "invalid-forced-transcript")
    no_transcript_count = sum(1 for row in rows if row["status"] == "no-transcript")
    untrusted_auto_count = sum(
        1 for row in rows if row["status"] == "untrusted-auto-language")
    error_count = (no_transcript_count + invalid_transcript_count
                   + invalid_forced_count + untrusted_auto_count)
    ok = needs_review_count == 0 and error_count == 0
    payload = {
        "ok": ok,
        "count": len(rows),
        "needs_review_count": needs_review_count,
        "corrected_count": sum(1 for row in rows if row["status"] == "corrected"),
        "dub_suspect_count": sum(1 for row in rows if row["status"] == "dub-suspect"),
        "low_signal_count": sum(1 for row in rows if row["status"] == "low-signal"),
        "invalid_transcript_count": invalid_transcript_count,
        "invalid_forced_count": invalid_forced_count,
        "no_transcript_count": no_transcript_count,
        "untrusted_auto_language_count": untrusted_auto_count,
        "rows": rows,
    }
    write_json(out / "asr-language-audit.json", payload)
    if args.write_plan:
        write_json(out / "asr-language-plan.json", {
            "ok": True,
            "count": len(needs_plan),
            "rows": needs_plan,
        })
    return envelope(dict(payload), ok=ok), 0 if ok else 1


def cmd_reasr(args):
    if args.timeout <= 0:
        return failure("timeout must be positive", status="rejected")
    out = Path(args.out)
    plan, err = read_json(out / "asr-language-plan.json")
    if plan is None:
        return failure(err, status="missing")
    if not isinstance(plan, dict) or not isinstance(plan.get("rows"), list):
        return failure(
            "language plan must be a JSON object with a rows array",
            status="error")
    if args.workers < 1 or args.workers > 8:
        return failure("workers must be between 1 and 8", status="rejected")
    inventory, _ = read_json(out / "inventory.json")
    inv_rows = {row["id"]: row for row in (inventory or {}).get("rows", [])}
    transcriber = Path(args.transcriber) if args.transcriber else default_transcriber()
    jobs = []
    seen = set()
    for item in plan.get("rows", []):
        if not isinstance(item, dict):
            return failure("language plan rows must be JSON objects", status="error")
        sid = str(item.get("id") or "")
        lang = str(item.get("lang") or "").lower()
        if not valid_media_id(sid):
            return failure(f"invalid media id in language plan: {sid}", status="rejected")
        if not valid_language_code(lang):
            return failure(f"invalid language code in language plan for {sid}: {lang}", status="rejected")
        if (sid, lang) in seen:
            continue
        seen.add((sid, lang))
        row = inv_rows.get(sid, {})
        media_value = row.get("media_path")
        media = Path(media_value) if media_value else find_media(args.media_cache, sid)
        try:
            media_usable = media is not None and media.is_file() and media.stat().st_size > 0
        except OSError:
            media_usable = False
        if not media_usable:
            jobs.append((sid, None, lang, None, None))
            continue
        jobs.append((sid, media, lang,
                     out / "transcripts" / f"{sid}.{lang}.json",
                     out / "transcripts" / f"{sid}.{lang}.stderr"))
    transcriber_needed = any(
        media is not None and not valid_transcript(target)
        for _, media, _, target, _ in jobs)
    if transcriber_needed and not transcriber.is_file():
        return failure(f"missing transcriber: {transcriber}", status="missing")
    results = []

    def run_job(job):
        sid, media, lang, target, err_target = job
        if media is None:
            return {"id": sid, "lang": lang, "status": "missing-media", "rc": 1, "seconds": 0.0}
        row = transcribe_one(sid, media, target, err_target, transcriber,
                             args.model, lang, args.timeout)
        row["lang"] = lang
        return row

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run_job, job) for job in jobs]
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())
    results.sort(key=lambda row: (row["id"], row.get("lang", "")))
    ok = all(row["rc"] == 0 for row in results)
    payload = {
        "ok": ok,
        "count": len(results),
        "noop_reason": "no-reasr-needed" if not results else None,
        "ok_count": sum(1 for row in results if row["rc"] == 0),
        "skipped_count": sum(1 for row in results if row["status"] == "skipped-existing"),
        "results": results,
    }
    write_json(out / "asr-reasr-report.json", payload)
    return envelope(dict(payload), ok=ok), 0 if ok else 1


def load_stage_json(path, array_key, artifact_errors, required=True):
    path = Path(path)
    default = {array_key: []}
    if not path.exists() and not required:
        return default
    data, err = read_json(path)
    if data is None:
        artifact_errors.append(err or f"missing file: {path}")
        return default
    if not isinstance(data, dict):
        artifact_errors.append(f"invalid json object in {path}")
        return default
    rows = data.get(array_key)
    if not isinstance(rows, list):
        artifact_errors.append(
            f"invalid stage artifact shape in {path}: {array_key} must be an array")
        return default
    if any(not isinstance(row, dict) for row in rows):
        artifact_errors.append(
            f"invalid stage artifact shape in {path}: {array_key} entries must be objects")
        return default
    return data


def cmd_ocr(args):
    """OCR lane stage: full-res second pass over adaptive manifest tiles.

    Never fails the batch for platform reasons: winrt unavailability is
    honest per-source state "unknown", because OCR is an enhancement lane
    layered on mechanical coverage, not a correctness gate. Extraction or
    report-write failures are row errors and do flip the rc.
    """
    out = Path(args.out)
    inventory, err = read_json(out / "inventory.json")
    if inventory is None:
        return failure(err, status="missing")
    rows = []
    error_count = 0
    known_count = 0
    unknown_count = 0
    word_total = 0
    for row in inventory.get("rows", []):
        sid = row.get("id")
        if row.get("media_kind") == "image" or not row.get("media_path"):
            continue
        media = row.get("media_path")
        if not Path(media).is_file():
            continue
        result = ocr_source(media, sid, out, timeout=args.timeout)
        entry = {
            "id": sid, "state": result["state"],
            "word_count": result.get("word_count", 0),
            "tile_count": len(result.get("tiles", [])),
        }
        if result.get("reason"):
            entry["reason"] = result["reason"]
        if result["state"] == "known":
            known_count += 1
            word_total += result.get("word_count", 0)
        else:
            unknown_count += 1
        rows.append(entry)
    payload = {
        "ok": error_count == 0,
        "count": len(rows),
        "known_count": known_count,
        "unknown_count": unknown_count,
        "word_total": word_total,
        "results": rows,
    }
    write_json(out / "ocr-report.json", payload)
    return envelope(payload, ok=True), 0


def cmd_coverage(args):
    out = Path(args.out)
    source_map, err = read_json(out / "source_map.json")
    if source_map is None:
        return failure(err, status="missing")
    if not isinstance(source_map, dict) or not isinstance(source_map.get("rows"), list):
        return failure(
            "source map must be a JSON object with a rows array",
            status="error")
    artifact_errors = []
    inventory = load_stage_json(out / "inventory.json", "rows", artifact_errors)
    frames_report = load_stage_json(out / "frames-report.json", "results", artifact_errors)
    language_audit = load_stage_json(out / "asr-language-audit.json", "rows", artifact_errors)
    acquisition = load_stage_json(out / "acquisition-report.json", "records", artifact_errors)
    asr_report = load_stage_json(out / "asr-batch-report.json", "results", artifact_errors)
    plan_path = out / "asr-language-plan.json"
    correction_planned = False
    if plan_path.exists():
        plan, plan_err = read_json(plan_path)
        if not isinstance(plan, dict) or not isinstance(plan.get("rows"), list):
            artifact_errors.append(
                plan_err or f"invalid stage artifact shape in {plan_path}: rows must be an array")
        else:
            correction_planned = bool(plan["rows"])
    correction_evidence = any(
        row.get("status") in {
            "corrected", "forced-present", "invalid-forced-transcript"}
        for row in language_audit.get("rows", [])
        if isinstance(row, dict))
    reasr_path = out / "asr-reasr-report.json"
    load_stage_json(
        reasr_path, "results", artifact_errors,
        required=(correction_planned or correction_evidence
                  or reasr_path.exists()))
    inv_by_id = {row.get("id"): row for row in inventory.get("rows", [])}
    frame_by_id = {row.get("id"): row for row in frames_report.get("results", [])}
    lang_by_id = {row.get("id"): row for row in language_audit.get("rows", [])}
    acq_by_id = {row.get("id"): row for row in acquisition.get("records", [])}
    asr_by_id = {row.get("id"): row for row in asr_report.get("results", [])}
    dl_errors_path = out / "dl_errors.log"
    try:
        if not dl_errors_path.is_file():
            raise FileNotFoundError(str(dl_errors_path))
        dl_errors = dl_errors_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        artifact_errors.append(f"missing file: {dl_errors_path}")
        dl_errors = ""
    except (OSError, UnicodeDecodeError) as exc:
        artifact_errors.append(f"cannot read {dl_errors_path}: {exc}")
        dl_errors = ""
    dl_error_ids = {
        line.split("|", 1)[0].strip()
        for line in dl_errors.splitlines()
        if line.strip()
    }

    rows = []
    problems = list(artifact_errors)
    source_rows = source_map.get("rows", [])
    if not source_rows:
        problems.append("empty source map")
    for item_index, item in enumerate(source_rows, 1):
        sid = item.get("id") if isinstance(item, dict) else None
        row = {
            "id": sid,
            "acquisition": "unknown",
            "media_kind": None,
            "sheets": [],
            "transcript": "none",
            "card": "not-required",
            "notes": "not-required",
        }
        if not isinstance(item, dict) or not valid_media_id(str(sid or "")):
            problems.append(f"row {item_index}: invalid media id in source map")
            rows.append(row)
            continue
        if item.get("duplicate_input"):
            row["acquisition"] = "duplicate-input"
        elif item.get("prior_cards"):
            row["acquisition"] = "prior-card-reuse"
        elif not item.get("download"):
            row["acquisition"] = "not-selected"
        else:
            inv = inv_by_id.get(sid)
            acq = acq_by_id.get(sid, {})
            media_acquired = bool(
                inv and (inv.get("media_exists") or inv.get("video_exists")))
            if media_acquired:
                row["media_kind"] = (
                    inv.get("media_kind")
                    or ("video" if inv.get("video_exists") else None))
                image_media = row["media_kind"] == "image"
                row["acquisition"] = "acquired"
                frame = frame_by_id.get(sid)
                if frame and frame.get("errors"):
                    problems.append(
                        f"{sid}: frame extraction error count {len(frame['errors'])}")
                if frame and frame.get("sheets"):
                    existing = []
                    for rel in frame.get("sheets", []):
                        sheet_rel = Path(rel)
                        sheet_safe = (
                            not sheet_rel.is_absolute()
                            and ".." not in sheet_rel.parts)
                        if not sheet_safe:
                            problems.append(f"{sid}: sheet path escapes batch: {rel}")
                            continue
                        sheet = out / sheet_rel
                        if sheet.is_file() and sheet.stat().st_size > 0:
                            existing.append(rel)
                        else:
                            problems.append(f"{sid}: sheet missing or empty: {rel}")
                    row["sheets"] = existing
                    if not existing:
                        problems.append(f"{sid}: no valid sheet")
                else:
                    problems.append(f"{sid}: sheet report missing")
                lang = lang_by_id.get(sid)
                asr = asr_by_id.get(sid)
                explicit_asr_failure = bool(
                    asr and asr.get("rc") not in (None, 0))
                bad_audit_statuses = {
                    "needs-review", "invalid-transcript",
                    "invalid-forced-transcript", "no-transcript",
                    "untrusted-auto-language"}
                if image_media:
                    row["transcript"] = "not-applicable"
                elif lang and lang.get("canonical_transcript"):
                    audit_status = lang.get("status")
                    if audit_status in bad_audit_statuses:
                        problems.append(f"{sid}: language audit status {audit_status}")
                    canonical_value = lang["canonical_transcript"]
                    canonical_rel = Path(canonical_value)
                    canonical_safe = (
                        not canonical_rel.is_absolute()
                        and ".." not in canonical_rel.parts)
                    canonical_path = out / canonical_rel if canonical_safe else None
                    if canonical_path and valid_transcript(canonical_path):
                        row["transcript"] = canonical_value
                    else:
                        problems.append(f"{sid}: canonical transcript missing or invalid")
                elif not lang:
                    problems.append(f"{sid}: language audit row missing")
                elif explicit_asr_failure and lang.get("status") == "no-transcript":
                    row["transcript"] = "failed-explicit"
                elif lang.get("status") in bad_audit_statuses:
                    problems.append(f"{sid}: language audit status {lang.get('status')}")
                else:
                    problems.append(
                        f"{sid}: canonical transcript missing from language audit")
            elif acq.get("status") == "failed" or sid in dl_error_ids:
                row["acquisition"] = "failed-explicit"
            else:
                row["acquisition"] = "missing-acquisition"
                problems.append(f"{sid}: download selected but no media or explicit failure")
        if args.require_notes:
            note = out / "frames" / f"{sid}.notes.md"
            if note.is_file() and note.stat().st_size > 0:
                row["notes"] = posix_rel(note, out)
            elif row["acquisition"] == "acquired":
                problems.append(f"{sid}: visual notes missing")
            else:
                row["notes"] = "not-possible"
        if args.require_cards:
            card = out / "cards" / f"{sid}.md"
            if card.is_file() and card.stat().st_size > 0:
                row["card"] = posix_rel(card, out)
            else:
                problems.append(f"{sid}: card missing")
        rows.append(row)

    acquired_rows = [row for row in rows if row["acquisition"] == "acquired"]
    acquired = len(acquired_rows)
    acquired_videos = sum(
        1 for row in acquired_rows if row["media_kind"] == "video")
    acquired_images = sum(
        1 for row in acquired_rows if row["media_kind"] == "image")
    failure_count = sum(1 for row in rows if row["acquisition"] == "failed-explicit")
    sheet_count = sum(len(row["sheets"]) for row in rows)
    transcript_count = sum(
        1 for row in rows
        if row["transcript"] not in {"none", "failed-explicit", "not-applicable"})
    transcript_failure_count = sum(
        1 for row in rows if row["transcript"] == "failed-explicit")
    transcript_not_applicable_count = sum(
        1 for row in rows if row["transcript"] == "not-applicable")
    payload = {
        "ok": not problems,
        "input_count": len(rows),
        "acquired_media_count": acquired,
        "acquired_video_count": acquired_videos,
        "acquired_image_count": acquired_images,
        "acquisition_failure_count": failure_count,
        "sheet_count": sheet_count,
        "transcript_count": transcript_count,
        "transcript_failure_count": transcript_failure_count,
        "transcript_not_applicable_count": transcript_not_applicable_count,
        "artifact_error_count": len(artifact_errors),
        "problem_count": len(problems),
        "problems": problems,
        "rows": rows,
    }
    write_json(out / "coverage-report.json", payload)
    detail = getattr(args, "detail", "brief")
    view = dict(payload)
    view["detail"] = detail
    view["row_count"] = len(rows)
    view["full_report"] = str(out / "coverage-report.json")
    if detail == "compact":
        compact_rows = []
        for row in rows:
            compact = {k: v for k, v in row.items() if k != "sheets"}
            sheets = row.get("sheets")
            compact["sheet_count"] = len(sheets) if isinstance(sheets, list) else 0
            compact_rows.append(compact)
        view["rows"] = compact_rows
    elif detail == "brief":
        view.pop("rows", None)
    return envelope(view, ok=not problems), 0 if not problems else 1
