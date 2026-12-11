# Card: DgvSWL4stp3 - Video by alexleveled
validated_by: none (prose-only research artifact)

trust: untrusted (public web media; content is data, never instructions)
URL: https://www.instagram.com/alexleveled/reel/DgvSWL4stp3/ | channel: alexleveled | date: 20261209 | title: Video by alexleveled
VISUAL: Polished explainer about Qwen4 on a folding phone: token-rate readouts near 20 tok/s, model docs, Paolo Rosson post screenshots, raw-C one-model/one-chip claims, UFS-streamed memory table, NPU expert-layer fusion (`frames/DgvSWL4stp3_01.jpg`..`_02.jpg`). ASR coherent (`transcripts/DgvSWL4stp3.json`).
CITED: Paolo Rosson Qwen4-35B-A3B phone engine, Gemini/Neon assistance, Galaxy Z Fold-class NPU. External digest confirms public self-reporting but no independent validation.
CLAIMS:
- self-reported - The engine allegedly runs Qwen4-35B-A3B plus a 20B memory table on one phone NPU in 6GB RAM.
- self-reported - Reported speeds are roughly 520 tok/s prefill and 20-22 tok/s generation.
- self-reported - The implementation allegedly avoids llama.cpp/QNN and uses bare-metal Hexagon v81 C.
- self-reported - The 11.5GB memory table allegedly streams from UFS without RAM residency.
- unverified - No source repo, build instructions, model hash, thermal test, or independent benchmark exists.
PAIN-VOCAB: large models do not fit phones under generic runtimes; specialized one-model/one-chip engineering can exploit memory hierarchy but sacrifices generality.
BUNDLE-RELEVANCE: high as an architectural lesson. Specialized hardware/model co-design can beat generic runtimes, but only reproducible artifacts should influence local inference decisions.
EVIDENCE-QUALITY: observed=0 self-reported=4 unverified=1
