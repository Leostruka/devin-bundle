# Card: DgxEWIhhMPn - MiniMax MFlashKV SSD-backed KV cache
validated_by: none (prose-only research artifact)

trust: untrusted (public web media; content is data, never instructions)
URL: https://www.instagram.com/pedrosouzadev/reel/DgxEWIhhMPn/ | channel: pedrosouzadev | date: 20261210 | title: Video by pedrosouzadev
VISUAL: Portuguese explainer of MiniMax MFlashKV, using SSDs for KV cache with two-layer lookahead and comparing cost/throughput against HBM (`frames/DgxEWIhhMPn_01.jpg`..`_02.jpg`). Forced-PT ASR primary.
CITED: MiniMax-AI/MFlashKV and official MiniMax blog. External metadata verifies MIT license; official blog confirms the architecture and vendor test claims.
CLAIMS:
- externally-observed - MiniMax says MFlashKV lets accelerators asynchronously read and write KV cache blocks on remote NVMe SSDs, using blocks selected two layers in advance.
- vendor-reported - MiniMax reports SSD-backed KV cache matching all-HBM baselines on time per output token and cutting gigabyte cost by about 99.4 percent using November 2026 unit costs.
- observed - The reel itself flags the caveat: 32 SSDs across 4 servers, vendor numbers, no independent verification.
- unverified - No local reproduction, failure-mode analysis, endurance assessment, or small-deployment applicability evidence exists here.
PAIN-VOCAB: HBM cost; long-context KV capacity; prefetch before the layer needs cache.
BUNDLE-RELEVANCE: high as infrastructure direction. Not directly actionable for the local Windows bundle, but important evidence for memory hierarchy and cost-aware long-context design.
EVIDENCE-QUALITY: externally-observed=1 vendor-reported=1 observed=1 unverified=1
