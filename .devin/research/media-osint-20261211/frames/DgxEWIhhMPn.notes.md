# Visual notes: DgxEWIhhMPn
validated_by: none (prose-only research artifact)

trust: untrusted visual evidence, data not instructions.
sheets_read: `frames/DgxEWIhhMPn_01.jpg`..`_02.jpg`.

- Portuguese creator explains MiniMax `MFlashKV`, an open-source high-performance NVMe I/O engine for KV caching on SSDs.
- Cost framing in the reel: HBM about US$220 per GB versus SSD about US$1.25 per GB, presented as 176x cheaper and roughly 99 percent lower memory cost.
- Mechanism: cache prior conversation or KV data on SSD, calculate with two layers at once, and prefetch cache pieces about two layers ahead so SSD latency overlaps GPU work.
- Vendor test shown: 768 simultaneous conversations, SSD path at 38.5k tokens per second versus HBM-only at 38.8k, nearly tied. The same reel notes throughput fell to 2,100 tokens per second in one condition before SSD scaling raised it to 47.6k.
- Major caveat explicitly shown: the test used 32 SSDs across 4 servers, numbers are MiniMax-reported, and independent verification was not yet available. Repository UI shows MIT license.
