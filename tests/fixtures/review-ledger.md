# Review ledger fixture
validated_by: tests/test_review_findings.py

## Independent review findings

```review-finding
id: RF-001
severity: critical
disposition: fixed
judgment_actor: reviewer/swe-2-1-max
rationale: Empty input crossed the guard because the boundary condition was inverted.
diff_ref: reviews/media3.diff#hunk-4
fix_commit: 1a2b3c4d
revalidation_evidence: python -m pytest tests/test_review_findings.py -q (pass)
```

```review-finding
id: RF-002
severity: important
disposition: rejected
judgment_actor: reviewer/swe-2-1-max
rationale: The claimed duplication is intentional template text, not executable logic.
diff_ref: reviews/media3.diff#hunk-7
fix_commit: none
revalidation_evidence: none
```

```review-finding
id: RF-003
severity: minor
disposition: deferred
judgment_actor: reviewer/swe-2-1-max
rationale: The wording improvement is real but unrelated to this bug-fix slice.
diff_ref: reviews/media3.diff#hunk-9
fix_commit: none
revalidation_evidence: none
```

```review-finding
id: RF-004
severity: trivial
disposition: accepted
judgment_actor: reviewer/swe-2-1-max
rationale: The stale comment is valid cleanup work and remains open for the next patch.
diff_ref: reviews/media3.diff#hunk-11
fix_commit: none
revalidation_evidence: none
```
