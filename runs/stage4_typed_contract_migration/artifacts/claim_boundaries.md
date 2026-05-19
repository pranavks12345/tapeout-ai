# Claim boundaries — stage4_typed_contract_migration

Anchored in docs/CLAIM_BOUNDARY_STANDARD.md and docs/TESTING_RULES.md.

## What this task *claims*

- `Stage4Result.stage_result: Optional[StageResult]` exists, defaults
  to `None`, and is populated by `Stage4Orchestrator.run()` on every
  invocation (success, partial, Docker-init early return).
- `Stage4Result.drc_verified_by_magic: bool` and
  `Stage4Result.lvs_verified_by_netgen: bool` are additive provenance
  flags that record whether Magic DRC / netgen LVS actually ran
  (verified) versus were inferred from OpenROAD's built-in checks
  with Magic / netgen skipped (the macOS shortcut path).
- Stage 4's typed status follows sound-by-construction rules:
    - synthesis_passed=False           → ERROR.
    - OpenROAD client init failed      → ERROR.
    - Stage 4 exception captured       → ERROR.
    - routing_passed=False             → FAIL + COUNTEREXAMPLE.
    - Magic DRC ran AND drc_clean=False → FAIL + COUNTEREXAMPLE.
    - netgen LVS ran AND lvs_match=False → FAIL + COUNTEREXAMPLE.
    - All clean BUT drc/lvs_verified=False → UNDETERMINED (regression).
    - All clean AND verified by sign-off → PASS + Verdict.UNDETERMINED.
    - WNS < -0.5 with routing closed   → FAIL.
    - WNS ∈ [-0.5, 0) with routing closed → UNDETERMINED.
- **Stage 4 PASS MUST NEVER claim `Verdict.EQUIVALENT`** (physical
  layout is not formal equivalence — same rule as Timing). Asserted
  by dedicated tests and cohort soundness gate.
- The orchestrator's `_record_stage4_typed` appends Stage 4's typed
  result into `PipelineResult.stages_typed` after `_run_stage4` runs,
  gated on Stage 3 having published its typed entry (preserves the
  pre-Stage-4-migration binding tests).
- `pipeline_run_result.product_ready` reflects the worst typed
  status across Stage 1, Stage 2, Stage 3, Timing, AND Stage 4 — a
  single non-PASS verdict at any of the five drags it False.
- The CLAUDE.md §2 reality-check regression — "Magic DRC/LVS skipped
  on macOS → drc_clean inferred, not verified" — is CLOSED at the
  typed surface: legacy `drc_clean=True` with
  `drc_verified_by_magic=False` surfaces typed UNDETERMINED, never
  PASS. Validated by unit test, cohort case 08, AND two real-file
  classifications in the real-corpus gate.
- On the typed cohort (`results/cohort.json`):
  `stage4_typed_publish_rate = 1.0`, `false_pass_rate = 0.0`,
  `false_equivalent_rate = 0.0`, `regression_safe_rate = 1.0`,
  `reproducibility = byte_identical`.
- On the real RTL corpus gate (`results/real_corpus.json`):
  14 classifications across 12 real FSM files (+ 2 macOS-sim),
  11 `can_run_stage` (≥10 gate met), `false_pass_rate = 0.0`,
  `false_equivalent_rate = 0.0`, `reproducibility = byte_identical`.

## What this task does **not** claim

- TapeOut AI is product-ready end-to-end on arbitrary RTL. The
  REAL RTL CORPUS GATE returned 11/14 synth-clean files; 3 of 12
  sampled FSMs are non-synthesizable / have testbench constructs.
  This task's product-ready verdict is **scoped to the Stage 4
  typed contract surface**, NOT to "the full TapeOut pipeline ships
  sound GDSII on any RTL".
- Stage 4 PASS proves the design works. It is a manufacturability
  claim: routing closed, DRC clean (per Magic), LVS match (per
  netgen), GDS produced. Behavioural equivalence is the FEC
  engine's job — Stage 3 owns that contract.
