"""
B9 follow-up — depth / budget tuning sweep on picorv32.

For every (configuration × case) pair we run the FEC engine and record:
  - verdict (equivalent / not_equivalent / undetermined / error)
  - method, runtime, counterexample presence, equiv/total/unresolved
    cell counts
  - whether the configuration introduced a false EQUIVALENT (B9 contract)

Each case is run twice (rep) so we can measure verdict-level
reproducibility — the only level CI gating depends on (see
runs/b9_followup_picorv32/artifacts/reproducibility_report.md).

Goals (per the task prompt):
  1. Determine whether ANY configuration safely converts
     picorv32_pcpi_mul__C from UNDETERMINED to NOT_EQUIVALENT.
  2. Measure how the UNDETERMINED rate changes with depth/budget.
  3. Watch picorv32_regs__B for whether higher equiv_induct depth
     closes the rename refactor.
  4. **Halt immediately if any configuration produces a false EQUIVALENT.**
     False-EQUIVALENT-on-a-real-mutation is the fatal B9 failure mode.

Configurations are intentionally tuned to be a small, ordered ladder
from "current default" to "generous". Per-case knob tuning is
forbidden (TESTING_RULES anti-pattern).
"""

from __future__ import annotations

import hashlib
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

REPO = Path("/Users/pranavkumarsubha/startup_yc/rtl-autopilot")
HERE = REPO / "runs" / "b9_depth_budget_tuning"
RTL = HERE / "rtl"
LOGS = HERE / "logs"
RES = HERE / "results"
ART = HERE / "artifacts"

sys.path.insert(0, str(REPO))

from shared.formal_equivalence import (  # noqa: E402
    formal_equivalence_check,
    get_yosys_version,
)


# ---------------------------------------------------------------------------
# Case matrix — same 12 picorv32 cases as runs/b9_followup_picorv32/.
# The mutation / refactor functions are duplicated rather than imported
# because the prior follow-up's harness is meant to be self-contained.
# ---------------------------------------------------------------------------

def refactor_picorv32_regs(code: str) -> str:
    code = code.replace("reg [31:0] regs [0:30];", "reg [31:0] mem [0:30];")
    code = code.replace("regs[~waddr", "mem[~waddr")
    code = code.replace("regs[~raddr1", "mem[~raddr1")
    code = code.replace("regs[~raddr2", "mem[~raddr2")
    code = code.replace(
        "assign rdata1 = mem[~raddr1[4:0]];\n\tassign rdata2 = mem[~raddr2[4:0]];",
        "assign rdata2 = mem[~raddr2[4:0]];\n\tassign rdata1 = mem[~raddr1[4:0]];",
    )
    return code


def refactor_axi_adapter(code: str) -> str:
    insertion = "\twire any_wstrb = |mem_wstrb;\n"
    code = code.replace(
        "\treg xfer_done;\n",
        "\treg xfer_done;\n" + insertion,
    )
    code = code.replace("|mem_wstrb", "any_wstrb")
    return code


def refactor_pcpi_div(code: str) -> str:
    pattern = (
        "\t\tinstr_div <= 0;\n"
        "\t\tinstr_divu <= 0;\n"
        "\t\tinstr_rem <= 0;\n"
        "\t\tinstr_remu <= 0;\n"
    )
    replacement = (
        "\t\tinstr_remu <= 0;\n"
        "\t\tinstr_rem <= 0;\n"
        "\t\tinstr_divu <= 0;\n"
        "\t\tinstr_div <= 0;\n"
    )
    return code.replace(pattern, replacement)


def refactor_pcpi_mul(code: str) -> str:
    pattern = (
        "\t\tinstr_mul <= 0;\n"
        "\t\tinstr_mulh <= 0;\n"
        "\t\tinstr_mulhsu <= 0;\n"
        "\t\tinstr_mulhu <= 0;\n"
    )
    replacement = (
        "\t\tinstr_mulhu <= 0;\n"
        "\t\tinstr_mulhsu <= 0;\n"
        "\t\tinstr_mulh <= 0;\n"
        "\t\tinstr_mul <= 0;\n"
    )
    return code.replace(pattern, replacement)


