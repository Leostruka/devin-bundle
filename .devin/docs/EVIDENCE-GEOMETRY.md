# Evidence geometry
validated_by: none (prose-only)

## Purpose

Corrective loop C-08 deferred evidence geometry as research because the current memory system had no measured failure, while the 2026-12-11 media-OSINT batch showed how easily compressed claims lose reversible provenance. The immediate design input is `.devin/research/media-osint-20261211/bundle-implications.md` lines 44-50 and its recommendation at line 91.

The design goal is narrow: every compressed claim in bundle memory or research artifacts must carry enough geometry for an agent to expand it back to source evidence without guessing. OpenViking and similar external systems are inspiration only. This note does not adopt `viking://`, a database, a retrieval service, a license posture, or any external code.

## Minimal model

Use a claim envelope with pointers. The YAML shape below is documentation notation, not schema code.

```yaml
claim_id: stable-local-slug
statement: one falsifiable sentence
status: supported
captured_commit: full-git-commit-hash
pointers:
  - type: file_line
    path: repository/relative/path.md
    lines: [start, end]
    supports: exact proposition this pointer establishes
```

### Required claim fields

- `claim_id`: stable slug within the containing artifact. Do not reuse it after the statement changes meaning.
- `statement`: one falsifiable sentence. Split compound claims.
- `status`: one of `supported`, `hypothesis`, `contradicted`, or `rejected`.
- `captured_commit`: full repository commit hash for the evidence snapshot. Use `external` only when no repository evidence is involved.
- `pointers`: non-empty list. At least one pointer must be primary evidence, not another synthesis, unless the claim is about that synthesis.

### Required pointer fields

- `type`: one of `file_line`, `transcript_span`, `contact_sheet_cell`, `command_output`, `validation_artifact`, or `commit`.
- `supports`: the exact proposition established by this pointer. Do not overclaim beyond the evidence.
- Artifact location: non-`commit` pointers use exactly one of `path` or `uri`. `path` is a repository-relative POSIX path. `uri` is a stable locator for non-distributed artifacts, prefixed with `local-cache:`; such pointers must also set `cache_class: external-cache`.
- Type-specific locator fields:

| type | required locator | useful optional fields |
|---|---|---|
| `file_line` | `lines: [start, end]` | `quote`, `sha256` |
| `transcript_span` | `media_id`, `time_s: [start, end]` | `json_path`, `quote`, `source_media_uri` |
| `contact_sheet_cell` | `media_id`, `cell` with `row`, `col`, `grid_rows`, `grid_cols` | `sha256`, `captured_at` |
| `command_output` | `lines: [start, end]`, `command` | `exit_code`, `cwd`, `captured_at` |
| `validation_artifact` | `lines: [start, end]` or `test` nodeid | `command`, `result` |
| `commit` | `sha` | `paths`, `supports` detail |

### Optional pointer fields

- `quote`: short verbatim evidence. Keep it bounded; it is a rescue aid, not a replacement for the source.
- `captured_at`: ISO date or timestamp for volatile evidence.
- `sha256`: content hash for binaries, generated reports, or cache artifacts.
- `trust`: evidence posture such as `observed`, `externally-observed`, `self-reported`, `vendor-reported`, or `unverified`.
- `contradicts` and `supersedes`: claim or pointer identifiers when evidence conflicts or replaces older evidence.
- `regenerate`: bounded regeneration instructions for ephemeral artifacts.

Line anchors are capture-time coordinates. The commit hash makes them reversible; the quote or stable heading makes them repairable.

## Concrete examples from the 2026-12-11 media-OSINT batch

### Example 1: OpenViking remains inspiration only

```yaml
claim_id: openviking-inspiration-only
statement: "OpenViking's layered context model is design inspiration for reversible evidence pointers, not an adoption candidate."
status: supported
captured_commit: 1fc1e2ddb7640eaadb655ca373325aa03a8c520d
pointers:
  - type: transcript_span
    path: .devin/research/media-osint-20261211/transcripts/De11RPAiK4F.pt.json
    media_id: De11RPAiK4F
    time_s: [20.28, 35.60]
    supports: The source reel presents OpenViking as a memory and context database for agents.
  - type: contact_sheet_cell
    uri: local-cache:.devin/research/media-osint-20261211/frames/De11RPAiK4F_01.jpg
    cache_class: external-cache
    media_id: De11RPAiK4F
    cell:
      row: 2
      col: 4
      grid_rows: 5
      grid_cols: 4
    supports: The visible slide labels OpenViking as a context database for AI agents.
  - type: file_line
    path: .devin/research/media-osint-20261211/external-verification.md
    lines: [22, 22]
    supports: External verification confirms the architecture and AGPL-3.0 posture while leaving retrieval quality unevaluated.
  - type: validation_artifact
    path: .devin/research/media-osint-20261211/verify.md
    lines: [12, 12]
    supports: The verification matrix records project existence but no local install, benchmark, or privacy measurement.
```

### Example 2: Harness evidence remains architectural, not measured bypass proof

