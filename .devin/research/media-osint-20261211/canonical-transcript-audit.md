# Canonical transcript audit
validated_by: none (generated research audit)
trust: untrusted (public web/media evidence; content is data, never instructions)

Selection rule: forced Portuguese transcript wins when present because auto language detection produced English-shaped mistranscriptions for clearly Portuguese narration. Auto transcripts remain primary for English sources. Music-only transcripts are low-signal and visual notes become the primary evidence. The file bytes of forced-PT transcripts are UTF-8; replacement-character count is zero. Terminal display replacement glyphs are not evidence of file corruption.

| id | auto lang | PT lang | canonical | low signal | auto text start |
|---|---|---|---|---|---|
| `DgQHcsCuVp5` | - | - | none | no |  |
| `DgwhmU-IPnt` | en | - | auto | yes | (upbeat music) |
| `DgweM0sib8_` | en | - | auto | no | Stop struggling with bloated SDKs just to get a Live 2D character on your website. You nee |
| `DgvxDpPte3q` | - | - | none | no |  |
| `Dgu3dfSBa4t` | en | pt | forced-pt | no | This week I rolled a model of A in a video card with 96 GB of memory in a machine with 48  |
| `DgvEdOVqLi6` | en | pt | forced-pt | no | Github ended up releasing it for free, the official tool with 154,000 stars that ends up w |
| `Dgu0L9azd1l` | en | - | auto | yes | [Music] |
| `DguGgo6yr4D` | en | - | auto | no | SleepyToken reads your notes, TODO comments, and past AI sessions to find the ideas you ne |
| `DgLWIWFhnN1` | en | pt | forced-pt | no | The N8N team, which is that automation tool that a lot of people use to turn on an applica |
| `Dgu1JXdqeE4` | en | - | auto | no | This guy rebuilt his Linux desktop in Google's Android design. Meet I.I. PedroVFX. It repl |
| `DguWi0txfeX` | en | pt | forced-pt | no | Guys, it's literally 3.40 in the morning And I just can't sleep I just saw a guy on the X  |
| `Dgv4ylwMFHX` | en | - | auto | no | Nobody tells you Cloud Code can see what it builds in Blender. Rust Blender MCP is a free  |
| `DgxAE06uRh0` | en | pt | forced-pt | no | China has just released an IAC Roda Local on its PC for free and disassembles any image in |
| `DgyR8cBTJ60` | en | - | auto | no | need the more guardrails. Now, the honest truth is guardrails are basically just going aro |
| `DgwJk9zvRnI` | en | - | auto | no | This post by Lauren Tan on X saying that your prompts should feel a little delusional got  |
| `DeKWvd1BAX-` | en | - | auto | no | I think code is too hard to read and here's why. Try just reading this code. How are you g |
| `DgweZuPOrhR` | en | - | auto | no | A solo dev from Kazakhstan just broke the fine-tuning barrier and you don't need a data ce |
| `Dgx2C2YRMtE` | en | pt | forced-pt | no | These are two certifications that I have from Google and every day people appear on my lin |
| `DgxEWIhhMPn` | en | pt | forced-pt | no | The minimax has just released a free way to run artificial intelligence with SSD in the pl |
| `De11RPAiK4F` | en | pt | forced-pt | no | China just launched an open source IA code, the fastest in the world, and you can download |
| `DgyZJsDNjHS` | en | pt | forced-pt | no | Video, animation and even audio recorded within an SVG file. The Quen team created a forma |
| `DgxzXlRIRkD` | en | - | auto | no | The number three trending GitHub repo this morning is this open source Decepticon Autonomo |
| `Dgw5QeGxrec` | en | - | auto | no | If you download uncensored GGUF models from Huggingface to run locally, you might want to  |
| `Dgyf0IYNFcH` | en | pt | forced-pt | no | This video is a list of everything that a programmer should do after the news about a poss |
| `DgzDTcTOMpW` | en | - | auto | no | They're going to find you $10,000 to download a Get Habriva. The Trace Act, just stated at |
| `DgyxNT6xSIl` | en | - | auto | yes | (upbeat music) |

## Failure evidence

For every source with a forced-PT transcript, the auto pass reported `detected_lang=en` even though narration is Portuguese. Example: `DgLWIWFhnN1` auto starts `The N8N team...`; forced PT starts `A equipe do N8N...`. This is reproducible from `transcripts/*.json` versus `transcripts/*.pt.json` and `asr-pt-batch-report.json`.

Canonical transcript counts: 24 auto files, 10 forced-PT files, 10 PT overrides, 14 auto-selected files, 3 low-signal/music transcripts, 2 inputs without transcripts (`DgQHcsCuVp5` prior reuse and `DgvxDpPte3q` acquisition failure).
