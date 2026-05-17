# PROMPT_PATTERNS.md — reusable prompt templates per task type

Every TapeOut task starts from a template here. Templates encode the
context files to read, the allowed/forbidden file scope, the baseline
commands, the required evals, the required artifacts, and the
claim-boundary requirements. They are how a brand-new Claude session
arrives ready to work in 30 seconds instead of 30 minutes.

Companion to [TASK_LIFECYCLE.md](TASK_LIFECYCLE.md) and
[CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md).

---

## How to use these templates

1. Find the closest pattern below.
2. Copy its block into your prompt.
3. Replace `<placeholders>` with the specifics of your task.
4. Append the **REALISM GATE block** (immediately below) verbatim for
   any task of kind `implementation`, `eval`, or `benchmark`. Tasks of
   kind `audit`, `docs`, or `planning` may skip the gate but must say so
   in the realism summary `notes`.
5. Include the **standard final-summary block** (at the end of this
   file) verbatim. Do not edit it; it is what makes the report
   comparable across tasks.

If no pattern fits, write a new pattern back into this file before
starting the task. The cost of one minute of template authoring saves
hours of audit time later.

---

## REALISM GATE — required block for implementation / eval / benchmark prompts

Every implementation, evaluation, or benchmark prompt **must** include
the following block verbatim (anchored in
[TEST_REALISM_STANDARD.md](TEST_REALISM_STANDARD.md)). It is what
prevents a future session from declaring readiness on toy / happy-path
evidence.

```
REALISM GATE — REQUIRED:

- Classify every test as exactly one of:
  toy_unit, synthetic, real_inspired, real_subset, real, negative,
  mutation, regression, artifact_inspection, reproducibility
  (definitions in docs/TEST_REALISM_STANDARD.md §2).
- Include at least one `real` or `real_subset` case unless real
  fixtures are genuinely impossible for this surface. If impossible,
  set `real_fixtures_impossible = true` in
  artifacts/test_realism_summary.json with an explicit reason, and
  downgrade the readiness claim accordingly.
- Include at least one `negative` case for behavior-changing systems
  (FEC / FV / sim / repair / optimization / synthesis / verification /
  physical / CLI / GHA / agent / healer).
- Include at least one `mutation` case for proof / FEC / FV / repair
  tasks. The mutation MUST change behavior (different output on at
  least one input) and the engine MUST NOT return EQUIVALENT.
- Inspect artifacts (logs, proofs, counterexamples, netlists, GDS,
  DRC / LVS reports, JSON metrics) — do not rely solely on exit codes.
- Run at least one reproducibility pass (two back-to-back runs, diff
  results.json modulo timestamps) for any task that claims readiness.
- Write artifacts/test_realism_summary.json and .md per
  docs/TEST_REALISM_SUMMARY_TEMPLATE.md.
- If the evidence is weak (no real/real_subset, no negative, no
  mutation on a surface that requires one), set
  product_ready_claimed = false AND state "not product-ready" in
  RESULTS.md. Silence is not allowed.
- Synthetic-only evidence cannot justify readiness. Synthetic
  dominance over real_or_real_subset on a product-ready claim trips
  the W1 warning.
- Compile-clean is not "works." Exit 0 from iverilog / verilator /
  yosys is necessary but never sufficient — pair it with FEC,
  simulation matching, or artifact inspection.

After finishing the task, run:
- python scripts/validate_test_realism.py runs/<task_name>
- python scripts/validate_task_artifacts.py runs/<task_name>   (PASS)

Both must agree before the task is "done."
```

This block is **not optional** for the patterns marked **(realism gate
required)** below — §2, §3, §4, §5, §6, §7, §8, §10, §12. The
audit-only (§1, §14), planning-only (§9, §11, §12-planning, §13, §15)
patterns may omit it but must produce a `test_realism_summary.json`
that sets `task_kind` accordingly and `realism_gate_passed = true` by
exemption.

---

## 1. Audit-only task

Use for: strategic audits, doc audits, code surveys, soundness audits
that diagnose without fixing.

