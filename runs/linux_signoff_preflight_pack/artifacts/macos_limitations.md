# macOS limitations for Stage 4 signoff

## Summary

On the macOS arm64 (Apple Silicon) host that produced this
preflight pack, `scripts/linux_signoff_preflight.sh` returns
**FINAL: PARTIAL** (exit code 2). The pipeline's Stage 4 agents
run Magic / netgen / OpenROAD inside `efabless/openlane:latest`,
which is an x86_64 Linux image. Docker Desktop on Apple Silicon
runs it via QEMU emulation. **The pipeline is not architecturally
blocked — performance is the blocker.**

Concrete observations from prior tasks on this host:

| Task | Observation |
|---|---|
| `end_to_end_real_corpus_validation` | OpenROAD synth on a single tiny FSM (`top_module` from `2012_q2b.v`, ~10 cells) exceeded a 540s wall-clock budget at Stage 4. |
| `stage2_testbench_gen_fix` postfix re-run | Stage 1+2+3+Timing on the same FSM completed in ~175s with Stage 4 stubbed. Stage 4 alone hits the same wall on every retry. |
| Probe inside `efabless/openlane:latest` | A simple `docker run --rm efabless/openlane:latest sh -c 'echo hi'` took >25 minutes to start (and was killed). Multiple stuck containers accumulated across sessions. |

## What this means concretely

| Workload | macOS arm64 verdict |
|---|---|
| Probe `tool_availability.json` (no Docker run) | works in <2s — captured here |
| Single `docker run --rm efabless/openlane:latest <cmd>` | minutes to start |
| `magic -dnull` on a tiny GDS | minutes |
| OpenROAD synth+PnR on a 10-cell FSM | >> 10 minutes per module |
| Broad signoff on 10 modules | impractical — multi-hour wall-clock with frequent stalls |
| Linux x86_64 host (cloud VM) | minutes per module; broad signoff in hours |

## Why arm64 native binaries won't help here

You could `brew install magic netgen` (assuming arm64 builds exist
and are reliable — both are sparse on arm64), but the Stage 4
agents DON'T call them on the host. They always shell out via
`docker run`. So native macOS Magic/netgen would sit unused.

Re-routing the agents to use host-native magic/netgen on macOS
would require modifying `agents/stage4_physical/{drc_agent,
lvs_agent}.py` — which is in this task's **forbidden** files. The
production pipeline must stay portable; the right answer is to run
on a host where the production pipeline already works well —
Linux x86_64.

## What's safe to do on macOS

- Run Phase 1 (Foundation + Stage 1 healing + Stage 1 FEC gate).
- Run Stage 2 (sim + coverage; iverilog+verilator are native on
  Apple Silicon).
- Run Stage 3 (Yosys synth + Stage 3 FEC gate; yosys is native).
- Drive the orchestrator with `--no-pnr` or by stubbing
  `_run_stage4` (validation tasks only — NOT production).
- Inspect/edit/test all non-Stage-4 code.

## What's NOT safe to claim from macOS

- `broad_product_ready=True` — sign-off requires Magic + netgen
  running on real netlists; that hasn't happened.
- `drc_verified_by_magic=True` — the Stage 4 typed surface
  explicitly refuses PASS on the macOS-shortcut path
  (regression contract from `stage4_typed_contract_migration`).
- Module-by-module GDS sign-off — even a single module takes
  longer than the OpenLane image startup overhead.

## Recommended path

Run `linux_sign_off_validation` on:

- a personal Linux x86_64 box (Intel/AMD desktop or workstation), or
- a cloud VM: AWS `c6i.xlarge` (4 vCPU / 8 GB), GCP `c2-standard-4`,
  Azure `Standard_D4s_v3`, or any Ubuntu 22.04 LTS image with at
  least 4 vCPU and 16 GB RAM.

The setup instructions in `docs/LINUX_SIGNOFF_SETUP.md` are
deterministic on a fresh Ubuntu 22.04 box. Expected wall-clock
budget for ≥10-module signoff is 1–3 hours.
