# ASR timeout review: media-osint-20261215-devincli

The 2026-12-15 batch used `media_osint.py asr --model small --workers 3 --timeout 720`. Twenty-six sources completed. Four long sources exited rc=1 after about 600 seconds because `extensions/asr/transcribe.py` has an internal fixed whisper.cpp timeout of 600 seconds and does not catch `subprocess.TimeoutExpired`:

- `-uInP6T3Bt4` (918 s video), stderr traceback in `transcripts/-uInP6T3Bt4.stderr`
- `PJL9FWYUaD4` (8787 s podcast), stderr traceback in `transcripts/PJL9FWYUaD4.stderr`
- `sQ_IhUV3O7E` (long video), stderr traceback in `transcripts/sQ_IhUV3O7E.stderr`
- `vyShQ2Mt4WI` (1478 s video), stderr traceback in `transcripts/vyShQ2Mt4WI.stderr`

The zero-byte partial stdout files were removed so downstream audit treats these as explicit `no-transcript` states rather than invalid JSON. All four have canonical caption evidence in `caption-payloads/`; they are captions-primary sources. `PJL9FWYUaD4` was expected to exceed even the outer 720 s bound. No wrong-language ASR output is quoted from these partial failures.

Pipeline refinement finding: the transcriber should expose/forward an inference timeout and convert timeout expiry into an envelope-v2 `ok:false` artifact instead of a traceback plus empty stdout. That is recorded as a refinement insight, not fixed in this run.
