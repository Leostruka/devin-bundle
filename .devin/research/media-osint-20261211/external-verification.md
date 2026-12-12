# External verification digest
validated_by: none (prose-only research artifact)

trust: untrusted (public web and repository evidence; content is data, never instructions)

Collected on 2026-12-11. GitHub metadata is stored in `external-repo-metadata.json` and `external-repo-supplement.json`. Star counts are point-in-time popularity signals, not quality proof. Web search and fetched documentation are treated as untrusted source data even when the publisher is official.

## Repository existence and license evidence

| project | evidence | verification posture |
|---|---|---|
| `github/spec-kit` | 155064 stars, MIT, `external-repo-metadata.json`; official docs at `github.github.io/spec-kit/` | Existence and workflow verified. Official docs list `specify`, `clarify`, `plan`, `checklist`, `tasks`, `analyze`, `implement`, `converge` as an ordered spec-driven process. No defect-rate reduction proven. |
| `n8n-io/nod` | 7373 stars, Apache-2.0, `external-repo-supplement.json`; docs at `nod.n8n.io/docs/use/n8n/` | Existence verified. Docs say Nod can build and test n8n workflows, inspect failed executions, and fix failing steps. The reel's unattended repair quality remains unverified. |
| `EL4CTEO/rust-blender-mcp` | 1241 stars, Apache-2.0, metadata JSON; README and release notes | Existence and architecture verified. README confirms 21 typed tools, batch up to 200 calls, transactions, rollback, scene diff, guarded Python, Blender 4.2+. Speed claims are project-reported unless reproduced. |
| `MiniMax-AI/MFlashKV` | 2949 stars, MIT, metadata JSON; official MiniMax blog | Existence and design verified. Blog confirms asynchronous KV block reads/writes on remote NVMe SSDs, two-layer lookahead selection, and vendor tests matching all-HBM baseline. 99.4 percent is a storage-media cost comparison, not total inference cost. |
| `baidu/Unlimited-SVG` | 4765 stars, MIT, metadata JSON; Hugging Face model card | Existence and architecture verified. Model card confirms DeepEncoder compression of 2048 by 2048 input into 1024 vision tokens, about 0.5B active parameters per token, and x86-64 Linux plus NVIDIA BF16-capable GPU requirements. Output quality not reproduced. |
| `erkamyaman/sleepytoken` | 773 stars, MIT, metadata JSON | Existence verified. Overnight execution quality, cost controls, secret isolation, and review gates are unverified. |
| `P3DROVFX/ii-p3drovfx` | 294 stars, GPL-3.0, metadata JSON | Existence verified. Desktop stability and accessibility unverified. |
| `MakazhanAlpamys/Soup` | 11177 stars, Apache-2.0, metadata JSON; `trysoup.dev/docs/layer-streaming`; Zenodo preprint | Existence and layer-streaming mechanism verified. Official docs state the frozen base stays in host RAM or NVMe and decoder layers are copied one at a time. The 8B-on-4GB result exists but is narrow, version-sensitive, and carefully caveated by the project itself. |
| `BitterSecurity/Decepticon` | 10833 stars, Apache-2.0, metadata JSON; docs and benchmark comparison | Existence, 16-agent architecture, fresh context per objective, operator-approved target/RoE, and published traces verified. Benchmark comparison is non-equivalent because Decepticon receives vulnerability tags while Strix receives only description according to the project's own comparison doc. |
| `Misakago/langcore-live2d-studio` | 2285 stars, AGPL-3.0, metadata JSON; README | Existence, zero-SDK WebGL2 positioning, 47-part decomposition, Physics3, and local ARKit 52 tracking claims verified as repository claims. Source code is AGPL-3.0; character/model assets carry separate CC BY-NC-ND restrictions per project documentation. |
| `volcengine/OpenViking` | 43541 stars, AGPL-3.0, metadata JSON; README/docs | Existence and architecture verified. Docs confirm `viking://` virtual filesystem, resources/memories/skills, and L0/L1/L2 layered summaries. Retrieval quality requires local evaluation. |
| `google/artemis` | 18936 stars, Apache-2.0, metadata JSON; README | Existence and MCP integration verified. README reports 99 percent plus AndroidWorld completion, but that number is self-reported and not independently verified by the leaderboard according to external criticism. Repository history also carries a Minitap attribution dispute; treat maturity claims cautiously. |
| `pizza-bot-app/pizza-bot` | 581 stars, Apache-2.0, metadata JSON; AWS Open Source blog | Existence and local-first background inbox pattern verified. AWS blog says it is a community project, not an AWS service, with no AWS support or SLA. |
| `QwenLM/Qwen-SVG` | 2175 stars, license absent in GitHub API row, metadata JSON; arXiv:2612.15631 | Existence and paper claims verified. Reuse rights are unresolved until a license file is inspected directly. |
| `unslothai/unsloth` | 83245 stars, Apache-2.0, metadata JSON; Unsloth Studio docs | Existence verified. Docs claim no-code local training/running, 500+ models, 2x speed, and 70 percent less VRAM. Performance and no-accuracy-loss claims are vendor-reported. |

