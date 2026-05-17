# Retry state matrix — orchestrator_reheal_loop_typed_binding

Maps every observable orchestrator state across the outer healing loop
under the new typed binding. Each row is one reachable
(loop_iteration, gate_outcome) cell; the columns enumerate every
state-bearing field the orchestrator updates.

Anchored in:

- [orchestrator/pipeline_orchestrator.py](../../../orchestrator/pipeline_orchestrator.py)
  (modified by this task; `run()` outer loop)
- [reheal_loop_flow_audit.md](reheal_loop_flow_audit.md) (the audit
  this matrix builds on)
- [shared/types.py](../../../shared/types.py) (typed contract layer)

## Legend

- `current_path` — the RTL path the next Stage 2/Stage 3 iteration
  reads. Advances only on a gate-PASS.
- `result.stage1` — the most-recent `Stage1Result`. Overwritten on
  every successful `_run_stage1`; preserved if `_run_stage1` raised
  silently.
- `stages_typed` — the typed history. Length grows by 1 per gate
  invocation. Never shrinks.
- `gate_invocation_count` — increments by 1 per gate fire (initial +
  every re-heal that publishes a `StageResult`).
- `gate_short_circuit_count` — increments by 1 per non-PASS gate
  outcome.
- `pipeline_run_result.product_ready` — False unless every published
  Stage 1 invocation closed PASS AND `result.success` (no orchestrator
  exception).
- `Stage 2 invoked?` — whether `_run_stage2` ran on this iteration.
- `loop_continues?` — whether the `for outer in range(...)` body
  continues to the next iteration. False on `break` / `return`.

## State matrix

### Iteration 0 (initial Stage 1 invocation)

| Initial gate verdict | current_path | stages_typed[0] | invoc_count | sc_count | product_ready | S2 invoked? | loop_continues? |
|---|---|---|---|---|---|---|---|
| `PASS / EQUIVALENT` | initial healed RTL | PASS / EQUIVALENT (initial) | 1 | 0 | (unset until end) | yes (iter 1) | yes |
| `FAIL / NOT_EQUIVALENT` | restored to user RTL (helper rolled back) | FAIL / NOT_EQUIVALENT | 1 | 1 | False | NO | NO — early return |
| `UNDETERMINED` | unchanged (no rollback by helper on UNDET) | UNDETERMINED | 1 | 1 | False | NO | NO — early return |
| `ERROR` (gate raised) | unchanged | ERROR / ERROR (synthesized) | 1 | 1 | False | NO | NO — early return |
| `timed_out + leaky PASS` | unchanged | UNDETERMINED (clamped) | 1 | 1 | False | NO | NO — early return |

### Iteration N (1 ≤ N ≤ max_outer_loops − 1, re-heal triggered after Stage 3 broke compile)

| Re-heal #N gate verdict | current_path | stages_typed[N] | invoc_count delta | sc_count delta | product_ready | S2 invoked? | loop_continues? |
|---|---|---|---|---|---|---|---|
| `PASS / EQUIVALENT` | advances to re-healed RTL | PASS / EQUIVALENT (`reheal_iter_N`) | +1 | 0 | (unset; depends on later iters) | yes (iter N+1) | yes |
| `FAIL / NOT_EQUIVALENT` | **rollback** to prior current_path (last gated-PASS RTL) | FAIL / NOT_EQUIVALENT (`reheal_iter_N`) | +1 | +1 | False | NO (iter N+1 never starts) | NO — break + early return |
| `UNDETERMINED` | rollback to prior current_path | UNDETERMINED (`reheal_iter_N`) | +1 | +1 | False | NO | NO — break + early return |
| `ERROR` (gate raised) | rollback to prior current_path | ERROR / ERROR (`reheal_iter_N`) | +1 | +1 | False | NO | NO — break + early return |
| Silent re-heal failure (`_run_stage1` raised; `result.stage1 is prev_stage1`) | rollback to prior current_path | ERROR (synthesized inline; gate stub NOT invoked) | +1 | +1 | False | NO | NO — break + early return |
| `timed_out + leaky PASS` | rollback to prior current_path | UNDETERMINED (clamped) | +1 | +1 | False | NO | NO — break + early return |

### Iteration max_outer_loops (last allowed iteration)

| Stage 3 outcome | Re-heal triggered? | current_path | invoc_count delta | loop_continues? |
|---|---|---|---|---|
| compile_ok=True (post-opt verify passes) | no | accepts optimized_code | 0 | NO — `break` (success) |
| compile_ok=False (post-opt verify fails) | NO — `outer < max_outer_loops` is False | unchanged | 0 | NO (loop ends; "Fell back to pre-optimization code" warning) |
| `result.stage3 == None` or `optimized_code == ""` | no | unchanged | 0 | NO — `break` (no opt happened) |

