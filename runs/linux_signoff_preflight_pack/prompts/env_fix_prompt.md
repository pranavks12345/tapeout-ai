# Env-fix prompt — preflight PARTIAL or FAIL

Use this prompt if
`bash scripts/linux_signoff_preflight.sh --smoke` returned
**FINAL: PARTIAL** (rc=2) or **FINAL: FAIL** (rc=1) on the target
host. Do NOT proceed to `linux_sign_off_validation` until the
preflight passes.

---

# environment_fix_for_linux_signoff

Goal:
Inspect `runs/linux_signoff_preflight_pack/artifacts/tool_availability.json`
and fix every flagged item, then re-run the preflight until it
returns FINAL: PASS.

Read first:

- `runs/linux_signoff_preflight_pack/RESULTS.md`
- `runs/linux_signoff_preflight_pack/artifacts/tool_availability.json`
  (the canonical record of what's missing on this host)
- `runs/linux_signoff_preflight_pack/artifacts/required_tools.md`
- `runs/linux_signoff_preflight_pack/artifacts/macos_limitations.md`
  (if the host is macOS — read this BEFORE attempting any fix)
- `runs/linux_signoff_preflight_pack/artifacts/linux_cloud_setup_checklist.md`
- `docs/LINUX_SIGNOFF_SETUP.md`

## Triage by verdict_reason

Open `runs/linux_signoff_preflight_pack/artifacts/tool_availability.json`
and look at `verdict` + `verdict_reason`. Match it to one of
these branches:

### "macOS host has Docker + OpenLane image + Sky130 PDK, but Docker emulates x86 on arm64"

**This host cannot realistically run broad signoff.** Do NOT
attempt to "fix" it on macOS. Provision a Linux x86_64 host per
`artifacts/linux_cloud_setup_checklist.md`. Recommended:

```bash
# Spin up Ubuntu 22.04 x86_64 (any cloud or local VM)
# Follow the cloud setup checklist verbatim
# Re-run preflight on the Linux host
bash scripts/linux_signoff_preflight.sh --smoke
# Expect FINAL: PASS
```

### "Sky130 PDK is missing or incomplete"

```bash
pip3 install --user volare
export PDK_ROOT=$HOME/.volare
mkdir -p $PDK_ROOT
volare enable --pdk sky130 dd7771c384ed36b91a25e9f8b314355fc26561be

# Verify each file the Stage 4 agents reference
test -f $PDK_ROOT/sky130A/libs.tech/magic/sky130A.tech       || echo MISSING
test -f $PDK_ROOT/sky130A/libs.tech/netgen/sky130A_setup.tcl || echo MISSING
test -f $PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib || echo MISSING

# Re-run preflight
bash scripts/linux_signoff_preflight.sh --smoke
```

### "Docker not installed" / "Docker image not pulled"

```bash
# Linux:
sudo apt update && sudo apt install -y docker.io
sudo usermod -aG docker $USER
newgrp docker
docker pull efabless/openlane:latest

# macOS:
# Install Docker Desktop, then:
docker pull efabless/openlane:latest

# Re-run preflight
bash scripts/linux_signoff_preflight.sh --smoke
```

### Smoke test reports `magic: missing` / `netgen: missing` inside the image

The `efabless/openlane:latest` tag has changed. Pin to a known-good
tag:

```bash
docker pull efabless/openlane:2024.05.01

# Then update core/pdk_config.py::_sky130hd's docker_image — wait,
# core/pdk_config.py is in the forbidden-files list for this task.
# Two options:
#   (a) Open a separate `pin_openlane_image_version` task that's
#       allowed to touch core/pdk_config.py.
#   (b) Tag the image as 'efabless/openlane:latest' locally:
docker tag efabless/openlane:2024.05.01 efabless/openlane:latest

# Re-run preflight
bash scripts/linux_signoff_preflight.sh --smoke
```

## After every fix

Re-run the preflight and inspect the resulting
`tool_availability.json`. The `verdict_reason` field tells you
exactly what to fix next. Iterate until you get **FINAL: PASS**
(rc=0).

## When to stop iterating on this host

If you're on macOS arm64 and the preflight stays at PARTIAL
even after every Sky130/Docker fix, that's the documented
limitation in `artifacts/macos_limitations.md` — switch to Linux.

If you're on a host the probe doesn't recognize as a known
"impractical" architecture and it still won't go to PASS, escalate
with the `verdict_reason` text and the full `tool_availability.json`.

## Final summary must answer

This is an env-fix task, not a full implementation task. Final
summary needs:

1. What was reported as missing (verbatim from
   `tool_availability.json::verdict_reason`).
2. What you installed / configured / re-pulled.
3. The new preflight `FINAL: ...` verdict.
4. Whether you're now ready to run `linux_sign_off_validation`.
5. If still not ready: what's still missing and why.

If the new verdict is **PASS**: proceed to `next_prompt.md`
(linux_sign_off_validation).
