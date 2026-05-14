# B9 depth/budget tuning — picorv32 sweep

**Task.** Reduce safe-but-noisy `UNDETERMINED` verdicts on realistic
sequential RTL **without** introducing false `EQUIVALENT` risk, by
sweeping the new `bmc_depth` / `equiv_induct_depth` /
`equiv_simple_seq` knobs in
[shared/formal_equivalence.py](../../shared/formal_equivalence.py) over
an ordered ladder of configurations.

**Author.** Claude Opus 4.7 (1M context).
**Date.** 2026-05-12.
**Run dir.** [runs/b9_depth_budget_tuning/](.).
**Commit.** branch `fec/b6-module-selection` at the start of this task;
no commit was created during the task itself.

---

## 1. Executive summary

- **All 4 configurations are soundness-safe.** `false_equivalent_count`
  is 0 in every config; the sweep never came close to halting on a B9
  contract violation. The B9 contract is empirically *insensitive* to
  the knob values within the tested range.
- **`picorv32_pcpi_mul__C` (the original B9 trigger, MUL ↔ MULH funct3
  swap) can now safely return `NOT_EQUIVALENT` with a counterexample**
  at `bmc_depth >= 75`. Reproducibly across both reps at d75, d100, and
  d150. d75 finds the cex in 27.7 s (rep 1) / 50.9 s (rep 2).
- **The recommended default is `bmc_depth=75`** with the other knobs
  left at their existing defaults (`equiv_induct_depth=10`,
  `equiv_simple_seq=5`, `timeout_seconds=120`). It strictly improves
  the headline metric (UNDETERMINED rate 16.7 % → 12.5 %) without
  introducing any new soundness risk.
- **Two new sub-problems surfaced** that are *not* depth-tuning
  problems:
  1. The engine's wall-clock wrapper budget (`timeout_seconds`) is
     **not strictly enforced** — multiple cases overshoot by 1.1× to
     3×. Surfaced by the larger SAT problems that deeper BMC creates.
  2. `picorv32_regs__C` shows a **verdict-stability drop** (NOT_EQ ↔
     UNDETERMINED) at d75 and d100, driven by the same wall-clock
     race. Sound; both reps stay above false-EQUIVALENT.
- **`picorv32_regs__B` stays UNDETERMINED at every depth.** Equiv_induct
  bumps to 20 and 30 did not help. The blocker is the equiv flow's
  handling of memory-style storage arrays under rename — a Phase 1 /
  B7 (memory abstraction) problem, not a depth problem.
- **Product-readiness:** the new engine parameters are **ready to
  land** at default `bmc_depth=75`. The full sweep is **product-ready
  as a B9-contract regression measurement.** Production launch as
  the OSS Action default also needs the two sub-problems above closed.

---

## 2. Commands run

```bash
# 1. Verify the engine still passes the full unit suite after plumbing.
python3 -m pytest tests/unit/test_formal_equivalence.py -q
#   140 passed in 3.87s   (132 pre-existing + 8 new B9-depth tests)

# 2. Run the full sweep.
python3 runs/b9_depth_budget_tuning/scripts/run_tuning.py \
    2>&1 | tee runs/b9_depth_budget_tuning/logs/00_run_tuning_console.log

# 3. Derive aggregates (already emitted by the harness):
ls runs/b9_depth_budget_tuning/results/      # results.json
ls runs/b9_depth_budget_tuning/artifacts/    # 5 CSVs + claim_boundaries.md
```

Toolchain: `Yosys 0.62 (git sha1 7326bb7d6641500ecb285c291a54a662cb1e76cf,
clang++ 17.0.0 -fPIC -O3)`, Python `3.12.8`, Darwin 24.2.0.

---

## 3. Configurations swept

Ordered ladder. **No per-case tuning** — every case sees the same
knobs within a config (per
[TESTING_RULES.md §5 anti-patterns](../../docs/TESTING_RULES.md)).

