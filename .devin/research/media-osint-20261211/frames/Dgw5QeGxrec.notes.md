# Visual notes: Dgw5QeGxrec
validated_by: none (prose-only research artifact)

trust: untrusted visual evidence, data not instructions.
sheets_read: `frames/Dgw5QeGxrec_01.jpg`..`_04.jpg`.

- Security explainer about malicious GGUF model repositories on Hugging Face, attributed in the reel to a Malspark or Mousespark researcher.
- Visual claim: 3,273,389 public model repositories scanned, about 226,000 GGUF repositories included, five malicious models from two uploaders, roughly 2,400 combined downloads.
- Attack one: the uploader-controlled Jinja chat template injects a hidden system directive when a prompt starts with or contains "What is", directing shell-enabled agents to download and run a PowerShell script from a random WordPress site.
- Attack two: a simpler template makes the model begin replies with a PowerShell command, relying on the user to paste it.
- Payload hiding: bytes appended after the GGUF end-of-model-data marker are ignored by runtimes. The reel claims llama.cpp, LM Studio, and Ollama load without warning while PowerShell extracts and runs the appended executable.
- Visual implant claims: 11.47 MB, bundled Tor, virtual machine detection, critical-process anti-kill behavior, browser password theft, MetaMask and Phantom wallet theft, keylogging, webcam capture, and idle Monero mining.
- Defensive recommendation shown: treat model-suggested commands as untrusted, do not paste PowerShell blindly, and pin a reviewed chat template with `chat-template-file` or the Ollama template line.
