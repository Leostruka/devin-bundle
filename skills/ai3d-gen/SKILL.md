---
name: ai3d-gen
description: Use when the user asks for generative 3D assets (text-to-3D, image-to-3D, mesh synthesis) via self-hosted open models. Routes to extensions/comfyui-operator/wrapper.py against a local ComfyUI server, with direct-model fallbacks (TRELLIS, TripoSG, InstantMesh, Hunyuan3D). All free/open weights, no paid SaaS.
preflight:
  runtime_deps:
    - local ComfyUI server (primary path)
    - ComfyUI-3D-Pack with NVIDIA GPU and CUDA toolkit (full 3D graph path)
    - Python model repositories (direct-model fallback)
  network: none
  scope_limits:
    - self-hosted open-weight generation only; hosted APIs require explicit user request
    - ComfyUI-3D-Pack fails on CPU-only machines; use direct-model fallback there
    - PERF-GS photo-to-splat path is Windows/macOS upstream, optional, and unmeasured locally
---

# AI 3D Generation (self-hosted)

Generate 3D assets locally via open-weight models. Two paths:

1. **ComfyUI-3D-Pack** (primary): visual workflow server.
   Wrapper: `extensions/comfyui-operator/wrapper.py` (stdlib HTTP, no deps).
2. **Direct model CLIs** (fallback / batch): run the model repos' own
   Python entrypoints, no ComfyUI needed.

Output of both paths: meshes (GLB/OBJ/PLY) that feed `operate-blender`
for cleanup, retopo, texturing, render, or `mesh-utils` for inspection.

## Prerequisites

- ComfyUI installed locally (user step): `git clone
  https://github.com/comfyanonymous/ComfyUI && pip install -r
  requirements.txt`, then `python main.py --port 8188`.
- `ComfyUI-3D-Pack` custom node pack for full 3D graph coverage:
  `git clone https://github.com/MrForExample/ComfyUI-3D-Pack
  ComfyUI/custom_nodes/ComfyUI-3D-Pack && pip install -r
  ComfyUI/custom_nodes/ComfyUI-3D-Pack/requirements.txt`
- **3D-Pack requires NVIDIA GPU + CUDA toolkit (nvcc).** It eagerly
  imports `nvdiffrast`, `spconv-cu126`, `nerfacc`, `slangtorch`; no CPU
  wheels exist. On CPU-only machines the whole pack fails import
  (ComfyUI core still runs). Use the direct-model fallback path there.
- GPU strongly recommended for generation speed regardless (models are
  diffusion transformers; CPU inference works but is very slow).

## Wrapper commands

```bash
python extensions/comfyui-operator/wrapper.py status          # health + VRAM
python extensions/comfyui-operator/wrapper.py submit wf.json  # queue job
python extensions/comfyui-operator/wrapper.py history <pid>   # poll status + outputs
python extensions/comfyui-operator/wrapper.py download <pid> --out dir/
python extensions/comfyui-operator/wrapper.py upload img.png  # input asset
```

`submit` requires **API-format JSON** (node-id -> {class_type, inputs}),
the shape produced by ComfyUI's "Save (API Format)". Build it
programmatically or export from the UI once.

`history` returns `files`: flattened output descriptors (filename,
subfolder, type) regardless of which node emitted them. `download`
fetches each via `/view`.

## Model choices (open weights, license-verified in research)

| Model | Input | Quality | License | Where |
|---|---|---|---|---|
| TRELLIS | text/img | high, GLB+texture | MIT | microsoft/TRELLIS |
| TripoSG | img | high mesh quality | MIT | VAST-AI/TripoSG |
| InstantMesh | img | fast | Apache-2.0 | TencentARC/InstantMesh |
| Hunyuan3D-2 | text/img | high + PBR | Tencent permissive | Tencent/Hunyuan3D-2 |
| Stable Fast 3D | img | fastest UV+mat | Stability Community | stabilityai/stable-fast-3d |

Prefer TRELLIS/TripoSG for permissive licensing; Hunyuan3D-2 when PBR
texture quality matters; Stable Fast 3D for speed.

**Machine-checkable preflight** - before any multi-GB weights download
or long generation run, write the preflight manifest and validate it:
`python extensions/media-tools/media_preflight.py preflight.json --json
--host-free-disk-gb <n> --host-vram-gb <n> --host-ram-gb <n>`. Verdict
block means do not start: insufficient disk (3x weights headroom),
resource shortfall, license/provenance gaps, or output overwrite risk.
The table above supplies the license fields; the run supplies the rest.

