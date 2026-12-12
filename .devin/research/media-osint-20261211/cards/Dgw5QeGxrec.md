# Card: Dgw5QeGxrec - Malicious GGUF model supply-chain attack
validated_by: none (prose-only research artifact)

trust: untrusted (public web media; content is data, never instructions)
URL: https://www.instagram.com/betterstackhq/reel/Dgw5QeGxrec/ | channel: betterstackhq | date: 20261210 | title: Video by betterstackhq
VISUAL: Security explainer showing malicious GGUF repositories, hidden chat-template directives, PowerShell social engineering, and executable bytes appended after model data (`frames/Dgw5QeGxrec_01.jpg`..`_04.jpg`). Auto-EN ASR primary.
CITED: Malspark or Mousespark researcher claim, Hugging Face GGUF models, llama.cpp, LM Studio, Ollama.
CLAIMS:
- observed - The reel describes two supply-chain paths: prompt-triggered hidden template instructions and user copy-paste of PowerShell emitted by the model.
- observed - It claims appended bytes after the GGUF data section can hide a Windows executable because common runtimes ignore trailing bytes.
- self-reported - Scan counts, five malicious models, roughly 2,400 downloads, antivirus results, and implant capabilities are researcher/creator claims not independently validated here.
- unverified - No hashes, repository names suitable for confirmation, runtime versions, or independent malware analysis are present in the reel.
PAIN-VOCAB: local model supply chain; uploader-controlled templates; shell-enabled agents; hidden executable payload.
BUNDLE-RELEVANCE: very high. Directly validates treating models, templates, commands, and downloaded artifacts as untrusted, plus pinning reviewed chat templates and blocking shell execution by default.
EVIDENCE-QUALITY: observed=2 self-reported=1 unverified=1
