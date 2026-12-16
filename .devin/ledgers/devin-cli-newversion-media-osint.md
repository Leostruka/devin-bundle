# GATES: devin-cli-newversion-media-osint
validated_by: .devin/research/media-osint-20261215-devincli/verify_artifacts.py

- [x] G1: frozen seed hash is reproducible
  CHECK: python -c "import hashlib;print(hashlib.sha256(open('.devin/specs/devin-cli-newversion-media-osint-seed.txt','rb').read().replace(b'\r\n', b'\n')).hexdigest())"
  EXPECT: 0e8cef083491ffe9d72e69cd675bcbc250e64d30d771ffaae8961fb259e2774c
  EVIDENCE: PASS 2026-12-15 - recomputed LF-normalized SHA256 `0e8cef083491ffe9d72e69cd675bcbc250e64d30d771ffaae8961fb259e2774c`; exact expected value.

- [x] G2: prepare normalizes all 32 media URLs and accounts for prior-card reuse
  CHECK: python extensions/media-tools/media_osint.py prepare --links .devin/research/devin-cli-newversion-media-links.txt --out .devin/research/media-osint-20261215-devincli
  EXPECT: ok true; 32 unique sources; 0 malformed; 0niAU07t8cc reuse or delta-probe explicit
  EVIDENCE: PASS 2026-12-15 - `source_map.json`: input_count 32, unique_count 32, prior_card_count 1 (`0niAU07t8cc`), download_count 31; no malformed rows.

- [x] G3: acquisition covers every non-reused source or records explicit failures
  CHECK: python extensions/media-tools/media_osint.py inventory --out .devin/research/media-osint-20261215-devincli --media-cache .devin/media-cache/media-osint-20261215-devincli
  EXPECT: ok true or every failure represented in acquisition-report.json and dl_errors.log
  EVIDENCE: PASS-WITH-EXPLICIT-FAILURE 2026-12-15 - `inventory.json`: video_count 30/31 download candidates; `dl_errors.log` has 8 initial failures, 7 YouTube recovered by captionless recovery, `DgZgaiIg2iI` explicit image-only/no-video. `coverage-report.json`: acquired_video_count 30, acquisition_failure_count 1, problem_count 0.

- [x] G4: transcript evidence covers every acquired source, with language mismatches corrected or explicit
  CHECK: python extensions/media-tools/media_osint.py language-audit --out .devin/research/media-osint-20261215-devincli
  EXPECT: canonical transcript selected per source; no silent wrong-language pass
  EVIDENCE: PASS-WITH-EXPLICIT-FAILURE 2026-12-15 - ASR ok_count 26/30; 4 long captioned videos explicit `no-transcript` after internal 600s whisper timeout (`asr-timeout-review.md`), all captions-primary. `asr-language-audit.json`: needs_review_count 0, no_transcript_count 4, low_signal_count 1; re-ASR plan empty, `asr-reasr-report.json` noop `no-reasr-needed`. Corrected caption payloads retained under `caption-payloads/`; Arabic mis-selection documented in `caption-language-review.md`.

- [x] G5: visual evidence is bounded, persisted, and explicit when capped/failed
  CHECK: python extensions/media-tools/media_osint.py coverage --out .devin/research/media-osint-20261215-devincli
  EXPECT: frames-report accounts for every acquired video; capped/failed states explicit
  EVIDENCE: PASS 2026-12-15 - `frames-report.json`: ok true, sheet_count 178, error_count 0 after fixing the fractional terminal-page boundary defect and rerunning; `coverage-report.json` mechanical run ok true, problem_count 0.

- [x] G6: all source cards and visual notes exist with citations
  CHECK: python extensions/media-tools/media_osint.py coverage --out .devin/research/media-osint-20261215-devincli --require-notes --require-cards
  EXPECT: ok true
  EVIDENCE: PASS 2026-12-16 - coverage command returned `ok:true`, `problem_count:0`, `input_count:32`, `acquired_video_count:30`, `sheet_count:178`, `transcript_count:26`; 32/32 cards present, 31/31 applicable visual notes present, `verify.md` records primary transcript evidence and explicit limitations.

- [x] G7: CLI 3000.17.20 compatibility evidence exists before any pin bump
  CHECK: ls .devin/scratch/cli-3000.17.20-probe && python -m pytest tests/validation/test_cli_3000_17_20_compatibility.py tests/validation/test_cli_contract_doc.py -q
  EXPECT: probe directory present; tests green
  EVIDENCE: PASS 2026-12-15 - probe directory exists; targeted rerun passed 14/14 (`test_cli_3000_17_20_compatibility.py` 11, `test_cli_contract_doc.py` 3). Pin/docs updated only after probe evidence.

- [x] G8: bundle validation is green before declaring implementation complete
  CHECK: python audit.py; python -m pytest tests -q -n auto --dist loadfile; pwsh -File export.ps1 -DryRun
  EXPECT: audit 0 errors; pytest 0 failures; exporter dry-run clean
  EVIDENCE: PASS 2026-12-15 - `managed-reconcile` final audit returned errors=0; full pytest passed 5552/5552 with 81 skips in 345.03s; held-out pytest passed 1113/1113 in 46.62s; `export.ps1 -DryRun` completed with components 8/8 and no `E_EXPORT_REGRESSION_HAZARD`. Commit `08b806e2` carries the CLI alignment plus media/reconcile fixes and is cryptographically signed locally.

- [x] G9: dossier and compiled prompt are materialized with seed-hash fidelity and no placeholders
  CHECK: python .devin/research/media-osint-20261215-devincli/verify_artifacts.py
  EXPECT: both artifacts non-empty; frontmatter hash matches seed; no unresolved TBD/TODO/<PLACEHOLDER> outside frozen seed
  EVIDENCE: PASS 2026-12-16 - verifier returned `ok:true` with seed SHA256 `0e8cef083491ffe9d72e69cd675bcbc250e64d30d771ffaae8961fb259e2774c`; both artifacts are `DRAFT-AUTO` and the embedded original prompt comparison passes exactly under the verifier normalization.
