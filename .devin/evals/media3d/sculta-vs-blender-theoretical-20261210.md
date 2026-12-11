# Sculta vs blender-operator theoretical benchmark

validated_by: tests/validation/test_media3d_sculta_probe.py

## Verdict

Sculta is a complement candidate for narrow agent-driven mechanical CAD and watertight polyhedral CSG work. It is not a substitute for `blender-operator`, because Blender remains the only measured local path for full scene construction, materials, sculpting, rigging, animation, camera work, photoreal or stylized rendering, and broad DCC interoperability.

No adoption, integration, replacement, or MCP registration is made by this benchmark. Human arbitration remains required.

## Evidence class and provenance

| Evidence | Status | Use in this benchmark |
|---|---|---|
| `.devin/evals/media3d/sculta-probe-20261209.json` | executed locally on 2026-12-09 | Feasibility facts: WASM CLI ran on Windows, bracket geometry was watertight, `--scene` controlled multi-part export. |
| `.devin/evals/media3d/sculta-local-supplement-20261210.json` | executed locally on 2026-12-10 | Repeated CLI timing, strict-eval output, lint output, spec size, and host Blender absence. |
| `extensions/blender-operator/wrapper.py`, `skills/operate-blender/SKILL.md`, `extensions/blender-operator/ROADMAP.md` | local primary code/docs | incumbent interface and capability inventory. |
| `extensions/mesh-utils/meshops.py`, `skills/mesh-utils/SKILL.md` | local primary code/docs | lightweight mesh inspection/conversion complement, not a modeling replacement. |
| `sculta-3d@0.4.6` npm package contents, including README, docs, `package.json`, grammar, and WASM artifact | vendor-primary package evidence | interface, license, package shape, and documented architecture. Benchmark tables inside those docs are vendor-reported, not independently reproduced here. |
| Blender upstream/product claims inside Sculta docs | vendor-reported comparison data | used only as hypotheses, never as local measurements. |

## Host constraint

Blender executable absent on this host. Direct verification on 2026-12-10 found `shutil.which("blender") == None` and no `blender.exe` in the standard install globs used by `extensions/blender-operator/wrapper.py`.

This conflicts with `.devin/docs/3D-STACK-INSTALL.md`, which still describes Blender 5.2.1 as installed. Treat that document as stale for this host until refreshed. Because Blender is absent, this is a theoretical/documental technical benchmark plus a local Sculta supplement, not an executed Blender comparison.

## Side-by-side technical matrix

| Axis | blender-operator incumbent | Sculta 0.4.6 candidate | Benchmark reading |
|---|---|---|---|
| Semantic scope | Full Blender through persistent `bpy` execution: meshes, scenes, modifiers, geometry nodes, materials, cameras, lights, rigging, animation, sculpting, rendering, import/export. | Narrow pure-Rust polyhedral modeling kernel: primitives, CSG, bevel/shell/subsurf, loft/pipe/thread/text, feature queries, PNG/SVG previews, mesh/CAD exports. | Sculta covers only the mechanical solid-modeling subset. It is not a full DCC replacement. |
| Agent interface | Imperative Python sent to a persistent TCP JSONL exec server. Flexible but verbose and stateful. | Declarative `Sculta-Pipe`, CLI, stdio MCP with 4 tools, WASM library, transactional scene state. | Sculta is much more agent-shaped for narrow CAD tasks. Blender is more general but cognitively expensive. |
| Local spec/token surface | No compact canonical modeling language. The agent must know or construct `bpy` scripts. | Local `sculta spec` output measured at 1537 bytes and 12 lines. MCP docs claim fewer than 800 `o200k` tokens for 4 tool schemas. | Strong Sculta advantage for context economy in its narrow domain. |
| Correctness oracle | Wrapper reliably reports process/stdout/stderr/result JSON, but geometry validity depends on the script the agent writes. Blender can complete with broken or non-manifold topology unless explicit checks are added. | Strict mode enforces watertightness, zero non-manifold edges, finite vertices, and non-degenerate volume with automatic rollback. Local strict bracket output showed `WT=ok NM=0 B=0`. | Strong Sculta advantage for solid geometry correctness gates. |
| Transaction safety | Blender scene state persists; wrapper has process ownership and nonce controls, but no O(1) modeling transaction abstraction. | Copy-on-write snapshots, `checkpoint`, `rollback`, `undo`, `reset`, and automatic rollback on strict failure. | Sculta advantage for exploratory parametric modeling. |
| Visual output | Full Blender renderers, cameras, lights, materials, animation, compositing, playblast, and camera metadata. Existing camera-blocking pipeline emits MP4 plus camera/handoff metadata. | Zero-GPU studio PNG previews and dimensioned SVG blueprints. Useful for verification, not a replacement for Blender rendering. | Blender dominates visual quality, animation, and camera workflows. |
| Geometry formats | Broad Blender import/export ecosystem through `bpy`, including glTF/FBX and many DCC formats. | `.glb`, `.step`, `.3mf`, `.stl`, `.obj`, `.svg`, `.png`; `.blend` only through a local Blender bridge. | Sculta is strong for CAD/mesh exchange, but `.blend` still depends on Blender. |
| Local runtime footprint | Requires a separately installed Blender desktop/runtime. Sculta docs cite a 953MB stock Blender footprint, but that number is vendor-reported and not measured here. | npm package unpacked size measured previously at 1,586,416 bytes, zero dependencies, no install scripts. Tarball is 634,947 bytes. | Sculta is operationally tiny. Blender is heavyweight but already integrated when installed. |
| Measured local latency | Not executable on this host because Blender is absent. | 5-run medians: `--version` 53.2ms, `spec` 88.44ms, strict bracket eval 164.22ms, lint 157.11ms. Engine-reported strict eval sample was 67.62ms. These include Node/WASM subprocess overhead. | Sculta is fast locally, but there is no local Blender latency comparison. |
| Supply-chain maturity | Blender is an established upstream project. The wrapper is local bundle code with tests. | npm package 0.4.6 was two days old when first probed. It has zero dependencies and no lifecycle install scripts, but remains immature. | Blender has the maturity advantage; Sculta needs continued supply-chain scrutiny. |
| License boundary | Blender is GPL, but the bundle does not ship Blender and Blender output is documented in the local skill as user property. | Sculta is GPL-3.0-or-later. Vendoring, static incorporation, or derivative distribution needs explicit license review before any bundle integration. | Hard adoption blocker until the user arbitrates the license boundary. |
| Bundle integration | Already integrated through `operate-blender`, camera-blocking, tests, docs, and export surfaces. | Not adopted or integrated. Only scratch probe evidence exists. | Incumbent remains the only supported path. |

