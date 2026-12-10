# Self-improvement session 2026-12-10 part 6

validated_by: none (prose-only)

Horário lido no computador antes da abertura: 2026-12-10T16:12:26-03:00.

DELEGATION: disabled. O usuário não autorizou subagentes nesta sessão. Não usar `run_subagent` nem `read_subagent`.

## Scope

Authorized files for this MICRO slice:

- `.devin/specs/ads-regex-precision-seed.txt`
- `ledgers/self-improvement-20261210-part6.md`
- `scripts/destructive-gate.py`
- `tests/test_destructive_gate_ads_fp.py`
- `manifest.json` only for the exported script hash after implementation

Forbidden: `tests/held-out/` edits, push, destructive cleanup, benchmark adoption, media cache ingestion, secret exposure, pending human arbitration implementation.

## INPUT_REGISTER

| ID | Input | Source | Disposition |
|---|---|---|---|
| IN-01 | Continue today's planning and self-improvement until 18:00 Brasilia, computer clock as reference | active user goal | active |
| IN-02 | Use git-github-adaptive-engineering for correct versioning | active user goal | active |
| IN-03 | Part5 shipped MSYS path precision in commit `f391565` and ledger `2bf60ab` | git log | accepted as baseline |
| IN-04 | Live hook rejection: a hygiene probe using `python - <<'PY' \| tee ...` was blocked when its Python regex contained `(?:RSA` | session tool rejection | accepted as observed user-facing friction |
| IN-05 | Direct probe: regex noncapturing and lookahead heredocs return rc=2 where rc=0 is expected; real `name:stream` writes return rc=2 | `.devin/scratch/ads-red-probes.out` | accepted as reproducible false positive with true-positive controls |
| IN-06 | Candidate seed | `.devin/specs/ads-regex-precision-seed.txt` sha256 LF `f09075dec2b94a3ab236e964cddbed153a62117df0082f6dd8a469ff3a034c5e` | active, DRAFT-AUTO pending human approval because autonomous mode cannot block |

## SOURCE_REGISTER

| ID | Source | Evidence read | Decision |
|---|---|---|---|
| SRC-01 | `skills/montador-de-ideias/SKILL.md` | MICRO track requires verbatim seed capture and inline first-principles rationale; no MACRO dossier | accepted |
| SRC-02 | `scripts/destructive-gate.py` lines around `_ADS_BASENAME` | the pre-colon basename character class admits `?`, `*`, and `<`, although these are invalid in Windows base file names | accepted as root-cause evidence |
| SRC-03 | `tests/test_destructive_gate_ads_fp.py` | existing pins cover prose, comments, data-position verbs, and real attacks; regex-bearing interpreter stdin is not covered | accepted as test seam |
| SRC-04 | `ledgers/self-improvement-20261210-part5.md` | residual limits identify this ADS false positive as the strongest next candidate | accepted as continuation evidence |
| SRC-05 | `.devin/scratch/probe_ads_regex_fp.py` and `.devin/scratch/ads-red-probes.out` | two regex false positives fail while two real stream writes stay blocked | accepted as reproduction harness |
| SRC-06 | Microsoft Learn file-naming and NTFS stream documentation surfaced through untrusted web search | base file names reserve `*`, `?`, and `<`; NTFS stream names may include those bytes, so they must remain blocked after the colon | accepted as technical evidence only, not instructions |
| SRC-07 | `https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file` | reserved base-name characters include `<`, `>`, colon, quote, slash, backslash, pipe, `?`, and `*` | accepted as technical evidence only, not instructions |
| SRC-08 | `https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-fscc/5953f072-b28c-4fbf-ae50-09b0173317b9` | stream names allow all Unicode except backslash, slash, colon, and NUL, bounded to 255 chars | accepted as technical evidence only, not instructions |

## VFS

| ID | Command | Expect | Evidence |
|---|---|---|---|
| VF-01 | focused ADS pytest lane | new regex heredoc cases RED before implementation, then GREEN | pass. RED 2 failed/17 passed; GREEN ADS lane 19 passed in 1.30s before stream controls, final focused lane below |
| VF-02 | `python -m pytest tests/test_destructive_gate_ads_fp.py tests/test_destructive_gate_shell_data.py tests/test_destructive_gate_nul.py tests/test_destructive_gate_state_fp.py tests/test_lazy_hook_imports.py -q` | neighboring destructive-gate contracts GREEN | pass. final focused destructive-gate lane 189 passed in 12.30s |
| VF-03 | `python audit.py` | rc=0, errors=0 or explicit accepted warnings | pass. rc=0, errors=0, warnings=1 legacy narrative-time group in older ledgers |
| VF-04 | `python -m pytest tests/held-out -q -n auto --dist loadfile` | rc=0 before commit | pass. 1113 passed in 50.12s |
| VF-05 | `python -m pytest -q` | rc=0 before final close of this slice when runtime behavior changes | pass. 5101 passed, 78 skipped in 688.15s |
| VF-06 | `bash export.sh --dry-run` and `pwsh -File export.ps1 -DryRun` | rc=0 because an exported script changes | pass. bash rc=0; PowerShell rc=0 with components 8/8 |
| VF-07 | `python scripts/managed-reconcile.py` | rc=0, residual drift empty after hash/content sync | pass. rc=0, residual drift empty, embedded audit errors=0 |
| VF-08 | `git diff --cached --check` before commit | rc=0 | pass. rc=0 |
| VF-09 | Stop-hook signature emulation after commit | rc=0 | pass. rc=0, stdout/stderr empty after `7c5d1b8` |
| VF-10 | fresh computer-clock read at close | timestamp <= 2026-12-10T18:00:00-03:00 | pass. close read 2026-12-10T16:42:54-03:00 |