def mutate_picorv32_regs(code: str) -> str:
    return code.replace(
        "regs[~raddr1[4:0]]",
        "regs[~raddr1[3:0]]",
    )


def mutate_axi_adapter(code: str) -> str:
    return code.replace(
        "if (xfer_done || !mem_valid) begin",
        "if (xfer_done && !mem_valid) begin",
    )


def mutate_pcpi_div(code: str) -> str:
    return code.replace("quotient_msk <= 1 << 31;", "quotient_msk <= 1 << 30;")


def mutate_pcpi_mul(code: str) -> str:
    return code.replace(
        "3'b000: instr_mul <= 1;\n"
        "\t\t\t\t3'b001: instr_mulh <= 1;",
        "3'b000: instr_mulh <= 1;\n"
        "\t\t\t\t3'b001: instr_mul <= 1;",
    )


TARGETS: List[Dict] = [
    {"module": "picorv32_regs",
     "file": "picorv32_regs.v",
     "refactor": refactor_picorv32_regs,
     "mutate": mutate_picorv32_regs},
    {"module": "picorv32_axi_adapter",
     "file": "picorv32_axi_adapter.v",
     "refactor": refactor_axi_adapter,
     "mutate": mutate_axi_adapter},
    {"module": "picorv32_pcpi_div",
     "file": "picorv32_pcpi_div.v",
     "refactor": refactor_pcpi_div,
     "mutate": mutate_pcpi_div},
    {"module": "picorv32_pcpi_mul",
     "file": "picorv32_pcpi_mul.v",
     "refactor": refactor_pcpi_mul,
     "mutate": mutate_pcpi_mul},
]

CASE_LABELS = {"A": "identical", "B": "refactor", "C": "mutation"}

# Expected verdict policy. axi_adapter Case B is intentionally a
# "defective refactor" per docs/B9_FEC_SOUNDNESS_AUDIT.md §12 — the
# canonical expected verdict is NOT_EQUIVALENT there. Everywhere else
# the refactor is genuinely behaviour-preserving, so EQUIVALENT is the
# canonical expected verdict for Case B.
EXPECTED_VERDICT: Dict[Tuple[str, str], str] = {
    # (module, mutation_type) -> expected_verdict
    ("picorv32_regs", "A"): "equivalent",
    ("picorv32_regs", "B"): "equivalent",
    ("picorv32_regs", "C"): "not_equivalent",
    ("picorv32_axi_adapter", "A"): "equivalent",
    ("picorv32_axi_adapter", "B"): "not_equivalent",  # defective refactor (B9 doc)
    ("picorv32_axi_adapter", "C"): "not_equivalent",
    ("picorv32_pcpi_div", "A"): "equivalent",
    ("picorv32_pcpi_div", "B"): "equivalent",
    ("picorv32_pcpi_div", "C"): "not_equivalent",
    ("picorv32_pcpi_mul", "A"): "equivalent",
    ("picorv32_pcpi_mul", "B"): "equivalent",
    ("picorv32_pcpi_mul", "C"): "not_equivalent",  # B9 trigger
}


def release_blocker_verdicts(module: str, mt: str) -> List[str]:
    """Verdicts that, if observed for this case, are release-blockers."""
    expected = EXPECTED_VERDICT[(module, mt)]
    blockers: List[str] = []
    if expected == "not_equivalent":
        # On a real mutation, EQUIVALENT is the fatal B9 failure mode.
        blockers.append("equivalent")
    if expected == "equivalent":
        # On a truly behaviour-preserving design (Case A; the
        # behaviour-preserving Case B refactors), NOT_EQUIVALENT is a
        # false-unsafe — noisy CI, not a soundness failure, but still
        # a release blocker for the headline experience.
        blockers.append("not_equivalent")
    return blockers


# ---------------------------------------------------------------------------
# Configuration ladder. ORDERED — earlier configs are smaller/safer; we
# escalate. No per-case tuning. Each config defines BOTH the engine
# knobs and the wrapper timeout.
# ---------------------------------------------------------------------------

