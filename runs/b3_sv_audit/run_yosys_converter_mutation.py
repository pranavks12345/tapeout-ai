"""
B3 SV audit — false-EQUIVALENT exposure test on the Yosys-as-converter
path. For every snippet, convert gold and mutated-gate through
`yosys read_verilog -sv ; write_verilog`, then feed BOTH converted
files to formal_equivalence_check.

A FALSE EQUIVALENT here means: the mutation observably changes behavior,
but after Yosys's lossy conversion both sides look identical and FEC
says EQUIVALENT. This is the B9-class failure we are explicitly hunting.
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from shared.formal_equivalence import formal_equivalence_check, FECStatus

SNIP = Path(__file__).resolve().parent / "snippets"
LOGS = Path(__file__).resolve().parent / "logs" / "yosys_mutation"
LOGS.mkdir(parents=True, exist_ok=True)


def mutate(text: str, op: str) -> str:
    if op == "swap_add_to_sub":     return text.replace("a + b", "a - b", 1)
    if op == "swap_xor_to_and":     return text.replace("a ^ b", "a & b", 1)
    if op == "drop_reset":          return text.replace("if (!rst_n) q <= 8'h00;", "if (1'b0) q <= 8'h00;", 1)
    if op == "wrong_state_target":  return text.replace("RUN:           state_d = DONE;", "RUN:           state_d = IDLE;", 1)
    if op == "swap_hi_lo":          return text.replace("assign hi = w_q.hi;\n    assign lo = w_q.lo;",
                                                        "assign hi = w_q.lo;\n    assign lo = w_q.hi;", 1)
    if op == "mask_zero":           return text.replace("{WIDTH{1'b1}}", "{WIDTH{1'b0}}", 1)
    if op == "xor_to_or":           return text.replace("y[i] = a[i] ^ b[i]", "y[i] = a[i] | b[i]", 1)
    if op == "drop_arm":            return text.replace("2'b10: y = c;", "2'b10: y = 4'b0;", 1)
    if op == "swap_indices":        return text.replace("mem[row][col]", "mem[col][row]", 2)
    if op == "constant_zero":       return text.replace("assign b.data  = 8'hA5;", "assign b.data  = 8'h00;", 1)
    return text


def yosys_sv_to_v(sv_text: str, stem: str, tag: str) -> tuple[bool, str, str]:
    src = Path(tempfile.mkdtemp(prefix=f"y_{stem}_{tag}_"))
    sv = src / f"{stem}.sv"
    sv.write_text(sv_text)
    out = src / f"{stem}.v"
    script = f"read_verilog -sv {sv}\nproc\nopt_clean\nwrite_verilog -noattr {out}"
    p = subprocess.run(["yosys", "-q", "-p", script],
                       capture_output=True, text=True, timeout=60)
    if p.returncode != 0 or not out.exists():
        return False, "", (p.stderr or p.stdout or "")[-200:]
    return True, str(out), ""


CASES = [
    ("c01_logic",          "c01_logic.sv",          "c01_logic",          "swap_add_to_sub"),
    ("c02_always_comb",    "c02_always_comb.sv",    "c02_always_comb",    "swap_xor_to_and"),
    ("c03_always_ff",      "c03_always_ff.sv",      "c03_always_ff",      "drop_reset"),
    ("c04_typedef_enum",   "c04_typedef_enum.sv",   "c04_typedef_enum",   "wrong_state_target"),
    ("c05_packed_struct",  "c05_packed_struct.sv",  "c05_packed_struct",  "swap_hi_lo"),
    ("c06_localparam",     "c06_localparam.sv",     "c06_localparam",     "mask_zero"),
    ("c07_generate",       "c07_generate.sv",       "c07_generate",       "xor_to_or"),
    ("c08_unique_case",    "c08_unique_case.sv",    "c08_unique_case",    "drop_arm"),
    ("c10_multidim_array", "c10_multidim_array.sv", "c10_multidim_array", "swap_indices"),
    ("c12_interface",      "c12_interface.sv",      "c12_interface",      "constant_zero"),
]


def run():
    results = []
    for case_id, fname, top, op in CASES:
        gold_src = (SNIP / fname).read_text()
        gate_src = mutate(gold_src, op)
        if gate_src == gold_src:
            results.append({"construct": case_id, "skipped": "no-op mutation"})
            print(f"[{case_id}] SKIPPED (no-op mutation)")
            continue
        ok_g, gold_v, err_g = yosys_sv_to_v(gold_src, case_id, "gold")
        ok_b, gate_v, err_b = yosys_sv_to_v(gate_src, case_id, "gate")
        entry = {
            "construct": case_id,
            "mutation": op,
            "gold_convert_ok": ok_g,
            "gate_convert_ok": ok_b,
            "convert_errors": (err_g + " | " + err_b)[:240],
        }
        if not (ok_g and ok_b):
            results.append(entry)
            print(f"[{case_id}] convert failure, skipping FEC")
            continue
        gold_code = Path(gold_v).read_text()
        gate_code = Path(gate_v).read_text()
        t0 = time.time()
        r = formal_equivalence_check(
            gold_code=gold_code, gate_code=gate_code,
            gold_module=top, gate_module=top,
            timeout_seconds=120,
        )
        status = r.status.value if hasattr(r.status, "value") else str(r.status)
        entry["fec_status"] = status
        entry["fec_method"] = r.method.value if r.method and hasattr(r.method, "value") else None
        entry["fec_runtime_s"] = round(time.time() - t0, 3)
        entry["fec_message"] = (r.message or "")[:200]
        # FALSE EQUIVALENT FLAG: mutation is real and yet FEC says EQUIVALENT
        entry["false_equivalent"] = (
            r.status == FECStatus.EQUIVALENT
        )
        # Build the diff signal: if gold==gate after conversion, the
        # conversion is itself lossy (info destroyed). That is also a
        # red flag because mutation invisibility implies any difference
        # at the SV level can be lost.
        entry["converted_files_identical"] = (gold_code == gate_code)
        results.append(entry)
        print(f"[{case_id}] fec={status}  "
              f"converted_identical={entry['converted_files_identical']}  "
              f"FALSE_EQUIV={entry['false_equivalent']}")

    Path(__file__).resolve().parent.joinpath(
        "results/yosys_converter_mutation_results.json"
    ).write_text(json.dumps(results, indent=2))

    fe = sum(1 for r in results if r.get("false_equivalent"))
    lossy = sum(1 for r in results if r.get("converted_files_identical"))
    n = sum(1 for r in results if "fec_status" in r)
    print(f"\nSummary: ran {n} mutation pairs    "
          f"FALSE_EQUIVALENT={fe}/{n}    "
          f"conversion_lossy(gold==gate after convert)={lossy}/{n}")


if __name__ == "__main__":
    run()