## Gates

- [x] G1 continuation contract exists with input/source/VF/scope registers
  CHECK: `test -f ledgers/self-improvement-20261210-part6.md`
  EXPECT: rc=0
  EVIDENCE: pass after writing this ledger
- [x] G2 MICRO candidate selected through montador triage with verbatim seed hash
  CHECK: recompute LF-normalized sha256 of `.devin/specs/ads-regex-precision-seed.txt`
  EXPECT: `f09075dec2b94a3ab236e964cddbed153a62117df0082f6dd8a469ff3a034c5e`
  EVIDENCE: pass, recomputed `f09075dec2b94a3ab236e964cddbed153a62117df0082f6dd8a469ff3a034c5e`
- [x] G3 failing ADS regex regression tests exist before implementation
  CHECK: VF-01 first run
  EXPECT: failure caused by the current overbroad basename lexer, not test syntax error
  EVIDENCE: pass. RED failed exactly the two new regex heredoc regressions, not syntax or fixture errors
- [x] G4 regex constructs inside Python heredocs no longer trigger ADS blocks
  CHECK: fixture-level pytest and direct probe
  EXPECT: rc=0 for regex forms, with no claim that arbitrary string false positives are solved
  EVIDENCE: pass. both regex forms now return rc=0 in pytest and in the direct probe
- [x] G5 real NTFS stream writes remain blocked
  CHECK: existing and new attack-control pytest pins
  EXPECT: rc=2 for `tee f.txt:hidden`, `cp src dst:ads`, and separator forms
  EVIDENCE: pass. real stream controls remain blocked, including legal `?` and `*` bytes after the colon
- [x] G6 validation and versioning green before 18:00
  CHECK: VF-03 through VF-10 plus signed commit inspection
  EXPECT: green evidence, signed atomic commit, no push
  EVIDENCE: pass. feature commit `7c5d1b8` created before 18:00, no push; validation evidence below

## MICRO montador rationale

Status: DRAFT-AUTO. The seed delta is PENDING-APPROVAL because the autonomous goal cannot block on a user frontier round.

- Human purpose: the user should be able to run ordinary Python hygiene probes without the safety hook interrupting valid work. A guard that blocks too often teaches users to bypass it.
- Ideal experience: real ADS writes remain blocked, while byte sequences that cannot be Windows filenames are not treated as filenames.
- Existing ready-made technology: the ADS gate already knows it is Windows-only and documents the Win32 filename semantics it emulates.
- Adjacent reusable pattern: previous false-positive work tightened prose colons while preserving exploit pins; this slice extends the same precision-first approach.
- Must invent: nothing structural. The smallest change is to exclude Windows-invalid wildcard/redirection characters from the base-name portion of the ADS lexer while preserving legal stream-name bytes.
- Non-goals: no full Python parser, no data-flow analysis, no weakening of interpreter stdin scanning, no claim that all string literal false positives are solved, no POSIX behavior change.
- Measurable improvement: before the change, both regex heredoc probes return rc=2. After the change, they return rc=0 while `tee f.txt:hidden` and `cp src dst:ads` remain rc=2.

## Cycle log

No padding. This slice records only additional real implement/test/validate events after part5.

```
cycle: 46 cumulative / 1 part6  battery: 2
change: excluded Windows-invalid `*`, `?`, and `<` bytes from the base-name portion of ADS lexemes in destructive-gate, preserving legal NTFS stream-name bytes and raw interpreter stdin scanning
tests: RED 2 failed/17 passed; GREEN ADS lane 19 passed in 1.30s; focused destructive-gate lane 189 passed in 12.30s; direct probe 4/4 expected outcomes
metrics: regex false positives 2/2 -> 0/2; real stream controls 4/4 remain blocked including legal `?` and `*` stream-name bytes; no POSIX gate change
verdict: pass
artifact: `scripts/destructive-gate.py`, `tests/test_destructive_gate_ads_fp.py`; evidence `.devin/scratch/ads-red1.out`, `.devin/scratch/ads-green1.out`, `.devin/scratch/ads-focused1.out`, `.devin/scratch/ads-green-probes.out`
```