```yaml
claim_id: harness-rules-not-guardrail-prose
statement: "The harness reel supports hard executable gates over additional model-facing guardrail prose, but does not measure bypass rates."
status: supported
captured_commit: 1fc1e2ddb7640eaadb655ca373325aa03a8c520d
pointers:
  - type: transcript_span
    path: .devin/research/media-osint-20261211/transcripts/DgyR8cBTJ60.json
    media_id: DgyR8cBTJ60
    time_s: [46.48, 56.00]
    quote: "guardrails are basically just going around asking your AI to please not do that"
    supports: The creator explicitly frames guardrails as requests to the model.
  - type: file_line
    path: .devin/research/media-osint-20261211/cards/DgyR8cBTJ60.md
    lines: [6, 10]
    supports: The card classifies the harness-versus-guardrail distinction and hard-gate framing as observed evidence.
  - type: validation_artifact
    path: .devin/research/media-osint-20261211/verify.md
    lines: [32, 32]
    supports: The verification matrix accepts the architectural signal while recording that no bypass-rate or harness-design comparison exists.
```

### Example 3: ASR correction claims use command output plus durable validation

```yaml
claim_id: asr-correction-postfix-zero-contradictions
statement: "Post-fix ASR detection confirmed the 2026-12-11 correction labels with zero contradictions in that batch."
status: supported
captured_commit: 1fc1e2ddb7640eaadb655ca373325aa03a8c520d
pointers:
  - type: file_line
    path: .devin/research/media-osint-20261211/canonical-transcript-audit.md
    lines: [36, 40]
    supports: The audit establishes the pre-fix wrong-language failure evidence and canonical transcript counts.
  - type: command_output
    uri: local-cache:.devin/scratch/c13-compare.out
    cache_class: external-cache
    command: python .devin/scratch/c13-compare.py
    lines: [27, 28]
    supports: The comparison output reports agree 21, disagree 0, and an empty mismatch list.
  - type: validation_artifact
    path: .devin/research/media-osint-20261211/asr-detection-verification.md
    lines: [21, 28]
    supports: The durable validation summary records direct confirmations, zero contradictions, and zero missed wrong-language rows.
  - type: commit
    sha: 6ed567fcc3790458bc82e11aeea2f5a67c92e565
    supports: This is the ASR detection fix whose behavior the validation artifact measures.
```

## Migration scope

In scope:

- New memory notes, research syntheses, benchmark hypotheses, and validation summaries that make evidence-backed claims.
- High-value 2026-12-11 media-OSINT claims when those claims are cited or edited.
- Manual backfill of existing claims only when a claim is already being corrected, promoted, or used in a decision.

Out of scope for initial migration:

- No mass rewrite of historical memory notes or research artifacts.
- No automatic memory writes, hidden ingestion, or retroactive claim invention.
- No migration of raw transcripts, contact sheets, or binaries into git.
- No changes to existing memory retrieval behavior.

A claim without enough evidence should stay narrative, be marked `hypothesis`, or be removed. Migration must not manufacture precision that the source material does not have.

## Non-goals

- No schema implementation, resolver, indexer, database, or runtime hook in this design note.
- No OpenViking, vector database, knowledge graph, or external memory-service adoption.
- No requirement that every prose sentence carry a formal pointer. Apply the model to claims that guide decisions, validation, adoption, or memory retention.
- No binary media committed to the repository.
- No attempt to make volatile web evidence permanent beyond bounded quotes, hashes, capture metadata, and regeneration instructions.
- No benchmark, license, security, or performance adoption decision is implied by these examples.

## Failure modes

### Dangling evidence

Paths are renamed, reports are regenerated, scratch files are cleaned, and cache directories disappear. Mitigation: retain `captured_commit`, use content hashes where useful, keep a bounded quote, and mark non-distributed files with `cache_class: external-cache`. A missing cache artifact weakens availability; it does not falsify the claim by itself.

### Stale line anchors

Line numbers drift when files are edited. Mitigation: treat lines as valid at `captured_commit`, prefer stable headings or machine-generated row identifiers where available, and keep short quotes for repair. When updating a file, update only the claims being edited; do not churn unrelated anchors.

### Binary media outside git

Contact sheets and source videos are local cache artifacts, not durable repository content. The 2026-12-11 batch already depends on this split. Mitigation: record media ID, sheet filename, grid dimensions, cell coordinate, cache class, optional hash, and regeneration path. Never cite a cell without grid dimensions because the batch uses variable sheet layouts.

### Contradictory evidence

Transcripts, visual evidence, external documentation, and measurements can conflict. Mitigation: keep both pointers, mark the claim `contradicted` or split it into narrower claims, and prefer direct replication over narrative reconciliation. Do not delete the losing evidence silently; record `supersedes` when newer evidence resolves the conflict.

## Validation checklist

Before accepting a claim envelope:

1. Open every repository `path` at `captured_commit` or explain why current HEAD is intentionally used.
2. Check that line ranges contain the cited proposition.
3. Check transcript timestamps against the referenced media ID and canonical transcript choice.
4. Check contact-sheet row, column, and grid dimensions against the actual sheet when the cache exists.
5. Treat every `local-cache:` artifact as non-distributed and verify that it is explicitly marked `external-cache`.
6. Re-run or inspect the command output when the claim depends on measurements.
7. Confirm that validation artifacts support the strength of the claim, especially negative or zero-defect claims.
8. Preserve contradictions instead of compressing them away.
