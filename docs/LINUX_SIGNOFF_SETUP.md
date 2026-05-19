# LINUX_SIGNOFF_SETUP.md

How to set up a Linux host so `linux_sign_off_validation` can run
real Magic DRC + netgen LVS + OpenROAD PnR on the TapeOut AI
pipeline.

Anchored in:
- `agents/stage4_physical/drc_agent.py` — Magic invocation (Docker)
- `agents/stage4_physical/lvs_agent.py` — netgen invocation (Docker)
- `agents/stage4_physical/openroad_client.py` — OpenROAD invocation (Docker)
- `core/pdk_config.py` — PDK paths + Docker image selection
- `runs/linux_signoff_preflight_pack/` — the verification harness
- `runs/end_to_end_real_corpus_validation/RESULTS.md` — the gap
  this setup closes

---

## TL;DR

```bash
# On a fresh Ubuntu 22.04 x86_64 box
sudo apt update && sudo apt install -y docker.io python3-pip git \
                                       iverilog verilator yosys
sudo usermod -aG docker $USER && newgrp docker
docker pull efabless/openlane:latest

# Sky130 PDK via volare
pip3 install --user volare
mkdir -p ~/.volare
volare enable --pdk sky130 dd7771c384ed36b91a25e9f8b314355fc26561be   # commit known to work
export PDK_ROOT=$HOME/.volare

# Verify
git clone <repo> && cd rtl-autopilot
bash scripts/linux_signoff_preflight.sh --smoke
# Expect: FINAL: PASS  (rc=0)

# Then run the actual signoff validation
# (this is the next task — see runs/linux_signoff_preflight_pack/prompts/next_prompt.md)
```

---

## 1. Required OS

| Requirement | Value |
|---|---|
| OS | Ubuntu 22.04 LTS (recommended) or 24.04 LTS |
| Architecture | **x86_64** required for OpenLane image at native speed |
| Kernel | 5.15+ |
| RAM | ≥ 8 GB (16 GB recommended for ≥10-module signoff runs) |
| Disk | ≥ 20 GB free (Docker image ~5 GB; PDK ~3 GB; per-module work dirs ~200 MB) |

**arm64 / aarch64 hosts (e.g. Apple Silicon, Graviton): NOT
supported for broad signoff.** The OpenLane image is x86 and
Docker emulation makes per-module runs take 10× longer.
`linux_signoff_preflight.sh` will return PARTIAL on arm64 by
design.

---

## 2. Required host tools

The only HARD host requirement is **Docker**. Stage 4 runs Magic,
netgen, and OpenROAD inside `efabless/openlane:latest`, so the host
does not need native Linux binaries for those sign-off tools.

| Tool | Required on host? | Why |
|---|---|---|
| **docker** | **YES** | Stage 4 agents shell out via `docker run`. |
| python3 (3.10+) | YES | The pipeline runs in Python. |
| git | YES | Clone the repo. |
| **yosys** | YES | Foundation + Stage 1 lint + Stage 3 synth use the host yosys (NOT the Docker one). |
| **iverilog** | YES | Stage 2 simulation (host-side). |
| **verilator** | YES | Stage 2 coverage (host-side). |
| sv2v | optional | SystemVerilog → Verilog conversion if you have SV input. |
| OpenSTA (host build) | optional | Stage 3 timing path can use host OpenSTA if installed; otherwise Docker. |
| magic | **NO** | Runs inside `efabless/openlane:latest`. |
| netgen | **NO** | Runs inside `efabless/openlane:latest`. |
| openroad | **NO** | Runs inside `efabless/openlane:latest`. |
| klayout | optional | For GDS viewing; not used by the pipeline directly. |

Install on Ubuntu:

```bash
sudo apt update
sudo apt install -y docker.io python3-pip git \
                    iverilog verilator yosys
sudo usermod -aG docker $USER
newgrp docker          # or log out + back in
# Verify:
docker run --rm hello-world
python3 --version      # must be ≥ 3.10
yosys -V
iverilog -V
verilator -V
```

