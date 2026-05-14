"""Sweep miter+SAT settings on the pcpi_mul Case C designs.

We bypass the FEC wrapper and call yosys directly so we can vary every
flag independently — depth, init policy, reset assumption, and induction
mode.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path("/Users/pranavkumarsubha/startup_yc/rtl-autopilot")
RTL = REPO / "runs/b9_fec_soundness_audit/rtl"
LOGS = REPO / "runs/b9_fec_soundness_audit/logs"
RESULTS = REPO / "runs/b9_fec_soundness_audit/results"

YOSYS = shutil.which("yosys") or "/opt/homebrew/bin/yosys"
GOLD = RTL / "pcpi_mul_gold.v"
GATE = RTL / "pcpi_mul_gate.v"


def run_yosys(script: str, label: str, timeout: int) -> dict:
    tmp = tempfile.NamedTemporaryFile("w", suffix=".ys", delete=False)
    tmp.write(script)
    tmp.flush()
    tmp.close()
    t0 = time.time()
    try:
        proc = subprocess.run(
            [YOSYS, "-s", tmp.name],
            capture_output=True, text=True, timeout=timeout,
        )
        log = proc.stdout + "\n" + proc.stderr
        rc = proc.returncode
        timed_out = False
    except subprocess.TimeoutExpired as e:
        log = (e.stdout or "") + "\n" + (e.stderr or "")
        rc = -1
        timed_out = True
    dt = time.time() - t0
    os.unlink(tmp.name)

    # Classify
    if "no model found" in log and "SUCCESS" in log:
        verdict = "no_cex_bmc"  # SAT proved no cex within bounded depth
    elif "model found" in log and "FAIL" in log:
        verdict = "cex_found"
    elif "Temporal induction successful" in log or "Induction successful" in log:
        verdict = "forever_proven_induct"
    elif "Temporal induction failed" in log or "induction failed" in log:
        verdict = "induct_failed"
    elif timed_out:
        verdict = "timeout"
    elif "ERROR" in log:
        verdict = "error"
    else:
        verdict = "unknown"

    out = {
        "label": label,
        "verdict": verdict,
        "yosys_returncode": rc,
        "runtime_s": round(dt, 2),
        "timed_out": timed_out,
        "log_path": str(LOGS / f"03_{label}.yosys.log"),
        "script_path": str(LOGS / f"03_{label}.yosys_script.ys"),
    }
    (LOGS / f"03_{label}.yosys.log").write_text(log)
    (LOGS / f"03_{label}.yosys_script.ys").write_text(script)
    return out


# Reusable header that reads gold/gate and builds the miter.
HEADER = f"""\
read_verilog {GOLD}
hierarchy -top picorv32_pcpi_mul
proc
flatten
memory
async2sync
clk2fflogic
opt_clean
rename picorv32_pcpi_mul __gold

read_verilog {GATE}
proc
flatten picorv32_pcpi_mul
memory
async2sync
clk2fflogic
opt_clean
rename picorv32_pcpi_mul __gate

miter -equiv -flatten -make_outputs -make_assert __gold __gate __miter
hierarchy -top __miter
flatten
opt -full
"""

experiments = []

# E1..E4: vary the SAT depth (BMC) — same -set-init-zero as the shipped FEC.
for seq in (50, 75, 100, 150):
    s = HEADER + (
        f"sat -prove trigger 0 -seq {seq} -set-init-zero "
        "-show-inputs -show-outputs __miter\n"
    )
    experiments.append(("bmc_init0_seq" + str(seq), s, 600))

# E5: drop -set-init-zero. SAT can choose any initial FF state — many of which
# are reachable from a real reset that drives mul_waiting=1. If the cex hides
# behind a particular init, this should find it. (Larger search space → slower.)
s = HEADER + (
    "sat -prove trigger 0 -seq 50 -show-inputs -show-outputs __miter\n"
)
experiments.append(("bmc_noinit_seq50", s, 600))

# E6: assume a proper reset transient — resetn=0 for the first 2 cycles,
# resetn=1 thereafter. This puts both designs into the proper post-reset state
# the testbench observed.
RESET_ASSUMPTION = """\
# Constrain the first two cycle-0 FFs of the input pin so the first ~2 cycles
# see resetn=0 (= the realistic reset transient).
sat -prove trigger 0 -seq 50 -set-init-zero \\
    -set-at 1 in_resetn 0 -set-at 2 in_resetn 0 \\
    -show-inputs -show-outputs __miter
"""
experiments.append(("bmc_reset_lo2_seq50", HEADER + RESET_ASSUMPTION, 600))

# E7: same reset-low transient, depth 100.
RESET_ASSUMPTION_100 = """\
sat -prove trigger 0 -seq 100 -set-init-zero \\
    -set-at 1 in_resetn 0 -set-at 2 in_resetn 0 \\
    -show-inputs -show-outputs __miter
"""
experiments.append(("bmc_reset_lo2_seq100", HEADER + RESET_ASSUMPTION_100, 900))

# E8: temporal induction (-tempinduct). Sound for forever-equivalence on
# sequential designs, if it succeeds.
s = HEADER + (
    "sat -prove trigger 0 -tempinduct -seq 10 -show-inputs -show-outputs __miter\n"
)
experiments.append(("tempinduct_seq10", s, 900))

# E9: equiv_induct with bigger depth (still bounded but k-induction).
s = HEADER.replace(
    "miter -equiv -flatten -make_outputs -make_assert __gold __gate __miter\n"
    "hierarchy -top __miter\n"
    "flatten\n"
    "opt -full\n",
    "equiv_make __gold __gate equiv_mod\n"
    "hierarchy -top equiv_mod\n"
    "equiv_struct\n"
    "equiv_simple -seq 5 -undef\n"
    "equiv_induct -seq 40\n"
    "equiv_status -assert\n",
)
experiments.append(("equiv_induct_seq40", s, 600))


def main():
    results = []
    for label, script, timeout in experiments:
        print(f"\n── {label} (timeout={timeout}s) ──", flush=True)
        r = run_yosys(script, label, timeout)
        print(
            f"  verdict={r['verdict']:25s} rc={r['yosys_returncode']:>3}  "
            f"runtime={r['runtime_s']:>7.1f}s"
        )
        results.append(r)
    out_path = RESULTS / "03_miter_experiments.json"
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nWrote {out_path}")


if __name__ == "__main__":
    main()
