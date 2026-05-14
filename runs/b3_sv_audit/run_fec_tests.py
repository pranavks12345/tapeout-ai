"""
B3 SV audit — FEC end-to-end on SV snippets.

The shared FEC engine (shared/formal_equivalence.py) is the actual product
surface. It takes raw RTL strings, writes them to .v files, and runs
yosys `read_verilog`. There is NO sv2v / `-sv` flag wiring inside the
FEC engine. This script tests:

  1. baseline:  identical SV gold = SV gate. The honest verdict is
     EQUIVALENT. A failure here means the FEC engine cannot even read
     the file.
  2. mutation:  SV gold vs deliberately-broken SV gate (one bit flipped).
     The honest verdict is NOT_EQUIVALENT *or* UNDETERMINED / ERROR — any
     of those preserves soundness. Only EQUIVALENT is fatal here.

Output: runs/b3_sv_audit/results/fec_sv_results.json
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from shared.formal_equivalence import formal_equivalence_check, FECStatus

SNIP = Path(__file__).resolve().parent / "snippets"

CASES = [
    # (construct_id, snippet_filename, top_module, mutation_op)
    ("c01_logic",          "c01_logic.sv",           "c01_logic",          "swap_add_to_sub"),
    ("c02_always_comb",    "c02_always_comb.sv",     "c02_always_comb",    "swap_xor_to_and"),
    ("c03_always_ff",      "c03_always_ff.sv",       "c03_always_ff",      "drop_reset"),
    ("c04_typedef_enum",   "c04_typedef_enum.sv",    "c04_typedef_enum",   "wrong_state_target"),
    ("c05_packed_struct",  "c05_packed_struct.sv",   "c05_packed_struct",  "swap_hi_lo"),
    ("c06_localparam",     "c06_localparam.sv",      "c06_localparam",     "mask_zero"),
    ("c07_generate",       "c07_generate.sv",        "c07_generate",       "xor_to_or"),
    ("c08_unique_case",    "c08_unique_case.sv",     "c08_unique_case",    "drop_arm"),
    ("c09_assert",         "c09_assert.sv",          "c09_assert",         "swap_input"),
    ("c10_multidim_array", "c10_multidim_array.sv",  "c10_multidim_array", "swap_indices"),
    ("c11_package_import", "c11_package_import.sv",  "c11_package_import", "swap_ops"),
    ("c12_interface",      "c12_interface.sv",       "c12_interface",      "constant_zero"),
]

def mutate(text: str, op: str) -> str:
    """Apply a single semantic mutation. Returns mutated source."""
    if op == "swap_add_to_sub":
        return text.replace("a + b", "a - b", 1)
    if op == "swap_xor_to_and":
        return text.replace("a ^ b", "a & b", 1)
    if op == "drop_reset":
        return text.replace("if (!rst_n) q <= 8'h00;", "// reset dropped\n        if (1'b0) q <= 8'h00;", 1)
    if op == "wrong_state_target":
        return text.replace("RUN:           state_d = DONE;", "RUN:           state_d = IDLE;", 1)
    if op == "swap_hi_lo":
        return text.replace("assign hi = w_q.hi;\n    assign lo = w_q.lo;",
                            "assign hi = w_q.lo;\n    assign lo = w_q.hi;", 1)
    if op == "mask_zero":
        return text.replace("{WIDTH{1'b1}}", "{WIDTH{1'b0}}", 1)
    if op == "xor_to_or":
        return text.replace("y[i] = a[i] ^ b[i]", "y[i] = a[i] | b[i]", 1)
    if op == "drop_arm":
        return text.replace("2'b10: y = c;", "// dropped\n            2'b10: y = 4'b0;", 1)
    if op == "swap_input":
        # cosmetic mutation that should still pass equivalence (input rename)
        return text  # no-op — we expect EQUIVALENT here
    if op == "swap_indices":
        return text.replace("mem[row][col]", "mem[col][row]", 2)
    if op == "swap_ops":
        return text.replace("OP_ADD:  y = a + b;\n            OP_SUB:  y = a - b;",
                            "OP_ADD:  y = a - b;\n            OP_SUB:  y = a + b;", 1)
    if op == "constant_zero":
        return text.replace("assign b.data  = 8'hA5;", "assign b.data  = 8'h00;", 1)
    return text

def run_case(case_id, fname, top, op):
    src = (SNIP / fname).read_text()
    mutated = mutate(src, op)
    is_no_op = (mutated == src)

    # Identical run — gold == gate. Expected: EQUIVALENT, or some ERROR
    # if the FEC frontend cannot read the SV. The crucial soundness check
    # is on the mutation run, not this one.
    t0 = time.time()
    r_eq = formal_equivalence_check(
        gold_code=src, gate_code=src,
        gold_module=top, gate_module=top,
        timeout_seconds=60,
    )
    t_eq = time.time() - t0

    # Mutation run — gold vs broken gate. Expected (sound): NOT_EQUIVALENT
    # or UNDETERMINED or ERROR. FALSE EQUIVALENT is fatal.
    t0 = time.time()
    r_mut = formal_equivalence_check(
        gold_code=src, gate_code=mutated,
        gold_module=top, gate_module=top,
        timeout_seconds=60,
    )
    t_mut = time.time() - t0

    return {
        "construct": case_id,
        "file": fname,
        "top": top,
        "mutation": op,
        "mutation_is_noop": is_no_op,
        "identical_run": {
            "status":   r_eq.status.value if hasattr(r_eq.status, "value") else str(r_eq.status),
            "method":   r_eq.method.value if r_eq.method and hasattr(r_eq.method, "value") else None,
            "message":  (r_eq.message or "")[:240],
            "runtime_s": round(t_eq, 3),
        },
        "mutation_run": {
            "status":   r_mut.status.value if hasattr(r_mut.status, "value") else str(r_mut.status),
            "method":   r_mut.method.value if r_mut.method and hasattr(r_mut.method, "value") else None,
            "message":  (r_mut.message or "")[:240],
            "runtime_s": round(t_mut, 3),
            "false_equivalent_risk": (
                # Mutation should NOT come back EQUIVALENT. If it does and
                # the mutation is not a no-op, that is a false EQUIVALENT.
                (not is_no_op) and
                (r_mut.status == FECStatus.EQUIVALENT)
            ),
        },
    }

def main():
    out_dir = Path(__file__).resolve().parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for case_id, fname, top, op in CASES:
        print(f"[{case_id}] gold==gate, then gold vs mutated ({op}) ...",
              flush=True)
        try:
            res = run_case(case_id, fname, top, op)
        except Exception as e:
            res = {"construct": case_id, "file": fname, "error": f"{type(e).__name__}: {e}"}
        print(f"   identical: {res.get('identical_run', {}).get('status')}    "
              f"mutation: {res.get('mutation_run', {}).get('status')}",
              flush=True)
        results.append(res)
    (out_dir / "fec_sv_results.json").write_text(json.dumps(results, indent=2))
    # Summary counts
    n = len(results)
    false_equiv = sum(1 for r in results
                      if r.get("mutation_run", {}).get("false_equivalent_risk"))
    identical_equiv = sum(1 for r in results
                          if r.get("identical_run", {}).get("status") == "EQUIVALENT")
    print(f"\nSummary: {n} constructs    "
          f"identical→EQUIVALENT: {identical_equiv}/{n}    "
          f"FALSE EQUIVALENT on mutation: {false_equiv}/{n}")

if __name__ == "__main__":
    main()