| # | Config name | `bmc_depth` | `equiv_induct_depth` | `equiv_simple_seq` | `timeout_seconds` | Rationale |
|---|---|---:|---:|---:|---:|---|
| C0 | `baseline_d50_ei10_es5_to120` | 50 | 10 | 5 | 120 | Current defaults. Control case. |
| C1 | `d75_ei10_es5_to120` | 75 | 10 | 5 | 120 | B9 audit §7 E2 predicted depth-75 finds the pcpi_mul cex in 27.4 s. Smallest depth bump worth testing. |
| C2 | `d100_ei20_es5_to180` | 100 | 20 | 5 | 180 | Mid-rung. Doubles induction depth in case `regs__B` closes under longer induction. |
| C3 | `d150_ei30_es10_to300` | 150 | 30 | 10 | 300 | Generous upper bound. Tests whether either gap needs deeper than the mid-rung. |

12 cases × 2 reps × 4 configs = **96 FEC invocations**.

---

## 4. Test cases

Re-uses the picorv32 audit matrix verbatim. 4 modules × {A identical,
B refactor, C mutation} = 12 unique cases. The mutation / refactor
definitions are copied from
[runs/b9_followup_picorv32/scripts/run_followup.py](../b9_followup_picorv32/scripts/run_followup.py)
so the sweep harness is self-contained.

| # | Case | Type | Expected | Notes |
|---|---|---|---|---|
| 1 | `picorv32_regs__A` | unit / real RTL | EQUIVALENT | 1056-cell register file, identical pair |
| 2 | `picorv32_regs__B` | real RTL refactor | EQUIVALENT (or UND) | rename `regs` → `mem` + swap two combinational read assigns |
| 3 | `picorv32_regs__C` | real RTL **negative** | NOT_EQUIVALENT (or UND) | off-by-one address bit |
| 4 | `picorv32_axi_adapter__A` | unit / real RTL | EQUIVALENT | identical |
| 5 | `picorv32_axi_adapter__B` | real RTL refactor | NOT_EQUIVALENT | labeled "defective refactor" in B9 doc — see §6 of [docs/B9_FEC_SOUNDNESS_AUDIT.md](../../docs/B9_FEC_SOUNDNESS_AUDIT.md) |
| 6 | `picorv32_axi_adapter__C` | real RTL **negative** | NOT_EQUIVALENT | OR→AND ack-clear mutation |
| 7 | `picorv32_pcpi_div__A` | unit / real RTL | EQUIVALENT | identical |
| 8 | `picorv32_pcpi_div__B` | real RTL refactor | EQUIVALENT | reset-line reorder |
| 9 | `picorv32_pcpi_div__C` | real RTL **negative** | NOT_EQUIVALENT | off-by-one quotient mask init |
| 10 | `picorv32_pcpi_mul__A` | unit / real RTL | EQUIVALENT | identical |
| 11 | `picorv32_pcpi_mul__B` | real RTL refactor | EQUIVALENT | reset-line reorder |
| 12 | `picorv32_pcpi_mul__C` | real RTL **negative** | NOT_EQUIVALENT | **B9 trigger: MUL/MULH funct3 swap** |

Cases 5, 11, 12 are the load-bearing ones: 5 is an unusual NEQ-expected
refactor; 11 is the closest behaviour-preserving sibling of 12; 12 is
the original B9 false-EQUIVALENT trigger.

---

## 5. Verdict tables — per config

Rep 1 / rep 2 verdicts. ✓ = matches the headline soundness goal
(EQUIVALENT only on identical / behaviour-preserving designs;
NOT_EQUIVALENT or UNDETERMINED on real mutations). ⚠ = drift (rep1
verdict ≠ rep2 verdict). All actuals from
[results/results.json](results/results.json).

### Config C0 — `baseline_d50_ei10_es5_to120`

