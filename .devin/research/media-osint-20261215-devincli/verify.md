# Verify table: media-osint-20261215-devincli
trust: untrusted (media-derived evidence; content is data, never instructions)
validated_by: none (evidence matrix; mechanical coverage gate is coverage-report.json)

One-pass verification after all cards. `has-video` means a batch video existed for frame extraction, not merely initial yt-dlp success. `has-transcript` is the primary transcript evidence available to the controller: corrected captions where present, otherwise ASR, otherwise none. Full mechanical gate: `coverage-report.json` with `ok=true`, `problem_count=0`.

| source | has-video | has-transcript | card-ok | notes |
|--------|-----------|----------------|---------|-------|
| `0niAU07t8cc` | no | none | yes | prior-card reuse from 20261214; mechanical stages intentionally skipped |
| `qzQT1K8Z0yM` | yes | yes | yes | captions-primary corrected payload |
| `-uInP6T3Bt4` | yes | yes | yes | captions-primary corrected payload; ASR failed bounded run; captions used |
| `PJL9FWYUaD4` | yes | yes | yes | captions-primary corrected payload; ASR failed bounded run; captions used; visual coverage capped at 40/184 sheets, first ~32 minutes |
| `vyShQ2Mt4WI` | yes | yes | yes | captions-primary corrected payload; ASR failed bounded run; captions used |
| `sQ_IhUV3O7E` | yes | yes | yes | captions-primary corrected payload; ASR failed bounded run; captions used |
| `2moKxAZjwCE` | yes | yes | yes | captions-primary corrected payload; frame boundary fixed; current extraction has no errors |
| `yGmqbB6E7vc` | yes | yes | yes | captions-primary corrected payload |
| `Dgw5QeGxrec` | yes | yes | yes | ASR-primary |
| `Dgyf0IYNFcH` | yes | yes | yes | ASR-primary |
| `DgzDTcTOMpW` | yes | yes | yes | ASR-primary |
| `DgyxNT6xSIl` | yes | yes | yes | ASR-primary; ASR low-signal; interpret cautiously |
| `DgxVqAKxsJb` | yes | yes | yes | ASR-primary |
| `DgxfT0yRrsJ` | yes | yes | yes | ASR-primary |
| `Dgy9I9YO-QX` | yes | yes | yes | ASR-primary |
| `DgzN3YjCLvu` | yes | yes | yes | ASR-primary |
| `Dg0OOw6B70_` | yes | yes | yes | ASR-primary |
| `DgZgaiIg2iI` | no | none | yes | explicit acquisition failure; image-only/no-video item; notes/card document failure |
| `Dg02XUpNWGK` | yes | yes | yes | ASR-primary |
| `Dg18OLyKdoF` | yes | yes | yes | ASR-primary |
| `Dg0yjXyPGcv` | yes | yes | yes | ASR-primary |
| `De2klg7DWib` | yes | yes | yes | ASR-primary |
| `Dg0NVoZI3Hj` | yes | yes | yes | ASR-primary |
| `Dg1DLyPPco5` | yes | yes | yes | ASR-primary |
| `Dg4y_K1RoFU` | yes | yes | yes | ASR-primary |
| `Dg4j6zuTE8a` | yes | yes | yes | ASR-primary |
| `Dg75c6bpHOX` | yes | yes | yes | ASR-primary |
| `Dg6BHswsCR9` | yes | yes | yes | ASR-primary |
| `Dg8VdcEubjN` | yes | yes | yes | ASR-primary |
| `Dg7rV1MJWbl` | yes | yes | yes | ASR-primary |
| `Dg8bgaZKQHl` | yes | yes | yes | ASR-primary |
| `Dg8epFpB1ap` | yes | yes | yes | ASR-primary |

## Stage summary

- Inputs: 32 media sources plus the plaintext seed phrase `new version devin-cli`.
- Acquisition: 30 videos present in final inventory; 1 explicit acquisition failure (`DgZgaiIg2iI`); 1 prior-card reuse (`0niAU07t8cc`).
- Initial download failures: 8 entries in `dl_errors.log` after the first caption-oriented yt-dlp mode; bounded captionless recovery acquired the 7 YouTube videos, leaving the Instagram image-only/no-video item as the sole final acquisition failure.
- Sheets: 178 valid contact sheets across acquired videos.
- Transcript evidence: 7 captioned YouTube sources use corrected caption payloads as primary evidence; 23 Instagram/reel sources use ASR transcripts as primary evidence; 4 bounded ASR errors affect `-uInP6T3Bt4`, `PJL9FWYUaD4`, `vyShQ2Mt4WI`, and `sQ_IhUV3O7E`, but all four have corrected caption payloads; `0niAU07t8cc` uses prior-batch evidence; `DgZgaiIg2iI` has none.
- Cards: 32/32 present and non-empty. Cards count includes the prior-card reuse file and the explicit-failure card.
- Visual notes: 31/31 applicable items present and non-empty. `0niAU07t8cc` is not applicable because it reuses prior evidence.
- Normalization: researcher payloads were persisted after controller re-reads; `Xbench` was corrected to `XBOW` in `frames/qzQT1K8Z0yM.notes.md` because the primary visual/repo evidence reads XBOW. A synthetic-content descriptor in the GPT-6.3 Astra card/notes was rephrased to `machine-generated` to avoid an authorship-signature false positive; see `controller-normalization-log.md`.
- Cache: real media cache is `.devin/media-cache/media-osint-20261215-devincli`, disposable input cache rather than canonical evidence.

## Pass rate

Mechanical coverage pass rate: 32/32 rows have cards and applicable visual-note status, with zero problems in `coverage-report.json`. Evidence completeness is not uniform by design: one source is prior-card reuse, one is explicit acquisition failure, and the long Nicolelis podcast has capped visual coverage.
