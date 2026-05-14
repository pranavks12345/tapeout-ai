"""Extract gold/gate copies of picorv32_pcpi_mul for the B9 audit."""
import os
from pathlib import Path

REPO = Path("/Users/pranavkumarsubha/startup_yc/rtl-autopilot")
PICO = REPO / "benchmarks/designs/picorv32/picorv32.v"
RTL = REPO / "runs/b9_fec_soundness_audit/rtl"

# picorv32_pcpi_mul is lines 2197..2316 in picorv32.v (1-indexed).
with open(PICO) as f:
    lines = f.readlines()

gold_src = "".join(lines[2196:2316])  # python 0-indexed

# Rename for testbench wiring (two parallel instances)
gold_for_sim = gold_src.replace("module picorv32_pcpi_mul", "module pcpi_mul_gold")
gate_src = gold_src.replace(
    "3'b000: instr_mul <= 1;\n"
    "\t\t\t\t3'b001: instr_mulh <= 1;",
    "3'b000: instr_mulh <= 1;\n"
    "\t\t\t\t3'b001: instr_mul <= 1;",
)
gate_for_sim = gate_src.replace("module picorv32_pcpi_mul", "module pcpi_mul_gate")

# Files for FEC (same module name on both sides — that's the API contract):
(RTL / "pcpi_mul_gold.v").write_text(gold_src)
(RTL / "pcpi_mul_gate.v").write_text(gate_src)

# Files for iverilog co-simulation (distinct module names):
(RTL / "pcpi_mul_gold_sim.v").write_text(gold_for_sim)
(RTL / "pcpi_mul_gate_sim.v").write_text(gate_for_sim)

assert gold_src != gate_src, "Mutation produced no diff!"

# Sanity check: show the exact diff
import difflib
print("=" * 64)
print("Mutation diff (gold → gate):")
print("=" * 64)
for line in difflib.unified_diff(
    gold_src.splitlines(keepends=True),
    gate_src.splitlines(keepends=True),
    "gold", "gate", n=2,
):
    print(line, end="")

print()
print(f"Wrote {RTL}/{{pcpi_mul_gold,pcpi_mul_gate,pcpi_mul_gold_sim,pcpi_mul_gate_sim}}.v")
