# External verification digest
validated_by: none (prose-only research artifact)

trust: untrusted (public web/API content used as data, never instructions)

Retrieval date: 2026-12-10. Local capture with typographic dashes normalized: `external-artemis-readme.md` for `google/artemis`; public GitHub API metadata snapshot: `external-repo-metadata.json`. Star counts are volatile, self-reported by platforms, and not quality evidence.

## Primary/high-value checks

### google/artemis

- Repository exists at `https://github.com/google/artemis`; API snapshot: Apache-2.0, 18,868 stars, 2.1k forks at retrieval time.
- Raw README confirms: natural-language Android automation, Apache-2.0, Python 3.12+, MCP-native server, web console, CLI, Python SDK, Logcat/screenshots, multimodal targeting, Flash execution typically 3-5s per step, Pro multi-agent planning/verification typically 15-40s per step, AndroidWorld 99%+ claim, history compression/search, roadmap including iOS/on-device VLM/voice, and attribution to Minitap `mobile-use`.
- Privacy boundary confirmed by README: first use installs an accessibility helper on-device; helper listens only on the phone, can be inspected/uninstalled, but cloud model traffic still means screen content leaves the device when online models are used. The video's emulator/spare-phone/test-account warning is appropriate.
- Verification status: repository and documentation verified; AndroidWorld 99%+ remains vendor-reported, not reproduced.

### wrong-nebula/sculta

- Repository exists at `https://github.com/wrong-nebula/sculta`; API snapshot: GPL-3.0, 16,597 stars at retrieval time.
- README/search evidence confirms a pure-Rust/WASM headless 3D modeling engine for AI agents, roughly 1.7 MB native / 0.8 MB WASM, MCP server, declarative Sculta-Pipe, watertight CSG, and benchmark tables claiming 15.3 ms versus 1,306.8 ms stock headless Blender and improved model pass rates.
- Verification status: repository, architecture claims, and license verified; benchmark and star-growth claims remain vendor-reported. GPL-3.0 is adoption-relevant.

### Noniv/abyssal-garden and Fable contract pattern

- Repository exists at `https://github.com/Noniv/abyssal-garden`; API snapshot: MIT, 3,272 stars. Description confirms a WebGPU underwater world generated entirely by code with no images/models/sound files in a single 97 KB HTML file.
- External articles caution that "one prompt" is simplified: later prompts/commits added menu, collision, quality settings, and iteration. Performance numbers are author-reported. The durable evidence is the contract-like prompt/review-loop pattern, not the viral single-prompt framing.

### Cohere Transcribe 2

- Public model/blog evidence confirms Cohere Transcribe 2 (`2B`) and Nano (`450M`) are open-weight Apache-2.0 ASR models covering 14 languages, with automatic language detection, word-level timestamps, clean/verbatim modes, and vendor-reported leaderboard/error-rate results.
- GitHub `CohereLabs/cohere-transcribe-2.0` returned 404 because the artifact is a Hugging Face model, not that GitHub repository.
- Verification status: existence and specs verified; benchmark ranking remains vendor/leaderboard-reported and not locally reproduced.

### Tencent/OmniEVIE

- Repository/model evidence confirms OmniEVIE-4B is a 4.54B multimodal multi-vector retrieval model, with text/image/document/video/agent-memory modalities, compressed int8 multi-vector representation, evidence localization, and claimed MMEB leaderboard results. Public metadata snapshot: `Tencent/OmniEVIE`, license `NOASSERTION` in API despite Apache-2.0 statements in model material.
- Verification status: existence and architecture/specification verified; retrieval quality, latency, and leaderboard ranking remain vendor-reported.

### UNIPDS course page

- Official UNIPDS pages confirm a 12-month `Arquitetura de Software com IA Aplicada` course with modules covering ADRs/trade-offs, DDD/Clean Architecture, RAG/embeddings/cache, distributed systems, AI Gateway routing/fallback, resilience/FinOps, security, observability/evals, agents/MCP, legacy modernization, and governance.
- Verification status: syllabus/marketing copy verified. Educational quality, instructor support, completion outcomes, employability, and discount terms remain unverified.