```
<task_name>

IMPORTANT:
This is an audit. No source code may be modified.

Context files (read first):
- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/CLAIM_BOUNDARY_STANDARD.md
- <any audit-specific source docs>

Allowed files:
- runs/<task_name>/**
- docs/<AUDIT_DOC>.md  (new, optional)

Forbidden files:
- everything else (the entire source tree)

Baseline commands:
- git status --porcelain
- python scripts/create_task_skeleton.py <task_name>

Required evals:
- none (this is an audit; do not run new benchmarks)
- inspect runs/*/results/results.json for current values

Required artifacts:
- runs/<task_name>/RESULTS.md (with readiness verdict)
- runs/<task_name>/results/results.json (audit summary; no engine metrics)
- runs/<task_name>/artifacts/claim_boundaries.md
- runs/<task_name>/prompts/next_prompt.md
- runs/<task_name>/artifacts/changed_files.txt

Final zip requirement:
- python scripts/package_task_artifacts.py runs/<task_name>

Claim boundary requirements:
- Audit may not introduce any new public claim.
- All references to existing claims must cite the source results.json
  or doc path.
```

Example: `runs/strategy_full_repo_audit/`.

---

## 2. Implementation task *(realism gate required — append the block from above)*

Use for: a non-FEC code change with bounded blast radius.

```
<task_name>

Context files:
- CLAUDE.md
- docs/TESTING_RULES.md
- docs/TASK_LIFECYCLE.md
- docs/PROMPT_PATTERNS.md
- <module-specific docs>

Allowed files:
- <explicit list, narrow as possible>
- tests/unit/<file>.py  (for the regression test)
- tests/integration/<file>.py  (if integration coverage required)
- runs/<task_name>/**

Forbidden files:
- shared/formal_equivalence.py (unless task is an FEC fix; then see pattern §4)
- foundation/sv_converter.py / foundation/dialect_detector.py (unless task is SV; see §6)
- benchmarks/run_*.py harnesses (read-only)
- agents/**, orchestrator/**, kg/**, dashboard.py (deferred subsystems)
- cli.py, main.py (until CLI task; see §11)

Baseline commands:
- python3 -m pytest tests/unit -q
- <any task-relevant benchmark you intend to regress later>

Required evals:
- unit tests pass before and after
- integration tests pass before and after
- task-relevant benchmark runs to JSON

Required artifacts:
- runs/<task_name>/RESULTS.md
- runs/<task_name>/results/results.json
- runs/<task_name>/artifacts/claim_boundaries.md
- runs/<task_name>/artifacts/changed_files.txt
- runs/<task_name>/prompts/next_prompt.md

Final zip requirement:
- python scripts/validate_task_artifacts.py runs/<task_name>  → PASS
- python scripts/package_task_artifacts.py runs/<task_name>

Claim boundary requirements:
- "what works / what does not work / what is unknown" — three bullets each.
- Numbers cited only from runs/<task_name>/results/results.json.
```

---

## 3. Benchmark expansion task *(realism gate required — append the block from above)*

Use for: widening a cohort (e.g. B3D → B3E), adding fixtures, adding
mutations.

```
<task_name>

Context files:
- CLAUDE.md, docs/TESTING_RULES.md, docs/TASK_LIFECYCLE.md
- .claude/skills/eval-harness/SKILL.md
- prior cohort: runs/<prior_task>/results/results.json
- prior cohort: runs/<prior_task>/RESULTS.md

Allowed files:
- tests/fixtures/<cohort>/**
- tests/integration/test_<cohort>*.py
- runs/<task_name>/**

Forbidden files:
- shared/formal_equivalence.py
- foundation/sv_converter.py
- everything else

Baseline commands:
- python3 -m pytest tests/integration/test_<related> -q
- python3 runs/<prior_task>/scripts/*.py  (sanity baseline)

Required evals (all eight metrics):
- false_equivalent_rate
- false_not_equivalent_rate
- undetermined_rate
- cex_extraction_success_rate
- timeout_rate
- mean_runtime_s
- p95_runtime_s
- reproducibility (run the harness twice, byte-identical JSON modulo timestamps)

Required artifacts:
- runs/<task_name>/RESULTS.md
- runs/<task_name>/results/results.json (matching eval-harness JSON schema)
- runs/<task_name>/artifacts/claim_boundaries.md
- runs/<task_name>/artifacts/<cohort>_matrix.csv
- runs/<task_name>/artifacts/changed_files.txt
- runs/<task_name>/prompts/next_prompt.md

Final zip requirement: standard.

Claim boundary requirements:
- A floor is not a rate. State explicitly which one this cohort produces.
- Real / synthetic / negative cases must be labeled in the cohort matrix.
```

