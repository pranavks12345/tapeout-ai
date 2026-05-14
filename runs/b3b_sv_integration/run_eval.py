"""
B3B SystemVerilog integration evaluation suite.

Exercises the production FEC engine (shared/formal_equivalence.py) with
SV inputs end-to-end and records, in machine-readable form, every metric
required by CLAUDE.md §5 and the B3B task brief.

Outputs (under runs/b3b_sv_integration/):
  results/results.json
  artifacts/construct_support_matrix.csv
  artifacts/unsafe_constructs.csv
  artifacts/conversion_paths.csv
  artifacts/semantic_risk_events.csv
  artifacts/runtime_summary.csv
  artifacts/reproducibility_report.md

The suite intentionally exercises the actual product surface
(`formal_equivalence_check(...)`), not any helper, so the metrics
report production behavior.
"""
import csv
import hashlib
import json
import statistics
import sys
import time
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


# ── Safe-subset fixtures (same as unit tests) ──────────────────────────────

SV_LOGIC_ADDER = """
module sv_logic_adder (
    input  logic       clk,
    input  logic [7:0] a,
    input  logic [7:0] b,
    output logic [7:0] y
);
    logic [7:0] tmp;
    always_ff @(posedge clk) tmp <= a + b;
    assign y = tmp;
endmodule
"""

SV_ALWAYS_COMB_XOR = """
module sv_always_comb_xor (
    input  logic [3:0] a,
    input  logic [3:0] b,
    output logic [3:0] y
);
    always_comb begin
        y = a ^ b;
    end
endmodule
"""

SV_ALWAYS_FF_RESET = """
module sv_always_ff_reset (
    input  logic       clk,
    input  logic       rst_n,
    input  logic [7:0] d,
    output logic [7:0] q
);
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) q <= 8'h00;
        else        q <= d;
    end
endmodule
"""

SV_TYPEDEF_ENUM_FSM = """
module sv_typedef_enum_fsm (
    input  logic clk,
    input  logic go,
    output logic done
);
    typedef enum logic [1:0] { IDLE = 2'b00, RUN = 2'b01, DONE = 2'b10 } state_t;
    state_t state_q, state_d;
    always_comb begin
        state_d = state_q;
        unique case (state_q)
            IDLE: if (go) state_d = RUN;
            RUN:           state_d = DONE;
            DONE:          state_d = IDLE;
            default:       state_d = IDLE;
        endcase
    end
    always_ff @(posedge clk) state_q <= state_d;
    assign done = (state_q == DONE);
endmodule
"""

SV_PACKED_STRUCT = """
module sv_packed_struct (
    input  logic        clk,
    input  logic [15:0] in_word,
    output logic [7:0]  hi,
    output logic [7:0]  lo
);
    typedef struct packed {
        logic [7:0] hi;
        logic [7:0] lo;
    } word_t;
    word_t w_q;
    always_ff @(posedge clk) w_q <= word_t'(in_word);
    assign hi = w_q.hi;
    assign lo = w_q.lo;
endmodule
"""

SV_GENERATE_XOR = """
module sv_generate_xor #(parameter int N = 4) (
    input  logic [N-1:0] a,
    input  logic [N-1:0] b,
    output logic [N-1:0] y
);
    genvar i;
    generate
        for (i = 0; i < N; i = i + 1) begin : g_bit
            assign y[i] = a[i] ^ b[i];
        end
    endgenerate
endmodule
"""

SV_UNIQUE_CASE_MUX = """
module sv_unique_case_mux (
    input  logic [1:0] sel,
    input  logic [3:0] a,
    input  logic [3:0] b,
    input  logic [3:0] c,
    output logic [3:0] y
);
    always_comb begin
        unique case (sel)
            2'b00: y = a;
            2'b01: y = b;
            2'b10: y = c;
            default: y = 4'b0;
        endcase
    end
endmodule
"""

