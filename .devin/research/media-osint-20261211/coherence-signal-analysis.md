# Coherence-signal analysis: rejected wrong-language detection heuristic
validated_by: none (prose-only research artifact)

## Question

Can a word-overlap ratio between the auto transcript and the metadata description
predict wrong-language ASR (the failure mode fixed procedurally in C-09), so that
future batches surface suspects without waiting for operator correction?

## Method

Signal: overlap = |content-words(transcript) intersect content-words(description)| /
|content-words(description)|, words length >= 4, ASCII-folded lowercase, descriptions
with >= 8 content words, low-signal/music transcripts excluded.

Training observation: on the 2026-12-11 batch, corrected rows averaged overlap 0.11
versus 0.46 for auto-ok rows. Held-out evaluation: the 2026-12-10 batch, which the
signal design never touched during tuning.

## Held-out results (2026-12-10 batch, 22 speech rows with sufficient description)

- corrected (4 rows): overlap 0.00, 0.05, 0.12, 0.16
- auto-ok (18 rows): minimum 0.096, then 0.15, all others >= 0.28

| threshold | true positives | false positives |
|---|---|---|
| 0.15 | 3/4 | 1/18 |
| 0.20 | 4/4 | 2/18 |
| 0.27 | 4/4 | 2/18 |

## Why the signal is confounded

1. The overlap measures description-transcript topical coherence, not language
   correctness. Corrected rows are Portuguese videos with Portuguese descriptions;
   a wrong-language English transcript shares almost no vocabulary with a Portuguese
   description, so the signal mostly redetects "transcript language != description
   language", which the existing metadata heuristic already approximates.
2. The two false-positive rows at threshold 0.20 are English videos whose written
   descriptions use different vocabulary than the speech. Legitimate correct rows
   land in the detection zone.
3. Zero-overlap auto-ok rows in the raw scan turned out to be music/low-signal reels
   (for example `Df6mXBSSBCv`, transcript "[Music] Hello, I've waited here for you"),
   not wrong-language failures. Ground-truth noise further inflates apparent
   separability if low-signal rows are not excluded.

## Cost asymmetry

A false positive is not free. Rows flagged needs-review enter the reASR plan
automatically in the canonical pipeline. ReASRing a correct English video with
forced Portuguese produces a garbage Portuguese transcript that then becomes
canonical evidence, actively corrupting the batch unless an operator reviews the
plan first. False positives therefore risk evidence corruption, not just wasted
compute.

## Decision

REJECTED. Not implemented. Recorded so future loops do not retry this heuristic
blindly. The existing metadata heuristic plus forced-transcript scan (C-09) already
achieved 24/24 canonical agreement on the 2026-12-11 batch. A better-designed future
signal would compare the auto transcript against a short forced-probe transcription
of the same audio (the manual protocol already documented in the media-osint skill),
which measures the actual failure mode directly at the cost of one extra whisper run
per suspect. That direction belongs to a compute-cost benchmark, out of scope today.
