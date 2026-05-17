# Re-heal loop flow audit — orchestrator_reheal_loop_typed_binding

Anchored in:

- [orchestrator/pipeline_orchestrator.py](../../../orchestrator/pipeline_orchestrator.py)
  (the surface under audit, modified by this task)
- [agents/stage1_healing/stage1_orchestrator.py](../../../agents/stage1_healing/stage1_orchestrator.py)
  (frozen — supplies `Stage1Result` and `apply_fec_gate_against_original`)
- [shared/types.py](../../../shared/types.py) (locked typed-contract layer)
- [runs/orchestrator_s1_typed_binding/RESULTS.md](../../orchestrator_s1_typed_binding/RESULTS.md)
  — the prior task that wired the gate at the **initial** Stage 1 entry only
- [runs/orchestrator_s1_typed_binding/artifacts/claim_boundaries.md](../../orchestrator_s1_typed_binding/artifacts/claim_boundaries.md)
  — explicitly carries forward "outer re-heal loop is NOT yet gated" as
  the open soundness gap

## 1. Where downstream failures trigger Stage 1 re-entry

`PipelineOrchestrator.run()` runs Foundation once, Stage 1 once, then
enters an outer loop:

```
for outer in range(1, max_outer_loops + 1):    # pipeline_orchestrator.py:372
    Stage 2  (verification)                    # pipeline_orchestrator.py:378
    Stage 3  (optimization)                    # pipeline_orchestrator.py:393
    write optimized RTL → tmp                  # pipeline_orchestrator.py:404
    _quick_verify(opt_path, ...)               # pipeline_orchestrator.py:407
    if recheck['compile_ok']:
        accept best_code; break                # pipeline_orchestrator.py:417
    else:
        warnings.append("Optimization broke compile on loop X, re-healing")
        if outer < max_outer_loops:
            broken_path = self._write_code_to_work(optimized_code, ...)   # :430
            current_path = self._run_stage1(broken_path, unified_db,
                                            work_dir, result,
                                            user_context=_ctx1)           # :432-434
        else:
            warnings.append("Fell back to pre-optimization code")          # :439
```

The re-entry happens at `pipeline_orchestrator.py:432-434`. The next
iteration of the `for` loop then re-runs Stage 2 on `current_path`,
which is the re-healed RTL file/dir.

