# stage1_fec_gating_prompt.md

## Task

Implement `s1_fec_gate_against_original` (roadmap task 2): add a FEC gate against the user's original RTL in Stage 1. This is the single largest soundness fix in the pipeline.

Read first:
- [runs/deep_stage_technical_audit/artifacts/stage1_healing_deep_audit.md](../artifacts/stage1_healing_deep_audit.md)
- [runs/deep_stage_technical_audit/artifacts/fec_deep_audit.md](../artifacts/fec_deep_audit.md)
- [docs/FEC_INTEGRATION_PLAN.md](../../../docs/FEC_INTEGRATION_PLAN.md)
- [docs/B9_FEC_SOUNDNESS_AUDIT.md](../../../docs/B9_FEC_SOUNDNESS_AUDIT.md)
- [.claude/skills/fec-soundness/SKILL.md](../../../.claude/skills/fec-soundness/SKILL.md)
- [docs/TESTING_RULES.md](../../../docs/TESTING_RULES.md)

## Allowed files

- `shared/fec_gate.py` (NEW) — policy wrapper over `shared.formal_equivalence.formal_equivalence_check`. Class `FECGatePolicy(Enum)`, dataclass `FECGateResult`, function `gate(gold, gate, *, policy, stage, technique, budget_wall_s, depth) -> FECGateResult`.
- `agents/stage1_healing/ultimate_healer_agent.py` (small edit — call `fec_gate.gate(...)` post-heal; revert on `accepted=False`; record CEX).
- `agents/stage1_healing/stage1_orchestrator.py` (small edit — extend `Stage1Result` with `fec_against_original: Optional[FECStatus]` and `fec_runtime_total_s: float`; thread to artifacts).
- `tests/integration/test_s1_fec_gate.py` (NEW).
- `tests/unit/test_fec_gate.py` (NEW).
- `runs/s1_fec_gate_against_original/`.

## Forbidden files

Everything not listed above. **In particular, do NOT edit `shared/formal_equivalence.py`** — the engine stays unchanged.

## Behaviour constraints

- The new gate runs only when an "original RTL" exists (i.e. the input file). For Stage 1 invocations without an original (e.g. user-supplied RTL with `intent_allows_behavior_change=True`), the gate runs in `ADVISORY` mode (records verdict; does not reject).
- Default policy when `intent_allows_behavior_change=False` (the default): `REQUIRE_EQUIVALENT`.
- On `accepted=False`:
  - Revert the iteration's RTL to the previous state.
  - Write the CEX to `runs/<task>/artifacts/stage1/cex/<iter>_<strategy>.{json,raw.txt,replay.v}`.
  - Increment iteration count; respect `max_iterations`.
- On `EQUIVALENT`: accept; record verdict.
- B9: bounded BMC success **never** promotes to `EQUIVALENT`. Use the existing engine; do not weaken.

## Required tests

1. **Unit.** `fec_gate.gate(...)` with each policy + each `FECStatus` combination yields the expected `accepted`.
2. **Unit.** CEX storage round-trip: structured JSON, raw text, `.replay.v` compiles under iverilog.
3. **Integration — FSM mutation cohort.** Run mutator × FSM cohort. For every behaviour-changing mutation that Stage 1 heals, `Stage1Result.fec_against_original ∈ {NOT_EQUIVALENT, UNDETERMINED}` — **never** `EQUIVALENT`.
4. **Integration — golden cohort.** Target ≥ 14/18 golden tests have `Stage1Result.fec_against_original = EQUIVALENT` against the corresponding `fixed.v`.
5. **Integration — picorv32 (clean).** `fec_against_original` is `EQUIVALENT` (no-op heal) or the heal loop does not enter at all.
6. **Negative — unrecoverable design.** Stage 1 surfaces `verdict=UNDETERMINED`, does NOT loop forever.

## Required eight metrics in `RESULTS.md`

- `false_safe_rate`: **must be 0.0** (release-blocker; this is the entire point).
- `false_unsafe_rate`, `undetermined_rate`, `timeout_rate`, `cex_extraction_success_rate`, `mean_runtime_s`, `p95_runtime_s`, `reproducibility=byte_identical`.

## Required artifacts

- `runs/s1_fec_gate_against_original/RESULTS.md`.
- `runs/s1_fec_gate_against_original/results/results.json` (8 metrics).
- `runs/s1_fec_gate_against_original/artifacts/stage1/fec_verdicts.jsonl` (per-iteration).
- `runs/s1_fec_gate_against_original/artifacts/stage1/cex/` (where applicable).
- `runs/s1_fec_gate_against_original/artifacts/changed_files.txt`.
- `runs/s1_fec_gate_against_original/artifacts/allowed_files.txt`.
- `runs/s1_fec_gate_against_original/claim_boundaries.md`.
- `runs/s1_fec_gate_against_original/reproducer.sh`.
- `runs/s1_fec_gate_against_original/prompts/next_prompt.md`.

## Done criteria

- All six tests pass.
- `false_safe_rate = 0.0`.
- `make forbidden-file-check TASK=s1_fec_gate_against_original` passes.
- `make validate-task TASK=s1_fec_gate_against_original` passes.
- `RESULTS.md` verdict: `product-ready` only if `false_safe_rate=0.0` AND all 8 metrics populated AND reproducibility byte-identical.

## Final bundle

`make package-task TASK=s1_fec_gate_against_original`. Print path, size, SHA256.