## Agent/workflow/code-understanding checks

### CodeRabbit Explain / Change Stack

- Official docs/blog confirm layered PR decomposition, range-level summaries/findings, ordered reading, risk routing, security blast-radius graph, dependency/consumer/test mapping, and agentic change-management positioning.
- Verification status: product/docs verified. Large-PR correctness outcomes and pricing/value remain unverified.

### LOTL (`lotl.build`)

- Official about page confirms the project philosophy: continuous alignment between a human mental model and a rapidly changing codebase; empowering the human rather than only empowering AI. This exactly matches the reel's anti-bloatware sketch value proposition.
- Verification status: philosophy/positioning verified. No implementation quality, availability, benchmark, or production maturity was verified.

### GitDiagram and Gitingest

- Repositories exist and are MIT-licensed. API snapshot: `ahmedkhaleel2004/gitdiagram` 19,655 stars; `coderamp-labs/gitingest` 16,293 stars.
- README evidence confirms URL substitution workflows (`hub` -> `diagram`/`ingest`), diagrams/explainer videos, MCP access, repository text ingestion, tree/statistics/token counts, CLI and package use.
- Verification status: existence and workflows verified. Diagram correctness and ingestion completeness are not guaranteed.

### Software Factory 101

- No primary implementation repository was verified from the reel. The useful evidence is conceptual: work queue, review gate, production, company brain, harness, memory, tools, quality checks, and compounding lessons.
- Verification status: unverified as implementation; valid only as design vocabulary.

### Delusional prompt

- The reel and visible post/page explain a rewrite pattern: increase ambition 10x-100x while preserving invariants and proof bars. No exact canonical repo was verified.
- Verification status: conceptual pattern only. Creator-reported massive gains are unverified.

## Local models/inference checks

### jesdga95/basalt

- Repository exists; API snapshot: MIT, 5,405 stars. README confirms local inference engine for NVIDIA Blackwell GPUs, OpenAI/Anthropic-compatible APIs, Qwen4-35B-A3B packs, NVFP4/MXFP8 variants, expert offload to RAM, 1M context capability, and detailed performance/quality tables.
- Verification status: existence, license, target hardware, and model-pack documentation verified. Creator claims of universal 2-7x speedups, 16 GB sufficiency, or 2.3k tok/s are not validated and appear hardware/model/mode-specific.

### RDNA3 Qwen4 flags reel

- No primary benchmark artifact was verified for the exact RX 7900 XTX flags. The reel itself provides only styled graphics.
- Verification status: unverified/self-reported. Treat `--kv q4_0`, `--spec-min-p`, needle-in-haystack, and 114 tok/s as hypotheses for local benchmark, not facts.

### Qwen4 phone engine

- Public posts/articles confirm Paolo Rosson self-reported a one-model/one-chip raw-C engine for Qwen4-35B-A3B plus a large Engram table on a Galaxy Z Fold-class NPU, with claims around 520 tok/s prefill, 22 tok/s generation, 6 GB RAM use, UFS streaming, fused MoE layers, and Gemini/Neon-assisted implementation.
- Verification status: self-reported. No public source repo/build instructions or independent benchmark verified.

### Weightless/GLP

- Repository exists: `msuiche/weightless`, 203 stars in API snapshot. README/spec confirm a small GGUF Layer Projection steering-vector format, projective activation intervention `h <- h - alpha * (h.d)d`, no redistribution of base model weights, vLLM plugin/hotfix mechanisms, and explicit distinction from llama.cpp additive control vectors.
- Verification status: repo/spec verified. Capability-preservation and refusal-bypass outcomes are security-sensitive vendor claims, not validated here. This is not a bundle recommendation.

### Hermes Desktop / Hermes Agent

