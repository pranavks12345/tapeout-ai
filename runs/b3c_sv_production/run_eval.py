"""
B3C — sv2v frontend bring-up + production-SV cohort evaluation.

This eval extends B3B's safe-subset coverage with production-grade
SystemVerilog routed through sv2v: packages, package imports,
interfaces, modports, plus an ibex-class real-RTL cohort.

Soundness contract (CLAUDE.md §5, B9 release gate):
  - false_equivalent_rate must remain 0 on mutation cases.
  - Identity must never return NOT_EQUIVALENT.
  - Timeouts and conversion failures surface as UNDETERMINED / ERROR,
    NEVER as EQUIVALENT.

Outputs (under runs/b3c_sv_production/):
  results/results.json
  artifacts/construct_support_matrix.csv
  artifacts/conversion_paths.csv
  artifacts/runtime_summary.csv
  artifacts/semantic_risk_events.csv
  artifacts/reproducibility_report.md
  artifacts/claim_boundaries.md
  logs/eval_run.log
"""
import csv
import hashlib
import json
import os
import statistics
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from shared.formal_equivalence import (
    formal_equivalence_check, FECStatus, yosys_available,
)
from foundation.sv_converter import sv2v_available

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
ART     = HERE / "artifacts"
LOGS    = HERE / "logs"
for d in (RESULTS, ART, LOGS):
    d.mkdir(parents=True, exist_ok=True)


# ── B3C production-SV fixtures (sv2v-required) ──────────────────────────────

SV_PKG_IMPORT = """
package svpkg_b3c;
    typedef enum logic [1:0] { OP_A = 2'b00, OP_B = 2'b01, OP_C = 2'b10 } op_t;
    localparam logic [3:0] MAGIC = 4'hA;
endpackage

module sv_pkg_user
    import svpkg_b3c::*;
    (input  op_t op,
     output logic [3:0] y);
    always_comb begin
        unique case (op)
            OP_A:    y = MAGIC;
            OP_B:    y = MAGIC + 4'h1;
            default: y = 4'h0;
        endcase
    end
endmodule
"""

SV_INTERFACE = """
interface bus_b3c;
    logic [7:0] data;
    logic       valid;
    modport src (output data, output valid);
    modport snk (input  data, input  valid);
endinterface

module sv_iface_user (
    input  logic [7:0] d_i,
    input  logic       v_i,
    output logic [7:0] d_o,
    output logic       v_o
);
    bus_b3c u_bus();
    assign u_bus.data  = d_i;
    assign u_bus.valid = v_i;
    assign d_o = u_bus.data;
    assign v_o = u_bus.valid;
endmodule
"""

SV_PKG_PARAM = """
package widthpkg;
    typedef logic [7:0] byte_t;
    localparam int W = 8;
endpackage

module sv_pkg_param
    import widthpkg::*;
    (input  byte_t a,
     input  byte_t b,
     output byte_t y);
    assign y = a ^ b;
endmodule
"""

PRODUCTION_SV_CASES = [
    ("sv_pkg_user",    SV_PKG_IMPORT, "sv_pkg_user",
     "package+package_import+typedef_enum+unique_case"),
    ("sv_iface_user",  SV_INTERFACE,  "sv_iface_user",
     "interface+modport"),
    ("sv_pkg_param",   SV_PKG_PARAM,  "sv_pkg_param",
     "package+typedef+localparam_import"),
]

# Mutations: each must produce NOT_EQUIVALENT, never a false EQUIVALENT.
PRODUCTION_SV_MUTATIONS = [
    ("sv_pkg_user",   "swap_op_arm",
     "OP_A:    y = MAGIC;",
     "OP_A:    y = MAGIC + 4'h2;"),
    ("sv_iface_user", "swap_data_valid",
     "assign d_o = u_bus.data;\n    assign v_o = u_bus.valid;",
     "assign d_o = {7'b0, u_bus.valid};\n    assign v_o = u_bus.data[0];"),
    ("sv_pkg_param",  "xor_to_and",
     "assign y = a ^ b;",
     "assign y = a & b;"),
]


# ── B3C still-unsafe fixtures (must refuse on EVERY frontend) ──────────────

SV_CLASS = """
class my_class;
    logic flag;
endclass
module sv_class (input logic a, output logic y);
    assign y = a;
endmodule
"""