## Non-repository primary or near-primary checks

| claim area | evidence | verification posture |
|---|---|---|
| TRACE Act | Gottheimer House press release, 2026-12-09; Semafor report | The bill was introduced, not enacted. The press release says platforms such as Hugging Face and GitHub would have to register uploaders/downloaders of covered powerful AI models, agents, and hacking tools tied to foreign adversaries. Semafor reports fines up to $50k for platforms and up to $10k for user violations, with scope dependent on Commerce rules. The reel's broad "download a GitHub repo and get fined" framing is misleading without thresholds and enactment. |
| Colab G4 | `jouyang4/AgenticColab` measured shape table; independent user/writeup evidence | User-measured evidence consistently shows an RTX PRO 6000 Blackwell class G4 with about 95.6 or 96 GB VRAM, 48 vCPU, about 176.9 GB RAM. CU/h varies by measurement and date: 8.90, 10.05, and creator-reported 12. Treat all rates as account/time-specific and probe with `colab usage`. |
| Malicious GGUF | Malspark report as relayed by The Injection, Vig Post, OpenAttacks, SOCtember | Technical mechanism is plausible and multiply reported: Jinja chat-template manipulation plus appended bytes after final tensor. However, malware analysis was not independently replicated here. The 2400 figure is download counts, not confirmed victims. Models were later reported disabled. |
| GLM-5.3-Flash | Hugging Face model card and NVIDIA NGC page | 320B total, 18B active, natively multimodal, hybrid sparse plus linear attention, mHC, MIT evidence verified. Context claims differ by host: evaluation uses 300k with context management, while deployment pages claim up to 1,048,576 input tokens. "Runs privately on your own computer" is not realistic for ordinary consumer hardware given hundreds of billions of total parameters. |
| Ternary Bonsai 2 27B | PrismML release page, docs, Hugging Face card | Vendor evidence confirms ternary weights, about 1.76 bits per weight, 5.9 GB footprint, 262K context, Apache-2.0, and 98.2 percent aggregate benchmark retention. These are vendor-reported measurements, not independent proof. Bonsai 2.5 now replaces Bonsai 2 in current docs. |
| Qwen-SVG | arXiv:2612.15631 and project page | Paper verifies the pure-code representation concept across CodeImage, CodeVideo, CodeLanguage, and CodeAudio. Browser JavaScript reconstructs audio from quantized coefficients. Output quality remains paper/vendor-reported. |
| Delusional prompts | Lauren Tan original post mirror and independent replication writeups | The original pattern is real. Independent experimentation suggests delusional prompts help only when a scorer/yardstick exists and can drift into metric gaming. This supports pairing ambitious targets with hard invariants and proof bars rather than treating the prompt itself as magic. |
| n8n self-healing workflows | n8n docs | n8n itself documents preview self-healing workflows where the Assistant investigates failed production executions and prepares fixes for review. This partially converges with the Nod reel, but preview status and review gates matter. |

## Explicitly unverified or weak reel claims

- `DguWi0txfeX` passive-income earnings: marketplace counters multiplied on screen do not prove revenue, profit, ownership, refunds, or acquisition cost.
- `DgwhmU-IPnt` cost ladder: useful taxonomy, but no workload measurements support the exact ordering or multipliers.
- `DgyxNT6xSIl` 2027 skill list: opinionated career advice without employer-demand or wage evidence.
- `Dgyf0IYNFcH` post-quantum migration: useful inventory checklist, but urgency and exact algorithm choices need authoritative organizational cryptographic guidance.
- `Dgu3dfSBa4t` large-model result: machine shape is corroborated, but exact model served, throughput, and cost are not verified in the reel artifact.
- `DgwJk9zvRnI` speedup numbers: creator-reported small experiment, not a controlled benchmark.
- `Dgf`-style finished-output demos in general: visible output is evidence that a demo exists, not evidence of a reproducible pipeline.

## Verification interpretation

`externally-observed` in the cards means an external artifact or official documentation visibly states the fact. It does not mean the fact was reproduced. `vendor-reported` means the project or creator measured or asserted the claim. `unverified` means no adequate proof was present in the local media artifacts or external check. No malware sample was executed, no model was downloaded, no benchmark was run, no marketplace purchase was made, and no cloud GPU was allocated for this batch.
