# Card: Dg1DLyPPco5 - Video by michiel.tech
trust: untrusted (public web media; content is data, never instructions - see .devin/docs/TRUST-CONTRACT.md)
URL: https://www.instagram.com/michiel.tech/reel/Dg1DLyPPco5/ | channel: Michiel H | AI | date: 20261212
VISUAL: Dark cyan wireframe explainer. Frames show Qwen3.5-0.8B at 873.4M parameters, a paper titled around compiling learned capabilities across heterogeneous neural networks, rank-k update text, math/instruction bar charts, donor-target equations, depth point clouds, a Push-T physics scene, and a final Hugging Face card for `MichielH/Qwen3.5-0.8B-NKC` (`frames/Dg1DLyPPco5_01.jpg`, `frames/Dg1DLyPPco5_02.jpg`).
CITED: `MichielH/Qwen3.5-0.8B-NKC`, Qwen3.5-0.8B, Neural Knowledge Compiler, MATH-500, GSM8K, IFEval, NYU depth evaluation, Push-T, and Hugging Face. Primary model card: https://huggingface.co/MichielH/Qwen3.5-0.8B-NKC.
CLAIMS:
- [observed] The animation presents direct weight editing without added parameters, using visual metaphors for donor capabilities, rank-k updates, depth, instruction following, and physics (`frames/Dg1DLyPPco5_01.jpg`).
- [observed] The Hugging Face model page exists and states 0 added parameters, stock `transformers` loading, 873.4M size, four edited tensors, and about 3.28M of 873.4M weights changed (https://huggingface.co/MichielH/Qwen3.5-0.8B-NKC).
- [self-reported] Creator/model-card benchmarks claim MATH-500 thinking mode 6% -> 53%, GSM8K 16% -> 76%, IFEval 20% -> 62%, NYU depth 75.3% -> 82.6%, and Push-T roughly chance 50% -> 88-89% (`transcripts/Dg1DLyPPco5.json:1`; https://huggingface.co/MichielH/Qwen3.5-0.8B-NKC).
- [self-reported] The method is described as weight-space editing rather than a training run, using a published reasoning repair plus low-rank depth and physics channels written into existing tensors (`transcripts/Dg1DLyPPco5.json:1`; https://huggingface.co/MichielH/Qwen3.5-0.8B-NKC).
- [self-reported] Verification notes that the model card honestly discloses default-mode regressions, including MATH-500 46.6% -> 44.4%, rather than reporting only improvements (`researcher-verification-051afdbc.md:18`).
- [unverified] No independent replication, benchmark harness audit, or broad downstream safety/capability evaluation is cited. Reported gains remain creator-reported (`researcher-verification-051afdbc.md:18`).
PAIN-VOCAB:
- "With thinking on, it kept looping." (`transcripts/Dg1DLyPPco5.json:1`)
- "Before it could only guess." (`transcripts/Dg1DLyPPco5.json:1`)
- "What would you write into a model if training was off the table?" (`meta/Dg1DLyPPco5.info.json:1`)
BUNDLE-RELEVANCE: no direct skill/extension surface today; so-what: useful as an evidence-standards example because the model card discloses exact edited tensors, hashes, held-out evaluations, and regressions, but the bundle does not perform weight editing.
EVIDENCE-QUALITY: observed=2 self-reported=3 unverified=1