---

## 4. Soundness regression task (FEC fix) *(realism gate required — append the block from above; surface = "fec", proof_or_fec_surface = true)*

Use for: `/fec-fix`-style minimal fixes after a diagnosis. Strictly
serialized per [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md).

```
<task_name>

This task is INSIDE the FEC blast radius. See
.claude/skills/fec-soundness/SKILL.md.

Context files:
- CLAUDE.md, docs/TESTING_RULES.md, docs/TASK_LIFECYCLE.md
- docs/B9_FEC_SOUNDNESS_AUDIT.md (the standing B9 contract)
- the diagnosis doc: docs/B<N>_*.md
- the audit dir: runs/<audit_name>/

Allowed files:
- shared/formal_equivalence.py
- tests/unit/test_formal_equivalence.py
- runs/<task_name>/**
- docs/B<N>_*.md (post-fix verification append only)

Forbidden files:
- every other file in the repo, including foundation/, agents/, kg/, cli.py.

Baseline commands:
- python3 -m pytest tests/unit/test_formal_equivalence.py -q
- python3 runs/<audit_name>/scripts/01_reproduce_*.py

Required evals:
- the new regression test FAILS before the fix
- the new regression test PASSES after the fix
- the full unit suite passes
- false_equivalent_rate stays 0 on the FSM + picorv32 + B3D + B3E cohorts
- eight metrics from eval-harness skill where applicable

Required artifacts:
- runs/<task_name>/RESULTS.md
- runs/<task_name>/results/results.json
- runs/<task_name>/artifacts/claim_boundaries.md
- runs/<task_name>/artifacts/changed_files.txt (must be subset of allow-list)
- runs/<task_name>/prompts/next_prompt.md

Final zip requirement: standard + python scripts/check_forbidden_files.py
against an allow-list pinned to the two source files above.

Claim boundary requirements:
- Bounded BMC success NEVER implies forever-equivalence — restate the B9 contract.
- The fix is the smallest possible diff; no drive-by refactors.
```

---

## 5. BMC / proof tuning task

Use for: depth-budget tuning, induction-depth changes, primitive
selection. *Tune the contract, not benchmarks.*

```
<task_name>

This task touches FEC primitive policy. Read .claude/skills/fec-soundness/SKILL.md
and CLAUDE.md §4 hard rules first.

Context files: as in §4.

Allowed files: as in §4.

Required evals:
- baseline run on FSM + picorv32 + B3E with the OLD config
- run on FSM + picorv32 + B3E with the NEW config
- diff between the two results.json (per-case verdict diff included)
- false_equivalent_rate must remain 0 in both

Claim boundary requirements:
- Do not claim "X is faster" without the diff JSON.
- Do not weaken the B9 contract for runtime gains.
- If the tuning collapses any prior UNDETERMINED into EQUIVALENT, prove
  it: the new primitive must be unbounded (induction / tempinduct / full
  equiv_status). Bounded BMC → still UNDETERMINED.
```

---

## 6. SystemVerilog frontend task

Use for: extending sv2v support, adding a construct, fixing a frontend
miscompile. *Touches the FEC blast radius via `_preelaborate_sv`.*

