# Linux cloud setup checklist

Step-by-step provisioning for an Ubuntu 22.04 x86_64 host capable of
running `linux_sign_off_validation`. Copy-paste safe.

---

## Provisioning a VM

| Provider | Recommended instance | RAM | vCPU | Disk | $/hr (approx) |
|---|---|---|---|---|---|
| AWS EC2 | `c6i.xlarge` (Ubuntu 22.04 AMI) | 8 GB | 4 | 50 GB gp3 | ~$0.17 |
| AWS EC2 (more RAM) | `m6i.xlarge` | 16 GB | 4 | 50 GB | ~$0.19 |
| GCP Compute | `c2-standard-4` (Ubuntu 22.04) | 16 GB | 4 | 50 GB pd-balanced | ~$0.21 |
| Azure | `Standard_D4s_v3` | 16 GB | 4 | 50 GB | ~$0.19 |
| Fly.io | `performance-4x` | 8 GB | 4 | 30 GB | ~$0.13 |
| Hetzner Cloud | `CCX22` (AMD shared) | 16 GB | 4 | 80 GB | ~$0.06 |

For a 1–3 hour broad-signoff run, total cost is well under $1.

**Avoid**: anything with t2/t3 burstable CPUs (signoff is
CPU-heavy and will throttle).

---

## Step-by-step checklist

```bash
# ── 1. Provision the box ────────────────────────────────────────
# (provider-specific; just spin up Ubuntu 22.04 LTS x86_64
#  with ≥4 vCPU, ≥8 GB RAM, ≥50 GB disk, public IP/SSH)

# ── 2. System update + basic tooling ───────────────────────────
sudo apt update && sudo apt -y upgrade
sudo apt install -y \
    git curl ca-certificates \
    python3 python3-pip python3-venv \
    iverilog verilator yosys \
    build-essential

# ── 3. Docker Engine (NOT Docker Desktop) ──────────────────────
sudo apt install -y docker.io
sudo usermod -aG docker $USER
newgrp docker   # or log out and back in
docker run --rm hello-world

# ── 4. Pull the OpenLane image (~5 GB; one-time) ───────────────
docker pull efabless/openlane:latest
# Verify the image has the sign-off tools we need:
docker run --rm --entrypoint sh efabless/openlane:latest -c '
    for t in yosys openroad magic netgen; do
        command -v $t && echo "$t: ok" || { echo "$t: MISSING"; exit 1; }
    done'

# ── 5. Sky130 PDK via volare ───────────────────────────────────
pip3 install --user volare
export PATH="$HOME/.local/bin:$PATH"
volare --version
mkdir -p $HOME/.volare
volare enable --pdk sky130 dd7771c384ed36b91a25e9f8b314355fc26561be
# Confirm key files:
ls $HOME/.volare/sky130A/libs.tech/magic/sky130A.tech     || exit 1
ls $HOME/.volare/sky130A/libs.tech/netgen/sky130A_setup.tcl || exit 1
ls $HOME/.volare/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib || exit 1

# ── 6. Env vars (commit to .bashrc) ────────────────────────────
cat >> $HOME/.bashrc <<'EOF'
export PDK_ROOT=$HOME/.volare
export PATH=$HOME/.local/bin:$PATH
# export ANTHROPIC_API_KEY="sk-ant-..."     # uncomment + fill
EOF
source $HOME/.bashrc

# ── 7. Clone the repo ──────────────────────────────────────────
cd $HOME
git clone <YOUR_REPO_URL> rtl-autopilot
cd rtl-autopilot

# Optional but recommended: pin the commit you tested against
git checkout <COMMIT_SHA>

# ── 8. Python deps ─────────────────────────────────────────────
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt   # if present, else install per repo docs

# ── 9. PREFLIGHT GATE — must return FINAL: PASS ───────────────
bash scripts/linux_signoff_preflight.sh --smoke
echo "rc=$?"
# Expected: FINAL: PASS, rc=0
# If rc=2 (PARTIAL): inspect artifacts/tool_availability.json's
#   verdict_reason and fix; usually a missing PDK file or stale
#   Docker image.
# If rc=1 (FAIL): missing Docker, image, or PDK_ROOT. Go back to
#   the step that failed.

# ── 10. Run linux_sign_off_validation ──────────────────────────
# Use the next-prompt under the preflight bundle:
cat runs/linux_signoff_preflight_pack/prompts/next_prompt.md
# Drive that prompt through your usual Claude Code workflow.
```

---

## Smoke-test what the preflight does NOT cover

After preflight PASS but BEFORE the broad signoff run, sanity-check
end-to-end on a single FSM module locally — should complete in
~5–15 minutes on the recommended VM:

```bash
python3 - <<'PY'
import sys
from pathlib import Path
from orchestrator.pipeline_orchestrator import PipelineOrchestrator
from shared.types import to_json_dict

rtl = Path("benchmarks/designs/fsms/FSM1/2012_q2b.v")
orch = PipelineOrchestrator(
    target_freq_mhz=50.0,
    optimize_power=False, optimize_area=False,
    verbose=True,
)
result = orch.run(rtl)
prr = result.pipeline_run_result
print("\n=== single-module signoff smoke ===")
for s in result.stages_typed:
    kind = s.metrics.get("stage_kind", s.stage.value) \
        if hasattr(s.stage, "value") else s.stage
    print(f"  {kind}: {s.status.value}  verdict={s.verdict}")
print(f"  product_ready: {prr.product_ready}")
print(f"  final_verdict: {prr.final_verdict}")
PY
```

Expected on a healthy host: 5 stages publish; `product_ready=True`
(if all PASS) AND at least one of Timing/Stage 4 carries
`Verdict.UNDETERMINED` (those stages don't claim EQUIVALENT by
contract).

If this single-module smoke fails, do NOT attempt the broad
signoff run — debug the single failure first.

---

## Cost / time budget guidance

| Phase | Wall time | Cost (c6i.xlarge) |
|---|---|---|
| Provision VM + install | 10–15 min | <$0.05 |
| Preflight (`--smoke`) | <5 min | <$0.02 |
| Single-module smoke | 5–15 min | <$0.05 |
| Broad signoff (10 modules) | 1–3 hr | $0.20–$0.60 |

Tear down the VM after the run completes (signoff artifacts can
be tarballed and downloaded first).

---

## Cleanup checklist (after the run)

```bash
# Tar up the run artifacts (small — usually < 100 MB)
tar czf linux_signoff_validation_run.tgz runs/linux_sign_off_validation/

# Copy off the box
scp -i <key> ubuntu@<host>:~/rtl-autopilot/linux_signoff_validation_run.tgz .

# Terminate the VM
```

Do NOT leave the VM running between tasks — Docker + OpenLane
images consume significant disk and the cost adds up.
