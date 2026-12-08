#!/usr/bin/env python3
"""media_preflight - heavy-media generation preflight contract (synthesis R7).

Fast preview before expensive generation is the verified media pattern
(Viggle/Meridian evidence, xDHD09fDUkQ): heavy generation without cheap
structural preview, license provenance, resource feasibility, and privacy
labeling burns hours and disk on wrong outputs. Breeze TTS showed the
license trap: code Apache-2.0 while weights are non-commercial.

Consumes a generation-request manifest (schema v1):

  schema_version  int, must be 1
  tool            non-empty string (renderer/generator name)
  output_path     non-empty string
  license         {weights_license, commercial_use_allowed bool}
  resources       {weights_size_gb, estimated_vram_gb, estimated_ram_gb,
                   estimated_render_min}
  privacy         {real_people_events bool, data_boundary string}
  preview         {cheap_preview_available bool}
  commercial_use  optional bool - declared intended use

Verdicts: pass / warn / block. Blocks: output path exists (overwrite
refusal per CLI contract c44), disk below 3x weights headroom (preflight
precedent), vram/ram shortfall, commercial use with non-commercial
weights, missing license provenance. Warnings: NC license without
commercial intent, real people/events (unverified visual assertion),
expensive render without cheap preview, missing render-time estimate.

Provenance rides in result.provenance: generated unseen content is an
unverified visual assertion until independently verified (media_verify).

Offline, deterministic, stdlib only. Host capacity comes from explicit
--host-* flags (agents measure once and pass values); absent flags mean
the resource checks are skipped loudly, never assumed sufficient.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from media_envelope import _stamp, _dumps  # noqa: E402

DISK_HEADROOM_FACTOR = 3.0
EXPENSIVE_WEIGHTS_GB = 5.0
EXPENSIVE_RENDER_MIN = 10.0


def _err(errors, field, msg):
    errors.append("%s: %s" % (field, msg))


def validate(manifest, host):
    blocks = []
    warnings = []

    if not isinstance(manifest, dict):
        return {"verdict": "block", "blocks": ["manifest not an object"],
                "warnings": []}
    if manifest.get("schema_version") != 1:
        _err(blocks, "schema_version", "must be 1")
    if not manifest.get("tool"):
        _err(blocks, "tool", "missing or empty")
    out_path = manifest.get("output_path")
    if not out_path:
        _err(blocks, "output_path", "missing or empty")
    elif Path(out_path).exists():
        _err(blocks, "output_path",
             "refuses overwrite: path already exists " + str(out_path))

    lic = manifest.get("license")
    if not isinstance(lic, dict):
        _err(blocks, "license",
             "missing license provenance - weights license required before generation")
    else:
        if not lic.get("weights_license"):
            _err(blocks, "license.weights_license", "missing or empty")
        if lic.get("commercial_use_allowed") is False:
            if manifest.get("commercial_use") is True:
                _err(blocks, "license",
                     "non-commercial weights with declared commercial use")
            else:
                warnings.append(
                    "license: weights are non-commercial - verify usage "
                    "terms even for non-commercial renders")
        elif lic.get("commercial_use_allowed") is not True:
            warnings.append(
                "license: commercial_use_allowed unset - provenance incomplete")

    res = manifest.get("resources")
    if not isinstance(res, dict):
        _err(blocks, "resources", "missing resources section")
        res = {}
    def num(field, value):
        """Coerce to float; malformed input is a validation error,
        never a crash (probe-found: traceback on garbage input)."""
        if value is None:
            return 0.0
        try:
            return float(value)
        except (TypeError, ValueError):
            _err(blocks, "resources." + field,
                 "invalid numeric value %r" % (value,))
            return 0.0

    weights_gb = num("weights_size_gb", res.get("weights_size_gb"))
    render_min = num("estimated_render_min", res.get("estimated_render_min"))
    if not render_min:
        warnings.append(
            "resources: estimated_render_min missing - cost transparency "
            "required for heavy generation")

    free_disk = host.get("free_disk_gb")
    if free_disk is not None and weights_gb:
        need = weights_gb * DISK_HEADROOM_FACTOR
        if float(free_disk) < need:
            _err(blocks, "resources.disk",
                 "weights %.1fGB need %.1fGB free (3x headroom), host has %.1fGB"
                 % (weights_gb, need, float(free_disk)))
    vram_need = num("estimated_vram_gb", res.get("estimated_vram_gb"))
    vram_have = host.get("vram_gb")
    if vram_have is not None and vram_need:
        if float(vram_have) < vram_need:
            _err(blocks, "resources.vram",
                 "estimated %.1fGB vram needed, host has %.1fGB"
                 % (vram_need, float(vram_have)))
    ram_need = num("estimated_ram_gb", res.get("estimated_ram_gb"))
    ram_have = host.get("ram_gb")
    if ram_have is not None and ram_need:
        if float(ram_have) < ram_need:
            _err(blocks, "resources.ram",
                 "estimated %.1fGB ram needed, host has %.1fGB"
                 % (ram_need, float(ram_have)))
    if free_disk is None or vram_have is None or ram_have is None:
        warnings.append(
            "host: some capacity values unmeasured - resource checks "
            "skipped for unmeasured axes, never assumed sufficient")

    priv = manifest.get("privacy")
    if not isinstance(priv, dict):
        warnings.append("privacy: section missing - data boundary undeclared")
        priv = {}
    if priv.get("real_people_events") is True:
        if not priv.get("data_boundary"):
            _err(blocks, "privacy.data_boundary",
                 "real people/events content requires an explicit data boundary label")
        warnings.append(
            "privacy: real people/events - generated content is an "
            "unverified visual assertion; do not present as evidence")
    if not priv.get("data_boundary"):
        warnings.append("privacy: data_boundary label missing")

    preview = manifest.get("preview")
    cheap = isinstance(preview, dict) and preview.get("cheap_preview_available")
    expensive = (weights_gb >= EXPENSIVE_WEIGHTS_GB
                 or render_min >= EXPENSIVE_RENDER_MIN)
    if expensive and not cheap:
        warnings.append(
            "preview: expensive render without cheap structural preview - "
            "Meridian pattern says preview first or expect wasted renders")

    verdict = "block" if blocks else ("warn" if warnings else "pass")
    return {
        "verdict": verdict,
        "blocks": blocks,
        "warnings": warnings,
        "provenance": {
            "content_verification": "unverified-visual-assertion",
            "verification_path": "extensions/media-tools/media_verify.py",
            "license_recorded": bool(isinstance(lic, dict)
                                     and lic.get("weights_license")),
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="heavy-media generation preflight contract validator")
    parser.add_argument("manifest", help="preflight manifest JSON path")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--host-free-disk-gb", type=float, default=None)
    parser.add_argument("--host-vram-gb", type=float, default=None)
    parser.add_argument("--host-ram-gb", type=float, default=None)
    args = parser.parse_args(argv)

    try:
        with open(args.manifest, encoding="utf-8") as fh:
            manifest = json.load(fh)
    except OSError as exc:
        print(_dumps({"ok": False, "error": "manifest_unreadable:%s" % exc}))
        return 2
    except ValueError as exc:
        print(_dumps({"ok": False, "error": "manifest_invalid_json:%s" % exc}))
        return 2

    host = {"free_disk_gb": args.host_free_disk_gb,
            "vram_gb": args.host_vram_gb,
            "ram_gb": args.host_ram_gb}
    result = validate(manifest, host)
    payload = {"ok": result["verdict"] != "block", "result": result}
    if args.json:
        print(_dumps(payload, indent=1))
    else:
        print(_dumps(payload))
    # contract v2: ok:false never exits 0
    return 0 if result["verdict"] != "block" else 1


if __name__ == "__main__":
    sys.exit(main())