| Case | rep1 verdict | rep2 verdict | rep1 (s) | rep2 (s) | Stable? | cex extracted? |
|---|---|---|---:|---:|:-:|:-:|
| `picorv32_regs__A`         | equivalent      | equivalent      | 3.6   | 3.8   | ✓ | n/a |
| `picorv32_regs__B`         | undetermined    | undetermined    | 134.5 | 137.4 | ✓ | n/a |
| `picorv32_regs__C`         | not_equivalent  | not_equivalent  | 30.9  | 32.9  | ✓ | yes |
| `picorv32_axi_adapter__A`  | equivalent      | equivalent      | 0.0   | 0.0   | ✓ | n/a |
| `picorv32_axi_adapter__B`  | not_equivalent  | not_equivalent  | 0.2   | 0.3   | ✓ | yes |
| `picorv32_axi_adapter__C`  | not_equivalent  | not_equivalent  | 0.3   | 0.3   | ✓ | yes |
| `picorv32_pcpi_div__A`     | equivalent      | equivalent      | 0.4   | 0.4   | ✓ | n/a |
| `picorv32_pcpi_div__B`     | equivalent      | equivalent      | 0.4   | 0.4   | ✓ | n/a |
| `picorv32_pcpi_div__C`     | not_equivalent  | not_equivalent  | 5.6   | 5.8   | ✓ | yes |
| `picorv32_pcpi_mul__A`     | equivalent      | equivalent      | 0.5   | 0.5   | ✓ | n/a |
| `picorv32_pcpi_mul__B`     | equivalent      | equivalent      | 0.5   | 0.5   | ✓ | n/a |
| **`picorv32_pcpi_mul__C`** | **undetermined** | **undetermined** | 121.1 | 121.1 | ✓ | no — engine had no cex |

### Config C1 — `d75_ei10_es5_to120`

| Case | rep1 verdict | rep2 verdict | rep1 (s) | rep2 (s) | Stable? | cex extracted? |
|---|---|---|---:|---:|:-:|:-:|
| `picorv32_regs__A`         | equivalent      | equivalent      | 3.5   | 3.4   | ✓ | n/a |
| `picorv32_regs__B`         | undetermined    | undetermined    | 370.6 | 430.4 | ✓ | n/a (timeout overshoot — see §9) |
| `picorv32_regs__C`         | not_equivalent  | **undetermined** | 45.7  | 138.0 | ⚠ | rep1 yes, rep2 n/a |
| `picorv32_axi_adapter__A`  | equivalent      | equivalent      | 0.0   | 0.4   | ✓ | n/a |
| `picorv32_axi_adapter__B`  | not_equivalent  | not_equivalent  | 0.3   | 0.4   | ✓ | yes |
| `picorv32_axi_adapter__C`  | not_equivalent  | not_equivalent  | 0.3   | 0.4   | ✓ | yes |
| `picorv32_pcpi_div__A`     | equivalent      | equivalent      | 0.4   | 0.4   | ✓ | n/a |
| `picorv32_pcpi_div__B`     | equivalent      | equivalent      | 0.4   | 0.4   | ✓ | n/a |
| `picorv32_pcpi_div__C`     | not_equivalent  | not_equivalent  | 8.2   | 15.3  | ✓ | yes |
| `picorv32_pcpi_mul__A`     | equivalent      | equivalent      | 0.5   | 0.6   | ✓ | n/a |
| `picorv32_pcpi_mul__B`     | equivalent      | equivalent      | 0.5   | 0.5   | ✓ | n/a |
| **`picorv32_pcpi_mul__C`** | **not_equivalent ✓** | **not_equivalent ✓** | **27.7** | **50.9** | ✓ | **yes — B9 trigger gets its cex** |

### Config C2 — `d100_ei20_es5_to180`