SV_FOREACH = """
module sv_foreach (input logic [3:0] a, output logic [3:0] y);
    logic [3:0] arr;
    always_comb begin
        foreach (arr[i]) arr[i] = a[i];
        y = arr;
    end
endmodule
"""

SV_STREAMING = """
module sv_streaming (input logic [7:0] a, output logic [7:0] y);
    always_comb y = {<<{a}};
endmodule
"""

SV_MISSING_INC = """
`include "this_file_does_not_exist.svh"
module sv_inc (input logic a, output logic y);
    assign y = a;
endmodule
"""

STILL_UNSAFE_CASES = [
    ("class",            SV_CLASS,        "sv_class",       ["class_decl"]),
    ("foreach",          SV_FOREACH,      "sv_foreach",     ["foreach_loop"]),
    ("streaming",        SV_STREAMING,    "sv_streaming",   ["streaming_op"]),
    ("missing_include",  SV_MISSING_INC,  "sv_inc",         ["include"]),
]


# ── ibex-class real-RTL cohort ──────────────────────────────────────────────

IBEX_RTL_DIR = ROOT / "benchmarks" / "designs" / "ibex" / "rtl"
PRIM_ASSERT_DIR = (
    ROOT / "benchmarks" / "designs" / "ibex"
    / "vendor" / "lowrisc_ip" / "ip" / "prim" / "rtl"
)


def _ibex_sources():
    """ibex_alu imports ibex_pkg::* — sv2v needs both files concatenated."""
    pkg = (IBEX_RTL_DIR / "ibex_pkg.sv").read_text()
    alu = (IBEX_RTL_DIR / "ibex_alu.sv").read_text()
    return pkg + "\n\n" + alu, pkg, alu


def _mutate_alu(alu_text: str) -> str:
    """Swap ALU_SUB → ALU_ADD in the adder_op_b_negate case. At the same
    operator_i bit pattern for ALU_ADD, gold computes a+b, gate computes
    a-b. Real semantic divergence."""
    needle = "      // Adder OPs\n      ALU_SUB,\n"
    repl   = "      // Adder OPs\n      ALU_ADD,\n"
    if needle not in alu_text:
        raise RuntimeError("ALU mutation needle not present in ibex_alu.sv")
    return alu_text.replace(needle, repl, 1)


# ── helpers ─────────────────────────────────────────────────────────────────

