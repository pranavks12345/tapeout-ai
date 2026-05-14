# Next prompt — after b9_followup_2_strict_timeout

Use this exact text as the next Claude CLI session's starting prompt.

---

b7_memory_abstraction_for_regs_b

IMPORTANT: Read first, in order:

- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/PROMPT_PATTERNS.md (pattern §4 — FEC fix)
- docs/CLAIM_BOUNDARY_STANDARD.md
- docs/PARALLEL_WORKFLOW.md
- docs/WORKTREE_PLAYBOOK.md
- .claude/skills/fec-soundness/SKILL.md
- docs/B9_FEC_SOUNDNESS_AUDIT.md (especially the standing B7 blocker)
- runs/b9_followup_2_strict_timeout/RESULTS.md (this task)
- runs/b9_followup_picorv32/RESULTS.md (flagged regs__B as a
  memory-abstraction blocker, not a budget bug)
- runs/b9_depth_budget_tuning/RESULTS.md (confirmed regs__B is NOT
  closed by depth tuning at any depth in the sweep)

Context:

`picorv32_regs__B` is a benign rename refactor (`regs[]` → `mem[]`) that
the FEC engine currently surfaces as `UNDETERMINED` across every BMC
depth and induction depth tested. The B9-followup-2 task confirmed the
engine honours the wall-clock budget strictly (verdict-stable UNDETERMINED
at 120 s wall clock); that closes the budget side. The verdict side is a
memory-abstraction problem: `equiv_induct` does not close the
`reg [31:0] regs [0:30]` array equality across two structurally identical
arrays whose only difference is a name.

This is the B7 task on the standing blocker list. It is INSIDE the FEC
blast radius. Open a dedicated worktree:

```bash
./scripts/bootstrap_worktree.sh fec/b7-memory-abstraction \
    ../rtl-autopilot-fec-current
```

Initialize the task skeleton in that worktree:

```bash
python scripts/create_task_skeleton.py b7_memory_abstraction_for_regs_b
```

Allowed files (write to
`runs/b7_memory_abstraction_for_regs_b/artifacts/allowed_files.txt`):

```
shared/formal_equivalence.py
tests/unit/test_formal_equivalence.py
runs/b7_memory_abstraction_for_regs_b/**
docs/B9_FEC_SOUNDNESS_AUDIT.md   (post-fix verification append only)
```

Forbidden files:

- every other file in the repo, especially `foundation/`, `agents/`,
  `kg/`, `cli.py`, `dashboard.py`, `orchestrator/`,
  `benchmarks/run_*.py`, and every `shared/` file other than
  `formal_equivalence.py`.

Baseline (must pass before edits):

```bash
python3 -m pytest tests/unit/test_formal_equivalence.py -q
python3 runs/b9_followup_2_strict_timeout/scripts/03_picorv32_regs_b.py
```

Investigation order:

1. **Reproduce.** Re-use the picorv32_regs__B harness from
   `runs/b9_followup_2_strict_timeout/scripts/03_picorv32_regs_b.py`
   but capture the Yosys log under
   `runs/b7_memory_abstraction_for_regs_b/logs/`. Read the log;
   identify the unproven `$equiv` cells.
2. **Diagnose without writing code.** Is the divergence at
   `equiv_struct` (structural mismatch on the memory cell after the
   rename)? Or does `equiv_simple` discharge per-cone, leaving
   `equiv_induct` to fail on the multi-port read? Or is it the
   `memory_collect`/`memory_share` pass interaction? Document each
   hypothesis with one Yosys-log line that supports or refutes it.
3. **Pick the minimal sound primitive.** Candidates:
   (a) `memory_share` pre-equiv on both sides;
   (b) `memory_dff` + `memory_collect`;
   (c) `equiv_make` with `-blacklist` of the memory cell + a side proof
       of memory-port equivalence.
   Each must preserve the B9 contract — bounded BMC alone is never
   `EQUIVALENT`. **Do NOT** add a path that promotes BMC to
   `EQUIVALENT`.

Required evals after the fix:

1. The new regression test FAILS BEFORE the fix and PASSES AFTER it.
   Add it to `tests/unit/test_formal_equivalence.py` under
   `TestB7MemoryAbstractionRegsB`.
2. `python3 -m pytest tests/unit/test_formal_equivalence.py -q` is green.
3. `picorv32_regs__B` now returns `EQUIVALENT` deterministically within
   `timeout_seconds`. JSON saved under
   `runs/b7_memory_abstraction_for_regs_b/results/`.
4. `false_equivalent_rate = 0.0` on the FSM mini cohort, the B3D cohort,
   AND the `picorv32_regs__C` mutation case (proving the fix is sound,
   not just permissive). Re-use the existing harnesses; do not invent
   new ones.
5. **Strict-budget contract preserved.** `picorv32_regs__B` wall-clock
   must remain ≤ `timeout_seconds + 5 s`. If the new abstraction is
   slower, the B9-followup-2 budget guard should still kick in
   correctly — surface UNDETERMINED, not EQUIVALENT.
6. **B9 contract preserved.** The new code path must not weaken the
   demote-bounded-BMC-to-UNDETERMINED rule. Restate the contract in
   the docstring of any new helper.

Required artifacts:

- `runs/b7_memory_abstraction_for_regs_b/RESULTS.md`  (with readiness
  verdict)
- `runs/b7_memory_abstraction_for_regs_b/results/results.json`  (eight
  metrics from `.claude/skills/eval-harness/SKILL.md`)
- `runs/b7_memory_abstraction_for_regs_b/artifacts/claim_boundaries.md`
- `runs/b7_memory_abstraction_for_regs_b/artifacts/allowed_files.txt`
- `runs/b7_memory_abstraction_for_regs_b/artifacts/changed_files.txt`
- `runs/b7_memory_abstraction_for_regs_b/prompts/next_prompt.md`

Self-check before declaring done:

```bash
python scripts/extract_changed_files.py --base main \
    --output runs/b7_memory_abstraction_for_regs_b/artifacts/changed_files.txt
python scripts/check_forbidden_files.py \
    --allowed runs/b7_memory_abstraction_for_regs_b/artifacts/allowed_files.txt \
    --changed runs/b7_memory_abstraction_for_regs_b/artifacts/changed_files.txt
# → must PASS
python scripts/validate_task_artifacts.py runs/b7_memory_abstraction_for_regs_b
# → must PASS
python scripts/package_task_artifacts.py runs/b7_memory_abstraction_for_regs_b
# → prints bundle path + SHA256
```

Hard constraints:

- One problem, one fix. The smallest possible diff to
  `shared/formal_equivalence.py`. No drive-by cleanup.
- **Bounded BMC success NEVER implies forever-equivalence** (B9
  contract, restated). The memory abstraction must not bias toward
  EQUIVALENT.
- **Strict wall-clock budget** (B9-followup-2 contract, restated). The
  miter cross-check must continue to share, not reset, the budget. If
  a third FEC flow is added under `method="auto"`, the same `remaining`
  computation must apply.
- Reproducibility: the rerun must produce verdict-stable `results.json`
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
