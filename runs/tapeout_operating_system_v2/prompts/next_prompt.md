# Next prompt — T1 strict wall-clock budget enforcement

Copy the block below as the next Claude CLI session's starting prompt.
It uses the operating-system v2 lifecycle: skeleton → declare scope →
baseline → implement → tests → results → claim boundaries → validate
→ package.

---

b9_followup_2_strict_timeout

IMPORTANT: Read first, in order:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/PROMPT_PATTERNS.md (pattern §8 — Timeout enforcement task — and §4 — FEC fix)
- docs/CLAIM_BOUNDARY_STANDARD.md
- docs/PARALLEL_WORKFLOW.md
- docs/WORKTREE_PLAYBOOK.md
- .claude/skills/fec-soundness/SKILL.md
- docs/B9_FEC_SOUNDNESS_AUDIT.md
- runs/b9_followup_picorv32/RESULTS.md (if present — the prior B9 follow-up)
- runs/strategy_full_repo_audit/artifacts/roadmap_30_60_90.md (the T1 description)

This is an FEC-blast-radius task. Open a dedicated worktree:

```bash
./scripts/bootstrap_worktree.sh fec/b9-followup-2 ../rtl-autopilot-fec-current
```

Initialize the task skeleton in that worktree:

```bash
python scripts/create_task_skeleton.py b9_followup_2_strict_timeout
```

Allowed files (write these to runs/b9_followup_2_strict_timeout/artifacts/allowed_files.txt):

```
shared/formal_equivalence.py
tests/unit/test_formal_equivalence.py
runs/b9_followup_2_strict_timeout/**
docs/B9_FEC_SOUNDNESS_AUDIT.md   (post-fix verification append only)
```

Forbidden files (mention explicitly in RESULTS.md):

- every other file in the repo, especially foundation/, agents/, kg/,
  cli.py, dashboard.py, orchestrator/, benchmarks/run_*.py.

Baseline (must pass before edits):

```bash
python3 -m pytest tests/unit/test_formal_equivalence.py -q
python3 runs/b9_followup_picorv32/scripts/01_reproduce_*.py   # if present
```

Required evals after the fix:

1. The new regression test fails BEFORE the fix and passes AFTER.
2. `python3 -m pytest tests/unit/test_formal_equivalence.py -q` is green.
3. The FSM + picorv32 + B3D + B3E cohorts are rerun and
   `false_equivalent_rate = 0.0` on each. JSON saved under
   `runs/b9_followup_2_strict_timeout/results/`.
4. The picorv32 regs__B case (which today runs 370–430 s against a
   120 s budget) now surfaces as `UNDETERMINED` with the budget in
   the reason field, within the configured `timeout_seconds`.

Required artifacts:

- runs/b9_followup_2_strict_timeout/RESULTS.md  (with readiness verdict)
- runs/b9_followup_2_strict_timeout/results/results.json  (with all
  eight metrics from .claude/skills/eval-harness/SKILL.md)
- runs/b9_followup_2_strict_timeout/artifacts/claim_boundaries.md
- runs/b9_followup_2_strict_timeout/artifacts/allowed_files.txt
- runs/b9_followup_2_strict_timeout/artifacts/changed_files.txt
- runs/b9_followup_2_strict_timeout/prompts/next_prompt.md

Self-check before declaring done:

```bash
python scripts/extract_changed_files.py --base main \
    --output runs/b9_followup_2_strict_timeout/artifacts/changed_files.txt
python scripts/check_forbidden_files.py \
    --allowed runs/b9_followup_2_strict_timeout/artifacts/allowed_files.txt \
    --changed runs/b9_followup_2_strict_timeout/artifacts/changed_files.txt
# → must PASS
python scripts/validate_task_artifacts.py runs/b9_followup_2_strict_timeout
# → must PASS
python scripts/package_task_artifacts.py runs/b9_followup_2_strict_timeout
# → prints bundle path + SHA256
```

Hard constraints:

- One bug, one fix. The smallest possible diff to
  shared/formal_equivalence.py. No drive-by cleanup.
- Bounded BMC success NEVER implies forever-equivalence (B9 contract,
  restated). The strict-timeout fix must not bias toward EQUIVALENT.
- A case that exceeds the wall-clock budget surfaces as UNDETERMINED
  with the budget value in the reason. Never EQUIVALENT, never silent.
- Reproducibility: the rerun must produce byte-identical results.json
  modulo timestamps.

Final summary (standard eight items, copy verbatim from
docs/PROMPT_PATTERNS.md):

1. Files changed (paths, one per line)
2. Commands run
3. Tests run (passed / failed)
4. Blockers
5. Bundle path + SHA256
6. Validation status (PASS / FAIL)
7. Readiness verdict
8. Exact next prompt (or pointer to prompts/next_prompt.md)

This is a soundness-critical task. Default verdict is **not
product-ready** unless every TESTING_RULES.md §2 box is independently
satisfied.