## Intake preflight (photo-sourced pipelines)

Before spending a reconstruction/splat run on user photos:

1. **Provenance**: source images should verify as real captures — run
   `extensions/image-forensics/verdict.py` per image when a camera
   reference exists; synthetic inputs break PRNU assumptions and usually
   produce bad splats.
2. **Photometric QC**: run `extensions/ppisp-prep/photo_qc.py` on the
   set; `correct`/`recapture` verdicts route through the PPISP
   correction pass or a re-shoot before generation. Evidence
   (synthetic held-out, 2026-11-25): PPISP correction is a reliable
   win only with strong per-frame appearance variation (+2.1dB mean
   over 4 seeds, all positive); at mild uniform drift the effect is a seed lottery
   around zero. Strong spread across frames (mixed devices, changing
   light) -> correct with confidence; small uniform spread -> consider
   training uncorrected and comparing.

## Photos -> Gaussian splat (PERF-GS backend, optional)

PERF-GS (EA SEED, `github.com/electronicarts/perf-gs`, v1.0.0 Nov 2026,
verified upstream in the ig8yt1 cycle) trains 3D Gaussian splats from a
photo folder: COLMAP camera reconstruction -> training -> `.ply` export.
Slang/Vulkan/D3D12, no CUDA or PyTorch dependency; NVIDIA and AMD.

Preflight disclosure (yt7 issue-05 standard; numbers are UPSTREAM-measured
on RTX 4090 over 9 Mip-NeRF-360 scenes, not ours):

| Item | Value |
|---|---|
| Ultrafast preset | 27.13 dB PSNR avg in 10.51s (RTX 4090) |
| Quality preset | 27.90 dB in 22.68s; Quality+ 28.227 dB held-out in ~2min |
| Headline exclusion | the "10 seconds" covers training only; COLMAP camera reconstruction is extra time |
| Platforms | Windows + macOS (macOS unbenchmarked); Linux absent upstream |
| Hardware floor | 6 GB VRAM notebook GPU runs standard mode in ~2min20s (upstream) |
| Dependencies | Python + the standalone app; free and open source |
| Verified on this machine | UNMEASURED - run one scene before trusting any number here |

Rules:

1. **Measure before repeating claims.** "Fastest open-source 3DGS trainer"
   is upstream's own assessment vs LiteGS/SAD-GS/FastGS. Do not repeat it
   without our own run (inference-optimisation standard).
2. **Opt-in install.** Never install implicitly. If the user wants
   photos-to-splat and PERF-GS is absent, state the exact step:
   `git clone https://github.com/electronicarts/perf-gs` and the repo's
   release/install notes; Windows was the tested platform upstream.
3. **Feed it QC'd photos.** The intake preflight above applies first:
   provenance check plus photometric QC before any reconstruction spend.
4. Output `.ply` splats are not meshes; for mesh pipelines convert or
   treat the splat as the deliverable itself.

## Recipes

**image -> textured GLB (ComfyUI path)**
1. `wrapper.py upload photo.png`
2. Build/submit a workflow JSON wiring `LoadImage` -> model node ->
   `SaveMesh`/`Preview3D` (node names per ComfyUI-3D-Pack version; query
   `GET /object_info` for exact class_type names on the live server).
3. `wrapper.py submit wf.json`, poll `history`, `download` outputs.
4. `python extensions/mesh-utils/meshops.py info out.glb` to verify.
5. Import into Blender via `operate-blender` for retopo/material work.

**text -> 3D without ComfyUI (direct)**
- Clone the model repo, `pip install -r requirements.txt`, run its
  inference script. E.g. TRELLIS example script produces GLB directly.
  Then `mesh-utils`/`operate-blender` downstream.

## Boundaries

- Never send user assets to hosted APIs (Meshy, Tripo cloud, etc.) unless
  explicitly asked. The point of this stack is self-hosted.
- ComfyUI not running -> wrapper exits 1 with a start hint. Don't spawn
  the server silently; tell the user.
- Check VRAM in `status` before queueing large models (>=8GB typical).

## Model notes

- ccore/Qwen3.5-4B-3D-Coder (ollama tag materion/qwen3.5-3d-coder:4b,
  ~4B params, ~2.7GB Q4_K_M) generates interactive three.js scenes
  in-browser from a prompt; a lightweight alternative to the ComfyUI
  pipeline for quick 3D prototypes.