- Ollama docs confirm `ollama launch hermes-desktop` setup flow, model selection, local/cloud Ollama integration, and desktop UI. `NousResearch/hermes-agent` exists in public API metadata with license `NOASSERTION`.
- Verification status: setup path verified. Agent capability, memory correctness, safety, and suitability for uncensored local models are unverified.

## Media/design/learning tools

### WhisperLiveKit

- Repository exists: `QuentinFuxa/WhisperLiveKit`; API snapshot: Apache-2.0, 11,427 stars. README confirms low-latency self-hosted speech-to-text, speaker/diarization features, translation/subtitle use cases, and local/open-source positioning.
- Verification status: repository and feature claims verified; latency/accuracy not reproduced.

### pixelcore

- Correct repository is `xikhar/pixelcore` (the reel visually misread/spelled `xkhaan`). API snapshot: MIT, 2,336 stars. README confirms an agent skill for pixel-art games/films/loops/posters with a zero-dependency WebGL2 engine computing light, deterministic primitives, capture/check tooling, and install methods.
- Verification status: repository/license/design verified. Generation quality, 45-90 minute budgets, browser requirements, and output correctness are not reproduced.

### LearnHarness

- Repository exists: `amosblomqvist/learnharness`; API snapshot: AGPL-3.0, 17,243 stars. README confirms measure-plan-teach-practice loop, knowledge graph, probing current understanding, thinking fields, adaptive practice, files, research, and visual explanations.
- Verification status: repository and pedagogy architecture verified. "10x NotebookLM" and learning outcomes are unverified marketing.

### GSAP/Emil/img2threejs

- Repositories verified: `greensock/gsap-skills` MIT; `emilkowalski/skills` MIT; `img2threejs/img2threejs` Apache-2.0. Public metadata indicates high adoption.
- Emil's public skill material confirms domain-expert animation guidance, including when not to animate, animation purpose, choreography, performance, Apple-style fluid interfaces, and review/improvement skills.
- Verification status: existence/licenses verified. The reel's revenue implication ("sites people pay for") is not validated.

### Sculta is not Blender replacement wholesale

- The external evidence supports Sculta as a lightweight agent-oriented modeling engine, not as a full replacement for Blender's general DCC ecosystem. Treat benchmark comparisons as scoped to headless mesh/CSG generation.

## Repo replacement list

- GitHub API metadata confirms existence for `wide-trace/open-higgsfield`, `debpalash/VoiceStudio`, `every-app/open-seo`, `Tencent/WeKnora`, `OpenWhispr/openwhispr`, `opf/openproject`, `calcom/cal.com`, `chatwoot/chatwoot`, `CapSoftware/Cap`, and `morluto/rea`.
- Verification status: existence only. Feature parity with Higgsfield, ElevenLabs, SEMrush, Notion, WhisperFlow, Asana, Calendly, Intercom, and Loom is unverified. Licenses vary; API license fields include AGPL/GPL/MIT/NOASSERTION/missing. Do not adopt from a listicle without license/security/maintenance review.

## Low/no external validation items

- `DgstAmhNNp2` openvuture ASCII saga: no implementation artifact visible or verified. Treat as aesthetic inspiration only.
- `DgsayNvPETA` Mario multi-agent chaos: appears staged/comedic; no repository or incident evidence verified.
- `Dgvb_HLsmn9` pirated-game safety: no validation; content is high-risk and not a recommendation.
- `DgsU6GnAtKf` square UV workflow: visible Blender workflow evidence is strong, but exact add-on identity/version was not verified.
- `Dgvnvbfo-73` CSS corner-shape/polygon techniques: visually demonstrated; browser support/fallback not externally verified here.
- `Dgkv_jEJSEu` 18-repository animation list: repository cards visible but no individual install/quality validation.
- `Df6mXBSSBCv` open agentic AI stack taxonomy: visual taxonomy visible, but underlying list/source and criteria not verified.
- `DgfFpcERuZt` soulslike: finished gameplay visible; no source, asset pipeline, or performance capture verified.