## Invariants enforced

I1. `len(result.stages_typed) == result.stage1_gate_invocation_count`
after the run completes — verified by every cohort case
(`count_eq_stages_typed_len_invariant=True`). Verified at the type
level by `test_count_equals_stages_typed_length`.

I2. `result.stage1_gate_short_circuit_count` ≤
`result.stage1_gate_invocation_count`. A single gate invocation can
contribute at most 1 to either counter.

I3. After any non-PASS gate outcome (initial OR re-heal):
- `result.stage1_gate_short_circuited == True`
- `result.pipeline_run_result.product_ready == False`
- Stage 2 was NOT invoked again on this run.

I4. The gate compares against the USER ORIGINAL RTL on every
invocation, not against the broken Stage 3 output. (Audit §6 E7;
verified by `test_reheal_compares_against_user_original_not_broken_stage3`.)

I5. A silent `_run_stage1` failure on re-heal (E1) MUST NOT recycle
the prior PASS verdict. The orchestrator synthesizes an ERROR typed
result inline; the gate stub is NOT re-invoked. (Verified by
`test_silent_reheal_failure_is_treated_as_error`; cohort case
`09_pass_then_silent_reheal_failure`.)

I6. Per-invocation `metrics["gate_label"]` carries the call-site name
(`"initial"` or `"reheal_iter_N"`) so a downstream consumer
distinguishes invocations without re-deriving from list indices.

## Iteration edge cases (from audit §6, formal)

| Edge case | Behaviour under new binding |
|---|---|
| E1 — Stage 1 raises silently on re-heal | ERROR synthesized inline; loop halts; rollback to prior current_path |
| E2 — Re-heal returns `final_code == original_code` | Helper's `run_fec_when_unchanged=False` → UNDETERMINED → loop halts |
| E3 — Stage 3 `optimized_code == ""` | Pre-existing `else: break` path; no re-heal; no extra gate fire |
| E4 — `outer == max_outer_loops` (last iter) | `outer < max_outer_loops` is False; no re-heal; no extra gate fire |
| E5 — `max_outer_loops=1` | Loop runs once; never re-heals; gate fires exactly 1× (initial only) |
| E6 — Healing-stage user checkpoint at line 358 | Runs only after INITIAL Stage 1; the re-heal gate fires before the next Stage 2's checkpoint, so the user cannot bypass via "skip" / "retry" |
| E7 — Re-heal `original_code` is broken Stage 3 output | Orchestrator overrides `result.stage1.original_code = user_original_rtl` before invoking the gate so the soundness statement is "vs. user RTL" on every invocation |

## Rollback contract

On any non-PASS gate outcome (initial or re-heal):

1. The gate helper restores `Stage1Result.final_code = original_code`
   and clears `modified_files` ON NEQ. (Pre-existing helper behavior.)
2. The orchestrator additionally refuses to advance `current_path` past
   the last RTL that DID close PASS. On re-heal: `current_path =
   prev_current_path`. On initial: control returns before
   `current_path` is consumed by Stage 2.
3. `pipeline_run_result.product_ready=False` is published.
4. `result.success=False` is set; `result.errors` is NOT appended (a
   non-PASS gate verdict is a soundness verdict, not an orchestrator
   error).
5. `_footer()` prints the loop summary so a CLI user sees the halt
   reason.

## Remaining limitations (explicit)

L1. **Stage 4 cross-stage re-heal (Stage4Orchestrator → Stage 1) is
out of scope.** Stage 4 is in this task's forbidden file list; the
re-heal binding here covers ONLY the master orchestrator's outer
loop, not Stage 4's internal "back-to-Stage-1" path. The Stage 4
re-heal-binding follow-up is documented in `RESULTS.md §"Remaining
risks"`.

L2. **Healing-stage user checkpoint asymmetry.** The
`_checkpoint("healing", ...)` call at line 358 runs only after the
INITIAL Stage 1. Re-heals do not surface a separate user checkpoint.
This is a UX asymmetry, not a soundness hole — the gate already runs
before the next iteration's verification-stage checkpoint, so
`"skip"` / `"retry"` cannot bypass the gate. Closing the asymmetry is
out of scope; tracked as a UX follow-up.

L3. **Multi-module / multi-file projects.** The binding overrides
`legacy.original_code` with the captured user-original-RTL. For a
multi-file project, the orchestrator captures the top file's content
only — the helper's same multi-module measurement limitation
documented in `runs/s1_fec_gate_against_original/` carries forward.
The cohort here uses single-module fixtures.

L4. **Budget enforcement.** This task does not add a global wall-clock
budget; the gate is bounded by `fec_gate_timeout_seconds` (default
120s), but a pathological run with many re-heals could still spend
N×120s. The `orchestrator_budget_resume` follow-up will close this.
