# Required tools — linux_sign_off_validation

This file is the canonical machine-checkable list of every tool,
env var, and file the Stage 4 signoff path needs. It is generated
by inspecting `agents/stage4_physical/*` + `core/pdk_config.py` —
not by guessing.

**Key finding.** Magic / netgen / OpenROAD run **inside the Docker
image `efabless/openlane:latest`** — they are NOT host-side
binaries. The host needs Docker + the image + the PDK on disk;
that's it.

## Host-side hard requirements

| Tool | Required? | Source of requirement |
|---|---|---|
| `docker` | YES | `agents/stage4_physical/{drc_agent,lvs_agent,openroad_client}.py` — all shell out via `docker run`. |
| `python3` ≥ 3.10 | YES | The pipeline itself. |
| `yosys` (host) | YES | Foundation + Stage 1 lint + Stage 3 synth use host yosys (not the Docker one). |
| `iverilog` | YES | Stage 2 simulation. |
| `verilator` | YES | Stage 2 coverage. |

## Host-side optional

| Tool | Used by | Notes |
|---|---|---|
| `sv2v` | rtl-intake | Only if the input is SystemVerilog. |
| OpenSTA (host build) | Stage 3 timing | Stage 3 falls back to Docker if absent. |
| klayout | (manual GDS viewing) | Not invoked by the pipeline. |

## NOT required on host

| Tool | Why not |
|---|---|
| `magic` | `agents/stage4_physical/drc_agent.py` runs Magic inside `efabless/openlane:latest`. |
| `netgen` | `agents/stage4_physical/lvs_agent.py` runs netgen inside the same image. |
| `openroad` (binary) | `agents/stage4_physical/openroad_client.py` always uses the Docker image. |

## Docker image expectations

| Image | Tag | Source of requirement |
|---|---|---|
| `efabless/openlane:latest` | latest (or pin to `2024.05.01` for reproducibility) | `core/pdk_config.py::_sky130hd()` sets `docker_image="efabless/openlane:latest"`. |

The image MUST contain, on the container PATH:
- `yosys`
- `openroad`
- `magic`
- `netgen`
- bash + standard GNU utils

Verify via `scripts/linux_signoff_preflight.sh --smoke` or directly:

```bash
docker run --rm --entrypoint sh efabless/openlane:latest -c '
    for t in yosys openroad magic netgen; do
        command -v $t || echo "$t: MISSING"
    done'
```

## Environment variables

| Variable | Required? | Effect |
|---|---|---|
| `PDK_ROOT` | YES (strongly recommended) | Read by `PDKConfig.find_pdk_root()` — points at the directory CONTAINING `sky130A/`. Default fallbacks: `~/.volare`, `~/pdk`, `~/rtl-autopilot/pdk`, `/opt/pdk`. |
| `OPENLANE_ROOT` | NO | The pipeline does not consult it; the OpenLane image is self-contained. |
| `ANTHROPIC_API_KEY` | YES (for AI agents) | Used by `shared/config.py`. |
| `PD_NEO4J_*` / `NEO4J_*` | NO | Stage 4 KG is optional. |

## PDK files (Sky130A)

All paths are relative to `$PDK_ROOT/sky130A/`. The Stage 4 agents
mount `$PDK_ROOT → /pdk` in the container, so these become
`/pdk/sky130A/<rest>` inside Docker.

| Path | Source of requirement |
|---|---|
| `libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib` | `core/pdk_config.py::_sky130hd` |
| `libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef` | same |
| `libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef` | same |
| `libs.tech/magic/sky130A.tech` | `agents/stage4_physical/drc_agent.py::_run_magic_drc` |
| `libs.tech/magic/sky130A.magicrc` | same |
| `libs.tech/netgen/sky130A_setup.tcl` | `agents/stage4_physical/lvs_agent.py::_run_netgen` |

Install via `pip3 install volare` → `volare enable --pdk sky130 <commit>`.

## Sanity-check one-liner

```bash
python3 scripts/check_signoff_env.py
# Verdict: PASS = ready; PARTIAL = some caveats; FAIL = fix needed.
```
