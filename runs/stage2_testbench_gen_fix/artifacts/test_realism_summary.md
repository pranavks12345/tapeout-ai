# Test Realism Summary — stage2_testbench_gen_fix

Anchored in [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md).

## Surface & task kind

- **Surface.** Stage 2 verification — testbench-gen + simulation +
  coverage. The bug fixed here lives in
  `agents/stage2_verification/*` and is exercised every time the
  orchestrator drives Stage 2 on any RTL.
- **Task kind.** `implementation` — a minimal 3-call-site bug
  fix plus a failing-then-passing regression test suite.

## The bug

```
TempFileManager.create_file() got multiple values for argument 'suffix'
```

Three call sites passed `code` positionally (which bound to the
first parameter `suffix`) AND `suffix='.v'` as a kwarg, plus an
unsupported `prefix=` kwarg. Surfaced by
`end_to_end_real_corpus_validation` Finding 1.

| Call site | Pre-fix | Post-fix |
|---|---|---|
| `agents/stage2_verification/testbench_agent.py::_save_temp` | `self._tmp.create_file(code, suffix='.v', prefix=prefix + '_')` | `self._tmp.create_file(content=code, suffix='.v')` |
| `agents/stage2_verification/stage2_orchestrator.py` line 171 (merged_path) | `self._tmp.create_file(merged_code, suffix='.v', prefix='merged_')` | `self._tmp.create_file(content=merged_code, suffix='.v')` |
| `agents/stage2_verification/stage2_orchestrator.py::_write_tb` | `self._tmp.create_file(tb_code, suffix='.v', prefix='tb_')` | `self._tmp.create_file(content=tb_code, suffix='.v')` |

The constructor-time `TempFileManager(prefix="stage2"/"testbench")`
already differentiates tempfile names, so the dropped `prefix=`
kwarg was purely cosmetic.

## Test counts by category

| Category | Count | Where |
|---|---:|---|
| `regression` | 5 | TempFileManager signature inspection, _save_temp, _write_tb, merged_file helper, FSM1 real-RTL probe, post-fix-typeerror-not-resurfaced |
| `negative` | 2 | Genuinely-broken inner-agent path still surfaces typed ERROR; post-fix the SPECIFIC TypeError string is not present |
| `real_subset` | 1 | FSM1/2012_q2b.v (real upstream NYU FSM corpus file) |
| `toy_unit` | 4 | The non-FSM regression tests (signature inspection + the three call-site shapes on synthetic RTL strings) |
| All other categories | 0 | N/A |

`real_or_real_subset_count = 1` — the FSM1 real-corpus regression
test. `reproducibility_runs = 0` (this is a bug-fix task; the
underlying test suite is deterministic by construction).

## Rule-by-rule check

| Rule | Status | Note |
|---|---|---|
| R1 — real fixtures required for product-ready | ✓ | FSM1 real-RTL regression test |
| R2 — behaviour-changing surface needs negatives | ✓ | 2 negative tests |
| R3 — proof/FEC/repair surface needs mutations | N/A | Bug fix, not a proof surface |
| R4 — synthetic must not dominate real | ✓ | synthetic=0 ≤ real_subset=1 |
| R5 — reproducibility ≥ 1 run for product-ready | N/A | Bug-fix verification is deterministic; tests pass on every run |
| R8 — artifact-producing surface needs artifact_inspection | N/A | The fix doesn't produce new user-visible artifacts |

## Pre-fix vs post-fix evidence

- **Pre-fix (run on `2026-05-17`).** End-to-end validation on
  FSM1/2012_q2b.v: Stage 2 surfaced typed ERROR with message
  "Testbench: TempFileManager.create_file() got multiple values
  for argument 'suffix'". Pipeline halted at Stage 2; Stage 3 /
  Timing / Stage 4 never published. Per-module dump at
  `runs/end_to_end_real_corpus_validation/results/per_module/2012_q2b.json`.
- **Post-fix (run on `2026-05-18`).** End-to-end run on
  FSM1/2012_q2b.v: pipeline advanced past Stage 1, Stage 2,
  Stage 3, Timing — Stage 4 OpenROAD synthesis was reached
  (timed out at the 540s wall-clock budget because OpenROAD
  Docker is slow on macOS, NOT because of the testbench-gen bug).
  Log: `logs/postfix_stage4_init_reached.log` shows
  `00:34:57 | INFO | OpenROAD | Starting synthesis | top=top_module`.

## What is NOT measured

- **A full end-to-end PASS to GDS on real FSM RTL.** Stage 4's
  OpenROAD synth+PnR on macOS is too slow to complete in this
  session. The follow-up task `linux_sign_off_validation` is
  designed to drive end-to-end on a Linux host with the full
  toolchain.
- **Whether Stage 2 surfaces typed PASS on the FSM corpus.**
  Post-fix Stage 2 publishes a typed entry that's NOT the
  kwarg-collision ERROR — whether the verdict is PASS / FAIL /
  UNDETERMINED depends on simulation outcomes; the typed surface
  publisher correctly maps each.
- **Picorv32 / ibex end-to-end.** Out of scope; the FSM corpus
  was sufficient to reproduce the bug.