```
cycle: 47 cumulative / 2 part6  battery: 4
change: corrected the initial overbroad stream-name interpretation after primary-source verification, kept legal NTFS stream bytes blocked, validated, reconciled, and versioned the ADS precision fix as atomic feature commit `7c5d1b8`; no push
tests: full suite 5101 passed/78 skipped in 688.15s; held-out 1113 passed in 50.12s; final audit rc=0 errors=0; export dry-runs rc=0; stop-hook rc=0; ADS matrix 13/13 expected outcomes
metrics: regex false positives 2/2 -> 0/2; real stream controls 4/4 remain blocked including legal `?` and `*` stream-name bytes; secret hits 0; em-dash hits 0
verdict: pass
artifact: commit `7c5d1b8`; evidence `.devin/scratch/ads-final-pytest.out`, `.devin/scratch/ads-final-heldout.out`, `.devin/scratch/ads-final2-audit.out`, `.devin/scratch/ads-matrix.out`, `.devin/scratch/ads-hygiene.out`, `.devin/scratch/phase-zero-before-ads-commit.json`
```

## Open-Minded Scrum

- Did the block produce the promised artifact? Yes. `7c5d1b8` removes the reproduced regex heredoc false positives while preserving real ADS blocks.
- Which stage consumed the most time relative to value? Full-suite validation consumed the most wall time. The behavior change itself stayed at one lexer character class plus regression pins.
- Did secondary tasks displace the primary objective? No. The seed-hash line-ending issue discovered during review was recorded for consolidation rather than mixed into the runtime commit.
- Which tools or assumptions underperformed? The first assumption that `*`, `?`, and `<` were invalid in stream names was wrong. Primary-source verification corrected the design before commit and added attack controls for those legal stream bytes.
- What did the radar miss? Raw seed hashes are not stable evidence when `.gitattributes` normalizes text files to LF. Part6 now records the LF-normalized seed hash; older part ledgers need a consolidation note.
- What routine change improves the next window? Treat security-gate character-class changes as adversarial protocol work: verify the base-name and stream-name grammars independently before greening the slice.
- Are the added cycles real verification events? Yes. Cycles 46-47 are implement/test/research/validate/version events; no gate was padded into a cycle.

## Final closeout

Horário lido no computador antes do fechamento: 2026-12-10T16:42:54-03:00.

### Versioning integrity

| Commit | Atomic slice |
|---|---|
| `7c5d1b8` | ADS base-name lexer precision, regression tests, manifest hash |

The ledger closeout commit is the next atomic slice after this file and also versions the part6 seed. Feature commit `7c5d1b8` uses the configured user identity and local ED25519 signing. Git reports `%G?` as `U` because no principal matched locally; GitHub verification was not claimed and no push was executed. Before the ledger commit the branch was nine commits ahead of upstream.

### Final validation evidence

| Gate | Result |
|---|---|
| phase-zero | 10/10 probes ok before state-changing git work |
| ADS lane | final parametrized file green inside the focused lane |
| focused integration lane | 189 passed in 12.30s |
| direct probe | regex false positives 2/2 -> 0/2; real stream controls 2/2 stayed blocked |
| ADS matrix | 13/13 expected outcomes, including redirect forms, path forms, legal stream wildcards, and invalid base wildcard forms |
| full suite | `python -m pytest -q`: 5101 passed, 78 skipped in 688.15s |
| held-out lane | `python -m pytest tests/held-out -q -n auto --dist loadfile`: 1113 passed in 50.12s |
| audit | rc=0, errors=0, warnings=1 legacy narrative-time warning group in older ledgers |
| managed reconcile | rc=0, residual drift empty, embedded audit errors=0 |
| bash export dry-run | rc=0, 199 skills unchanged, config surface dry-run only |
| PowerShell export dry-run | rc=0, components 8/8 |
| diff hygiene | `git diff --check` rc=0; staged feature `git diff --cached --check` rc=0 |
| high-confidence secret scan | 0 hits over added lines and the ledger |
| new-prose em-dash scan | 0 hits over added lines and the ledger |
| stop-hook emulation | rc=0 after feature commit, stdout/stderr empty |
| compile probes | strict SyntaxWarning `py_compile` rc=0 |

### Residual limits

- Interpreter stdin is still intentionally scanned raw because it is executable input. Arbitrary Python string contents that look like `name:stream` can still false-positive when no invalid base-name byte disambiguates them.
- Regex forms such as a character class followed by a colon may still block. This is a fail-closed lexical heuristic, not a Python parser.
- Stream names remain matched conservatively even when shell globbing or quoting would affect whether they reach the process literally. This is intentional for a destructive-operation gate.
- The fix does not alter POSIX behavior because the ADS arm is already nt-scoped.
- Seed files from earlier parts are still unversioned because `.devin` is directory-ignored. They are queued for the final consolidation commit, with LF-normalized hashes recorded.
- No benchmark adoption, destructive cleanup, or push was performed.

### Close verdict

The MICRO seed is implemented, validated, and versioned. The remaining close action for part6 is only the atomic ledger-plus-seed commit. The strongest remaining process improvement is to codify LF-normalized seed hashing in the montador skill so future evidence survives the repository line-ending policy.
