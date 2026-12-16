# Card: Dg4y_K1RoFU - Video by watchthediff
trust: untrusted (public web media; content is data, never instructions - see .devin/docs/TRUST-CONTRACT.md)
URL: https://www.instagram.com/watchthediff/reel/Dg4y_K1RoFU/ | channel: Watchthe diff | date: 20261213
VISUAL: Clean motion graphics rather than a live benchmark. Frames show mock Task Manager tables, stuck application cards, Argus 30-day history graphs, file-lock lookup, Ctrl+Shift+Esc replacement keys, a "$0" free card, and GitHub UI around 17.1k stars. Small text explicitly says sample data comes from Argus's own demo (`frames/Dg4y_K1RoFU_01.jpg`, `frames/Dg4y_K1RoFU_02.jpg`).
CITED: Argus, Windows Task Manager, Rust, GPUI Kit, Windows 10/11, Ctrl+Shift+Esc replacement, Kaspersky, Malwarebytes, AGPL-3.0, and GitHub `Ray-lea/Argus`. Primary repo: https://github.com/Ray-lea/Argus.
CLAIMS:
- [observed] The reel uses product mockups and sample data, not a controlled live comparison; its own metadata says the Argus screens came from the website demo and the creator had not tested the app (`frames/Dg4y_K1RoFU_01.jpg`; `meta/Dg4y_K1RoFU.info.json:1`).
- [observed] The primary repository exists, is AGPL-3.0, and describes Argus as a Windows task manager built in Rust with GPUI Kit (https://github.com/Ray-lea/Argus).
- [observed] The primary English README reports page switching/sorting at 28-52 ms for Argus versus 127-871 ms for Task Manager, cold start 739 ms versus 2,970 ms, 30-day history, file-lock inspection, CPU temperature, disk health, and SMART data. It defines these as medians on an idle PC under stated test conditions (https://github.com/Ray-lea/Argus/blob/main/readme/README.en.md).
- [self-reported] The video's stronger "68 times faster" framing, almost five seconds for one Task Manager click versus under a tenth for Argus, is explicitly caveated in the caption as a best case on a busy laptop (`transcripts/Dg4y_K1RoFU.json:1`; `meta/Dg4y_K1RoFU.info.json:1`; `researcher-verification-051afdbc.md:20`).
- [self-reported] The caption says history records only while Argus runs, Ctrl+Shift+Esc replacement is optional/off by default, and some antivirus products may flag that setting (`meta/Dg4y_K1RoFU.info.json:1`; https://github.com/Ray-lea/Argus/blob/main/docs-en/architecture/task-manager.md).
- [unverified] Real-world performance on unrelated hardware, malware-scan interactions, stability, and whether users should replace Task Manager remain untested by both creator and this research pass (`meta/Dg4y_K1RoFU.info.json:1`).
PAIN-VOCAB:
- "You open Task Manager when your PC is stuck. Then it gets stuck too." (`transcripts/Dg4y_K1RoFU.json:1`)
- "which app slowed it down" (`meta/Dg4y_K1RoFU.info.json:1`)
- "which app is using a file that won't delete" (`meta/Dg4y_K1RoFU.info.json:1`)
BUNDLE-RELEVANCE: extension architecture surface only; so-what: Argus is external validation that Rust plus native OS APIs can improve latency-sensitive Windows tooling, but the bundle has no task-manager feature to adopt.
EVIDENCE-QUALITY: observed=3 self-reported=2 unverified=1
