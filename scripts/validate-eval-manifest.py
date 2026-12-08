#!/usr/bin/env python3
"""validate-eval-manifest - reproducibility manifest validator (issue 02, R2+R7).

Model evaluation claims are only useful when reproducible (Heretic
Grimoire pattern, media-osint R2). This validator enforces the manifest
contract: checkpoint/dataset/evaluator hashes, seed, backend+version,
package versions, hardware + memory, context allocation, decoding
params with worst-case, raw output path, wall time, memory peak. R7
adds license provenance: license tag, commercial-use flag, weights
URL/hash, estimated memory.

Schema version 1. Exit 0 when valid, 2 when invalid or unreadable.
Envelope v2 with --json; errors/warnings listed in result.
Stdlib only, offline, read-only.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bundle_envelope import bind

_stamp, _dumps = bind("validate-eval-manifest")

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

# (section, field, kind) - kind: str/int/float/bool/sha256/dict/number
REQUIRED = [
    ("model", "name", "str"),
    ("model", "checkpoint_sha256", "sha256"),
    ("model", "base_model", "str"),
    ("model", "quantization", "str"),
    ("model", "license", "str"),
    ("model", "commercial_use_allowed", "bool"),
    ("model", "weights_url", "str"),
    ("model", "weights_sha256", "sha256"),
    ("backend", "name", "str"),
    ("backend", "version", "str"),
    ("packages", None, "dict"),
    ("hardware", "vram_gb", "number"),
    ("hardware", "ram_gb", "number"),
    ("hardware", "estimated_memory_gb", "number"),
    ("context", "num_ctx", "int"),
    ("decoding", "seed", "int"),
    ("decoding", "worst_case", "str"),
    ("dataset", "sha256", "sha256"),
    ("run", "raw_output_path", "str"),
    ("run", "evaluator_sha256", "sha256"),
    ("run", "wall_time_s", "number"),
    ("run", "memory_peak_gb", "number"),
]

# eval_type amendment (dogfood-driven): schema v1 assumed LLM-generation
# evals - decoding seed/worst-case and context allocation are generation
# concepts. Discriminative/encoder evals (deterministic forward pass) have
# neither; requiring them forced fabrication. Generative keeps full strictness.
GENERATIVE_ONLY = [
    ("context", "num_ctx", "int"),
    ("decoding", "seed", "int"),
    ("decoding", "worst_case", "str"),
]
REQUIRED_ALWAYS = [r for r in REQUIRED if r not in GENERATIVE_ONLY]

VALID_EVAL_TYPES = ("generative", "discriminative")

TOP_SECTIONS = sorted({s for s, _, _ in REQUIRED})


def _type_ok(value, kind):
    if kind == "str":
        return isinstance(value, str) and bool(value)
    if kind == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return (isinstance(value, (int, float))
                and not isinstance(value, bool))
    if kind == "bool":
        return isinstance(value, bool)
    if kind == "dict":
        return isinstance(value, dict) and bool(value)
    if kind == "sha256":
        return isinstance(value, str) and bool(SHA256_RE.match(value))
    return False


def validate(data):
    """Return (errors, warnings) for a parsed manifest dict."""
    errors = []
    warnings = []
    if not isinstance(data, dict):
        return ["manifest root must be a JSON object"], warnings
    eval_type = data.get("eval_type")
    if eval_type not in VALID_EVAL_TYPES:
        errors.append("eval_type missing or invalid (expected one of %s)"
                      % "/".join(VALID_EVAL_TYPES))
    generative = eval_type == "generative"
    required = list(REQUIRED_ALWAYS) + (list(GENERATIVE_ONLY)
                                        if generative else [])
    sections = sorted({s for s, _, _ in required})
    for section in sections:
        if not isinstance(data.get(section), dict):
            errors.append("missing or non-object section: " + section)
    for section, field, kind in required:
        sec = data.get(section)
        if not isinstance(sec, dict):
            continue  # section error already reported
        if field is None:
            if not _type_ok(sec, kind):
                errors.append("%s must be a non-empty %s" % (section, kind))
            continue
        if field not in sec:
            errors.append("missing required field: %s.%s" % (section, field))
            continue
        if not _type_ok(sec[field], kind):
            if (section, field) == ("run", "memory_peak_gb")                     and sec[field] is None:
                continue  # honest null handled below with warning
            errors.append("invalid type/format: %s.%s (expected %s)"
                          % (section, field, kind))
    # null memory_peak_gb is valid-with-warning: capture pipelines
    # degrade to null when memory is honestly unmeasurable (no psutil),
    # and fabrication is worse than an explicit hole. wall_time stays
    # strict - it is always measurable.
    run = data.get("run")
    if isinstance(run, dict) and "memory_peak_gb" in run             and run.get("memory_peak_gb") is None:
        warnings.append(
            "run.memory_peak_gb is null - memory honestly unmeasurable "
            "in this capture; acceptable but limits reproducibility")
    model = data.get("model")
    if isinstance(model, dict) and model.get("commercial_use_allowed") is False:
        warnings.append(
            "model.commercial_use_allowed is false - verify usage terms "
            "before redistribution or commercial deployment (R7)")
    if isinstance(model, dict):
        lic = str(model.get("license", "")).lower()
        if lic in ("", "unknown", "unlicensed", "proprietary-unknown"):
            warnings.append(
                "model.license unclear (%r) - record provenance before reuse"
                % lic)
    return errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="validate a model-eval reproducibility manifest")
    parser.add_argument("manifest", help="path to manifest JSON file")
    parser.add_argument("--json", action="store_true",
                        help="emit Envelope v2 JSON")
    args = parser.parse_args(argv)

    try:
        with open(args.manifest, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        errors = ["cannot read manifest: %s" % exc]
        data = None
    except ValueError as exc:
        errors = ["invalid JSON: %s" % exc]
        data = None

    warnings = []
    if data is not None:
        errors, warnings = validate(data)

    ok = not errors
    result = {"errors": errors, "warnings": warnings,
              "manifest": os.path.abspath(args.manifest)}
    if args.json:
        sys.stdout.write(_dumps({"ok": ok, "result": result}))
        sys.stdout.write("\n")
    else:
        if ok:
            sys.stdout.write("OK %s (%d warning%s)\n" % (
                args.manifest, len(warnings), "" if len(warnings) == 1 else "s"))
            for w in warnings:
                sys.stdout.write("  WARN %s\n" % w)
        else:
            sys.stdout.write("INVALID %s\n" % args.manifest)
            for e in errors:
                sys.stdout.write("  ERROR %s\n" % e)
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