Optional: install sv2v from binaries
(https://github.com/zachjs/sv2v/releases) or via Haskell stack.

---

## 3. Required environment variables

| Variable | Required? | Value |
|---|---|---|
| **PDK_ROOT** | YES (strongly recommended) | Directory CONTAINING `sky130A/`. The Stage 4 agents read this to mount the PDK into the OpenLane container. Default fallback locations: `~/.volare`, `~/pdk`, `~/rtl-autopilot/pdk`, `/opt/pdk` — but setting `PDK_ROOT` explicitly is safer. |
| OPENLANE_ROOT | NO | The pipeline does not read this; the OpenLane image bundles its own internals. Set only if you run the OpenLane CLI separately. |
| ANTHROPIC_API_KEY | YES (for the AI agents) | Used by `shared/config.py` for testbench generation, healer recommendations, etc. Set in `.env` or shell profile. |
| PD_NEO4J_* / NEO4J_* | NO | Only if you wire the Stage 4 KG; optional. |

Recommended `~/.bashrc` snippet:

```bash
export PDK_ROOT=$HOME/.volare
export ANTHROPIC_API_KEY="sk-ant-..."
```

---

## 4. Docker image expectations

The pipeline pins **`efabless/openlane:latest`** (configured in
`core/pdk_config.py`). It must contain:

- `yosys` (synthesis)
- `openroad` (PnR + STA)
- `magic` (sign-off DRC + GDS streaming)
- `netgen` (LVS comparison)
- bash, common GNU utils

Pull and verify:

```bash
docker pull efabless/openlane:latest

# Peek inside (slow on macOS arm64; fast on Linux x86_64):
docker run --rm --entrypoint sh efabless/openlane:latest -c '
    for t in yosys openroad magic netgen klayout sta; do
        command -v $t && echo "$t: ok" || echo "$t: MISSING"
    done'
```

If any of {yosys, openroad, magic, netgen} report MISSING, the
image is broken or out-of-date — re-pull or pin to a known-good
tag (e.g. `efabless/openlane:2024.05.01`).

---

## 5. PDK setup (Sky130)

The TapeOut AI pipeline reads:

```
$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef
$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef
$PDK_ROOT/sky130A/libs.tech/magic/sky130A.tech
$PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc
$PDK_ROOT/sky130A/libs.tech/netgen/sky130A_setup.tcl
```

Install via `volare`:

```bash
pip3 install --user volare
volare --version

# Pin to a commit (recommended for reproducibility)
volare enable --pdk sky130 dd7771c384ed36b91a25e9f8b314355fc26561be

# Or grab the latest open_pdks build
volare enable --pdk sky130

# Verify
ls $HOME/.volare/sky130A/libs.tech/magic/   # should show sky130A.tech and .magicrc
ls $HOME/.volare/sky130A/libs.tech/netgen/  # should show sky130A_setup.tcl
```

### Verify the Magic tech file

```bash
test -f $PDK_ROOT/sky130A/libs.tech/magic/sky130A.tech \
    && echo "magic_tech_file: ok" \
    || echo "magic_tech_file: MISSING — re-run volare enable"
```

### Verify the netgen setup file

```bash
test -f $PDK_ROOT/sky130A/libs.tech/netgen/sky130A_setup.tcl \
    && echo "netgen_setup_file: ok" \
    || echo "netgen_setup_file: MISSING — re-run volare enable"
```

The Stage 4 agents reference these specific paths INSIDE the
container at `/pdk/sky130A/libs.tech/magic/sky130A.tech` (because
they mount `$PDK_ROOT → /pdk`). If the host paths are intact, the
container paths will resolve.

---

## 6. Tiny signoff smoke test

Run this BEFORE attempting `linux_sign_off_validation`:

```bash
cd rtl-autopilot
bash scripts/linux_signoff_preflight.sh --smoke
```

Expected output on a healthy Linux x86_64 host:

```
=== Linux signoff preflight — FINAL ===
  probe_verdict: PASS
  smoke_verdict: PASS
  FINAL:         PASS

Next: run 'linux_sign_off_validation' on this host.
```

Exit code `0` = PASS, `2` = PARTIAL (proceed with caveats),
`1` = FAIL (fix the missing components first).

The smoke step inside `--smoke` runs a short Docker container that:
1. Reports `yosys`, `openroad`, `magic`, `netgen` paths inside
   the image.
2. Mounts `$PDK_ROOT → /pdk` and verifies the magic tech file
   and netgen setup file are reachable from the container.

It does NOT run real DRC/LVS on a netlist — that's the next task.

---

## 7. Running linux_sign_off_validation

Only after `bash scripts/linux_signoff_preflight.sh --smoke`
returns `FINAL: PASS`:

```bash
# Open the prompt
cat runs/linux_signoff_preflight_pack/prompts/next_prompt.md

# That prompt drives the linux_sign_off_validation task — it samples
# ≥10 real upstream modules from benchmarks/designs/, drives them
# through the full PipelineOrchestrator.run() with verified Magic
# DRC + netgen LVS, and emits a corpus-level rollup.
```

If `linux_signoff_preflight.sh` returns FINAL=PARTIAL or FAIL, do
NOT proceed. Fix the failing component (see the verdict_reason in
`artifacts/tool_availability.json`) and re-run.

---

## 8. Common failure modes

### `docker: command not found`

Install Docker Engine (Ubuntu): `sudo apt install docker.io` and
add yourself to the docker group (`sudo usermod -aG docker $USER`,
then `newgrp docker`).

### `docker: permission denied`

You haven't joined the `docker` group OR your session hasn't
picked up the group change. Run `newgrp docker` or log out and
back in.

### Image pull stalls on slow networks

```bash
docker pull --quiet efabless/openlane:latest   # 5+ GB
# If it fails, pin to a smaller stable tag like
# efabless/openlane-base:latest (no magic) or
# ghcr.io/the-openroad-project/openroad:latest (OpenROAD only —
# missing sign-off tools; do NOT use for this task).
```

### `Liberty file not found: ... sky130_fd_sc_hd__tt_025C_1v80.lib`

Sky130 PDK not installed at the expected path. Re-run
`volare enable --pdk sky130 <commit>` and set
`PDK_ROOT=$HOME/.volare`.

### Smoke test reports `magic: missing` inside the image

The `efabless/openlane:latest` tag was updated and broke. Pin to
`efabless/openlane:2024.05.01` or another known-good tag.

### `docker run` hangs / takes minutes per command (macOS arm64)

This is the macOS limitation documented in
`artifacts/macos_limitations.md`. Switch to a Linux x86_64 host.

---

## 9. Hardening for repeat runs

For multi-module signoff runs (≥10 modules), tune Docker resources:

```bash
# Docker daemon config (/etc/docker/daemon.json)
{
    "default-shm-size": "2G",
    "default-ulimits": {
        "memlock": {"Name": "memlock", "Hard": -1, "Soft": -1}
    }
}
sudo systemctl restart docker
```

OpenROAD synthesis on a 1000-cell design typically uses ~2 GB RAM.
A 16 GB host comfortably runs 4 modules in parallel.

---

## 10. Reproducibility

The preflight script + env probe is deterministic on a given host.
The `tool_availability.json` it emits is the canonical record of
that host's signoff capability. Commit a copy of it into the
`linux_sign_off_validation` task artifacts when you run there.