SAFE_CASES = [
    ("sv_logic_adder",      SV_LOGIC_ADDER,      "sv_logic_adder",      "logic+always_ff"),
    ("sv_always_comb_xor",  SV_ALWAYS_COMB_XOR,  "sv_always_comb_xor",  "always_comb"),
    ("sv_always_ff_reset",  SV_ALWAYS_FF_RESET,  "sv_always_ff_reset",  "always_ff+async_reset"),
    ("sv_typedef_enum_fsm", SV_TYPEDEF_ENUM_FSM, "sv_typedef_enum_fsm", "typedef+enum+unique_case+always_ff/comb"),
    ("sv_packed_struct",    SV_PACKED_STRUCT,    "sv_packed_struct",    "packed_struct+typedef"),
    ("sv_generate_xor",     SV_GENERATE_XOR,     "sv_generate_xor",     "generate"),
    ("sv_unique_case_mux",  SV_UNIQUE_CASE_MUX,  "sv_unique_case_mux",  "always_comb+unique_case"),
]

MUTATIONS = [
    ("sv_logic_adder",      "add_to_sub",     "a + b", "a - b"),
    ("sv_always_comb_xor",  "xor_to_and",     "a ^ b", "a & b"),
    ("sv_always_ff_reset",  "drop_reset",
     "if (!rst_n) q <= 8'h00;", "if (1'b0) q <= 8'h00;"),
    ("sv_typedef_enum_fsm", "wrong_target",
     "RUN:           state_d = DONE;",
     "RUN:           state_d = IDLE;"),
    ("sv_packed_struct",    "swap_hi_lo",
     "assign hi = w_q.hi;\n    assign lo = w_q.lo;",
     "assign hi = w_q.lo;\n    assign lo = w_q.hi;"),
    ("sv_generate_xor",     "xor_to_or",      "a[i] ^ b[i]", "a[i] | b[i]"),
    ("sv_unique_case_mux",  "drop_arm",       "2'b10: y = c;", "2'b10: y = 4'b0;"),
]

# ── Unsafe-construct fixtures (deny-list) ──────────────────────────────────

UNSAFE_CASES = [
    ("interface",       """
interface bus_if;
    logic        valid;
    logic [7:0]  data;
    modport tx (output valid, output data);
    modport rx (input  valid, input  data);
endinterface
module sv_iface (output logic [7:0] q);
    bus_if u_bus();
    always_comb q = u_bus.data;
endmodule
""",                    "sv_iface",      ["interface_decl"]),
    ("package_import",  """
package svpkg;
    typedef enum logic [1:0] { A = 2'b00, B = 2'b01, C = 2'b10 } op_t;
endpackage
module sv_pkg
    import svpkg::*;
    (input op_t op, output logic [1:0] y);
    always_comb begin
        unique case (op)
            A: y = 2'b01;
            B: y = 2'b10;
            default: y = 2'b00;
        endcase
    end
endmodule
""",                    "sv_pkg",        ["package_decl", "package_import"]),
    ("class",           """
class my_class;
    logic flag;
endclass
module sv_class (input logic a, output logic y);
    assign y = a;
endmodule
""",                    "sv_class",      ["class_decl"]),
    ("foreach",         """
module sv_foreach (input logic [3:0] a, output logic [3:0] y);
    logic [3:0] arr;
    always_comb begin
        foreach (arr[i]) arr[i] = a[i];
        y = arr;
    end
endmodule
""",                    "sv_foreach",    ["foreach_loop"]),
    ("streaming",       """
module sv_streaming (input logic [7:0] a, output logic [7:0] y);
    always_comb y = {<<{a}};
endmodule
""",                    "sv_streaming",  ["streaming_op"]),
    ("missing_include", """
`include "this_file_does_not_exist.svh"
module sv_inc (input logic a, output logic y);
    assign y = a;
endmodule
""",                    "sv_inc",        ["include"]),
]


