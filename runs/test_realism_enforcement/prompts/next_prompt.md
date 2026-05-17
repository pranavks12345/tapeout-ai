# Next prompt — after test_realism_enforcement

Use this exact text as the next Claude CLI session's starting prompt.

---

backfill_realism_summaries_for_existing_runs

IMPORTANT:
- Read CLAUDE.md, docs/TESTING_RULES.md, docs/TASK_LIFECYCLE.md,
  docs/TEST_REALISM_STANDARD.md, docs/TEST_REALISM_SUMMARY_TEMPLATE.md,
  docs/PROMPT_PATTERNS.md.
- This is a workflow / audit task. Do NOT modify production code,
  agents, orchestrator, FEC engine, foundation, KG, CLI, dashboard,
  benchmarks, or any tests/ file.

Context files:
- runs/test_realism_enforcement/RESULTS.md
- runs/test_realism_enforcement/results/results.json
- runs/test_realism_enforcement/artifacts/claim_boundaries.md
- scripts/validate_test_realism.py
- scripts/validate_task_artifacts.py

Allowed files:
- runs/<existing_task>/artifacts/test_realism_summary.json   (each existing run we backfill)
- runs/<existing_task>/artifacts/test_realism_summary.md     (each existing run we backfill)
- runs/<existing_task>/RESULTS.md                            (ONLY to downgrade product-ready language when warranted)
- runs/backfill_realism_summaries_for_existing_runs/**
- docs/TEST_REALISM_STANDARD.md (append clarifications only if needed)

Forbidden files:
- everything else

Baseline commands:
- python3 scripts/create_task_skeleton.py backfill_realism_summaries_for_existing_runs
- python3 scripts/validate_test_realism.py runs/<existing_task>   (for each existing run, to gather the current W2 / F5 state)

REALISM GATE — REQUIRED:

- Classify every test in each existing run by reading its RESULTS.md
  test table and cross-referencing the tests file paths it cites.
- For each existing run:
  - if the run is a docs / audit / planning task, write the summary
    with task_kind = "audit" (or matching) and realism_gate_passed =
    true by exemption.
  - if the run claims product-ready in RESULTS.md and has no real /
    real_subset / mutation / negative coverage, the prompt MUST
    propose downgrading the RESULTS.md verdict to "not product-ready"
    rather than fabricating mutation counts. Surface the decision to
    the user before editing the existing RESULTS.md.
- Do NOT invent test counts. The summary must reflect what the run
  actually tested. When in doubt, undercount.
- Write artifacts/test_realism_summary.{json,md} for every targeted
  existing run.
- Run scripts/validate_test_realism.py on every targeted run.
- Run scripts/validate_task_artifacts.py runs/backfill_realism_summaries_for_existing_runs.

Required priority order for existing runs (highest-stakes first):
1. b9_followup_2_strict_timeout
2. s1_fec_gate_against_original
3. pipeline_contract_lock
4. b9_followup_picorv32
5. b3e_deeper_sv_benchmark / b3d_real_rtl_benchmark
6. b9_depth_budget_tuning
7. b9_fec_soundness_audit

If time-boxed, complete 1–3 minimally. Document the rest as deferred in
RESULTS.md.

Required artifacts:
- runs/backfill_realism_summaries_for_existing_runs/RESULTS.md (with product-readiness verdict)
- runs/backfill_realism_summaries_for_existing_runs/results/results.json
- runs/backfill_realism_summaries_for_existing_runs/artifacts/claim_boundaries.md
- runs/backfill_realism_summaries_for_existing_runs/artifacts/test_realism_summary.json
- runs/backfill_realism_summaries_for_existing_runs/artifacts/test_realism_summary.md
- runs/backfill_realism_summaries_for_existing_runs/artifacts/per_run_classifications.md   (one section per backfilled run)
- runs/backfill_realism_summaries_for_existing_runs/artifacts/changed_files.txt
- runs/backfill_realism_summaries_for_existing_runs/prompts/next_prompt.md
- python scripts/validate_test_realism.py runs/backfill_realism_summaries_for_existing_runs (PASS)
- python scripts/validate_task_artifacts.py runs/backfill_realism_summaries_for_existing_runs (PASS)
- python scripts/package_task_artifacts.py runs/backfill_realism_summaries_for_existing_runs

Final summary must answer:
1. files changed
2. commands run
3. tests run
4. blockers
5. exact next prompt
