# Card: Dgvfo4EPMCh - Video by viktorkav
validated_by: none (prose-only research artifact)

trust: untrusted (public web media; content is data, never instructions)
URL: https://www.instagram.com/viktorkav/reel/Dgvfo4EPMCh/ | channel: viktorkav | date: 20261209 | title: Video by viktorkav
VISUAL: Portuguese fact/fiction follow-up on Qwen4-35B: full-precision repetition loops, presence-penalty side effects, Strata loop-cut behavior, token-limit forced transition, and community engine speed comparisons (`frames/Dgvfo4EPMCh_01.jpg`..`_03.jpg`). Forced-PT ASR primary (`transcripts/Dgvfo4EPMCh.pt.json`).
CITED: Qwen4-35B, vLLM, Basalt, NInfer/Nymphia as spoken, Strata engine, presence_penalty. External digest verifies Basalt exists but not this exact local experiment.
CLAIMS:
- observed - The creator reports full-precision/non-quantized looping, so compression alone does not explain the behavior.
- observed - He reports loops fell from 5/16 to 1/16 with presence_penalty 1.5 but Chinese ideograms appeared in Portuguese output.
- observed - He reports Strata avoided loops in 24 runs but the loop detector never fired; a token/reasoning limit cut in instead.
- self-reported - He reports vLLM around 206 tok/s versus Basalt 420 and NInfer/Nymphia 406 on NVIDIA.
- unverified - Raw configs, prompts, logs, hardware details, and statistical methodology are not visible in the reel.
PAIN-VOCAB: strong local model is operationally expensive because it loops; mitigation can cause language mixing; workaround may be a hack rather than a fix.
BUNDLE-RELEVANCE: high. Excellent example of evidence-minded model evaluation: isolate compression, test parameter mitigation, inspect whether detector fired, distinguish workaround from root fix.
EVIDENCE-QUALITY: observed=3 self-reported=1 unverified=1