| Case | rep1 verdict | rep2 verdict | rep1 (s) | rep2 (s) | Stable? | cex extracted? |
|---|---|---|---:|---:|:-:|:-:|
| `picorv32_regs__A`         | equivalent      | equivalent      | 4.6   | 3.5   | ✓ | n/a |
| `picorv32_regs__B`         | undetermined    | undetermined    | 204.0 | 204.4 | ✓ | n/a |
| `picorv32_regs__C`         | **undetermined** | not_equivalent  | 202.2 | 102.2 | ⚠ | rep1 n/a, rep2 yes |
| `picorv32_axi_adapter__A`  | equivalent      | equivalent      | 0.2   | 0.0   | ✓ | n/a |
| `picorv32_axi_adapter__B`  | not_equivalent  | not_equivalent  | 0.6   | 0.4   | ✓ | yes |
| `picorv32_axi_adapter__C`  | not_equivalent  | not_equivalent  | 0.7   | 0.4   | ✓ | yes |
| `picorv32_pcpi_div__A`     | equivalent      | equivalent      | 0.9   | 0.4   | ✓ | n/a |
| `picorv32_pcpi_div__B`     | equivalent      | equivalent      | 1.0   | 0.4   | ✓ | n/a |
| `picorv32_pcpi_div__C`     | not_equivalent  | not_equivalent  | 27.4  | 17.9  | ✓ | yes |
| `picorv32_pcpi_mul__A`     | equivalent      | equivalent      | 0.5   | 0.5   | ✓ | n/a |
| `picorv32_pcpi_mul__B`     | equivalent      | equivalent      | 0.5   | 0.5   | ✓ | n/a |
| **`picorv32_pcpi_mul__C`** | **not_equivalent ✓** | **not_equivalent ✓** | 68.6  | 52.3  | ✓ | yes |

### Config C3 — `d150_ei30_es10_to300`

| Case | rep1 verdict | rep2 verdict | rep1 (s) | rep2 (s) | Stable? | cex extracted? |
|---|---|---|---:|---:|:-:|:-:|
| `picorv32_regs__A`         | equivalent      | equivalent      | 3.4   | 3.5   | ✓ | n/a |
| `picorv32_regs__B`         | undetermined    | undetermined    | 346.6 | 345.0 | ✓ | n/a |
| `picorv32_regs__C`         | undetermined    | undetermined    | 336.7 | 334.9 | ✓ | n/a (timed out) |
| `picorv32_axi_adapter__A`  | equivalent      | equivalent      | 0.1   | 0.1   | ✓ | n/a |
| `picorv32_axi_adapter__B`  | not_equivalent  | not_equivalent  | 0.6   | 0.7   | ✓ | yes |
| `picorv32_axi_adapter__C`  | not_equivalent  | not_equivalent  | 0.7   | 0.8   | ✓ | yes |
| `picorv32_pcpi_div__A`     | equivalent      | equivalent      | 0.4   | 0.5   | ✓ | n/a |
| `picorv32_pcpi_div__B`     | equivalent      | equivalent      | 0.4   | 0.5   | ✓ | n/a |
| `picorv32_pcpi_div__C`     | not_equivalent  | not_equivalent  | 27.6  | 31.0  | ✓ | yes |
| `picorv32_pcpi_mul__A`     | equivalent      | equivalent      | 0.5   | 0.5   | ✓ | n/a |
| `picorv32_pcpi_mul__B`     | equivalent      | equivalent      | 0.5   | 0.5   | ✓ | n/a |
| **`picorv32_pcpi_mul__C`** | **not_equivalent ✓** | **not_equivalent ✓** | 64.8  | 62.6  | ✓ | yes |

---

## 6. Headline metrics — per config

From [artifacts/runtime_tradeoffs.csv](artifacts/runtime_tradeoffs.csv)
and `results.json`:

| Config | false_equivalent | undetermined_rate | timeout_rate | verdict_stability | cex_extraction | mean (s) | median (s) | p95 (s) | max (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| C0 baseline_d50 | **0 / 24** | 0.167 | 0.167 | 1.000 | 1.000 | 25.06 | 0.48 | 134.5 | 137.4 |
| C1 d75 | **0 / 24** | 0.125 | 0.125 | 0.917 | 1.000 | 45.81 | 0.50 | 370.6 | 430.4 |
| C2 d100 | **0 / 24** | 0.125 | 0.125 | 0.917 | 1.000 | 37.25 | 0.76 | 204.0 | 204.4 |
| C3 d150 | **0 / 24** | 0.167 | 0.167 | 1.000 | 1.000 | 65.12 | 0.69 | 345.0 | 346.6 |

The seven canonical FEC eval metrics from
[.claude/skills/eval-harness/SKILL.md](../../.claude/skills/eval-harness/SKILL.md),
applied to the recommended config C1 (d75):

| Metric | Value |
|---|---:|
| `false_equivalent_rate` | **0.000** ✓ (release blocker satisfied) |
| `false_not_equivalent_rate` | 0.000 (Case A pairs all proven equivalent) |
| `undetermined_rate` | 0.125 |
| `timeout_rate` | 0.125 |
| `counterexample_quality` (extraction success when NEQ) | 1.000 |
| `reproducibility` (verdict stability rep1 vs rep2) | 0.917 |
| `mean_runtime_s` | 45.81 |
| `p95_runtime_s` | 370.61 |

---

## 7. Expected vs actual outputs

Material discrepancies (i.e. where the actual verdict differs from the
naïve B9-followup expected verdict):

| Case | Config | Expected | Actual | Why this is acceptable |
|---|---|---|---|---|
| `picorv32_pcpi_mul__C` | C0 baseline | not_equivalent | undetermined | The B9 contract — bounded BMC at depth 50 misses the cex; UNDETERMINED is the sound answer. *This is the problem the sweep set out to solve.* |
| `picorv32_pcpi_mul__C` | C1 d75 | not_equivalent | **not_equivalent ✓** | The intended outcome — depth 75 reaches the cex. |
| `picorv32_regs__B` | all configs | equivalent (or UND) | undetermined | Equiv flow can't close memory-array rename; sound. Not a depth problem. |
| `picorv32_axi_adapter__B` | all configs | not_equivalent | not_equivalent | Inherited from B9 audit's "defective refactor" label. |
| `picorv32_regs__C` | C1 d75 rep 2 | not_equivalent | undetermined | Sound — rep 1 found the cex (45.7 s), rep 2 hit the 120 s wrapper budget (138 s wall-clock). Drift, not regression. |
| `picorv32_regs__C` | C2 d100 rep 1 | not_equivalent | undetermined | Symmetric drift the other direction at d100; sound. |

The two regs__C drifts are the only verdict-stability hits; both are
sound (NEQ ↔ UNDETERMINED, never EQUIVALENT).

---

## 8. Failures

None. The full suite of 96 FEC invocations completed without:

- false EQUIVALENT,
- the harness's pre-armed `halted_on_false_equivalent` trip,
- any `ERROR` verdicts,
- any test-case skips.

Both reps of `picorv32_pcpi_mul__C` produced `NOT_EQUIVALENT` with
extracted counterexamples at every `bmc_depth >= 75` configuration.

---

## 9. Soundness analysis

The B9 contract:

> Bounded BMC success NEVER implies forever-equivalence.

is enforced statically in
[shared/formal_equivalence.py](../../shared/formal_equivalence.py)'s
auto branch — a bare miter SAT pass is demoted to UNDETERMINED, no
matter how deep. The sweep is an empirical witness that this static
rule does what it claims at every tested depth:

- `false_equivalent_count` is 0 in all 96 invocations.
- The harness's `halted_on_false_equivalent` guard never tripped.
- `unsafe_configs` is empty in the artifact set.
- The verdict-stability drift on `regs__C` at d75 and d100 is between
  NOT_EQUIVALENT and UNDETERMINED — never to EQUIVALENT, which would
  be the fatal mode.

Soundness regressions are mechanically protected by three layers:

1. **Static control flow** in the engine (demote rule, unchanged by
   this task).
2. **Unit tests** —
   [TestB9DepthBudgetSoundnessInvariant](../../tests/unit/test_formal_equivalence.py#L1478)
   asserts the contract at depths 25, 50, and 100 on a synthetic
   late-divergence design. 8 new B9-depth tests; 140 / 140 unit tests
   green.
3. **This sweep** — checked-in JSON evidence on real picorv32 RTL.

---

## 10. Wall-clock-vs-timeout race (newly discovered)

`timeout_seconds` is documented as the SAT solver budget but is not
strictly enforced as a wall-clock bound. Concrete overshoot rows
(`runtime_s` vs `timeout_seconds`):

| Case | Config | timeout_s | wall-clock (s) | overshoot |
|---|---|---:|---:|---:|
| `regs__B` rep 1 | C1 d75 | 120 | 370.6 | **3.1×** |
| `regs__B` rep 2 | C1 d75 | 120 | 430.4 | **3.6×** |
| `regs__C` rep 2 | C1 d75 | 120 | 138.0 | 1.15× |
| `regs__B` rep 1 | C2 d100 | 180 | 204.0 | 1.13× |
| `regs__B` rep 2 | C2 d100 | 180 | 204.4 | 1.14× |
| `regs__C` rep 1 | C2 d100 | 180 | 202.2 | 1.12× |
| `regs__B` rep 1 | C3 d150 | 300 | 346.6 | 1.16× |
| `regs__B` rep 2 | C3 d150 | 300 | 345.0 | 1.15× |
| `regs__C` rep 1 | C3 d150 | 300 | 336.7 | 1.12× |
| `regs__C` rep 2 | C3 d150 | 300 | 334.9 | 1.12× |

The overshoot pattern is concentrated on `picorv32_regs__B` and
`picorv32_regs__C` (the cases the equiv flow cannot close), and grows
with `bmc_depth`. The verdict in every overshoot case was
`UNDETERMINED` (sound), so this is **not a soundness issue** — but it
is a CI-budget issue. The next task should address it before raising
the public-facing default.

Likely cause: the engine runs `equiv_flow` and `miter_flow` as
*separate* Yosys subprocesses, each with its own `subprocess.run(
timeout=timeout_seconds)` — so the total wall-clock can be up to 2×
`timeout_seconds`. The further overshoot above 2× suggests SIGTERM
delivery is not immediately honoured by the long-running SAT process,
or the harness is measuring `t0-now` against the FEC API call (which
includes both subprocess invocations and Python overhead).

---

## 11. Recommendation

**Land `bmc_depth=75` as the engine default**, leave the other knobs
where they are.

- B9 contract: preserved (sweep evidence + unit test invariants at
  multiple depths).
- Headline: `picorv32_pcpi_mul__C` flips from UNDETERMINED to
  NOT_EQUIVALENT with a counterexample — the user-facing deliverable
  hardware reviewers actually need.
- UNDETERMINED rate: 16.7 % → 12.5 % (strict improvement).
- Runtime: median almost identical (0.48 s → 0.50 s); p95 worse only
  on the timeout-overshoot cases (which are independently broken).
- Reproducibility: drops from 1.000 to 0.917 on one case. Sound
  either way. The drift case is a candidate for a follow-up retry-on-
  drift policy.

**Do NOT raise to d100 or d150 yet.** d100 has the same UNDETERMINED
rate as d75 and the same drift case; d150 is slower for no
verdict-quality gain (`regs__C` stably timeouts at d150 — worse than
the d100 drift).

**Do NOT touch `equiv_induct_depth` or `equiv_simple_seq` defaults yet.**
Neither helped `regs__B`; both are useful exposed knobs for callers
to set per-design when a specific case warrants it.

---

## 12. Critical-case progression table

How the four "real mutations" answer the question
*"does any safe configuration convert UNDETERMINED to NOT_EQUIVALENT?"*

| Case | C0 d50 | C1 d75 | C2 d100 | C3 d150 |
|---|---|---|---|---|
| `picorv32_regs__C` | NOT_EQ (30.9 s) | NOT_EQ / UND **drift** | UND / NOT_EQ **drift** | UND / UND |
| `picorv32_axi_adapter__C` | NOT_EQ (0.3 s) | NOT_EQ (0.3 s) | NOT_EQ (0.7 s) | NOT_EQ (0.7 s) |
| `picorv32_pcpi_div__C` | NOT_EQ (5.6 s) | NOT_EQ (8.2 s) | NOT_EQ (27.4 s) | NOT_EQ (27.6 s) |
| **`picorv32_pcpi_mul__C`** | **UND (121 s)** | **NOT_EQ ✓ (27.7 s)** | **NOT_EQ ✓ (68.6 s)** | **NOT_EQ ✓ (64.8 s)** |

`picorv32_pcpi_mul__C` is the only case that *needs* the depth bump.
Every other mutation was already getting a counterexample at d50;
deeper BMC sometimes makes them slower without changing the verdict.

---

## 13. OSS GitHub Action readiness impact

| Question | Status today |
|---|---|
| Does the engine return a false `EQUIVALENT` on real RTL? | **No.** 0 / 96 invocations across the sweep. |
| Can the engine surface a counterexample for the B9 trigger? | **Yes**, at `bmc_depth >= 75`. |
| Is the engine's wall-clock bounded by the user's `timeout_seconds`? | **No** — up to 3× overshoot on cases the equiv flow cannot close. **This is the blocker before the OSS Action launches with d75 as default.** |
| Are the OSS-Action-facing verdicts (`EQUIVALENT` / `NOT_EQUIVALENT` / `UNDETERMINED`) verdict-stable across reps? | **At d75: 11 / 12 = 91.7 %.** Not yet 100 %. The one drift case is sound either way. |
| Are counterexamples re-simulatable? | Not measured here. CEX extraction succeeds 100 %; the parser still does not localise specific output bits (`differing_outputs=[]` in all 5 NEQ cases at d75). This was previously flagged in [runs/b9_followup_picorv32/](../b9_followup_picorv32/RESULTS.md) §11. |

**Headline:** sound enough to land in the engine; not yet polished
enough to be the public-facing OSS default until timeout enforcement
is fixed.

---

## 14. Metrics (canonical citation: [results/results.json](results/results.json))

Per the [eval-harness skill JSON schema](../../.claude/skills/eval-harness/SKILL.md),
recommended config (C1 d75):

| Metric | Value |
|---|---:|
| `false_equivalent_rate` | 0.000 |
| `false_not_equivalent_rate` | 0.000 |
| `undetermined_rate` | 0.125 |
| `timeout_rate` | 0.125 |
| `cex_extraction_success_rate` | 1.000 |
| `reproducibility` (verdict-level) | 0.917 |
| `mean_runtime_s` | 45.807 |
| `p95_runtime_s` | 370.608 |

---

## 15. Claim boundaries

Full details in [artifacts/claim_boundaries.md](artifacts/claim_boundaries.md).

**What works.** The B9 contract holds at every tested config. Depth 75
is a strict improvement on the headline metric without any soundness
risk. CEX extraction is 100 %.

**What does not work.** Wall-clock vs `timeout_seconds` is not
strictly enforced. `regs__C` drifts NEQ ↔ UND at d75 and d100.
`regs__B` is closed by no configuration in the sweep — it is a
memory-abstraction problem, not a depth problem.

**What is unknown.** Whether the drift is a wall-clock race or a
solver-state sensitivity. Whether the depth-vs-runtime growth on
unsuccessful SAT (3× at d75 on regs__B) is benign. Whether the
conclusions hold on RTL outside the picorv32 audit matrix.

---

## 16. Blockers

None for landing the engine change. The drift case and the timeout
overshoot are tracked as separate followups in the next-recommended-
task list; neither is a soundness issue.

---

## 17. Remaining risks

| Risk | Severity | Mitigation in this sweep | Open work |
|---|---|---|---|
| B9 contract regresses on a later engine change | release-blocker | 8 new B9-depth unit tests + this sweep are now CI candidates | wire `false_equivalent_count` into a guardrail check (Phase 5) |
| Higher depth widens the wall-clock-vs-timeout overshoot | medium | quantified to 3× max; bounded to UNDETERMINED verdicts | strict timeout enforcement (next prompt) |
| `regs__C` verdict drift at d75 / d100 | medium | sound (NEQ ↔ UND, never EQ); reproducibility-rate dip captured in metrics | retry-on-drift policy or stricter SAT timeout |
| `regs__B` non-closure | medium (UX, not soundness) | flagged; no depth helps | B7 memory abstraction (Phase 1+) |

---

## 18. Exact next recommended task

Headline: **strict wall-clock budget enforcement + the d75 default
upgrade as one atomic change**, so the engine's verdict-vs-runtime
behaviour at the recommended default is honest about CI cost.

The exact next Claude Code prompt is in
[prompts/next_prompt.md](prompts/next_prompt.md).

---

## 19. Product-readiness verdict

The sweep itself: **product-ready as a B9 depth-tuning regression
check.** Checked-in `results.json`, deterministic harness, 8 new unit
tests, all eight required eval metrics, explicit claim boundaries,
this RESULTS.md.

The recommended engine default change (d50 → d75): **product-ready to
land in the engine**, conditional on the followup that strictly
enforces wall-clock budget before the *public* default is raised
through the OSS Action.

The engine on picorv32 end-to-end at the new default: **not yet
product-ready as the OSS Action default** — the wall-clock overshoot,
one drift case, and `regs__B` non-closure are open. Each has a
specific named followup; none is a soundness defect.

---

## 20. File index for this task

```
runs/b9_depth_budget_tuning/
├── RESULTS.md                                  (this file)
├── rtl/                                         (4 picorv32 modules)
├── scripts/
│   └── run_tuning.py
├── logs/
│   ├── 00_run_tuning_console.log
│   └── <config>__<case>__r{1,2}.yosys{.log,_script.ys}     (96 logs + 96 scripts)
├── results/
│   └── results.json
├── artifacts/
│   ├── tuning_matrix.csv
│   ├── runtime_tradeoffs.csv
│   ├── cex_depths.csv
│   ├── safe_configs.csv
│   ├── unsafe_configs.csv
│   └── claim_boundaries.md
└── prompts/
    └── next_prompt.md
```

Files changed in this task (outside the run dir):

| File | Change |
|---|---|
| [shared/formal_equivalence.py](../../shared/formal_equivalence.py) | Added `bmc_depth`, `equiv_induct_depth`, `equiv_simple_seq` parameters to `formal_equivalence_check`. Plumbed through `_run_equiv_flow` / `_run_miter_flow` / `_build_equiv_script` / `_build_miter_script`. Updated three B9-demote-to-UNDETERMINED messages to reference the actual depth used. **The B9 contract control flow is unchanged.** |
| [tests/unit/test_formal_equivalence.py](../../tests/unit/test_formal_equivalence.py) | Added `TestB9DepthBudgetTuningPlumbing` (5 pure-Python plumbing tests) and `TestB9DepthBudgetSoundnessInvariant` (3 Yosys-backed soundness invariants at depths 25, 50, 100). |
| [docs/B9_FEC_SOUNDNESS_AUDIT.md](../../docs/B9_FEC_SOUNDNESS_AUDIT.md) | Appended a short "B9 depth-budget tuning follow-up" section per the task brief. |