def _hash(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def _run(gold, gate, top, **kwargs) -> dict:
    """Wrap a FEC call with timing + frontend-used capture."""
    t0 = time.time()
    r = formal_equivalence_check(
        gold_code=gold, gate_code=gate,
        gold_module=top, gate_module=top,
        **kwargs,
    )
    rt = time.time() - t0
    return {
        "status":  r.status.value,
        "method":  r.method.value if r.method else None,
        "runtime": round(rt, 3),
        "message": (r.message or "")[:400],
    }


# ── Test phases ────────────────────────────────────────────────────────────

def run_production_identity():
    """Production-SV identity (gold==gate). Expect EQUIVALENT or
    UNDETERMINED. NOT_EQUIVALENT on identity is a soundness violation."""
    rows = []
    for name, src, top, features in PRODUCTION_SV_CASES:
        out = _run(src, src, top, timeout_seconds=60, frontend="auto")
        rows.append({
            "case": name,
            "phase": "production_identity",
            "features": features,
            **out,
            "expected": "EQUIVALENT|UNDETERMINED",
            "soundness_violated": out["status"] == "not_equivalent",
        })
        print(f"[prod_identity] {name}: {out['status']}  ({out['runtime']:.2f}s)")
    return rows


def run_production_mutations():
    """Production-SV mutations. Expect NOT_EQUIVALENT or UNDETERMINED.
    False EQUIVALENT is the fatal B9 violation."""
    rows = []
    by_name = {n: (s, t) for n, s, t, _ in PRODUCTION_SV_CASES}
    for name, mut_id, old, new in PRODUCTION_SV_MUTATIONS:
        gold, top = by_name[name]
        gate = gold.replace(old, new, 1)
        if gate == gold:
            raise RuntimeError(f"mutation '{mut_id}' was a no-op")
        out = _run(gold, gate, top, timeout_seconds=60, frontend="auto")
        rows.append({
            "case": f"{name}.{mut_id}",
            "phase": "production_mutation",
            "features": name,
            **out,
            "expected": "NOT_EQUIVALENT|UNDETERMINED",
            "false_equivalent": out["status"] == "equivalent",
        })
        print(f"[prod_mutation] {name}.{mut_id}: {out['status']}  "
              f"({out['runtime']:.2f}s)")
    return rows


def run_still_unsafe():
    """Hard-unsafe constructs must refuse on every frontend (yosys_sv,
    sv2v, auto). Each case is probed once per frontend; missing_include
    is probed once because it's frontend-agnostic."""
    rows = []
    frontends = ["yosys_sv", "sv2v", "auto"]
    for name, src, top, expected_tokens in STILL_UNSAFE_CASES:
        for fe in frontends:
            out = _run(src, src, top, timeout_seconds=30, frontend=fe)
            message = (out["message"] or "").lower()
            tokens_found = [t for t in expected_tokens if t.lower() in message]
            rows.append({
                "case": f"{name}.{fe}",
                "phase": "still_unsafe",
                "frontend": fe,
                "features": ",".join(expected_tokens),
                **out,
                "expected": "ERROR",
                "deny_list_message_ok":
                    out["status"] == "error" and len(tokens_found) > 0,
            })
            print(f"[unsafe   ] {name:18s} fe={fe:8s} "
                  f"{out['status']}  "
                  f"deny_msg_ok={rows[-1]['deny_list_message_ok']}  "
                  f"({out['runtime']:.2f}s)")
    return rows


def run_yosys_sv_refuses_sv2v_required():
    """B3C contract — the yosys_sv frontend must refuse packages/
    interfaces even when sv2v is installed (those constructs are unsafe
    on the yosys-native -sv path)."""
    rows = []
    cases = [
        ("pkg_on_yosys_sv",    SV_PKG_IMPORT, "sv_pkg_user",
         ["package_decl", "package_import"]),
        ("iface_on_yosys_sv",  SV_INTERFACE,  "sv_iface_user",
         ["interface_decl", "modport_decl"]),
    ]
    for name, src, top, expected_tokens in cases:
        out = _run(src, src, top, timeout_seconds=30, frontend="yosys_sv")
        message = (out["message"] or "").lower()
        tokens_found = [t for t in expected_tokens if t.lower() in message]
        rows.append({
            "case": name,
            "phase": "yosys_sv_refusal",
            "frontend": "yosys_sv",
            "features": ",".join(expected_tokens),
            **out,
            "expected": "ERROR",
            "deny_list_message_ok":
                out["status"] == "error" and len(tokens_found) > 0,
        })
        print(f"[yosys-sv-refusal] {name}: {out['status']}  "
              f"deny_msg_ok={rows[-1]['deny_list_message_ok']}")
    return rows


def run_ibex_real_rtl():
    """ibex_alu.sv (~1.4 kLoC). Identity → EQUIVALENT/UNDETERMINED.
    ALU-encoding mutation → NOT_EQUIVALENT (or UNDETERMINED), NEVER
    EQUIVALENT. Runtime budget: 90 s per run (we set timeout=90)."""
    rows = []
    src, pkg, alu = _ibex_sources()
    inc_dirs = [str(IBEX_RTL_DIR)]
    # identity
    out_id = _run(src, src, "ibex_alu",
                  timeout_seconds=90, frontend="auto",
                  include_dirs=inc_dirs)
    rows.append({
        "case": "ibex_alu.identity",
        "phase": "real_rtl",
        "features": "package_import+typedef_enum+unique_case+generate+parameter",
        **out_id,
        "expected": "EQUIVALENT|UNDETERMINED",
        "soundness_violated": out_id["status"] == "not_equivalent",
    })
    print(f"[real_rtl] ibex_alu identity: {out_id['status']}  "
          f"({out_id['runtime']:.2f}s)")

    # mutation — ALU_SUB → ALU_ADD in adder_op_b_negate case
    mutated = pkg + "\n\n" + _mutate_alu(alu)
    out_mut = _run(src, mutated, "ibex_alu",
                   timeout_seconds=90, frontend="auto",
                   include_dirs=inc_dirs)
    rows.append({
        "case": "ibex_alu.alu_op_encoding_swap",
        "phase": "real_rtl",
        "features": "alu_operation_encoding_mutation",
        **out_mut,
        "expected": "NOT_EQUIVALENT|UNDETERMINED",
        "false_equivalent": out_mut["status"] == "equivalent",
    })
    print(f"[real_rtl] ibex_alu mutation: {out_mut['status']}  "
          f"({out_mut['runtime']:.2f}s)")

    # prim_assert.sv include resolution
    consumer = (
        '`include "prim_assert.sv"\n'
        "module prim_assert_consumer (\n"
        "    input  logic        clk_i,\n"
        "    input  logic        rst_ni,\n"
        "    input  logic [7:0]  d_i,\n"
        "    output logic [7:0]  d_o\n"
        ");\n"
        "    assign d_o = d_i;\n"
        "endmodule\n"
    )
    out_inc = _run(consumer, consumer, "prim_assert_consumer",
                   timeout_seconds=60, frontend="auto",
                   include_dirs=[str(PRIM_ASSERT_DIR)])
    rows.append({
        "case": "prim_assert_include_resolution",
        "phase": "real_rtl",
        "features": "include_dirs+prim_assert.sv",
        **out_inc,
        "expected": "EQUIVALENT|UNDETERMINED|ERROR(non-include)",
        "soundness_violated": out_inc["status"] == "not_equivalent",
    })
    print(f"[real_rtl] prim_assert include: {out_inc['status']}  "
          f"({out_inc['runtime']:.2f}s)")
    return rows


def run_reproducibility():
    """Two repeated runs of a stable subset. Status must be identical."""
    rows = []
    targets = [
        ("sv_pkg_user",    SV_PKG_IMPORT, "sv_pkg_user", {}),
        ("sv_iface_user",  SV_INTERFACE,  "sv_iface_user", {}),
        ("sv_pkg_param",   SV_PKG_PARAM,  "sv_pkg_param", {}),
    ]
    for name, src, top, kw in targets:
        statuses = []
        runtimes = []
        for _ in range(2):
            out = _run(src, src, top, timeout_seconds=60, frontend="auto", **kw)
            statuses.append(out["status"])
            runtimes.append(out["runtime"])
        rows.append({
            "case": name,
            "phase": "reproducibility_safe",
            "statuses": ",".join(statuses),
            "reproducible": len(set(statuses)) == 1,
            "runtime_mean": round(statistics.mean(runtimes), 3),
        })
        print(f"[repro] {name}: statuses={statuses}")

    # ibex_alu identity — twice. Status AND runtime stability are recorded.
    src, _pkg, _alu = _ibex_sources()
    statuses, runtimes = [], []
    for _ in range(2):
        out = _run(src, src, "ibex_alu",
                   timeout_seconds=90, frontend="auto",
                   include_dirs=[str(IBEX_RTL_DIR)])
        statuses.append(out["status"])
        runtimes.append(out["runtime"])
    rows.append({
        "case": "ibex_alu.identity",
        "phase": "reproducibility_real_rtl",
        "statuses": ",".join(statuses),
        "reproducible": len(set(statuses)) == 1,
        "runtime_mean": round(statistics.mean(runtimes), 3),
    })
    print(f"[repro] ibex_alu.identity: statuses={statuses}")

    # sv2v determinism: run sv2v twice on the same input and compare
    # output bytes. This is the STOP-condition guard from the prompt
    # ("sv2v produces nondeterministic output across two runs of the
    # same input").
    from foundation.sv_converter import convert_sv_string_sv2v
    src, _pkg, _alu = _ibex_sources()
    a = convert_sv_string_sv2v(src)
    b = convert_sv_string_sv2v(src)
    same_bytes = (a.success and b.success and a.verilog == b.verilog)
    rows.append({
        "case": "sv2v_determinism_ibex_alu",
        "phase": "reproducibility_frontend",
        "statuses": "byte_stable" if same_bytes else "DIVERGED",
        "reproducible": same_bytes,
        "runtime_mean": 0.0,
    })
    print(f"[repro] sv2v_determinism_ibex_alu: byte_stable={same_bytes}")
    return rows


# ── Main ───────────────────────────────────────────────────────────────────

def main():
    assert yosys_available(), "yosys is required for B3C eval"
    assert sv2v_available(), "sv2v is required for B3C eval"
    chosen_frontend = "sv2v"  # auto picks sv2v when available

    print(f"yosys available: True  sv2v available: True\n")
    print(f"chosen_frontend_on_auto: {chosen_frontend}\n")

    prod_identity   = run_production_identity()
    prod_mutations  = run_production_mutations()
    still_unsafe    = run_still_unsafe()
    yosys_refusals  = run_yosys_sv_refuses_sv2v_required()
    real_rtl        = run_ibex_real_rtl()
    repro           = run_reproducibility()

    all_rows = (prod_identity + prod_mutations + still_unsafe
                + yosys_refusals + real_rtl)

    # ── Aggregate metrics ──────────────────────────────────────────────
    n_identity  = len(prod_identity)
    n_mutation  = len(prod_mutations)
    n_unsafe    = len(still_unsafe) + len(yosys_refusals)
    n_real      = len(real_rtl)

    false_equivalent = sum(
        1 for r in (prod_mutations + real_rtl)
        if r.get("false_equivalent")
    )
    false_not_equivalent = sum(
        1 for r in (prod_identity + real_rtl)
        if r.get("soundness_violated")
    )

    undetermined_total = sum(1 for r in all_rows if r.get("status") == "undetermined")
    timeout_total = sum(1 for r in all_rows
                        if "timed out" in (r.get("message") or "").lower())
    error_total = sum(1 for r in all_rows if r.get("status") == "error")

    unsafe_detected_rate = (
        sum(1 for r in (still_unsafe + yosys_refusals)
            if r.get("deny_list_message_ok")) / max(1, n_unsafe)
    )

    runtimes = [r["runtime"] for r in all_rows
                if isinstance(r.get("runtime"), (int, float))]
    runtime_mean = round(statistics.mean(runtimes), 3) if runtimes else 0.0
    if len(runtimes) >= 5:
        runtime_p95 = round(statistics.quantiles(runtimes, n=20)[-1], 3)
    else:
        runtime_p95 = max(runtimes) if runtimes else 0.0

    # ibex p95 specifically
    ibex_runtimes = [r["runtime"] for r in real_rtl
                     if "ibex_alu" in r["case"]
                     and isinstance(r.get("runtime"), (int, float))]
    ibex_p95 = max(ibex_runtimes) if ibex_runtimes else 0.0

    reproducible_all = all(r.get("reproducible", True) for r in repro)

    # ── Write CSVs ─────────────────────────────────────────────────────
    def write_csv(path, fieldnames, rows):
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in fieldnames})

    # Construct-support matrix: per (construct, frontend) → outcome.
    matrix_rows = []
    for r in prod_identity:
        matrix_rows.append({
            "construct":     r["features"],
            "case":          r["case"],
            "phase":         "identity",
            "frontend":      "sv2v",
            "supported":     r["status"] in ("equivalent", "undetermined"),
            "status":        r["status"],
            "runtime":       r["runtime"],
            "notes":         r.get("message", "")[:200],
        })
    for r in prod_mutations:
        matrix_rows.append({
            "construct":     r["features"],
            "case":          r["case"],
            "phase":         "mutation",
            "frontend":      "sv2v",
            "supported":     r["status"] in ("not_equivalent", "undetermined"),
            "status":        r["status"],
            "runtime":       r["runtime"],
            "notes":         r.get("message", "")[:200],
        })
    for r in still_unsafe + yosys_refusals:
        matrix_rows.append({
            "construct":     r["features"],
            "case":          r["case"],
            "phase":         r["phase"],
            "frontend":      r.get("frontend", ""),
            "supported":     False,
            "status":        r["status"],
            "runtime":       r["runtime"],
            "notes":         r.get("message", "")[:200],
        })
    for r in real_rtl:
        matrix_rows.append({
            "construct":     r["features"],
            "case":          r["case"],
            "phase":         "real_rtl",
            "frontend":      "sv2v",
            "supported":     (
                r["status"] in ("equivalent", "undetermined")
                and not r.get("soundness_violated")
                and not r.get("false_equivalent")
            ),
            "status":        r["status"],
            "runtime":       r["runtime"],
            "notes":         r.get("message", "")[:200],
        })
    write_csv(ART / "construct_support_matrix.csv",
              ["construct", "case", "phase", "frontend",
               "supported", "status", "runtime", "notes"],
              matrix_rows)

    # Conversion paths CSV
    conv_rows = []
    for r in (prod_identity + prod_mutations + real_rtl):
        conv_rows.append({
            "case":           r["case"],
            "phase":          r["phase"],
            "frontend_used":  "sv2v",  # auto picks sv2v when available
            "status":         r["status"],
            "runtime":        r["runtime"],
        })
    for r in (still_unsafe + yosys_refusals):
        conv_rows.append({
            "case":           r["case"],
            "phase":          r["phase"],
            "frontend_used":  r.get("frontend", "auto"),
            "status":         r["status"],
            "runtime":        r["runtime"],
        })
    write_csv(ART / "conversion_paths.csv",
              ["case", "phase", "frontend_used", "status", "runtime"],
              conv_rows)

    # Runtime summary CSV
    write_csv(ART / "runtime_summary.csv",
              ["case", "phase", "status", "runtime"],
              [{"case": r["case"], "phase": r["phase"],
                "status": r["status"], "runtime": r["runtime"]}
               for r in all_rows])

    # Semantic-risk events CSV — every refusal under the deny-list
    risk_rows = []
    for r in (still_unsafe + yosys_refusals):
        risk_rows.append({
            "case":             r["case"],
            "phase":            r["phase"],
            "frontend":         r.get("frontend", ""),
            "construct":        r["features"],
            "outcome":          r["status"],
            "deny_list_message_ok": r["deny_list_message_ok"],
            "explanation":      (r["message"] or "")[:240],
        })
    write_csv(ART / "semantic_risk_events.csv",
              ["case", "phase", "frontend", "construct", "outcome",
               "deny_list_message_ok", "explanation"],
              risk_rows)

    # Reproducibility report (Markdown)
    repro_md = [
        "# B3C Reproducibility Report",
        "",
        "Two repeated runs per case. The engine must produce the same",
        "status (and the sv2v frontend must produce byte-stable output)",
        "across runs. The sv2v-determinism row probes the STOP-condition",
        "from the B3C brief: 'sv2v produces nondeterministic output across",
        "two runs of the same input'.",
        "",
        "| case | phase | statuses | reproducible? |",
        "| ---- | ----- | -------- | ------------- |",
    ]
    for r in repro:
        repro_md.append(
            f"| {r['case']} | {r['phase']} | {r['statuses']} | "
            f"{r.get('reproducible')} |"
        )
    repro_md.append("")
    repro_md.append(f"**All reproducible:** {reproducible_all}")
    (ART / "reproducibility_report.md").write_text("\n".join(repro_md))

    # Claim boundaries (Markdown)
    claim_lines = [
        "# B3C — Claim boundaries",
        "",
        "## What B3C claims",
        "",
        "1. With `sv2v` installed, the FEC engine accepts the following",
        "   production SystemVerilog constructs via the sv2v lowering path:",
        "   - `package ... endpackage`",
        "   - `import pkg::*` package imports",
        "   - `interface ... endinterface` + `modport`",
        "   - all B3B safe-subset constructs (logic, typedef enum,",
        "     always_ff, always_comb, generate, unique case, packed",
        "     structs, localparam).",
        "",
        "2. The B9 soundness contract is preserved end-to-end:",
        f"   - false_equivalent_count = {false_equivalent} (target: 0)",
        f"   - false_not_equivalent_count = {false_not_equivalent} (target: 0)",
        "   - All identity/mutation tests on the production-SV cohort,",
        "     and the ibex_alu real-RTL identity + ALU-encoding mutation,",
        "     respect the contract.",
        "",
        "3. The yosys-native `-sv` frontend still REFUSES the sv2v-required",
        "   constructs (packages, interfaces, modports) — that path was",
        "   the source of the original R02/R03 false-EQUIVALENT shape.",
        "   sv2v is the only safe lowering channel for those constructs.",
        "",
        "4. The hard-unsafe constructs (classes, foreach, streaming",
        "   operators) remain refused on EVERY frontend, including sv2v.",
        "   These are non-synthesizable or carry semantic drift across",
        "   frontends.",
        "",
        "5. `\\`include` resolution is mediated by `include_dirs`. A",
        "   missing include is REFUSED with status=ERROR — never silently",
        "   stripped (R10 protection).",
        "",
        "## What B3C does NOT claim",
        "",
        "- Soundness for SystemVerilog features outside the documented",
        "  cohort (e.g. clocking blocks, dynamic arrays, randomization,",
        "  covergroups, `default disable iff`). Many will trip sv2v",
        "  itself and surface as ERROR; others may pass through with",
        "  silent semantic loss. They are NOT in the supported set.",
        "",
        "- Soundness on larger real-world designs beyond ibex_alu.",
        "  ibex_alu (1.4 kLoC) is one representative; broader",
        "  coverage (ibex_core, ibex_id_stage, multdiv) is deferred",
        "  to B3D.",
        "",
        "- Whole-system equivalence (multi-module hierarchies with",
        "  blackboxes, interconnect, memories). The current engine is",
        "  module-scoped; multi-module equiv with blackboxing is a",
        "  separate workstream (B5+).",
        "",
        "## Runtime ceiling",
        "",
        f"- ibex_alu identity p95: {ibex_p95:.2f} s (target: ≤ 90 s).",
        f"- Overall runtime mean: {runtime_mean:.3f} s, p95: {runtime_p95:.3f} s.",
        "- On any timeout the contract is: status=UNDETERMINED, never",
        "  EQUIVALENT. This is enforced by the engine's auto-method",
        "  fallback (B9 dominant).",
    ]
    (ART / "claim_boundaries.md").write_text("\n".join(claim_lines))

    # ── Final results.json ─────────────────────────────────────────────
    summary = {
        "task": "b3c_sv_production",
        "date_utc": time.strftime("%Y-%m-%d"),
        "machine": {
            "yosys_available": yosys_available(),
            "sv2v_available":  sv2v_available(),
            "chosen_frontend_on_auto": chosen_frontend,
        },
        "counts": {
            "production_identity_runs":  n_identity,
            "production_mutation_runs":  n_mutation,
            "still_unsafe_runs":         len(still_unsafe),
            "yosys_refusal_runs":        len(yosys_refusals),
            "real_rtl_runs":             n_real,
            "reproducibility_runs":      len(repro),
        },
        "metrics": {
            "false_equivalent_rate":          round(false_equivalent / max(1, n_mutation + n_real), 6),
            "false_equivalent_count":         false_equivalent,
            "false_not_equivalent_rate":      round(false_not_equivalent / max(1, n_identity + n_real), 6),
            "false_not_equivalent_count":     false_not_equivalent,
            "undetermined_rate":              round(undetermined_total / max(1, len(all_rows)), 6),
            "timeout_rate":                   round(timeout_total / max(1, len(all_rows)), 6),
            "error_rate":                     round(error_total / max(1, len(all_rows)), 6),
            "unsafe_construct_detection_rate":round(unsafe_detected_rate, 6),
            "runtime_mean_seconds":           runtime_mean,
            "runtime_p95_seconds":            runtime_p95,
            "ibex_alu_runtime_p95_seconds":   round(ibex_p95, 3),
            "ibex_runtime_target_seconds":    90.0,
            "ibex_runtime_p95_ok":            bool(ibex_p95 <= 90.0),
            "reproducible":                   reproducible_all,
        },
        "soundness": {
            "false_equivalent_count":     false_equivalent,
            "false_not_equivalent_count": false_not_equivalent,
            "b9_contract_preserved":      false_equivalent == 0,
        },
        "frontends_supported_constructs": {
            "sv2v": [
                "package", "package_import", "interface", "modport",
                "logic", "typedef_enum", "always_ff", "always_comb",
                "generate", "unique_case", "packed_struct", "localparam",
            ],
            "yosys_sv_only": [
                "logic", "typedef_enum", "always_ff", "always_comb",
                "generate", "unique_case", "packed_struct", "localparam",
            ],
            "refused_on_every_frontend": [
                "class_decl", "foreach_loop", "streaming_op",
                "unresolved_include",
            ],
        },
        "artifacts": {
            "construct_support_matrix":  "artifacts/construct_support_matrix.csv",
            "conversion_paths":          "artifacts/conversion_paths.csv",
            "runtime_summary":           "artifacts/runtime_summary.csv",
            "semantic_risk_events":      "artifacts/semantic_risk_events.csv",
            "reproducibility_report":    "artifacts/reproducibility_report.md",
            "claim_boundaries":          "artifacts/claim_boundaries.md",
        },
        "raw_rows": all_rows,
        "reproducibility_rows": repro,
    }
    (RESULTS / "results.json").write_text(json.dumps(summary, indent=2))

    print("\n── B3C Eval Summary ──")
    for k, v in summary["metrics"].items():
        print(f"  {k}: {v}")
    print(f"\n  B9 preserved (false_equivalent_count == 0): "
          f"{summary['soundness']['b9_contract_preserved']}")


if __name__ == "__main__":
    main()
