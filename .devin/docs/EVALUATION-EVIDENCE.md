# Evaluation evidence policy

validated_by: tests/test_managed_reconcile.py, tests/validation/test_tool_categories.py, tests/test_sync_live.py, tests/test_install_ledger.py

Benchmark harnesses, scorecards, reports, benches, and evaluation fixtures under `.devin/evals` are development evidence. They are not distributed runtime resources.

`managed-reconcile.py` intentionally does not map `.devin/evals` into the live installation. Repository validation requires those artifacts because reproducibility is part of development evidence. Installed validation uses installed mode and validates the distributed registry structure without requiring repo-only evidence files.

Legacy live copies may exist because earlier synchronization was explicit and partial. They are inert historical mirror residue, not a distribution contract. Installed validation must ignore their contents even when present. `sync-live.py` rejects `.devin/evals` copies, and `install-ledger.py` treats legacy ledger records as inert residue rather than distribution drift. Do not treat their presence as proof that evals are distributed, and do not delete them silently; cleanup requires an explicit human decision.