```
<task_name>

Context files:
- docs/B3_SYSTEMVERILOG_AUDIT.md
- docs/SYSTEMVERILOG_SUPPORT.md
- foundation/sv_converter.py, foundation/dialect_detector.py
- runs/b3*/RESULTS.md (prior frontend audits)

Allowed files:
- foundation/sv_converter.py
- foundation/dialect_detector.py
- shared/formal_equivalence.py (only the `_preelaborate_sv` path, if needed)
- tests/unit/test_formal_equivalence.py (frontend tests)
- tests/integration/test_sv_*.py
- runs/<task_name>/**

Forbidden files:
- everything else.

Required evals:
- new construct: positive test (declares support)
- new construct: negative test (declares refusal mode)
- B3D + B3E benchmarks must pass unchanged
- false_equivalent_rate = 0 on the labeled benchmarks

Claim boundary requirements:
- Bounded support only. Update docs/SYSTEMVERILOG_SUPPORT.md.
- "supports a documented subset" is the only allowed framing.
```

---

## 7. B8 scaling task

Use for: scaling cohort to full-CPU designs (picorv32 / ibex full).

```
<task_name>

Read docs/EXECUTION_ROADMAP.md Phase 1 first.

Allowed files:
- tests/fixtures/<full_cpu>/**
- tests/integration/test_<full_cpu>*.py
- runs/<task_name>/**
- benchmarks/<new_runner>.py (new file only, no edits to existing harnesses)

Forbidden files:
- shared/formal_equivalence.py (this task scales the cohort, not the engine)

Required evals:
- run on full design, per-module verdicts
- module-selection failures classified (B6 known-gaps explicit)
- timeout-rate must be bounded by the configured wall-clock; runtime
  enforced strictly (T1 from the roadmap must be in place)

Claim boundary requirements:
- "Supports per-module verification within a full <X> design" — bounded.
- Do not claim "supports picorv32 end-to-end" — we verify changed modules,
  not whole designs.
```

---

## 8. Timeout enforcement task

Use for: strict wall-clock-budget enforcement in the FEC wrapper (T1).

```
<task_name>

This is an FEC fix scoped narrowly to the timeout wrapper. See pattern §4
for the blast radius.

Required evals:
- a case known to exceed budget: must surface UNDETERMINED with the
  budget in the reason field
- runtime stays within budget on the FSM + picorv32 + B3E cohorts
- false_equivalent_rate stays 0

Claim boundary requirements:
- "Strict wall-clock enforcement: any case exceeding `timeout_seconds`
  is surfaced as UNDETERMINED, never EQUIVALENT."
```

---

## 9. GitHub Action planning task

Use for: `/build-check-flow` and similar. Planning only — no
implementation.

```
<task_name>

Output: docs/<PLAN>.md + runs/<task_name>/** (no source edits).

Context files:
- .claude/skills/github-native-distribution/SKILL.md
- .claude/skills/formal-review/SKILL.md
- .claude/skills/eval-harness/SKILL.md
- docs/EXECUTION_ROADMAP.md (Phase 2)
- docs/PROMPT_PATTERNS.md (this doc)

Allowed files:
- docs/<PLAN>.md
- runs/<task_name>/**

Forbidden files:
- action.yml, .github/**, cli.py, main.py, tapeoutai/** (this is planning, not implementation)
- shared/formal_equivalence.py

Required evals: none (planning).

Required artifacts:
- runs/<task_name>/RESULTS.md (kind: "planning")
- runs/<task_name>/results/results.json (planning summary)
- runs/<task_name>/artifacts/claim_boundaries.md
- runs/<task_name>/prompts/next_prompt.md (the implementation prompt)

Claim boundary requirements:
- No launch-date promises.
- Every open question lives in an explicit "Open questions" section.
```

---

## 10. GitHub Action implementation task

Use for: the implementation slice after the plan in §9 is approved.

```
<task_name>

Allowed files:
- action.yml
- .github/workflows/**
- tapeoutai/** (new package, if chosen)
- runs/<task_name>/**

Forbidden files:
- shared/formal_equivalence.py (engine is frozen for this task)
- foundation/sv_converter.py
- agents/**, kg/**, orchestrator/**, dashboard.py

Required evals:
- fixture repo with three PRs (EQUIVALENT / NOT_EQUIVALENT / UNDETERMINED)
- byte-identical results.json between Action run and local CLI run

Claim boundary requirements:
- Frictionless-install north star from github-native-distribution skill.
- Trust boundary statement in the action README.
```

---

## 11. CLI planning task

