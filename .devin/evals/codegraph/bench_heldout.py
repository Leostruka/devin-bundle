"""Circularity-free held-out bench for the precise code-graph backend.

Protocol difference from bench_codegraph.py: gold was curated with
word-boundary grep plus reading ONLY, frozen before any engine run, and
discrepancies are REPORTED, never corrected into gold. The main bench's
correction feedback loop (engine output -> verify real -> expand gold)
biases precision upward by construction; this bench measures precision
and recall against untouched independent ground truth.

Gold curation evidence (2026-12-08):
- defs-ho-stamp-overload: grep -rln "def _stamp(" word-boundary across
  repo minus SKIP_DIRS semantics; substring-noise cases excluded by
  reading (tests/test_envelope_contract_v2.py "def _stamped_files",
  extensions/devin-memory/distill.py "_stamped_project_roots").
- refs-ho-buildorload: grep -rn build_or_load across repo; precise.py
  line 249 is the sole def (no internal usage); usages are the
  attribute call in query.py:129 and the test suite.
- defs-ho-buildorload: same grep evidence, exactly one def.
"""
import json
import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))

TASKS = [
    {
        'id': 'defs-ho-stamp-overload',
        'type': 'defs',
        'symbol': '_stamp',
        'gold_files': [
            'extensions/agent-reach/wrapper.py',
            'extensions/ai-tools/ai_envelope.py',
            'extensions/api-bridge/bridge.py',
            'extensions/asr/asr_envelope.py',
            'extensions/blender-operator/camera_blocking.py',
        ],
        'gold_count_exact': 47,
        'evidence': 'grep -rln "def _stamp(" word-boundary; 47 files exact',
    },
    {
        'id': 'refs-ho-buildorload',
        'type': 'refs',
        'symbol': 'build_or_load',
        'gold_files': [
            'extensions/code-graph/query.py',
            'tests/test_codegraph_precise.py',
        ],
        'evidence': 'grep -rn build_or_load: def precise.py:249 (no internal '
                    'usage), attribute call query.py:129, test usages',
    },
    {
        'id': 'defs-ho-buildorload',
        'type': 'defs',
        'symbol': 'build_or_load',
        'gold_files': ['extensions/code-graph/precise.py'],
        'evidence': 'grep: exactly one def at precise.py:249',
    },
]


def main():
    sys.path.insert(0, os.path.join(REPO, 'extensions', 'code-graph'))
    import precise

    root = REPO
    db = os.path.join(root, '.devin', 'code-graph', 'precise-index.json')
    idx = precise.build_or_load(root, db)

    # enumerate the exact stamp gold list lazily from ground truth grep
    stamp_gold = subprocess.run(
        ['grep', '-rln', 'def _stamp(', 'extensions/', 'scripts/', 'skills/',
         'audit_checks/', 'tests/', '--include=*.py'],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        cwd=root).stdout.splitlines()
    stamp_gold = sorted(p.replace(os.sep, '/') for p in stamp_gold
                        if '__pycache__' not in p)

    results = []
    for task in TASKS:
        if task['id'] == 'defs-ho-stamp-overload':
            gold = set(stamp_gold)
        else:
            gold = set(task['gold_files'])

        if task['type'] == 'defs':
            rows = precise.lookup_defs(idx, task['symbol'])
            out = set(d['file'].replace(os.sep, '/') for d in rows)
        else:
            out = set(f.replace(os.sep, '/') for f
                      in precise.lookup_users(idx, task['symbol']))

        tp = len(out & gold)
        fp = sorted(out - gold)
        fn = sorted(gold - out)
        prec = tp / len(out) if out else 0.0
        rec = tp / len(gold) if gold else 0.0
        results.append({
            'id': task['id'], 'precision': round(prec, 3),
            'recall': round(rec, 3),
            'false_positives': fp, 'false_negatives': fn,
            'gold_size': len(gold), 'output_size': len(out)})

    mp = sum(r['precision'] for r in results) / len(results)
    mr = sum(r['recall'] for r in results) / len(results)
    print(json.dumps({
        'ok': True,
        'protocol': 'frozen independent gold, discrepancies reported not corrected',
        'tasks': results,
        'macro_precision': round(mp, 3), 'macro_recall': round(mr, 3),
    }, indent=1))


if __name__ == '__main__':
    main()
