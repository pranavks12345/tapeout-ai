"""
B3 SV audit — feasibility test for using Yosys-native -sv as a
converter (since sv2v is not installed and yosys-slang is not present).

Pipeline: SV file → `yosys read_verilog -sv ... ; write_verilog out.v` →
re-read out.v in plain mode → does FEC succeed?

If yes: Yosys can serve as a degraded SV frontend without sv2v. If no:
we are committed to installing sv2v / yosys-slang as a hard dep.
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
LOGS = Path(__file__).resolve().parent / "logs" / "yosys_converter"
LOGS.mkdir(parents=True, exist_ok=True)


def yosys_sv_to_v(sv_path: Path) -> tuple[bool, str, str]:
    """Convert SV → V2001 via `yosys -p 'read_verilog -sv X; write_verilog Y'`.
    Returns (success, output_path or '', diagnostic)."""
    out = Path(tempfile.mkdtemp(prefix="yosys_sv2v_")) / (sv_path.stem + ".v")
    script = f"read_verilog -sv {sv_path}\nproc\nopt_clean\nwrite_verilog -noattr {out}"
    log_file = LOGS / f"{sv_path.stem}.log"
    proc = subprocess.run(
        ["yosys", "-q", "-p", script],
        capture_output=True, text=True, timeout=60,
    )
    log_file.write_text(f"STDOUT:\n{proc.stdout}\n\nSTDERR:\n{proc.stderr}")
    if proc.returncode != 0 or not out.exists():
        # extract a short diagnostic
        err = (proc.stderr or proc.stdout or "")[-300:]
        return False, "", err
    return True, str(out), ""


CASES = [
    ("c01_logic",          "c01_logic.sv",           "c01_logic"),
    ("c02_always_comb",    "c02_always_comb.sv",     "c02_always_comb"),
    ("c03_always_ff",      "c03_always_ff.sv",       "c03_always_ff"),
    ("c04_typedef_enum",   "c04_typedef_enum.sv",    "c04_typedef_enum"),
    ("c05_packed_struct",  "c05_packed_struct.sv",   "c05_packed_struct"),
    ("c06_localparam",     "c06_localparam.sv",      "c06_localparam"),
    ("c07_generate",       "c07_generate.sv",        "c07_generate"),
    ("c08_unique_case",    "c08_unique_case.sv",     "c08_unique_case"),
    ("c09_assert",         "c09_assert.sv",          "c09_assert"),
    ("c10_multidim_array", "c10_multidim_array.sv",  "c10_multidim_array"),
    ("c11_package_import", "c11_package_import.sv",  "c11_package_import"),
    ("c12_interface",      "c12_interface.sv",       "c12_interface"),
]


def run():
    results = []
    for case_id, fname, top in CASES:
        sv = SNIP / fname
        ok, vpath, err = yosys_sv_to_v(sv)
        entry = {
            "construct": case_id,
            "yosys_sv_convert_ok": ok,
            "convert_error": err if not ok else "",
            "converted_path": vpath if ok else "",
        }
        if ok:
            # Now feed the *converted* V2001 file into the FEC engine
            # (identical gold==gate). This is the path B3B would take if
            # Yosys-as-converter were the chosen strategy.
            code = Path(vpath).read_text()
            t0 = time.time()
            r = formal_equivalence_check(
                gold_code=code, gate_code=code,
                gold_module=top, gate_module=top,
                timeout_seconds=60,
            )
            entry["fec_after_conversion"] = {
                "status": r.status.value if hasattr(r.status, "value") else str(r.status),
                "runtime_s": round(time.time() - t0, 3),
                "message": (r.message or "")[:200],
            }
        results.append(entry)
        print(f"[{case_id}] convert={ok}  fec_after={entry.get('fec_after_conversion', {}).get('status', 'n/a')}")
    Path(__file__).resolve().parent.joinpath("results/yosys_converter_results.json").write_text(
        json.dumps(results, indent=2))
    converted = sum(1 for r in results if r["yosys_sv_convert_ok"])
    fec_eq = sum(1 for r in results if r.get("fec_after_conversion", {}).get("status") == "EQUIVALENT")
    print(f"\nSummary: {converted}/{len(results)} converted ok; "
          f"{fec_eq}/{len(results)} reached EQUIVALENT after conversion")


if __name__ == "__main__":
    run()
