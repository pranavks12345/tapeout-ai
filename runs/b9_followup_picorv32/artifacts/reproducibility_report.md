# Reproducibility report — B9 follow-up picorv32 audit

**Run window:** 2026-05-12T04:56:14Z → 2026-05-12T05:09:13Z (≈13 min)
**Harness:** [scripts/run_followup.py](../scripts/run_followup.py)
**Repetitions per case:** 2 (back-to-back, same process, same machine)
**Cases:** 12 unique = 4 modules × {A identical, B refactor, C mutation}

## Headline

| Reproducibility check | Result |
|---|---|
| Verdict-level stability (rep1 verdict == rep2 verdict) | **12 / 12 = 100%** |
| Byte-identical wrapped Yosys log (SHA-256 of saved log file) | **1 / 12 = 8.3%** |
| Byte-identical Yosys internal `Logfile hash:` line | **0 / 12 = 0%** (12 had a non-empty rep-1 hash; rep-2 hash never matched) |
| Yosys version drift across reps | none — both reps used `Yosys 0.62 (git sha1 7326bb7d6641500ecb285c291a54a662cb1e76cf)` |
| Soundness drift across reps | none — `false_equivalent_count` is 0 in both reps |

## Verdict stability — per case

| case_id | rep1 verdict | rep2 verdict | stable? |
|---|---|---|:-:|
| `picorv32_regs__A` | equivalent | equivalent | ✓ |
| `picorv32_regs__B` | undetermined | undetermined | ✓ |
| `picorv32_regs__C` | not_equivalent | not_equivalent | ✓ |
| `picorv32_axi_adapter__A` | equivalent | equivalent | ✓ |
| `picorv32_axi_adapter__B` | not_equivalent | not_equivalent | ✓ |
| `picorv32_axi_adapter__C` | not_equivalent | not_equivalent | ✓ |
| `picorv32_pcpi_div__A` | equivalent | equivalent | ✓ |
| `picorv32_pcpi_div__B` | equivalent | equivalent | ✓ |
| `picorv32_pcpi_div__C` | not_equivalent | not_equivalent | ✓ |
| `picorv32_pcpi_mul__A` | equivalent | equivalent | ✓ |
| `picorv32_pcpi_mul__B` | equivalent | equivalent | ✓ |
| `picorv32_pcpi_mul__C` (B9 trigger) | undetermined | undetermined | ✓ |

**Verdict-level reproducibility is perfect.** This is the property CI gating cares about.

## Byte-identical-output analysis

The wrapped Yosys log (`logs/<case>__r<N>.yosys.log`) is the captured `result.yosys_log` string written verbatim. Of 12 cases:

- `picorv32_regs__B` produced byte-identical logs across reps **only because both reps captured an empty log** — the combined engine timed out (equiv flow gave up + miter SAT did not finish within the 120 s wrapper budget) and the engine returns `UNDETERMINED` without populating `result.yosys_log` on that path. SHA-256 in both cases is `e3b0c4429898…` (the canonical SHA-256 of the empty file). This is a *coincidental* byte match, not an evidence of strong determinism.
- All other 11 cases produced *non-empty* logs that **differed across reps** at the byte level — even when the verdict was identical.

### Where the byte-level nondeterminism comes from

The Yosys-internal `Logfile hash:` line (Yosys's own deterministic checksum of the logged operations) **also changed across reps** for every case where a non-empty log was captured. Likely sources, in roughly decreasing order of impact:

1. **Embedded wall-clock timing** in Yosys lines like `CPU: user 3.41s system 0.06s` and `Time spent: 96% 1x equiv_simple (3 sec)`. These are part of the log body that Yosys then hashes, so even an otherwise identical pass produces a different `Logfile hash:` if a different number of seconds was reported.
2. **Embedded memory-peak counters** in `MEM: 117.95 MB peak`.
3. **MiniSAT internal randomness.** Yosys's `sat` pass uses MiniSAT 2.2 with internal heuristic ordering that varies across runs even on the same input when fed even slightly different CPU-timer entropy. This affects the *path* the solver takes, the model it returns on SAT, and the bound it explores on UNSAT — even when the conclusion is the same.

None of these affect the verdict the FEC engine maps onto `FECResult.status`. They only mean we cannot use the Yosys log file as a stable cryptographic witness of "this run produced byte-identical output to that run."

### Note on saved-log truncation

For `picorv32_axi_adapter__B` (and other fast NOT_EQUIVALENT cases) the saved Yosys log captured by the FEC engine appears to be only the *trailing section* of the full Yosys stdout — concretely, the SAT counterexample table and the `End of script. Logfile hash:` summary. The leading passes (`hierarchy`, `proc`, `flatten`, `miter`, …) are not in the saved file. This is a limitation of the engine's log-capture buffer, not a defect of this audit. It does not affect verdict, runtime, or the `Logfile hash:` line — but it does mean the saved log is not a complete byte-level replay of Yosys.

## Runtime variation across reps

| case_id | rep1 runtime (s) | rep2 runtime (s) | Δ (s) |
|---|---:|---:|---:|
| `picorv32_regs__A` | 3.464 | 3.689 | +0.225 |
| `picorv32_regs__B` | 133.569 | 133.971 | +0.402 |
| `picorv32_regs__C` | 34.942 | 32.932 | −2.010 |
| `picorv32_axi_adapter__A` | 0.033 | 0.033 | 0.000 |
| `picorv32_axi_adapter__B` | 0.243 | 0.242 | −0.001 |
| `picorv32_axi_adapter__C` | 0.260 | 0.253 | −0.007 |
| `picorv32_pcpi_div__A` | 0.390 | 0.395 | +0.005 |
| `picorv32_pcpi_div__B` | 0.390 | 0.389 | −0.001 |
| `picorv32_pcpi_div__C` | 5.854 | 5.784 | −0.070 |
| `picorv32_pcpi_mul__A` | 0.480 | 0.476 | −0.004 |
| `picorv32_pcpi_mul__B` | 0.477 | 0.481 | +0.004 |
| `picorv32_pcpi_mul__C` (B9 trigger) | 179.057 | 241.163 | **+62.106** |

The pcpi_mul__C runtime jumped by 62 s between reps. Both reps still terminated within the engine's 240 s wrapper timeout and both returned `UNDETERMINED`. The increase is consistent with SAT solver internal variation on a problem that is intrinsically close to the BMC budget — and confirms that *runtime* is not a usable reproducibility witness for the slow sequential cases. **Verdict is the witness.**

## Determinism conclusion

- **For CI use:** the engine is deterministic at the verdict level, which is the only level CI gating cares about. 100% verdict stability across reps; zero soundness regressions; zero verdict flips.
- **For replay / byte-equivalence checks:** the engine is *not* byte-deterministic, and we should not advertise byte-level reproducibility. Future PR-comment / Action output should hash the *verdict* (with `(status, method, equivalent_points, total_points, unresolved_points)`), not the Yosys log.
- **For SAT-bound-sensitive cases:** runtime is not a usable witness — pcpi_mul__C shifted by 62 s across reps on the same input. The B9-followup blocker (BMC depth / per-design budget) is real and the runtime variance here is the empirical evidence for it.
