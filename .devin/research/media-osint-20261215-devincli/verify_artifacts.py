#!/usr/bin/env python3
"""Verify MACRO dossier artifacts for devin-cli-newversion-media-osint."""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path.cwd()
SLUG = "devin-cli-newversion-media-osint"
EXPECTED = "0e8cef083491ffe9d72e69cd675bcbc250e64d30d771ffaae8961fb259e2774c"
seed_path = ROOT / ".devin" / "specs" / f"{SLUG}-seed.txt"
dossier_path = ROOT / ".devin" / "specs" / f"{SLUG}-idea-dossier.md"
prompt_path = ROOT / ".devin" / "specs" / f"{SLUG}-compiled-prompt.md"
research = ROOT / ".devin" / "research" / "media-osint-20261215-devincli"

errors = []

def fail(msg):
    errors.append(msg)

def lf_bytes(path):
    return path.read_bytes().replace(b"\r\n", b"\n")

if not seed_path.is_file():
    fail("missing frozen seed")
else:
    digest = hashlib.sha256(lf_bytes(seed_path)).hexdigest()
    if digest != EXPECTED:
        fail(f"seed hash mismatch: {digest}")

for path in (dossier_path, prompt_path):
    if not path.is_file():
        fail(f"missing artifact: {path}")
    elif path.stat().st_size == 0:
        fail(f"empty artifact: {path}")

def frontmatter_hash(text, path):
    match = re.search(r"^original_prompt_sha256:\s*([0-9a-f]{64})\s*$", text, re.M)
    if not match:
        fail(f"missing original_prompt_sha256 frontmatter: {path}")
    elif match.group(1) != EXPECTED:
        fail(f"frontmatter hash mismatch in {path}: {match.group(1)}")

def status_value(text):
    match = re.search(r"^status:\s*([A-Z-]+)\s*$", text, re.M)
    return match.group(1) if match else None

if dossier_path.is_file():
    dossier = dossier_path.read_text(encoding="utf-8")
    frontmatter_hash(dossier, dossier_path)
    if status_value(dossier) not in {"DRAFT", "DRAFT-AUTO", "APPROVED"}:
        fail("dossier status missing or invalid")

if prompt_path.is_file() and seed_path.is_file():
    prompt = prompt_path.read_text(encoding="utf-8")
    frontmatter_hash(prompt, prompt_path)
    if status_value(prompt) not in {"DRAFT", "DRAFT-AUTO", "APPROVED"}:
        fail("compiled prompt status missing or invalid")
    block = re.search(
        r"## 1\. Prompt Original \(Preservado Intacto\).*?```text\n(.*?)\n```",
        prompt, re.S)
    if not block:
        fail("compiled prompt lacks frozen original text block")
    else:
        embedded = (block.group(1) + "\n").replace("\r\n", "\n")
        frozen = lf_bytes(seed_path).decode("utf-8")
        if embedded != frozen:
            fail("embedded original prompt differs from frozen seed")
        outside = prompt[:block.start(1)] + prompt[block.end(1):]
        leftovers = [
            m.group(0) for m in re.finditer(r"\bTBD\b|\bTODO\b|<[A-Z_]+>", outside)
        ]
        if leftovers:
            fail("unresolved placeholders outside frozen seed: " + ", ".join(leftovers[:8]))

if research.is_dir():
    cards = sorted((research / "cards").glob("*.md"))
    notes = sorted((research / "frames").glob("*.notes.md"))
    card_ids = {p.stem for p in cards if not p.name.startswith("_")}
    note_ids = {p.name[:-len(".notes.md")] for p in notes}
    source_map = research / "source_map.json"
    inventory = research / "inventory.json"
    if source_map.is_file():
        rows = json.loads(source_map.read_text(encoding="utf-8"))["rows"]
        required = {r["id"] for r in rows}
        missing_cards = sorted(required - card_ids)
        if missing_cards:
            fail("missing source cards: " + ",".join(missing_cards))
    else:
        fail("missing source_map.json")
    if inventory.is_file():
        rows = json.loads(inventory.read_text(encoding="utf-8"))["rows"]
        acquired = {r["id"] for r in rows if r.get("video_exists")}
        missing_notes = sorted(acquired - note_ids)
        if missing_notes:
            fail("missing visual notes: " + ",".join(missing_notes))
    else:
        fail("missing inventory.json")
    if not (research / "verify.md").is_file():
        fail("missing verify.md")
    if not (research / "bundle-implications.md").is_file():
        fail("missing bundle-implications.md")
else:
    fail("missing media research directory")

if errors:
    print(json.dumps({"ok": False, "errors": errors}, indent=2))
    sys.exit(1)
print(json.dumps({"ok": True, "seed_sha256": EXPECTED}, indent=2))
