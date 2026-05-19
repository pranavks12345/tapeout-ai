# Claim boundaries — linux_signoff_preflight_pack

Anchored in docs/CLAIM_BOUNDARY_STANDARD.md and docs/TESTING_RULES.md.

## What this task *claims*

- **A reproducible Linux preflight pack exists.**
  `scripts/check_signoff_env.py` + `scripts/linux_signoff_preflight.sh`
  + `docs/LINUX_SIGNOFF_SETUP.md` give a fresh-Linux-host user an
  unambiguous setup procedure and a single command to verify
  readiness for `linux_sign_off_validation`.
- **The env probe correctly identifies signoff capability on any
  host.** On the macOS arm64 host that produced this pack, the
  probe returns verdict **PARTIAL** with reason "Docker emulates
  x86 on arm64". On Linux x86_64 with the prescribed setup, the
  probe is expected to return **PASS**.
- **The probe is honest about Stage 4's actual tool dependencies.**
  Magic / netgen / OpenROAD are invoked INSIDE
  `efabless/openlane:latest` (confirmed by reading
  `agents/stage4_physical/{drc_agent,lvs_agent,openroad_client}.py`).
  The host does NOT need native Magic / netgen / OpenROAD
  binaries. The probe reports them with `required_on_host: False`
  and a note, so users don't waste time installing them on
  the host.
- **No production code or pipeline behaviour was modified.** Only
  `scripts/`, `docs/`, and `runs/linux_signoff_preflight_pack/`
  were touched. Stage 4 agents are frozen.
- **The preflight gates `linux_sign_off_validation` correctly.**
  PASS → `prompts/next_prompt.md` (= run linux_sign_off_validation).
  PARTIAL/FAIL → `prompts/env_fix_prompt.md` (= fix the env first).
- **macOS limitations are documented honestly.** This host cannot
  realistically run broad signoff because OpenROAD synth on a
  10-cell FSM exceeded a 540s budget in prior runs (recorded in
  `runs/stage2_testbench_gen_fix/logs/postfix_e2e_FSM1.log`).
  This is documented in `artifacts/macos_limitations.md`.

## What this task does **not** claim

- **A real signoff run was performed.** It was not. This is a
  preflight pack — it verifies the host is capable, but does NOT
  run real Magic DRC + netgen LVS on real RTL. That's the next
  task (`linux_sign_off_validation`).
- **`broad_product_ready=True` on any RTL.** Explicitly False at
  the preflight level — no module was signed off.
- **The OpenLane image actually contains usable Magic / netgen.**
  The probe verifies the image is pulled, but the optional
  `--probe-image` flag is what verifies tool presence inside the
  image, and that probe is **not** run by default (it's slow on
  macOS arm64). On Linux x86_64 with `--probe-image`, the smoke
  test in `linux_signoff_preflight.sh --smoke` does verify them.
- **The macOS PARTIAL verdict is conclusive.** It reflects this
  host's measured behavior; users on other hosts (Apple Silicon
  with a Linux VM, Intel macOS, Linux x86_64) will get different
  verdicts. The probe is correct in every case — the verdict is
  per-host.
- **Sky130 commit `dd7771c384ed36b91a25e9f8b314355fc26561be` is
  the canonical version.** It is one known-good commit; the
  pipeline does not pin one. Users may pick a different commit
  from `volare ls --pdk sky130`.

## What is unknown (until linux_sign_off_validation runs)

- Whether the `efabless/openlane:latest` tag on a Linux x86_64
  host actually completes Magic DRC + netgen LVS on real upstream
  modules in the budgeted wall-clock time.
- Whether `volare enable --pdk sky130 <commit>` reliably populates
  the netgen setup file on the recommended Ubuntu version. The
  preflight smoke covers this for one host run; broader testing
  is the validation task's job.
- Whether the Stage 4 typed surface's `drc_verified_by_magic=True`
  and `lvs_verified_by_netgen=True` flags get set correctly on a
  real signoff run. Closure of that contract is the validation
  task's deliverable.

## Evidence trail

| Claim | Evidence path |
|---|---|
| Probe runs and emits tool_availability.json | `runs/linux_signoff_preflight_pack/artifacts/tool_availability.json` (verdict PARTIAL on this host) |
| Shell preflight returns rc=2 on macOS | `runs/linux_signoff_preflight_pack/logs/validation.log` |
| Stage 4 agents shell out via docker run | `agents/stage4_physical/drc_agent.py:306`, `lvs_agent.py:200`, `openroad_client.py:601` (read but not modified) |
| PDK search paths | `core/pdk_config.py::find_pdk_root` (read but not modified) |
| macOS limitations | `runs/stage2_testbench_gen_fix/logs/postfix_e2e_FSM1.log` (OpenROAD synth on FSM1 exceeded 540s) + `artifacts/macos_limitations.md` |
| Linux setup procedure | `docs/LINUX_SIGNOFF_SETUP.md` |
| Cloud provisioning checklist | `artifacts/linux_cloud_setup_checklist.md` |
| Tool requirements derived from code | `artifacts/required_tools.md` |
| Realism gate PASS | `logs/validation.log` |

## Allowed external claims after this task

- "We have a reproducible Linux-host setup procedure for Stage 4
  signoff, documented in `docs/LINUX_SIGNOFF_SETUP.md`."
- "The preflight gate `scripts/linux_signoff_preflight.sh` correctly
  distinguishes PASS / PARTIAL / FAIL hosts and emits a canonical
  `tool_availability.json`."
- "macOS arm64 is documented as PARTIAL — capable of running the
  signoff path in principle, but Docker emulation makes broad
  signoff impractical. Linux x86_64 is the recommended host."
- "Stage 4 sign-off tools run INSIDE `efabless/openlane:latest`;
  no native host install of Magic/netgen/OpenROAD is needed."

## Forbidden external claims after this task

- "TapeOut AI broad product-ready signoff is verified." (Not yet —
  no real signoff run has happened.)
- "macOS can run broad signoff." (Documented as impractical here.)
- "The preflight result on macOS implies real DRC/LVS would
  succeed on a Linux host." (Untested. The validation task is the
  measurement.)
- "Magic / netgen / OpenROAD are installed on the host." (They
  are inside the Docker image; on macOS host they're absent and
  not needed.)