## Locally verified Sculta facts

| Fact | Evidence |
|---|---|
| `sculta 0.4.6` WASM CLI runs locally through Node v26.5.0. | `sculta-local-supplement-20261210.json`, 5/5 version probes rc=0. |
| Core spec is compact. | `spec` output measured 1537 bytes, 1537 chars, 12 lines. |
| Strict bracket evaluation succeeds. | 5/5 strict eval probes rc=0; sample output: `WT=ok NM=0 B=0`, genus 5, volume 21980.009. |
| Deterministic lint succeeds on the clean bracket. | 5/5 lint probes rc=0; sample `OK lint: 0 findings`. |
| Prior bracket GLB was watertight and contained the expected node. | `sculta-probe-20261209.json`. |
| Multi-part default exports only the last part; `--scene` exports all named parts. | `assembly-default` versus `assembly-scene` probes in `sculta-probe-20261209.json`. |
| The packaged WASM artifact is 1,303,392 bytes. | direct file measurement of `wasm/sculta.wasm` in the npm package. |

## Vendor-reported claims not accepted as local measurements

The upstream package reports large speed, memory, token, pass-rate, and IoU advantages over stock headless Blender 5.3, including millisecond-scale exports, lower completion tokens, higher Pass@3, and independent verifier tables. Those reports are technically detailed, but they remain vendor-reported for this benchmark because:

1. Blender is absent on this host, so no paired local Blender arm ran.
2. The reports were produced upstream on a different host and toolchain.
3. Some report tables are archived snapshots from older Sculta versions.
4. Local package evidence already found one footprint mismatch: README prose describes roughly 0.8 to 0.99MB WASM, while the packaged `sculta.wasm` artifact measures 1,303,392 bytes. This is still small, but it means vendor size prose cannot be repeated without qualification.

## Technical interpretation

### Where Sculta is genuinely strong

Sculta is designed around the exact pain points that make imperative `bpy` expensive for agents: verbose modal boilerplate, fragile integer topology indices, silent non-manifold geometry, and weak transactional recovery. The combination of semantic selectors, a compact grammar, strict manifold invariants, automatic rollback, deterministic lint, small textual observations, and fused eval/export/render calls is a real architectural advantage for narrow mechanical CAD tasks.

The local evidence supports the shape of that advantage: the spec really is compact, strict evaluation really returns actionable geometry invariants, lint really runs, and the WASM package really executes on Windows without Blender or a Rust toolchain.

### Where Sculta cannot replace Blender

The incumbent is not just a mesh boolean engine. `blender-operator` exposes full bpy access. That means scene hierarchy, cameras, lights, materials, UVs, sculpting, geometry nodes, rigging, animation, rendering, compositing, visual inspection, camera blocking, and broad interoperability. Sculta's zero-GPU preview is a verification aid, not a cinematographic renderer. Its `.blend` export path uses Blender rather than replacing it.

### Correct role if ever adopted

The only defensible future role is an optional complement in front of Blender for mechanical solid generation: Sculta creates or verifies watertight CAD-like solids, exports `.glb` or `.step`, and Blender/mesh-utils consume the result for scene assembly, visual rendering, retopo, or animation. Even that role requires explicit user arbitration because of GPL-3.0-or-later, package immaturity, and the missing paired Blender benchmark.

## Required evidence before any integration spike

1. User arbitration on GPL-3.0-or-later distribution and linking boundaries.
2. A user-approved gold corpus of mechanical modeling tasks, including exact dimensions, multi-part assemblies, negative mutant cases, and visual/geometry acceptance criteria.
3. A host or container with Blender installed so `blender-operator` can execute the same corpus.
4. Independent output verification with mesh-utils/trimesh-style checks: watertightness, non-manifold edges, bounding boxes, volumetric or surface error, export validity, and visual inspection where applicable.
5. Repeated interleaved latency and token-cost measurement, with process startup separated from engine time.
6. Supply-chain review of the pinned npm package and upstream repository activity before any dependency or MCP registration.

## Final classification

Benchmark status: executed as a theoretical/documental technical benchmark with a local Sculta supplement. Decision status: complement candidate, not a substitute, no adoption. Next decision owner: user.