- The macOS shortcut path produces sign-off-quality GDS. It does
  not — the typed surface explicitly surfaces UNDETERMINED to
  signal "no sign-off evidence."
- Cross-PVT / multi-corner timing closure is verified. It is not;
  this task pins the typed surface, not the PVT coverage.
- The real corpus gate exercises real OpenROAD + Magic DRC + netgen
  LVS. It does not — that would take hours per file and is
  Linux-only. The gate exercises iverilog + yosys-synth as a proxy
  for "would Stage 4 even attempt this file" AND drives the typed
  publisher with a verified-clean Stage4Result on synth-clean files.

## What is unknown

- Behaviour of the typed publisher on a real OpenROAD run that
  encountered partial routing closure with mixed DRC outcomes
  (some violations caught by Magic, others inferred). The current
  rules treat the verified-DRC path as authoritative; the boundary
  between "Magic-ran-and-found-zero-violations" vs
  "Magic-ran-and-found-some-violations-but-OpenROAD-disagrees" is
  not exercised here.
- How Stage 4 PASS interacts with downstream tape-out checklist
  systems (mask-data prep, foundry sign-off rules). Out of scope.
- Performance of the typed publisher on million-cell designs. The
  publisher itself is sub-millisecond; OpenROAD runtime is not
  part of the typed contract.

## Evidence trail

| Claim | Evidence path |
|---|---|
| Stage 4 publishes typed StageResult | `tests/unit/test_stage4_typed_contract.py` (18 tests) |
| Orchestrator appends Stage 4 typed entry | `tests/integration/test_stage4_typed_contract.py` (4 tests) |
| Cohort: publish_rate=1.0, false_pass=0, false_equiv=0 | `results/cohort.json` |
| Real corpus gate: ≥10 files, false_pass=0 | `results/real_corpus.json` |
| Reproducibility = byte_identical | `logs/cohort.log`, `logs/real_corpus.log` |
| Unit + integration suites green | `logs/pytest_unit.log`, `logs/pytest_integration.log` |
| Realism gate PASS | `logs/validation.log` |
| macOS shortcut regression closed | unit `test_regression_macos_inferred_drc_lvs_does_not_surface_pass`, cohort case 08, real corpus macOS-sim runs |

## Allowed external claims after this task

- "Stage 4 publishes a typed `StageResult` on every
  `Stage4Orchestrator.run()` invocation; the typed verdict reflects
  synth + PnR + DRC + LVS outcomes AND the verification provenance
  (Magic DRC + netgen LVS actually ran, vs inferred from OpenROAD)."
- "`PipelineRunResult.stages` carries entries for Stage 1, Stage 2,
  Stage 3, Timing, AND Stage 4 after a clean run with all five
  stages publishing."
- "`pipeline_run_result.product_ready` rolls up over all five
  stages (S1+S2+S3+Timing+S4); a non-PASS verdict at any of the
  five drags it False."
- "Stage 4 PASS NEVER claims Verdict.EQUIVALENT — physical layout
  is not formal equivalence."
- "The CLAUDE.md §2 reality-check regression — drc_clean inferred,
  not verified on macOS — is closed at the typed surface: inferred
  surfaces UNDETERMINED, NOT PASS."
- "On the stage4_typed_contract_migration cohort:
  stage4_typed_publish_rate = 1.0, false_equivalent_rate = 0.0,
  reproducibility = byte_identical."
- "On the real RTL corpus gate (12 files from
  benchmarks/designs/fsms): 11 can_run_stage,
  false_equivalent_rate = 0.0, regression case validated on real
  files."

## Forbidden external claims after this task

- "Stage 4 is product-ready in end-to-end terms."
- "Stage 4 PASS proves the design works."
- "TapeOut AI ships sound GDSII end-to-end on arbitrary RTL."
- "All FSM corpus files synthesize through Stage 4 cleanly." (3 of
  12 sampled files are non-synthesizable — testbench / parse
  errors. The real corpus gate is exactly about being honest on
  this.)
- "macOS Magic-skipped path is acceptable for tape-out." (It is
  not; the typed surface explicitly refuses PASS on that path.)
