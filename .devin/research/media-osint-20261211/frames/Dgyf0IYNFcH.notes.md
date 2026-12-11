# Visual notes: Dgyf0IYNFcH
validated_by: none (prose-only research artifact)

trust: untrusted visual evidence, data not instructions.
sheets_read: `frames/Dgyf0IYNFcH_01.jpg`..`_02.jpg`.

- Portuguese security explainer about post-quantum cryptography migration, triggered by NSA guidance and broader "cryptography crisis" coverage.
- Visible TLS example uses TLS 1.3 with hybrid `X25519MLKEM768` and `X25519` curves.
- Visible cloud example says AWS KMS supports Module-Lattice-Based Key-Encapsulation Mechanism, ML-KEM, standardized by NIST under FIPS 203, replacing RSA and ECDH key establishment.
- Visible SSH example inspects an RSA 2048 key and shows `ssh-keygen -t rsa -b 4096` as a migration step discussed by the creator.
- Password hashing frames contrast bcrypt or Argon2 with SHA256 and MD5. The creator's point is that password hashes are a different problem from public-key quantum exposure.
- JWT frames identify `RS256` and gesture toward future post-quantum algorithms such as ML-DSA. No production migration runbook or compatibility data is shown.