Use for: shaping the `tapeoutai check` entrypoint. Planning-first.

```
<task_name>

Allowed files: docs/<CLI_PLAN>.md, runs/<task_name>/**

Forbidden files:
- cli.py (legacy; will be replaced — do not edit in this task)
- shared/formal_equivalence.py
- everything else.

Required artifacts: as in §9.
Claim boundary requirements:
- Same exit-code contract as the Action.
- No new options without a default.
```

---

## 12. AI repair-loop planning task

Use for: Phase 6 design work. Planning only.

```
<task_name>

Read docs/AGENT_REUSE_DECISION.md first.

Allowed files: docs/AI_REPAIR_PLAN.md, runs/<task_name>/**.
Forbidden files: everything else, especially agents/**, orchestrator/**.

Required evals: none (planning).

Claim boundary requirements:
- The repair loop's output is "verified-EQUIVALENT patch" only. No
  suggestion shipped without verification.
- Measured repair_success_rate is required before *implementing*.
```

---

## 13. KG / workflow-memory later task

Use for: Phase 8-ish work. Planning only; deferred per
docs/DEFERRED_WORK.md and docs/KG_RAG_REUSE_DECISION.md.

```
<task_name>

Read docs/KG_RAG_REUSE_DECISION.md first.

Allowed files: docs/WORKFLOW_MEMORY_PLAN.md, runs/<task_name>/**.
Forbidden files: every existing file under kg/ (no edits to legacy code).

Required evals: none (planning).

Claim boundary requirements:
- Workflow memory is a Phase 8 candidate, not a current product surface.
- Do not promise "learns from past PRs"; promise nothing past the plan.
```

---

## 14. Strategy audit task

Use for: founder-level strategy passes (e.g. `strategy_full_repo_audit`).

```
<task_name>

Context files: CLAUDE.md, docs/STARTUP_STRATEGY.md, docs/EXECUTION_ROADMAP.md,
docs/DEFERRED_WORK.md, all runs/*/RESULTS.md.

Allowed files: runs/<task_name>/**, new docs/ files (only when strictly required).
Forbidden files: every source path.

Required artifacts: as in §1, plus an artifact_inventory.csv if the audit
ranges over many components.

Claim boundary requirements:
- Strategy audits do not produce new metric values.
- All cited numbers must trace back to a checked-in results.json.
```

---

## 15. API / MCP expansion architecture task

Use for: future hosted / programmatic-access surfaces, *only* when the
user explicitly requests one. Defaults to deferred.

```
<task_name>

This task is normally OUT OF SCOPE (see docs/DEFERRED_WORK.md).
Proceed only on explicit user confirmation, and emit a plan, not an
implementation.

Allowed files: docs/<API_PLAN>.md, runs/<task_name>/**.
Forbidden files: every source path.

Required artifacts: as in §9.

Claim boundary requirements:
- API/MCP surfaces are not currently in scope. The plan must state
  what would have to change strategically before they earned their way in.
```

---

## Standard final-summary block (copy verbatim)

Every task ends with the same final summary so reports are
diff-comparable across runs.

```
At the end of the task, print:

1. Files changed (paths, one per line)
2. Commands run (copy-pasteable, in order)
3. Tests run (what passed / what failed)
4. Blockers (anything that stopped progress)
5. Bundle path (absolute path) + SHA256
6. Validation status (PASS / FAIL from validate_task_artifacts.py)
7. Readiness verdict (product-ready / not product-ready)
8. Exact next prompt (or a pointer to runs/<task>/prompts/next_prompt.md)
```

---

## See also

- [docs/TASK_LIFECYCLE.md](TASK_LIFECYCLE.md) — the lifecycle these
  templates feed.
- [docs/CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md) — the
  bar every claim in a `RESULTS.md` must clear.
- [docs/WORKTREE_PLAYBOOK.md](WORKTREE_PLAYBOOK.md) — how to combine
  patterns across parallel sessions.
- [docs/CLAUDE_WORKFLOW_AUTOMATION.md](CLAUDE_WORKFLOW_AUTOMATION.md) —
  the scripts each template references.
