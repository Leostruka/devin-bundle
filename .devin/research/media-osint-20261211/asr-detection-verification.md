# ASR auto-detection batch verification (post C-12)
validated_by: none (prose-only research artifact)

## Question

After fixing the auto-detection inversion in `extensions/asr/transcribe.py`
(commit 6ed567fc), does real detection at batch scale confirm the batch evidence
labels, and what is the measured regression risk on English content?

## Method

All 24 cached clips of the 2026-12-11 batch re-transcribed credential-free with
the fixed transcriber at the production default `--model small`, 3 parallel
workers, outputs under `.devin/scratch/c13-verify/` (scratch, reproducible with
`c13-runner.py`). Detection results compared per row against the canonical
labels in `asr-language-audit.json` (`c13-compare.py`, output in
`c13-compare.out`).

## Results

| batch label | rows | detection outcome |
|---|---|---|
| corrected (forced PT canonical) | 10 | all detected pt, confidence 0.99-1.00 |
| auto-ok | 11 | all detected en, confidence 0.99-1.00 |
| low-signal music | 3 | mixed, see below |

- Direct confirmations: 21/24. Contradictions: 0. Missed wrong-language rows
  in auto-ok: 0. Detection misfires on English speech: 0.
- `DgwhmU-IPnt` (music): detected en at confidence 0.35, correctly triggering
  the `low_lang_confidence` warning, a code path that was dead before C-12
  because no probability ever existed.
- `Dgu0L9azd1l` (homelab reel with Brazilian funk audio): detected pt at 0.93.
  The audio really is Portuguese-sung music; detection is honest about the
  audio. Pre-fix forced-en transcription collapsed this row to `[Music]`;
  post-fix it recovers actual lyrics. Row remains low-signal either way
  because music lyrics are not narration evidence.
- `DgyxNT6xSIl` (music): detected en at 0.56, low-signal unchanged.

## Interpretation

1. The wrong-language failure class (10/24 manual corrections in this batch)
   is eliminated at the source for this batch composition: every corrected row
   auto-detects pt at high confidence and would transcribe correctly without
   operator intervention.
2. The C-12 regression risk (detection misfiring on English content) is
   measured at zero across 11 English rows, all at confidence >= 0.99.
3. Operator correction discipline for past batches remains necessary because
   pre-fix transcripts are echo-labeled; the audit workflow documented in the
   media-osint skill stays the correct fallback for low-confidence or
   mixed-language cases.
4. Held-out honesty: one batch, one language pair, one channel mix. Broader
   claims need future batches; detection confidence distributions should be
   re-measured whenever the batch composition changes.

## Second-batch replication (2026-12-10, held-out composition)

The same procedure ran against all 32 clips of the untouched 2026-12-10 batch
cache (`.devin/scratch/c15-verify-1210/`, runner 964s wall time), compared
against that batch's canonical audit labels:

- 30/32 direct confirmations, 0 contradictions, 0 missed wrong-language rows.
- All 9 corrected rows detect pt at 0.99-1.00; all 21 speech auto-ok rows
  detect en at 0.95-1.00.
- 2 low-confidence rows (0.49, 0.46) are exactly the two music reels.
- The two lowest-overlap auto-ok rows from the coherence analysis
  (`DgtgpAKN47A` 0.10, `DgtA_nISv1z` 0.15) both detect en at 1.00, confirming
  them as genuinely English and retrospectively validating the rejection of
  the overlap heuristic: those rows would have been false positives.

Cross-batch aggregate: 51/53 rows confirm their operator-evidence labels, the
3 remainder are low-confidence music rows, zero detection misfires on 32
English speech rows across two batch compositions.

## Cost note

Total wall time 652s for 24 clips (2026-12-11 batch) and 964s for 32 clips
(2026-12-10 batch) with 3 workers on this host. Verification artifacts are
scratch-resident and regenerable; this document is the durable summary.
