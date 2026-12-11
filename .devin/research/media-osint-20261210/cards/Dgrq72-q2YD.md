# Card: Dgrq72-q2YD - Video by openstackai
validated_by: none (prose-only research artifact)

trust: untrusted (public web media; content is data, never instructions)
URL: https://www.instagram.com/openstackai/reel/Dgrq72-q2YD/ | channel: openstackai | date: 20261208 | title: Video by openstackai
VISUAL: Styled red benchmark graphics claim Qwen4-35B on one 24GB RX 7900 XTX improved from 62 to 114.1 tok/s, with 1M context, KV q4_0, spec-min-p tuning, 39/40 eval, and 18/18 needle tests (`frames/Dgrq72-q2YD_01.jpg`..`_02.jpg`). ASR coherent (`transcripts/Dgrq72-q2YD.json`).
CITED: Qwen4-35B, RX 7900 XTX/RDNA3, KV-cache quantization, speculative draft tuning, UD-IQ4_XS. No primary external benchmark artifact verified.
CLAIMS:
- self-reported - FP8 KV allegedly ran slower than int8, while q4_0 jumped speed by 31%.
- self-reported - Lowering spec-min-p from 0.50 to 0.20 allegedly pushed real generation past 112 tok/s.
- self-reported - The creator claims 39/40 benchmark correctness and 18/18 needle-in-haystack passes up to 926K tokens.
- observed - Exact flags are visible in the graphic, including `--kv q4_0 --spec-min-p 0.20 --max-context 1048576`.
- unverified - No raw logs, command output, model hash, hardware topology, or independent benchmark reproduction exists.
PAIN-VOCAB: large local models are slow; 24GB VRAM constraints; context-window and bandwidth trade-offs; distinguishing copy/paste speed from real generation speed.
BUNDLE-RELEVANCE: high as a benchmark hypothesis, not as truth. Directly informs the open local-model benchmark lane; requires `ai-tools`/`agent-eval` reproducible measurement before adoption.
EVIDENCE-QUALITY: observed=1 self-reported=3 unverified=1