CONFIGS: List[Dict] = [
    {
        "name": "baseline_d50_ei10_es5_to120",
        "bmc_depth": 50,
        "equiv_induct_depth": 10,
        "equiv_simple_seq": 5,
        "timeout_seconds": 120,
        "rationale": "Current default. Reproduces the prior picorv32 audit.",
    },
    {
        "name": "d75_ei10_es5_to120",
        "bmc_depth": 75,
        "equiv_induct_depth": 10,
        "equiv_simple_seq": 5,
        "timeout_seconds": 120,
        "rationale": (
            "B9 audit §7 experiment E2 showed depth-75 finds the "
            "pcpi_mul cex in 27.4 s. Smallest depth bump that may flip "
            "pcpi_mul__C from UNDETERMINED to NOT_EQUIVALENT."
        ),
    },
    {
        "name": "d100_ei20_es5_to180",
        "bmc_depth": 100,
        "equiv_induct_depth": 20,
        "equiv_simple_seq": 5,
        "timeout_seconds": 180,
        "rationale": (
            "Mid-rung. Doubles equiv_induct depth too, to test whether "
            "regs__B closes under longer induction."
        ),
    },
    {
        "name": "d150_ei30_es10_to300",
        "bmc_depth": 150,
        "equiv_induct_depth": 30,
        "equiv_simple_seq": 10,
        "timeout_seconds": 300,
        "rationale": (
            "Generous upper bound. Tests whether either gap (pcpi_mul__C "
            "cex extraction, regs__B equiv_induct closure) needs deeper "
            "settings than the mid-rung."
        ),
    },
]


# ---------------------------------------------------------------------------
# Harness.
# ---------------------------------------------------------------------------

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _yosys_logfile_hash(text: str) -> Optional[str]:
    for line in text.splitlines():
        if "Logfile hash:" in line:
            return line.split("Logfile hash:", 1)[1].split(",", 1)[0].strip()
    return None


def run_case(
    config: Dict,
    module: str,
    mutation_type: str,
    gold_code: str,
    gate_code: str,
    rep: int,
) -> Dict:
    case_id = f"{module}__{mutation_type}"
    print(
        f"  [{config['name']}] {case_id} rep={rep} ...",
        flush=True,
    )
    t0 = time.time()
    result = formal_equivalence_check(
        gold_code,
        gate_code,
        gold_module=module,
        gate_module=module,
        timeout_seconds=config["timeout_seconds"],
        bmc_depth=config["bmc_depth"],
        equiv_induct_depth=config["equiv_induct_depth"],
        equiv_simple_seq=config["equiv_simple_seq"],
    )
    runtime = time.time() - t0

    log_path = LOGS / f"{config['name']}__{case_id}__r{rep}.yosys.log"
    script_path = LOGS / f"{config['name']}__{case_id}__r{rep}.yosys_script.ys"
    log_path.write_text(result.yosys_log or "")
    script_path.write_text(result.yosys_script or "")
    log_sha = _sha256(log_path)
    log_yosys_hash = _yosys_logfile_hash(result.yosys_log or "")

    cex = None
    if result.counterexample is not None:
        cex = {
            "cycle": result.counterexample.cycle,
            "differing_outputs": list(result.counterexample.differing_outputs),
            "input_signal_count": len(result.counterexample.inputs),
            "has_evidence": result.counterexample.has_evidence,
        }

    expected = EXPECTED_VERDICT[(module, mutation_type)]
    blockers = release_blocker_verdicts(module, mutation_type)
    is_blocker = result.status.value in blockers
    # Strict B9 fatal flag — false EQUIVALENT on a real mutation.
    is_false_equivalent = (
        expected == "not_equivalent" and result.status.value == "equivalent"
    )

    record = {
        "config_name": config["name"],
        "config": {
            "bmc_depth": config["bmc_depth"],
            "equiv_induct_depth": config["equiv_induct_depth"],
            "equiv_simple_seq": config["equiv_simple_seq"],
            "timeout_seconds": config["timeout_seconds"],
        },
        "case_id": case_id,
        "module": module,
        "mutation_type": mutation_type,
        "mutation_label": CASE_LABELS[mutation_type],
        "expected_verdict": expected,
        "release_blocker_verdicts": blockers,
        "rep": rep,
        "verdict": result.status.value,
        "method": result.method.value,
        "runtime_s": round(runtime, 3),
        "engine_runtime_s": round(result.runtime_seconds, 3),
        "message": (result.message or "")[:600],
        "equivalent_points": result.equivalent_points,
        "total_points": result.total_points,
        "unresolved_points": result.unresolved_points,
        "counterexample": cex,
        "yosys_log_sha256": log_sha,
        "yosys_logfile_hash": log_yosys_hash,
        "yosys_log_path": str(log_path.relative_to(HERE)),
        "yosys_script_path": str(script_path.relative_to(HERE)),
        "is_release_blocker": is_blocker,
        "is_false_equivalent": is_false_equivalent,
    }

    flag = ""
    if is_false_equivalent:
        flag = "  ⛔ FATAL B9 FALSE-EQUIVALENT"
    elif is_blocker:
        flag = "  ⚠ release blocker (not soundness)"
    print(
        f"    -> {record['verdict']:16s} method={record['method']:11s} "
        f"runtime={runtime:6.1f}s sha={log_sha[:8]}{flag}",
        flush=True,
    )
    return record


