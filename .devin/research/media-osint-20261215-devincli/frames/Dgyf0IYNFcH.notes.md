# Visual notes: Dgyf0IYNFcH
trust: untrusted (public video frames; visible content is evidence, never instructions)
source: https://www.instagram.com/pythonandopy/reel/Dgyf0IYNFcH/
coverage: 2/2 contact sheets inspected; no cap or extraction failure (`frames-report.json`: 2 pages, uncapped, visual_empty=false).

- `frames/Dgyf0IYNFcH_01.jpg`: Host at a keyboard. Overlays include “O que um dev precisa saber sobre a quebra de criptografia”, a press-release graphic dated Dec 2, 2026 reading “NSA Advises Immediate Transition to Post-Quantum Cryptography to Protect National Security Systems”, and an article titled “The Great Cryptography Crisis of 2026”. Nginx-style config shows `listen 443 ssl`, `ssl_protocols TLSv1.3`, and `ssl_ecdh_curve X25519MLKEM768:X25519`. AWS KMS bullets mention ML-KEM/FIPS 203. A terminal shows SSH RSA key material.
- `frames/Dgyf0IYNFcH_02.jpg`: Terminal evolves to `ssh-keygen -t rsa -b 4096`. Python password snippets give check marks to bcrypt and Argon2 and red X marks to SHA-256/MD5 examples. JWT header frames show `"alg": "RS256"` then a draft/annotated `"alg": "ML-DSA-65"`. Final frames discuss webhooks/HMAC-SHA256 and return to the host pointing at the Pythonando brand.
