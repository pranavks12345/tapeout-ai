# toolchain_validation_prompt.md — `toolchain_smoke_v1`

Runs in parallel with the contract-lock task (uses a separate worktree per [docs/PARALLEL_WORKFLOW.md](../../../docs/PARALLEL_WORKFLOW.md)).

## Prompt to paste into the next Claude Code session

> You are continuing the RTL-AUTOPILOT reset. Read [docs/TOOLCHAIN_PLAN.md](../../../docs/TOOLCHAIN_PLAN.md), [.claude/skills/toolchain-research/SKILL.md](../../../.claude/skills/toolchain-research/SKILL.md), [foundation/tool_integration.py](../../../foundation/tool_integration.py) first.
>
> Task: **`toolchain_smoke_v1`**. Goal: a single pre-flight + smoke test that validates every external tool the pipeline shells out to is callable, with the right version, in this environment. Failure surfaces a single human-readable message.
>
> Allowed files:
> - `tools.yaml` (NEW) — version pins for yosys, iverilog, verilator, sv2v, docker, openroad (image tag), magic (image tag), netgen (image tag), Python.
> - `scripts/preflight.py` (NEW) — reads `tools.yaml`, asserts each tool. Returns 0 on green; non-zero with a list of missing.
> - `tests/integration/test_toolchain_smoke.py` (NEW) — pytest wrapper that runs preflight.
> - `runs/toolchain_smoke_v1/**`
>
> Forbidden:
> - Adopting any new orchestrator / framework.
> - Modifying `cli.py` flow.
> - Modifying `core/pdk_config.py` beyond version pin notes.
>
> Method:
> 1. `tools.yaml` — minimum versions + (where applicable) Docker image digests.
> 2. `scripts/preflight.py` — subprocess + parse `--version` per tool; for Docker tools, `docker pull <image>:<tag>` + `docker run --rm <image> --version`.
> 3. Pytest wrapper.
> 4. Cache results into `runs/<task>/artifacts/preflight.json`.
>
> Evidence:
> - Smoke: all tools green on the dev machine.
> - Negative: rename `yosys` temporarily → preflight returns non-zero with the missing tool's name.
> - Cost: zero LLM calls.
>
> Done: `python scripts/preflight.py` exits 0 (when tools installed); exits non-zero with helpful list (when not); test asserts both behaviors via mocking.

## Why this task

- Future pipeline runs assume tools exist. Pre-flight catches drift early.
- Documents which Docker images we actually use (reproducibility).
- Foundation for `devcontainer_reproducibility` (week 13).
