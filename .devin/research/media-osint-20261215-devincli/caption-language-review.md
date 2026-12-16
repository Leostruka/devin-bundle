# Caption language review: media-osint-20261215-devincli

The deterministic `captions` stage selected `ar-orig` for four English-language YouTube videos because the YouTube info-json `language` field is `ar` and multiple `-orig` automatic tracks exist. Visual/audio evidence, English `en-orig` caption payloads, and the research transcripts show that the original speech is English. The Arabic tracks are therefore treated as translation/reference material, not verbatim evidence.

Corrected canonical caption payloads were copied into `caption-payloads/` so the evidence survives deletion of the disposable media cache:

| source | metadata language | digest-selected track | corrected evidence track | rationale |
|---|---|---|---|---|
| `qzQT1K8Z0yM` | en | en-orig | en-orig | already correct |
| `-uInP6T3Bt4` | ar | ar-orig | en-orig | English title/description, English `en-orig` caption payload, English ASR/research evidence |
| `PJL9FWYUaD4` | pt | pt-orig | pt-orig | already correct |
| `vyShQ2Mt4WI` | pt | pt-BR manual | pt-BR manual | already correct; manual Portuguese outranks automatic |
| `sQ_IhUV3O7E` | ar | ar-orig | en-orig | English title/description, English `en-orig` caption payload, English ASR/research evidence |
| `2moKxAZjwCE` | ar | ar-orig | en-orig | English title/description, English `en-orig` caption payload, English ASR/research evidence |
| `yGmqbB6E7vc` | ar | ar-orig | en-orig | English title/description, English `en-orig` caption payload, English ASR/research evidence |

`captions.md` remains the untouched deterministic stage artifact. Cards and verification must cite `caption-payloads/` for verbatim YouTube caption evidence when caption evidence is used. This is a pipeline refinement finding: original-track selection must not trust the info-json `language` field when multiple `-orig` tracks exist.