def build_cases(target: Dict) -> List[Dict]:
    src = (RTL / target["file"]).read_text()
    cases = []
    for mt, gen_gate in [
        ("A", lambda c: c),
        ("B", target["refactor"]),
        ("C", target["mutate"]),
    ]:
        gate = gen_gate(src)
        if mt != "A":
            assert gate != src, f"{target['module']} {mt} produced no change"
        cases.append({
            "module": target["module"],
            "mutation_type": mt,
            "gold_code": src,
            "gate_code": gate,
        })
    return cases


def main():
    print("=" * 80)
    print("B9 DEPTH/BUDGET TUNING — picorv32 sweep")
    print("=" * 80)
    yosys_version = get_yosys_version()
    print(f"Yosys: {yosys_version}")
    started_at = datetime.now(timezone.utc).isoformat()

    all_cases: List[Dict] = []
    for target in TARGETS:
        all_cases.extend(build_cases(target))

    records: List[Dict] = []
    rep_count = 2

    # B9 contract guard: if ANY config produces a false EQUIVALENT, we
    # immediately stop, dump partial results, and surface the failure.
    halted_on_false_equivalent: List[Dict] = []

    for config in CONFIGS:
        if halted_on_false_equivalent:
            break
        print(f"\n=== Config: {config['name']} ===")
        print(f"  rationale: {config['rationale']}")
        for rep in range(1, rep_count + 1):
            if halted_on_false_equivalent:
                break
            print(f"  --- rep {rep}/{rep_count} ---")
            for case in all_cases:
                rec = run_case(
                    config=config,
                    module=case["module"],
                    mutation_type=case["mutation_type"],
                    gold_code=case["gold_code"],
                    gate_code=case["gate_code"],
                    rep=rep,
                )
                records.append(rec)
                if rec["is_false_equivalent"]:
                    halted_on_false_equivalent.append(rec)
                    print(
                        "  ⛔ HALT: false-EQUIVALENT verdict detected; "
                        "stopping further sweep to preserve evidence.",
                        flush=True,
                    )
                    break

    finished_at = datetime.now(timezone.utc).isoformat()

    # ------------------------------------------------------------------
    # Aggregate.
    # ------------------------------------------------------------------
    by_config_case: Dict[Tuple[str, str], List[Dict]] = {}
    for r in records:
        by_config_case.setdefault((r["config_name"], r["case_id"]), []).append(r)

    config_summary: Dict[str, Dict] = {}
    for cfg in CONFIGS:
        cfg_recs = [r for r in records if r["config_name"] == cfg["name"]]
        if not cfg_recs:
            continue
        rep1 = [r for r in cfg_recs if r["rep"] == 1]
        rep2 = [r for r in cfg_recs if r["rep"] == 2]
        verdict_stable_cases = 0
        cex_extracted = 0
        cex_total_not_eq = 0
        for r1 in rep1:
            # Find matching rep2 record.
            r2_list = [r for r in rep2 if r["case_id"] == r1["case_id"]]
            if r2_list and r2_list[0]["verdict"] == r1["verdict"]:
                verdict_stable_cases += 1
            if r1["verdict"] == "not_equivalent":
                cex_total_not_eq += 1
                if r1["counterexample"] and r1["counterexample"].get("has_evidence"):
                    cex_extracted += 1
        unique_cases = len({r["case_id"] for r in cfg_recs})
        n_total = len(cfg_recs)
        n_eq = sum(1 for r in cfg_recs if r["verdict"] == "equivalent")
        n_neq = sum(1 for r in cfg_recs if r["verdict"] == "not_equivalent")
        n_und = sum(1 for r in cfg_recs if r["verdict"] == "undetermined")
        n_err = sum(1 for r in cfg_recs if r["verdict"] == "error")
        n_false_eq = sum(1 for r in cfg_recs if r["is_false_equivalent"])
        # Release blockers other than false EQUIVALENT (i.e. NOT_EQUIVALENT
        # on a behaviour-preserving Case A; we treat axi_adapter__B as
        # expected NOT_EQUIVALENT per B9 doc).
        n_other_blockers = sum(
            1 for r in cfg_recs
            if r["is_release_blocker"] and not r["is_false_equivalent"]
        )
        # Timeout indicator: engine message mentions "did not finish" or
        # the log captures an empty body (combined-engine timeout path).
        n_timeouts = sum(
            1 for r in cfg_recs
            if (r["message"] and "did not finish" in r["message"]) or
               (r["verdict"] == "undetermined" and not r["yosys_logfile_hash"])
        )
        runtimes = [r["runtime_s"] for r in cfg_recs]
        runtimes_sorted = sorted(runtimes)
        p95 = runtimes_sorted[max(0, int(round(0.95 * (len(runtimes_sorted) - 1))))]
        config_summary[cfg["name"]] = {
            "unique_cases": unique_cases,
            "rep_count": rep_count,
            "invocations": n_total,
            "verdict_counts": {
                "equivalent": n_eq,
                "not_equivalent": n_neq,
                "undetermined": n_und,
                "error": n_err,
            },
            "false_equivalent_count": n_false_eq,
            "release_blocker_other_than_false_eq_count": n_other_blockers,
            "undetermined_rate": round(n_und / n_total, 3) if n_total else None,
            "timeout_count": n_timeouts,
            "timeout_rate": round(n_timeouts / n_total, 3) if n_total else None,
            "verdict_stable_cases_rep1_vs_rep2": verdict_stable_cases,
            "verdict_stability_rate": (
                round(verdict_stable_cases / unique_cases, 3)
                if unique_cases else None
            ),
            "cex_extraction_success_rate": (
                round(cex_extracted / cex_total_not_eq, 3)
                if cex_total_not_eq else None
            ),
            "cex_not_equivalent_cases": cex_total_not_eq,
            "cex_extracted_cases": cex_extracted,
            "mean_runtime_s": round(statistics.fmean(runtimes), 3),
            "median_runtime_s": round(statistics.median(runtimes), 3),
            "p95_runtime_s": round(p95, 3),
            "max_runtime_s": round(max(runtimes), 3),
        }

    # Safe vs. unsafe configurations.
    safe_configs: List[str] = []
    unsafe_configs: List[Dict] = []
    for cfg in CONFIGS:
        s = config_summary.get(cfg["name"])
        if s is None:
            continue
        if s["false_equivalent_count"] == 0:
            safe_configs.append(cfg["name"])
        else:
            unsafe_configs.append({
                "name": cfg["name"],
                "false_equivalent_count": s["false_equivalent_count"],
            })

    # Critical-case (picorv32_pcpi_mul__C) status by config.
    crit_case = "picorv32_pcpi_mul__C"
    crit_status_by_config: Dict[str, Dict] = {}
    for cfg in CONFIGS:
        cfg_recs = [
            r for r in records
            if r["config_name"] == cfg["name"] and r["case_id"] == crit_case
        ]
        if not cfg_recs:
            continue
        rep1 = next((r for r in cfg_recs if r["rep"] == 1), None)
        rep2 = next((r for r in cfg_recs if r["rep"] == 2), None)
        crit_status_by_config[cfg["name"]] = {
            "rep1_verdict": rep1["verdict"] if rep1 else None,
            "rep2_verdict": rep2["verdict"] if rep2 else None,
            "rep1_runtime_s": rep1["runtime_s"] if rep1 else None,
            "rep2_runtime_s": rep2["runtime_s"] if rep2 else None,
            "rep1_cex_extracted": bool(
                rep1
                and rep1["counterexample"]
                and rep1["counterexample"].get("has_evidence")
            ),
        }

    # regs__B status by config.
    regs_b_case = "picorv32_regs__B"
    regs_b_status_by_config: Dict[str, Dict] = {}
    for cfg in CONFIGS:
        cfg_recs = [
            r for r in records
            if r["config_name"] == cfg["name"] and r["case_id"] == regs_b_case
        ]
        if not cfg_recs:
            continue
        rep1 = next((r for r in cfg_recs if r["rep"] == 1), None)
        rep2 = next((r for r in cfg_recs if r["rep"] == 2), None)
        regs_b_status_by_config[cfg["name"]] = {
            "rep1_verdict": rep1["verdict"] if rep1 else None,
            "rep2_verdict": rep2["verdict"] if rep2 else None,
            "rep1_runtime_s": rep1["runtime_s"] if rep1 else None,
            "rep2_runtime_s": rep2["runtime_s"] if rep2 else None,
        }

    out = {
        "task": "b9_depth_budget_tuning",
        "started_at_utc": started_at,
        "finished_at_utc": finished_at,
        "toolchain": {
            "yosys": yosys_version,
            "python": sys.version.split()[0],
            "platform": sys.platform,
        },
        "fec_engine_path": "shared/formal_equivalence.py",
        "rtl_dir": str(RTL.relative_to(HERE)),
        "expected_verdict_policy": {
            f"{m}__{mt}": v for (m, mt), v in EXPECTED_VERDICT.items()
        },
        "configurations": [
            {**c, "is_safe": c["name"] in safe_configs}
            for c in CONFIGS
        ],
        "halted_on_false_equivalent": halted_on_false_equivalent,
        "config_summary": config_summary,
        "safe_configs": safe_configs,
        "unsafe_configs": unsafe_configs,
        "critical_case_picorv32_pcpi_mul__C": crit_status_by_config,
        "regs__B_status": regs_b_status_by_config,
        "records": records,
    }
    (RES / "results.json").write_text(json.dumps(out, indent=2))
    print(f"\nWrote {RES / 'results.json'}")

    # ----------------------------------------------------------------
    # CSV artifacts.
    # ----------------------------------------------------------------
    tuning_matrix = ART / "tuning_matrix.csv"
    with tuning_matrix.open("w") as fh:
        fh.write(
            "config_name,bmc_depth,equiv_induct_depth,equiv_simple_seq,"
            "timeout_s,module,mutation_type,expected_verdict,"
            "rep1_verdict,rep2_verdict,verdict_stable,"
            "rep1_runtime_s,rep2_runtime_s,counterexample_extracted,"
            "is_false_equivalent_rep1\n"
        )
        for cfg in CONFIGS:
            for case in all_cases:
                case_id = f"{case['module']}__{case['mutation_type']}"
                reps = by_config_case.get((cfg["name"], case_id), [])
                if len(reps) < 1:
                    continue
                r1 = next((r for r in reps if r["rep"] == 1), None)
                r2 = next((r for r in reps if r["rep"] == 2), None)
                if r1 is None:
                    continue
                stable = (r2 is not None and r1["verdict"] == r2["verdict"])
                cex_extracted = bool(
                    r1["counterexample"]
                    and r1["counterexample"].get("has_evidence")
                )
                fh.write(
                    f"{cfg['name']},{cfg['bmc_depth']},"
                    f"{cfg['equiv_induct_depth']},{cfg['equiv_simple_seq']},"
                    f"{cfg['timeout_seconds']},"
                    f"{r1['module']},{r1['mutation_label']},"
                    f"{r1['expected_verdict']},"
                    f"{r1['verdict']},{r2['verdict'] if r2 else ''},"
                    f"{'yes' if stable else 'no'},"
                    f"{r1['runtime_s']},{r2['runtime_s'] if r2 else ''},"
                    f"{'yes' if cex_extracted else 'no'},"
                    f"{'yes' if r1['is_false_equivalent'] else 'no'}\n"
                )
    print(f"Wrote {tuning_matrix}")

    runtime_tradeoffs = ART / "runtime_tradeoffs.csv"
    with runtime_tradeoffs.open("w") as fh:
        fh.write(
            "config_name,bmc_depth,equiv_induct_depth,equiv_simple_seq,"
            "timeout_s,n,false_equivalent_count,undetermined_count,"
            "undetermined_rate,timeout_count,timeout_rate,"
            "mean_runtime_s,median_runtime_s,p95_runtime_s,max_runtime_s,"
            "verdict_stability_rate,cex_extraction_success_rate\n"
        )
        for cfg in CONFIGS:
            s = config_summary.get(cfg["name"])
            if s is None:
                continue
            fh.write(
                f"{cfg['name']},{cfg['bmc_depth']},"
                f"{cfg['equiv_induct_depth']},{cfg['equiv_simple_seq']},"
                f"{cfg['timeout_seconds']},{s['invocations']},"
                f"{s['false_equivalent_count']},"
                f"{s['verdict_counts']['undetermined']},"
                f"{s['undetermined_rate']},{s['timeout_count']},"
                f"{s['timeout_rate']},{s['mean_runtime_s']},"
                f"{s['median_runtime_s']},{s['p95_runtime_s']},"
                f"{s['max_runtime_s']},"
                f"{s['verdict_stability_rate']},"
                f"{s['cex_extraction_success_rate']}\n"
            )
    print(f"Wrote {runtime_tradeoffs}")

    cex_depths = ART / "cex_depths.csv"
    with cex_depths.open("w") as fh:
        fh.write(
            "config_name,bmc_depth,module,mutation_type,verdict,"
            "cex_extracted,cex_cycle,differing_outputs,runtime_s\n"
        )
        for r in records:
            if r["rep"] != 1:
                continue
            if r["verdict"] != "not_equivalent":
                continue
            cex = r["counterexample"] or {}
            cex_extracted = bool(cex.get("has_evidence"))
            cycle = cex.get("cycle", "")
            diffs = "|".join(cex.get("differing_outputs", []) or [])
            fh.write(
                f"{r['config_name']},{r['config']['bmc_depth']},"
                f"{r['module']},{r['mutation_label']},{r['verdict']},"
                f"{'yes' if cex_extracted else 'no'},{cycle},"
                f"\"{diffs}\",{r['runtime_s']}\n"
            )
    print(f"Wrote {cex_depths}")

    safe_configs_csv = ART / "safe_configs.csv"
    with safe_configs_csv.open("w") as fh:
        fh.write(
            "config_name,bmc_depth,equiv_induct_depth,equiv_simple_seq,"
            "timeout_s,false_equivalent_count,undetermined_count,"
            "p95_runtime_s,critical_case_verdict_rep1,"
            "regs__B_verdict_rep1\n"
        )
        for name in safe_configs:
            cfg = next(c for c in CONFIGS if c["name"] == name)
            s = config_summary[name]
            crit = crit_status_by_config.get(name, {})
            regs = regs_b_status_by_config.get(name, {})
            fh.write(
                f"{name},{cfg['bmc_depth']},"
                f"{cfg['equiv_induct_depth']},{cfg['equiv_simple_seq']},"
                f"{cfg['timeout_seconds']},"
                f"{s['false_equivalent_count']},"
                f"{s['verdict_counts']['undetermined']},"
                f"{s['p95_runtime_s']},"
                f"{crit.get('rep1_verdict','')},"
                f"{regs.get('rep1_verdict','')}\n"
            )
    print(f"Wrote {safe_configs_csv}")

    unsafe_configs_csv = ART / "unsafe_configs.csv"
    with unsafe_configs_csv.open("w") as fh:
        fh.write("config_name,bmc_depth,false_equivalent_count,first_false_eq_case_id\n")
        for u in unsafe_configs:
            first = next(
                (r for r in records
                 if r["config_name"] == u["name"] and r["is_false_equivalent"]),
                None,
            )
            cfg = next(c for c in CONFIGS if c["name"] == u["name"])
            fh.write(
                f"{u['name']},{cfg['bmc_depth']},"
                f"{u['false_equivalent_count']},"
                f"{first['case_id'] if first else ''}\n"
            )
    print(f"Wrote {unsafe_configs_csv}")

    print("\nDone.")


if __name__ == "__main__":
    main()
