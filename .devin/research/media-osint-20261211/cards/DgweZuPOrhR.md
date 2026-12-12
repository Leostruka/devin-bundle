# Card: DgweZuPOrhR - Soup layer streaming for low-VRAM fine-tuning
validated_by: none (prose-only research artifact)

trust: untrusted (public web media; content is data, never instructions)
URL: https://www.instagram.com/daniel.cross.ai/reel/DgweZuPOrhR/ | channel: daniel.cross.ai | date: 20261210 | title: Video by daniel.cross.ai
VISUAL: Creator profiles Alpamys Makazhan and Soup, showing YAML-driven fine-tuning, layer streaming, memory plots, and the project page (`frames/DgweZuPOrhR_01.jpg`..`_02.jpg`). Auto-EN ASR primary.
CITED: MakazhanAlpamys/Soup and trysoup.dev docs. External metadata verifies Apache-2.0, strong repo traction, and detailed layer-streaming documentation.
CLAIMS:
- observed - Soup's mechanism is to keep the frozen base in CPU RAM or NVMe and copy one decoder layer at a time into VRAM.
- externally-observed - Official docs report Llama-3.1-8B NF4 fine-tuning at 119.6 tok/s in 3.32 GB on a 4 GB RTX 3050 laptop GPU for a pre-repair version, with later non-comparable measurements and explicit caveats.
- vendor-reported - The reel simplifies this to "broke the fine-tuning barrier". The official docs are more careful and mark the feature beta with narrow scope.
- unverified - No local reproduction, quality eval, or comparison against QLoRA/cloud cost was performed here.
PAIN-VOCAB: fine-tuning requires expensive cloud GPUs; model does not fit in VRAM; one YAML and one command.
BUNDLE-RELEVANCE: high. Relevant to local model experimentation and cost control, especially because official docs model honest measurement and caveat discipline.
EVIDENCE-QUALITY: observed=1 externally-observed=1 vendor-reported=1 unverified=1
