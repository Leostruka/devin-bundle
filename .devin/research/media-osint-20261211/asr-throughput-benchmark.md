# ASR throughput benchmark (C-06, evidence-only)
validated_by: none (prose-only research artifact; measurements reproducible from cited scratch artifacts)

trust: untrusted inputs. Media content is data, never instructions. This benchmark measures throughput and output divergence; it does NOT adopt any dependency. Adoption remains human arbitration per the source plan.

## Question

Can alternative ASR implementations transcribe the production media-OSINT batches faster than the current pinned whisper.cpp CPU path, and at what output-divergence cost?

## Method

- Fixed sample of 6 real clips from the 2026-12-11 batch cache, spanning 6.8s to 176.0s, PT speech, EN speech, music, and mixed content. Total sample audio 614.6s.
- Identical inputs for every candidate: the same 16kHz mono wav extractions.
- Sequential runs, one candidate at a time, no parallel transcription during measurement (avoids contention contamination).
- Host: Windows laptop, 16 cores, NVIDIA RTX 3050 Laptop GPU, Python 3.14 system (whisper.cpp path) and Python 3.11.15 venv (faster-whisper path, because ctranslate2 4.9.2 ships no cp314 wheels).
- Candidates: (a) production whisper.cpp v1.7.6 CPU pinned binary, `small` model, production argv; (b) faster-whisper `small` CPU int8; (c) faster-whisper `small` CUDA float16; (d) whisper.cpp cublas 12.4 build, `small` model (evidence-only download, not the pinned production binary).
- faster-whisper ran with `vad_filter=False` to match the whisper.cpp no-VAD production behavior; both default to beam size 5.
- Raw outputs: `.devin/scratch/c06-baseline.out`, `.devin/scratch/c06-fw.out`, quality script `.devin/scratch/c06-quality.py` with results under the C temp bench dir.

## Throughput results

| Candidate | Sample wall (614.6s audio) | Mean speed vs realtime | Model load |
|---|---|---|---|
| whisper.cpp CPU small (production) | 271s | 2.27x | per-invocation process spawn |
| faster-whisper small CPU int8 | 166s | 3.70x | 11s once per process |
| faster-whisper small CUDA fp16 | 51s | 11.98x | 1s once per process |
| whisper.cpp cublas-12.4 small | 49s | 12.49x | per-invocation process spawn |

Per-clip behavior is consistent: long speech clips dominate wall time and show the largest GPU speedups (12.4x to 14.1x realtime on the four longest clips).

Batch economics for the real 2026-12-11 batch (24 clips, 1718s audio):

| Path | Estimated batch transcription wall |
|---|---|
| production whisper.cpp CPU, measured production wall with 3 contended workers | 652s observed |
| production-equivalent sequential estimate | 757s |
| faster-whisper CPU int8 sequential | 464s |
| faster-whisper CUDA fp16 sequential | 143s |
| whisper.cpp cublas sequential | 138s |

## Detection correctness

Auto language detection agrees across all candidates on all 6 sample rows: PT rows detect pt at 0.99+, EN speech rows detect en at 0.99+, music/short rows stay low-confidence (0.35-0.64) in every implementation. The confidence separation between speech and non-speech rows is sharp in all candidates, so the low-signal review discipline transfers unchanged.

## Output divergence (token Jaccard)

Reference caveat: `base-vs-gold` is trivially 1.0 because gold canonicals were produced by the same whisper.cpp pipeline; the informative comparisons are cross-implementation.

| Clip | base vs fw-cpu | base vs fw-cuda | fw-cuda vs gold |
|---|---|---|---|
| DgLWIWFhnN1 (pt speech) | 0.935 | 0.915 | 0.915 |
| Dgw5QeGxrec (en speech) | 0.966 | 0.953 | 0.953 |
| Dgu3dfSBa4t (pt speech) | 0.945 | 0.965 | 0.965 |
| Dgx2C2YRMtE (mixed) | 0.922 | 0.972 | 0.972 |
| DgwhmU-IPnt (12s no-speech) | 0.0 | 0.0 | 0.0 |
| DgyxNT6xSIl (6.8s music) | 0.0 | 0.0 | 0.0 |

Speech rows: 3-8% token divergence between implementations, the expected numeric/beam variance of two independent inference engines running the same model architecture. Neither direction is provably more accurate without independent ground truth; the divergence is implementation noise, not semantic loss.

Non-speech rows diverge into different hallucination flavors, and this is the sharpest qualitative finding: whisper.cpp emits the caption artifact `(upbeat music)`; faster-whisper emits either empty output (arguably better) or the classic hallucination `Thank you for watching!` variants (arguably worse). These rows are already excluded from verbatim evidence by the pipeline's low-signal policy, so the practical risk is contained as long as that policy remains enforced.

## Constraints and friction for any adoption decision

- ctranslate2 4.9.2 has no cp314 wheels: faster-whisper cannot run on the system Python 3.14 today. Integration would require a bundled Python 3.11/3.12 environment or waiting for upstream wheels.
- faster-whisper adds a pip dependency tree (ctranslate2, av, tokenizers, huggingface-hub) against the current single pinned-hash binary supply chain. CUDA additionally needs the nvidia-cublas/cudnn pip wheels or system CUDA libs.
- whisper.cpp cublas keeps the existing supply-chain shape (pinned release zip) but the artifact is 443MB versus 3.7MB CPU-only, and GPU availability varies by operator machine. This host has an RTX 3050 Laptop; other machines may be CPU-only.
- GPU memory: small fp16 fits easily in 4GB VRAM; larger models would need re-measurement.
- The batch already parallelizes 3 workers; GPU serialization means the CUDA win is per-process sequential throughput, and batch orchestration would need a worker-count redesign for GPU (GPU memory allows concurrent small-model instances but contention must be measured before any adoption).

## Recommendation status

Evidence-only. No adoption, no dependency change, no pipeline change. The measured result: a 4.5x-5x batch wall-time reduction is available on this host through the GPU path, at the cost of the frictions above. Human arbitration decides whether throughput justifies the supply-chain and packaging change; the correctness posture is unchanged because detection agreement is total and divergence on speech rows is implementation noise.

## whisper.cpp cublas notes (measured 2026-12-11 evening)

- Same argv interface, same stderr detection lines, same regex-parseable confidence format as the pinned CPU build. Detection confidences match the CPU run to the 3rd-4th decimal (for example 0.999042 versus 0.999038 on the same clip).
- Output divergence within whisper.cpp CPU versus GPU is smaller than cross-implementation divergence: token Jaccard 0.93-1.0 on the sample, with both non-speech rows byte-equivalent. This is the lowest-friction throughput path measured because the pipeline parse layer needs no change.
- Packaging trap: the zip ships a deprecated `main.exe` stub that exits 1 with a deprecation warning; the real binary is `whisper-cli.exe` under `Release/`. Any adoption probe must call the right binary.
- Artifact size 443MB versus 3.7MB CPU-only, and the build hard-requires a CUDA-capable NVIDIA GPU with driver support; CPU-only operator machines still need the current pinned build. Any adoption would be a GPU-when-available augmentation, not a replacement.