There is no other Stage 1 re-entry path in the orchestrator. Stage 4's
"back-to-Stage-1" cross-stage healing is documented in `_run_stage4`'s
docstring (line 919) but is implemented inside `Stage4Orchestrator`,
not in the master orchestrator (and Stage 4 is forbidden in this
task's allow-list). So the re-heal binding under audit is exactly the
inner-loop re-entry above.

## 2. Where retry iteration state is stored

- `outer` — the loop counter (1..max_outer_loops). Local to `run()`.
- `current_path` — the path the next Stage 2 / Stage 3 call will read.
  Updated in place by the re-heal at line 432.
- `result.stage1` — the `Stage1Result` from the most-recent invocation.
  **Overwritten** on each `_run_stage1` call (see
  `pipeline_orchestrator.py:635`: `result.stage1 = s1r`). This means
  the prior Stage 1 typed surface is **lost** on the second invocation
  unless we capture it before re-heal. (We do — by appending to
  `result.stages_typed` at the gate site.)
- `result.warnings` — accumulates "Optimization broke compile on loop X,
  re-healing".
- `result.stage_times['stage1']` — overwritten on each `_run_stage1`
  call (only the last duration survives).
- `best_code` / `best_coverage` — local accumulators in `run()`.

There is no explicit retry-state struct. The orchestrator's notion of
"re-heal" is purely the loop counter and the side-effect of overwriting
`current_path` + `result.stage1`.

## 3. Whether typed StageResult / FECGateResult are currently propagated

**Initial Stage 1 invocation.** Yes — gate fires at
`pipeline_orchestrator.py:333-356` (orchestrator_s1_typed_binding):

- `result.stage1_gate_invoked` is set True.
- `_apply_stage1_fec_gate_and_decide(result.stage1)` runs.
- The typed `StageResult` is appended to `result.stages_typed`.
- On non-PASS, `result.stage1_gate_short_circuited=True`,
  `pipeline_run_result` is built with `product_ready=False`, and the
  function returns early.

**Re-heal Stage 1 invocations (lines 432-434).** **NO.** The gate is
NOT re-applied. After `_run_stage1(broken_path, ...)`:

- `result.stage1` is the new `Stage1Result` (whose `stage_result` is
  None — populated only by the gate helper).
- `result.stages_typed` does NOT receive a new entry.
- `result.stage1_gate_invoked` stays True from the initial invocation
  but the count of invocations is not tracked.
- `result.stage1_gate_short_circuited` stays False even if the re-heal
  introduced a behavior change.
- The next loop iteration runs Stage 2 on the re-healed RTL **without
  any FEC verdict gating that re-heal**.

This is the soundness hole the prior task explicitly carried forward as
a known gap (see [orchestrator_s1_typed_binding RESULTS.md §"What does
not work in the old pipeline"](../../orchestrator_s1_typed_binding/RESULTS.md)
row 5 and the §3 "Remaining risks" bullet).

## 4. Whether rollback paths preserve original RTL correctly

**Initial gate.** On non-PASS, the helper
`apply_fec_gate_against_original` rolls back `legacy_result.final_code
= legacy_result.original_code` and clears `modified_files`. The
orchestrator then returns early — `current_path` is never advanced past
the original input. **Correct.**

**Re-heal gate (today).** Not applicable — no gate runs. After a
re-heal:

- `current_path = self._run_stage1(broken_path, ...)` always advances
  to the re-healed path (or to `broken_path` itself if Stage 1 raised
  silently — see §6 below).
- The next Stage 2 / Stage 3 iteration runs on whatever `_run_stage1`
  returned, regardless of whether the re-heal preserved equivalence
  with the user's original RTL.
- `result.optimized_code` / `best_code` may end up reflecting the
  re-healed-broken-stage-3-output rather than a known-good state.

When this task lands, the rollback policy on the re-heal gate is:

1. Capture `prev_current_path` and `prev_stage1 = result.stage1`
   **before** the re-heal call.
2. Run `_run_stage1(broken_path, ...)` → `new_path`.
3. Run the gate on `result.stage1` (the new instance).
4. If gate is non-PASS: do NOT update `current_path` to `new_path`.
   Leave it pointing at `prev_current_path` (the last RTL that DID
   close the soundness gate). Append the typed failure to
   `stages_typed`. Halt the outer loop. Return early with
   `pipeline_run_result.product_ready=False`.

This preserves the prior-good `current_path` so any artifact-level
inspection downstream sees the last RTL that closed EQUIVALENT against
the user's original.

## 5. Whether timeouts / UNDETERMINED propagate correctly

**Initial gate.** Yes — the orchestrator's defensive STRICT clamp at
`pipeline_orchestrator.py:1325-1328` ensures `timed_out + PASS` is
clamped to `UNDETERMINED` at the boundary; `UNDETERMINED` is treated
as not-PASS and short-circuits.

**Re-heal gate (today).** Not applicable — no gate runs, so no timeout
to propagate. A re-heal that the FEC engine would have classified
`UNDETERMINED` (or whose engine call would have timed out) is silently
treated as success today.

When this task lands:

- The same `_apply_stage1_fec_gate_and_decide` helper is used →
  identical clamp logic.
- A re-heal that times out → `UNDETERMINED` typed status → halt loop
  with `product_ready=False`.
- A re-heal that the engine cannot decide → `UNDETERMINED` typed
  status → same halt path.

## 6. Iteration edge cases

E1. **Stage 1 raises silently on re-heal.** `_run_stage1`'s
exception-handling path (lines 690-695) appends a warning and returns
`input_path` (the broken stage 3 output). `result.stage1` is **NOT
overwritten** on this branch (the assignment `result.stage1 = s1r` is
inside the `try` block before the exception). After the re-heal call,
`result.stage1` is still the prior PASS instance. If we naively re-run
the gate on the prior instance, it would surface the prior PASS verdict
again — masking the silent failure.

Mitigation in this task: capture `prev_stage1 = result.stage1` BEFORE
re-heal. After re-heal, if `result.stage1 is prev_stage1`, treat the
re-heal as ERROR — synthesize a typed `StageResult` with
`status=ERROR + verdict=ERROR`, append to `stages_typed`, halt loop.

E2. **Re-heal returns `final_code == original_code` (no changes).** The
gate helper's `run_fec_when_unchanged=False` contract surfaces
`UNDETERMINED` — already handled by the existing helper. Halts loop
correctly under the new binding.

E3. **Stage 3's optimized_code is the empty string.** The existing
loop guards on `result.stage3.optimized_code` truthiness at line 400.
Under empty optimized_code, the re-heal branch is never reached, so no
new gate fires. Existing behavior unchanged.

E4. **Max loops reached.** Existing fallback (line 437-439) takes the
"pre-optimization code" path. No re-heal occurs in the final iteration
(`if outer < max_outer_loops`), so no extra gate to fire. The aggregate
`pipeline_run_result.product_ready` reflects the most recent gated
Stage 1 verdict.

E5. **`max_outer_loops=1`.** The for-loop runs exactly once; the
`outer < max_outer_loops` guard is False; no re-heal occurs. Today's
behavior. Under the new binding, only the initial gate fires →
`stages_typed` has length 1.

E6. **User picks `_checkpoint == "skip"` after re-heal but before
next Stage 2.** Today the checkpoint runs **after** Stage 2 / Stage 3
completion, not after the re-heal Stage 1 call. Under the new binding,
the re-heal gate runs BEFORE the next Stage 2 invocation, so the user
cannot bypass it via the verification-stage checkpoint. (The
healing-stage checkpoint at line 358 only runs after the **initial**
Stage 1, not re-heals — that asymmetry is preserved as out-of-scope
for this task; it is documented as a remaining risk in
RESULTS.md §"Remaining risks".)

E7. **Re-heal whose `original_code` differs from user's RTL.** The
helper `apply_fec_gate_against_original` compares
`legacy_result.original_code` ↔ `legacy_result.final_code`. On a
re-heal, `original_code` is the **broken stage 3 output**, NOT the
user's original RTL. Comparing re-heal output vs broken stage 3 output
is not the soundness statement we want — broken stage 3 output is
already corrupted.

Mitigation in this task: capture `_user_original_rtl =
result.stage1.original_code` after the **initial** Stage 1. Before
each re-heal gate invocation, override `result.stage1.original_code =
_user_original_rtl` so the gate compares the re-healed output against
the **user's original RTL**. This makes "every Stage 1 invocation is
proof-gated against the user's intent", which is the soundness
statement the task requires.

## 7. Artifact propagation gaps

Today the re-heal does not produce typed `StageResult` evidence
artifacts. Under the new binding, every gate invocation produces a
typed `StageResult` with `evidence` (FEC log, optionally CEX). These
results all live in `result.stages_typed` and the aggregate
`pipeline_run_result.stages` so a downstream consumer (CLI / dashboard
/ bundle) can render every gate invocation.

The prior-task `result.stage1_gate_invoked: bool` field becomes
insufficient — we need an integer count to surface "the gate fired N
times this run". This task adds `stage1_gate_invocation_count: int =
0` to `PipelineResult` (additive, default 0 — legacy callers that
ignore it see no change).

## 8. Summary of missing gate points / unsafe bypasses

| # | Bypass | Where | Severity | Closed by this task |
|---|---|---|---|---|
| B1 | Re-heal Stage 1 result advances to next Stage 2 with no FEC verdict | `pipeline_orchestrator.py:432-434` | **HIGH** — silent behavior change reaches downstream | yes |
| B2 | Re-heal Stage 1 silent failure (`_run_stage1` exception path) leaves prior `result.stage1` in place; next iteration uses broken stage 3 output | `_run_stage1` lines 690-695, called from `pipeline_orchestrator.py:432-434` | **HIGH** — broken RTL flows downstream | yes (E1 above) |
| B3 | Re-heal compares against broken stage 3 output, not user RTL | `apply_fec_gate_against_original` reads `legacy_result.original_code` | **MEDIUM** — even with binding, soundness statement is wrong unless we override | yes (E7 above) |
| B4 | Stage 4 cross-stage re-heal trigger (`_run_stage4` may request "back-to-Stage-1" via Stage4Orchestrator) | `agents/stage4_physical/*` | **OUT OF SCOPE** — Stage 4 forbidden in this task | no — documented as future-task |
| B5 | Healing-stage user checkpoint at line 358 only runs after initial Stage 1 | `_checkpoint("healing", ...)` only at line 358 | **LOW** — UX asymmetry, not a soundness hole because gate runs first | no — UX polish, separate task |

## 9. What the new binding looks like (sketch)

```python
# Inside the outer healing loop, replacing lines 428-439:

if outer < max_outer_loops:
    prev_stage1_ref = result.stage1
    prev_current_path = current_path
    broken_path = self._write_code_to_work(
        optimized_code, current_path, work_dir, f"broken_{outer}")
    new_path = self._run_stage1(
        broken_path, unified_db, work_dir, result, user_context=_ctx1)

    # ── Re-heal FEC gate (orchestrator_reheal_loop_typed_binding) ──
    if result.stage1 is prev_stage1_ref:
        # Stage 1 raised silently; synthesize ERROR typed result.
        err_typed = StageResult(
            stage=StageName.STAGE_1,
            status=StageStatus.ERROR,
            verdict=Verdict.ERROR,
            claim_strength=ClaimStrength.ERROR,
            message=f"re-heal #{outer} silent failure",
            errors=["_run_stage1 returned without overwriting result.stage1"],
        )
        result.stage1_gate_invocation_count += 1
        result.stages_typed.append(err_typed)
        result.stage1_gate_short_circuited = True
        gate_failed = True
        break

    # Compare re-heal against USER ORIGINAL RTL, not broken stage 3 output.
    if _user_original_rtl is not None:
        result.stage1.original_code = _user_original_rtl

    proceed_reheal, reheal_typed = self._apply_stage1_fec_gate_and_decide(
        result.stage1)
    result.stage1_gate_invocation_count += 1
    if reheal_typed is not None:
        result.stages_typed.append(reheal_typed)
    if not proceed_reheal:
        result.stage1_gate_short_circuited = True
        gate_failed = True
        break  # rollback: keep prev_current_path; do NOT advance.

    current_path = new_path  # gate passed → safe to advance
else:
    # max loops — fall back to pre-optimization code (unchanged)
    ...

# After the loop:
if gate_failed:
    result.pipeline_run_result = self._build_pipeline_run_result(
        result, product_ready=False)
    result.total_time_seconds = time.time() - t0
    result.success = False
    if self.verbose:
        self._footer(result)
    return result
```

This is the minimum-diff change that closes B1-B3.
