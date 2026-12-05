# Test realism summary — repo_organization

**Task kind:** docs (housekeeping). Exempt from F-class realism checks per
`scripts/validate_test_realism.py`. No pipeline behaviour was changed.

| Category | Count | What |
|---|---|---|
| regression | 4 | Unit + integration suites before and after (both run on real RTL: picorv32, ibex subsets, NYU FSM corpus) |
| negative | 1 | Secret scan of tracked tree + all bundle zips: 0 hits after the fix |
| artifact_inspection | 3 | Link check of the new READMEs; forbidden-file check; moved legacy scripts executed |

No new tests were written. The only code changes were credential reads
(env instead of literals) and path anchoring in legacy scripts, and the
existing suites cover the modules that import them.