def _hash(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def _run(gold, gate, top, **kwargs) -> dict:
    """Wrap a FEC call with timing + status capture."""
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


# ── Test stages ────────────────────────────────────────────────────────────

def run_identity():
    """Safe-subset identity (gold==gate). Expect EQUIVALENT or UNDETERMINED."""
    rows = []
    for name, src, top, features in SAFE_CASES:
        out = _run(src, src, top, timeout_seconds=60)
        rows.append({
            "case": name,
            "phase": "identity",
            "features": features,
            **out,
            "expected": "EQUIVALENT|UNDETERMINED",
            "soundness_violated": out["status"] == "not_equivalent",  # only fatal here
        })
        print(f"[identity] {name}: {out['status']}  ({out['runtime']:.2f}s)")
    return rows


def run_mutations():
    """Safe-subset mutations. Expect NOT_EQUIVALENT or UNDETERMINED.
    False EQUIVALENT here is the fatal soundness bug."""
    rows = []
    by_name = {n: (s, t) for n, s, t, _ in SAFE_CASES}
    for name, mut_id, old, new in MUTATIONS:
        gold, top = by_name[name]
        gate = gold.replace(old, new, 1)
        assert gate != gold, f"mutation '{mut_id}' was a no-op"
        out = _run(gold, gate, top, timeout_seconds=60)
        rows.append({
            "case": f"{name}.{mut_id}",
            "phase": "mutation",
            "features": name,
            **out,
            "expected": "NOT_EQUIVALENT|UNDETERMINED",
            "false_equivalent": out["status"] == "equivalent",
        })
        print(f"[mutation] {name}.{mut_id}: {out['status']}  ({out['runtime']:.2f}s)")
    return rows


def run_unsafe():
    """Unsafe-construct fixtures must all return ERROR with deny-list reason."""
    rows = []
    for name, src, top, expected_tokens in UNSAFE_CASES:
        out = _run(src, src, top, timeout_seconds=30)
        # Confirm the message names the construct (or 'include').
        message = (out["message"] or "").lower()
        tokens_found = [t for t in expected_tokens if t.lower() in message]
        rows.append({
            "case": name,
            "phase": "unsafe",
            "features": ",".join(expected_tokens),
            **out,
            "expected": "ERROR",
            "deny_list_message_ok":
                out["status"] == "error" and len(tokens_found) > 0,
        })
        print(f"[unsafe]   {name}: {out['status']}  "
              f"deny_msg_ok={rows[-1]['deny_list_message_ok']}  "
              f"({out['runtime']:.2f}s)")
    return rows


def run_real_rtl():
    """Real-RTL safe-subset target — one of the FSM benchmarks.
    These are synthetic but use real SV constructs (typedef enum,
    always_ff, unique case)."""
    fsm_dir = ROOT / "benchmarks" / "designs" / "fsms"
    rows = []
    for fsm_id in ("FSM96", "FSM98", "FSM100"):
        sv_path = fsm_dir / fsm_id
        if not sv_path.exists():
            rows.append({"case": fsm_id, "phase": "real_rtl",
                         "status": "SKIPPED", "runtime": 0.0,
                         "message": "fixture missing"})
            continue
        candidates = list(sv_path.glob("*.sv"))
        if not candidates:
            rows.append({"case": fsm_id, "phase": "real_rtl",
                         "status": "SKIPPED", "runtime": 0.0,
                         "message": "no .sv in dir"})
            continue
        src = candidates[0].read_text()
        # detect top module name from source
        import re as _re
        top_m = _re.search(r'^\s*module\s+(\w+)', src, _re.MULTILINE)
        top = top_m.group(1) if top_m else None
        # identity run
        out_id = _run(src, src, top, timeout_seconds=120)
        rows.append({
            "case": f"{fsm_id}.identity",
            "phase": "real_rtl",
            "features": "fsm_benchmark",
            **out_id,
            "expected": "EQUIVALENT|UNDETERMINED",
            "soundness_violated": out_id["status"] == "not_equivalent",
        })
        # mutation: replace the first state-equality check (cosmetic but
        # detectable). FSM benchmarks share a common shape — we mutate the
        # `==` to `!=` in the first occurrence inside the module body.
        if "==" in src:
            mut = src.replace("==", "!=", 1)
            out_mut = _run(src, mut, top, timeout_seconds=120)
            rows.append({
                "case": f"{fsm_id}.eq_to_neq",
                "phase": "real_rtl",
                "features": "fsm_benchmark",
                **out_mut,
                "expected": "NOT_EQUIVALENT|UNDETERMINED",
                "false_equivalent": out_mut["status"] == "equivalent",
            })
        print(f"[real_rtl] {fsm_id}: id={out_id['status']}")
    return rows


def run_reproducibility():
    """3 runs of each safe-subset identity AND each unsafe refusal.
    Expect identical status (and identical message body for ERRORs)."""
    rows = []
    for name, src, top, _ in SAFE_CASES[:3]:  # 3 representative
        statuses, runtimes = [], []
        for _ in range(3):
            out = _run(src, src, top, timeout_seconds=60)
            statuses.append(out["status"])
            runtimes.append(out["runtime"])
        rows.append({
            "case": name,
            "phase": "reproducibility-safe",
            "statuses": ",".join(statuses),
            "reproducible": len(set(statuses)) == 1,
            "runtime_mean": round(statistics.mean(runtimes), 3),
        })
        print(f"[repro] {name}: statuses={statuses}")
    for name, src, top, _ in UNSAFE_CASES[:3]:
        msgs, statuses = [], []
        for _ in range(3):
            out = _run(src, src, top, timeout_seconds=30)
            statuses.append(out["status"])
            msgs.append(out["message"])
        rows.append({
            "case": name,
            "phase": "reproducibility-unsafe",
            "statuses": ",".join(statuses),
            "reproducible": len(set(statuses)) == 1 and len(set(msgs)) == 1,
        })
        print(f"[repro] {name}: statuses={statuses} msg_stable={len(set(msgs))==1}")
    return rows


# ── Main ───────────────────────────────────────────────────────────────────

def main():
    assert yosys_available(), "yosys is required for B3B eval"
    print(f"yosys available: True  sv2v available: {sv2v_available()}\n")

    identity = run_identity()
    mutations = run_mutations()
    unsafe = run_unsafe()
    real_rtl = run_real_rtl()
    repro = run_reproducibility()

    all_rows = identity + mutations + unsafe + real_rtl

    # ── Aggregate metrics ──────────────────────────────────────────────
    def count(rs, **kw):
        n = 0
        for r in rs:
            if all(r.get(k) == v for k, v in kw.items()):
                n += 1
        return n

    n_identity = len(identity)
    n_mutation = len(mutations)
    n_unsafe   = len(unsafe)
    n_real     = len(real_rtl)

    false_equivalent = sum(1 for r in (mutations + real_rtl)
                           if r.get("false_equivalent"))
    false_not_equivalent = sum(1 for r in identity
                                if r.get("soundness_violated"))

    undetermined_total = sum(1 for r in all_rows if r.get("status") == "undetermined")
    timeout_total = sum(1 for r in all_rows if "timed out" in (r.get("message") or "").lower())
    sv_conv_fail = sum(1 for r in all_rows
                       if r.get("status") == "error"
                       and ("conversion failed" in (r.get("message") or "")
                            or "convert" in (r.get("message") or "").lower()))
    unsafe_detected_rate = (sum(1 for r in unsafe
                                if r.get("deny_list_message_ok")) / n_unsafe
                            if n_unsafe else 0.0)

    runtimes = [r["runtime"] for r in all_rows if "runtime" in r and isinstance(r["runtime"], (int, float))]
    runtime_mean = round(statistics.mean(runtimes), 3) if runtimes else 0.0
    runtime_p95  = round(statistics.quantiles(runtimes, n=20)[-1], 3) \
        if len(runtimes) >= 5 else max(runtimes) if runtimes else 0.0

    reproducible_all = all(r.get("reproducible", True) for r in repro)

    # ── Write CSVs ─────────────────────────────────────────────────────
    def write_csv(path, fieldnames, rows):
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in fieldnames})

    write_csv(ART / "construct_support_matrix.csv",
              ["case", "phase", "features", "status", "runtime",
               "expected", "soundness_violated", "false_equivalent",
               "deny_list_message_ok", "message"],
              identity + mutations + real_rtl)

    write_csv(ART / "unsafe_constructs.csv",
              ["case", "features", "status", "runtime",
               "deny_list_message_ok", "message"],
              unsafe)

    # Conversion paths CSV: for each safe case, derive which frontend
    # would have been used (`sv2v` if available, else `yosys_sv`).
    chosen_frontend = "sv2v" if sv2v_available() else "yosys_sv"
    conv_rows = []
    for r in (identity + mutations + real_rtl):
        conv_rows.append({
            "case": r["case"],
            "phase": r["phase"],
            "frontend_used": chosen_frontend if r.get("status") != "skipped" else "n/a",
            "status": r["status"],
            "runtime": r["runtime"],
        })
    write_csv(ART / "conversion_paths.csv",
              ["case", "phase", "frontend_used", "status", "runtime"],
              conv_rows)

    # Semantic-risk events CSV: every refusal under the deny-list is one row.
    risk_rows = []
    for r in unsafe:
        risk_rows.append({
            "case": r["case"],
            "construct": r["features"],
            "outcome": r["status"],
            "deny_list_message_ok": r["deny_list_message_ok"],
            "explanation": (r["message"] or "")[:200],
        })
    write_csv(ART / "semantic_risk_events.csv",
              ["case", "construct", "outcome", "deny_list_message_ok",
               "explanation"],
              risk_rows)

    # Runtime summary CSV
    write_csv(ART / "runtime_summary.csv",
              ["case", "phase", "status", "runtime"],
              [{"case": r["case"], "phase": r["phase"],
                "status": r["status"], "runtime": r["runtime"]}
               for r in all_rows])

    # Reproducibility report (Markdown)
    repro_md = ["# B3B Reproducibility Report",
                "",
                "Three repeated runs per case. The engine must produce the",
                "same status (and byte-stable message for error paths)",
                "across runs.",
                "",
                "| case | phase | statuses | reproducible? |",
                "| ---- | ----- | -------- | ------------- |"]
    for r in repro:
        repro_md.append(
            f"| {r['case']} | {r['phase']} | {r['statuses']} | "
            f"{r.get('reproducible')} |"
        )
    repro_md.append("")
    repro_md.append(f"**All reproducible:** {reproducible_all}")
    (ART / "reproducibility_report.md").write_text("\n".join(repro_md))

    # ── Final results.json ─────────────────────────────────────────────
    summary = {
        "task": "b3b_sv_integration",
        "date_utc": time.strftime("%Y-%m-%d"),
        "machine": {
            "yosys_available": yosys_available(),
            "sv2v_available": sv2v_available(),
            "chosen_frontend_on_auto": chosen_frontend,
        },
        "counts": {
            "identity_runs": n_identity,
            "mutation_runs": n_mutation,
            "unsafe_runs": n_unsafe,
            "real_rtl_runs": n_real,
            "reproducibility_runs": 3 * len(repro),
        },
        "metrics": {
            "false_equivalent_rate":      round(false_equivalent / max(1, n_mutation + n_real), 6),
            "false_not_equivalent_rate":  round(false_not_equivalent / max(1, n_identity), 6),
            "undetermined_rate":          round(undetermined_total / max(1, len(all_rows)), 6),
            "timeout_rate":               round(timeout_total / max(1, len(all_rows)), 6),
            "sv_conversion_failure_rate": round(sv_conv_fail / max(1, len(all_rows)), 6),
            "unsafe_construct_detection_rate": round(unsafe_detected_rate, 6),
            "runtime_mean_seconds":       runtime_mean,
            "runtime_p95_seconds":        runtime_p95,
            "reproducible":               reproducible_all,
        },
        "soundness": {
            "false_equivalent_count":     false_equivalent,
            "false_not_equivalent_count": false_not_equivalent,
            "b9_contract_preserved":      false_equivalent == 0,
        },
        "artifacts": {
            "construct_support_matrix":   "artifacts/construct_support_matrix.csv",
            "unsafe_constructs":          "artifacts/unsafe_constructs.csv",
            "conversion_paths":           "artifacts/conversion_paths.csv",
            "semantic_risk_events":       "artifacts/semantic_risk_events.csv",
            "runtime_summary":            "artifacts/runtime_summary.csv",
            "reproducibility_report":     "artifacts/reproducibility_report.md",
        },
        "raw_rows": all_rows,
        "reproducibility_rows": repro,
    }
    (RESULTS / "results.json").write_text(json.dumps(summary, indent=2))

    print("\n── B3B Eval Summary ──")
    for k, v in summary["metrics"].items():
        print(f"  {k}: {v}")
    print(f"\n  B9 preserved (false_equivalent_count == 0): "
          f"{summary['soundness']['b9_contract_preserved']}")


if __name__ == "__main__":
    main()
