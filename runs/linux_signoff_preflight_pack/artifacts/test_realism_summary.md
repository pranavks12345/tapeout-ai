# Test Realism Summary — linux_signoff_preflight_pack

Anchored in [docs/TEST_REALISM_STANDARD.md](../../../docs/TEST_REALISM_STANDARD.md).

## Surface & task kind

- **Surface.** Verification / signoff preparation. No production
  code modified.
- **Task kind.** `docs` — this is a setup-tooling + documentation
  pack. Per docs/TEST_REALISM_STANDARD.md §6 worked-example D,
  F-class realism checks are waived for `task_kind=docs`.

## What was tested

| Category | Count | Where |
|---|---:|---|
| `real` | 1 | `scripts/check_signoff_env.py` executed against this REAL macOS host (Darwin / arm64 / Docker installed / OpenLane image pulled / Sky130 PDK present). |
| `artifact_inspection` | 1 | Verified the resulting `artifacts/tool_availability.json` matches the probed reality (correct tool/PDK/env-var flags, verdict=PARTIAL with accurate verdict_reason). |
| `reproducibility` | 1 | The probe is deterministic on a given host. Re-running `check_signoff_env.py` on the same host produces the same JSON (modulo no timestamps in the output). |
| `toy_unit` / `synthetic` / `real_subset` / `negative` / `mutation` / `regression` | 0 | N/A — this is a docs / setup task with one real host probe. |

## Rule-by-rule check

| Rule | Status | Note |
|---|---|---|
| R1 — real fixtures required for product-ready | N/A | product_ready NOT claimed at the broad level. |
| R2 — behaviour-changing surface needs negatives | N/A | task_kind=docs; no behaviour changed. |
| R3 — proof / FEC / repair surface needs mutations | N/A | Not a proof surface. |
| R4 — synthetic must not dominate real | ✓ | synthetic=0 ≤ real=1. |
| R5 — reproducibility ≥ 1 run for product-ready | ✓ | Probe is deterministic on a given host. |
| R8 — artifact-producing surface needs artifact_inspection | ✓ | 1 artifact_inspection check. |

## What is NOT measured

- Whether `linux_sign_off_validation` actually succeeds on a Linux
  x86_64 host. That is the explicit scope of the NEXT task.
- Whether the OpenLane image's Magic / netgen binaries produce
  correct DRC / LVS verdicts on real designs. The `--probe-image`
  flag verifies they're PRESENT inside the image; verifying they
  RUN correctly is a job for `linux_sign_off_validation`.
- Performance on other macOS arm64 hosts. Each host gets its own
  probe; PARTIAL is the verdict on THIS host's measured Docker
  behavior, not a generalization.

## Honest verdict on the realism gate

PASS — `task_kind=docs` exemption applies; the one real probe is
honest, the artifact_inspection check matches reality, and the
reproducibility property is intrinsic to the probe's design (pure
read-only inspection of host state).

`product_ready_claimed=false` is the only consistent verdict for
a preflight pack: it verifies the host is capable of running
signoff but does NOT itself perform any signoff. The follow-up
task is what gates broad product-readiness.
