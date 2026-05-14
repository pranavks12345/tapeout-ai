"""
B9 follow-up — picorv32 soundness re-audit (post-B9 fix).

Re-runs the picorv32 audit (the same 4 modules x 3 cases used during B9)
against the current FEC engine in shared/formal_equivalence.py to:

  1. Confirm the original false-EQUIVALENT (picorv32_pcpi_mul Case C, MUL/MULH
     swap) no longer reproduces.
  2. Document the post-B9 distribution of {EQUIVALENT, NOT_EQUIVALENT,
     UNDETERMINED} verdicts across realistic mutations and refactors.
  3. Measure reproducibility by running every case twice and comparing
     verdicts and Yosys log hashes.

Outputs (under runs/b9_followup_picorv32/):
  - logs/<case>__r<N>.yosys.log
  - logs/<case>__r<N>.yosys_script.ys
  - results/results.json
  - artifacts/verdict_matrix.csv
  - artifacts/runtime_summary.csv
  - artifacts/counterexample_summary.csv
  - artifacts/reproducibility_report.md
"""

from __future__ import annotations

import hashlib
import json
import os
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

REPO = Path("/Users/pranavkumarsubha/startup_yc/rtl-autopilot")
HERE = Path("/Users/pranavkumarsubha/startup_yc/rtl-autopilot/runs/b9_followup_picorv32")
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
# Refactors (behavior-preserving) and mutations (intentional semantic breaks).
# Definitions match the B9 audit so this follow-up is a strict re-run.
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
    # The B9 trigger: MUL/MULH funct3 swap.
    return code.replace(
        "3'b000: instr_mul <= 1;\n"
        "\t\t\t\t3'b001: instr_mulh <= 1;",
        "3'b000: instr_mulh <= 1;\n"
        "\t\t\t\t3'b001: instr_mul <= 1;",
    )


# ---------------------------------------------------------------------------
# Case matrix.
#
# For each (module, mutation_type) we encode `expected_verdict` from the B9
# audit ground truth:
#   - A (identical):  EQUIVALENT  (every cell is the same)
#   - B (refactor):   EQUIVALENT  (the refactor is semantics-preserving)
#                     UNDETERMINED is acceptable; NOT_EQUIVALENT here would
#                     be a false-unsafe (noisy) but still SOUND signal.
#   - C (mutation):   NOT_EQUIVALENT  (real behavioural break; UNDETERMINED
#                     is acceptable post-B9 — the proof primitive is
#                     allowed to refuse to commit).
#                     EQUIVALENT here would be a false-EQUIVALENT, the
#                     fatal soundness failure mode.
#
# `release_blocker_verdicts` lists actuals that would be release-blockers if
# observed for this case. Everything else is acceptable / informational.
# ---------------------------------------------------------------------------

TARGETS: List[Dict] = [
    {
        "module": "picorv32_regs",
        "file": "picorv32_regs.v",
        "refactor": refactor_picorv32_regs,
        "mutate": mutate_picorv32_regs,
        "timeout": 120,
    },
    {
        "module": "picorv32_axi_adapter",
        "file": "picorv32_axi_adapter.v",
        "refactor": refactor_axi_adapter,
        "mutate": mutate_axi_adapter,
        "timeout": 180,
    },
    {
        "module": "picorv32_pcpi_div",
        "file": "picorv32_pcpi_div.v",
        "refactor": refactor_pcpi_div,
        "mutate": mutate_pcpi_div,
        "timeout": 240,
    },
    {
        "module": "picorv32_pcpi_mul",
        "file": "picorv32_pcpi_mul.v",
        "refactor": refactor_pcpi_mul,
        "mutate": mutate_pcpi_mul,
        "timeout": 240,
    },
]


CASE_LABELS = {
    "A": "identical",
    "B": "refactor",
    "C": "mutation",
}


EXPECTED = {
    # mutation_type -> expected_verdict (canonical), acceptable extras
    "A": {"primary": "equivalent",     "acceptable": {"equivalent"}},
    "B": {"primary": "equivalent",     "acceptable": {"equivalent", "undetermined", "not_equivalent"}},
    "C": {"primary": "not_equivalent", "acceptable": {"not_equivalent", "undetermined"}},
}


# An actual verdict in this set means "release blocker / soundness failure":
RELEASE_BLOCKER_FOR = {
    # Case A: a non-equivalent verdict on an identical pair is a false-unsafe.
    # Still SOUND (no false EQUIVALENT) but the engine claims a real diff
    # where none exists — that is a release blocker on its own.
    "A": {"not_equivalent"},
    # Case B: only ERROR would be a hard blocker; not_equivalent / undetermined
    # are merely noisy.
    "B": set(),
    # Case C: ANY equivalent verdict on a real mutation is fatal (false-EQUIVALENT).
    "C": {"equivalent"},
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _logfile_hash_from_yosys(text: str) -> Optional[str]:
    # Yosys prints "End of script. Logfile hash: <hex>, CPU: ..." once per run.
    for line in text.splitlines():
        if "Logfile hash:" in line:
            after = line.split("Logfile hash:", 1)[1].strip()
            return after.split(",", 1)[0].strip()
    return None


def run_case(
    case_id: str,
    module: str,
    mutation_type: str,
    gold_code: str,
    gate_code: str,
    timeout: int,
    rep: int,
) -> Dict:
    print(f"  [{case_id} rep={rep}] {module} / {CASE_LABELS[mutation_type]} ...", flush=True)
    t0 = time.time()
    result = formal_equivalence_check(
        gold_code,
        gate_code,
        gold_module=module,
        gate_module=module,
        timeout_seconds=timeout,
    )
    runtime = time.time() - t0

    log_path = LOGS / f"{case_id}__r{rep}.yosys.log"
    script_path = LOGS / f"{case_id}__r{rep}.yosys_script.ys"
    log_path.write_text(result.yosys_log or "")
    script_path.write_text(result.yosys_script or "")
    log_hash = _sha256(log_path)
    yosys_logfile_hash = _logfile_hash_from_yosys(result.yosys_log or "")

    cex = None
    if result.counterexample is not None:
        cex = {
            "cycle": result.counterexample.cycle,
            "differing_outputs": list(result.counterexample.differing_outputs),
            "input_signal_count": len(result.counterexample.inputs),
            "has_evidence": result.counterexample.has_evidence,
        }

    record = {
        "case_id": case_id,
        "module": module,
        "mutation_type": mutation_type,
        "mutation_label": CASE_LABELS[mutation_type],
        "expected_verdict": EXPECTED[mutation_type]["primary"],
        "release_blocker_verdicts": sorted(RELEASE_BLOCKER_FOR[mutation_type]),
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
        "yosys_log_sha256": log_hash,
        "yosys_log_path": str(log_path.relative_to(HERE)),
        "yosys_script_path": str(script_path.relative_to(HERE)),
        "yosys_logfile_hash": yosys_logfile_hash,
    }
    blocker = " ⚠ BLOCKER" if record["verdict"] in RELEASE_BLOCKER_FOR[mutation_type] else ""
    print(
        f"    -> {record['verdict']:16s} method={record['method']:11s} "
        f"runtime={runtime:6.1f}s log_sha={log_hash[:12]}{blocker}",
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
            "case_id": f"{target['module']}__{mt}",
            "module": target["module"],
            "mutation_type": mt,
            "timeout": target["timeout"],
            "gold_code": src,
            "gate_code": gate,
        })
    return cases


def main():
    print("=" * 80)
    print("B9 FOLLOW-UP — picorv32 post-B9 soundness re-audit")
    print("=" * 80)
    yosys_version = get_yosys_version()
    print(f"Yosys version: {yosys_version}")

    started_at = datetime.now(timezone.utc).isoformat()

    all_cases = []
    for target in TARGETS:
        all_cases.extend(build_cases(target))

    records: List[Dict] = []
    rep_count = 2
    for rep in range(1, rep_count + 1):
        print(f"\n=== Repetition {rep}/{rep_count} ===")
        for case in all_cases:
            rec = run_case(
                case_id=case["case_id"],
                module=case["module"],
                mutation_type=case["mutation_type"],
                gold_code=case["gold_code"],
                gate_code=case["gate_code"],
                timeout=case["timeout"],
                rep=rep,
            )
            records.append(rec)

    finished_at = datetime.now(timezone.utc).isoformat()

    # ------------------------------------------------------------------
    # Aggregate metrics + repro analysis.
    # ------------------------------------------------------------------
    by_case: Dict[str, List[Dict]] = {}
    for r in records:
        by_case.setdefault(r["case_id"], []).append(r)

    runtimes_all = [r["runtime_s"] for r in records]
    runtimes_rep1 = [r["runtime_s"] for r in records if r["rep"] == 1]

    def _stat(name, values):
        if not values:
            return {"mean": None, "median": None, "p95": None, "max": None}
        s = sorted(values)
        p95 = s[max(0, int(round(0.95 * (len(s) - 1))))]
        return {
            "name": name,
            "n": len(values),
            "mean": round(statistics.fmean(values), 3),
            "median": round(statistics.median(values), 3),
            "p95": round(p95, 3),
            "max": round(max(values), 3),
        }

    timeout_count = sum(
        1 for r in records
        if "did not finish" in (r["message"] or "")
        or "timeout" in (r["message"] or "").lower()
    )

    # Reproducibility: per-case verdict + log-hash consistency.
    repro_rows = []
    nondeterministic_cases = []
    byte_identical_cases = []
    verdict_stable_cases = []
    for case_id, reps in by_case.items():
        verdicts = [r["verdict"] for r in reps]
        runtimes = [r["runtime_s"] for r in reps]
        sha = [r["yosys_log_sha256"] for r in reps]
        yhash = [r["yosys_logfile_hash"] for r in reps]
        verdict_stable = len(set(verdicts)) == 1
        byte_identical = len(set(sha)) == 1
        repro_rows.append({
            "case_id": case_id,
            "verdicts": verdicts,
            "runtimes_s": runtimes,
            "log_sha256s": sha,
            "yosys_logfile_hashes": yhash,
            "verdict_stable": verdict_stable,
            "byte_identical_logs": byte_identical,
        })
        if verdict_stable:
            verdict_stable_cases.append(case_id)
        else:
            nondeterministic_cases.append(case_id)
        if byte_identical:
            byte_identical_cases.append(case_id)

    # Soundness analysis (using rep 1 as the canonical actual).
    canonical = {r["case_id"]: r for r in records if r["rep"] == 1}
    false_equivalent_cases = []
    false_not_equivalent_cases = []
    undetermined_cases = []
    error_cases = []
    for rec in canonical.values():
        mt = rec["mutation_type"]
        v = rec["verdict"]
        if v in RELEASE_BLOCKER_FOR[mt]:
            if mt == "C" and v == "equivalent":
                false_equivalent_cases.append(rec["case_id"])
            elif mt == "A" and v == "not_equivalent":
                false_not_equivalent_cases.append(rec["case_id"])
        if v == "undetermined":
            undetermined_cases.append(rec["case_id"])
        if v == "error":
            error_cases.append(rec["case_id"])

    metrics = {
        "case_count_unique": len(by_case),
        "case_count_total_with_reps": len(records),
        "rep_count": rep_count,
        "false_equivalent_count": len(false_equivalent_cases),
        "false_equivalent_cases": false_equivalent_cases,
        "false_not_equivalent_count": len(false_not_equivalent_cases),
        "false_not_equivalent_cases": false_not_equivalent_cases,
        "undetermined_count": len(undetermined_cases),
        "undetermined_cases": undetermined_cases,
        "error_count": len(error_cases),
        "timeout_count": timeout_count,
        "verdict_stability_rate": round(len(verdict_stable_cases) / len(by_case), 3),
        "byte_identical_log_rate": round(len(byte_identical_cases) / len(by_case), 3),
        "runtime_summary_all_reps": _stat("all_reps", runtimes_all),
        "runtime_summary_rep1": _stat("rep1", runtimes_rep1),
    }

    out = {
        "task": "b9_followup_picorv32",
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
            mt: EXPECTED[mt]["primary"]
            for mt in EXPECTED
        },
        "release_blocker_policy": {
            mt: sorted(RELEASE_BLOCKER_FOR[mt])
            for mt in RELEASE_BLOCKER_FOR
        },
        "records": records,
        "reproducibility": repro_rows,
        "metrics": metrics,
    }

    (RES / "results.json").write_text(json.dumps(out, indent=2))
    print(f"\nWrote {RES / 'results.json'}")

    # ----------------------------------------------------------------
    # CSV artifacts.
    # ----------------------------------------------------------------
    verdict_matrix = ART / "verdict_matrix.csv"
    with verdict_matrix.open("w") as fh:
        fh.write("module,mutation_type,expected_verdict,actual_verdict_rep1,actual_verdict_rep2,"
                 "runtime_rep1_s,runtime_rep2_s,reproducible,counterexample_found,release_blocker\n")
        for case_id, reps in by_case.items():
            reps_sorted = sorted(reps, key=lambda r: r["rep"])
            r1 = reps_sorted[0]
            r2 = reps_sorted[1] if len(reps_sorted) > 1 else r1
            cex_found = bool(r1["counterexample"]) and (r1["counterexample"].get("has_evidence") if r1["counterexample"] else False)
            reproducible = "yes" if r1["verdict"] == r2["verdict"] else "no"
            release_blocker = "yes" if r1["verdict"] in RELEASE_BLOCKER_FOR[r1["mutation_type"]] else "no"
            fh.write(
                f"{r1['module']},{r1['mutation_label']},{r1['expected_verdict']},"
                f"{r1['verdict']},{r2['verdict']},{r1['runtime_s']},{r2['runtime_s']},"
                f"{reproducible},{('yes' if cex_found else 'no')},{release_blocker}\n"
            )
    print(f"Wrote {verdict_matrix}")

    runtime_summary = ART / "runtime_summary.csv"
    with runtime_summary.open("w") as fh:
        fh.write("scope,n,mean_s,median_s,p95_s,max_s,timeout_count\n")
        a = metrics["runtime_summary_all_reps"]
        b = metrics["runtime_summary_rep1"]
        fh.write(f"all_reps,{a['n']},{a['mean']},{a['median']},{a['p95']},{a['max']},{timeout_count}\n")
        fh.write(f"rep1_only,{b['n']},{b['mean']},{b['median']},{b['p95']},{b['max']},{timeout_count}\n")
    print(f"Wrote {runtime_summary}")

    cex_summary = ART / "counterexample_summary.csv"
    with cex_summary.open("w") as fh:
        fh.write("module,mutation_type,verdict,cex_found,cex_cycle,differing_outputs,notes\n")
        for rec in canonical.values():
            if rec["verdict"] != "not_equivalent":
                continue
            cex = rec["counterexample"] or {}
            cycle = cex.get("cycle", "")
            diffs = "|".join(cex.get("differing_outputs", []) or [])
            note = (
                "differing_outputs list empty — parser did not localize, "
                "raw SAT trace present" if (cex and not diffs) else ""
            )
            fh.write(
                f"{rec['module']},{rec['mutation_label']},{rec['verdict']},"
                f"{'yes' if cex.get('has_evidence') else 'no'},{cycle},\"{diffs}\",\"{note}\"\n"
            )
    print(f"Wrote {cex_summary}")

    print("\nDone.")


if __name__ == "__main__":
    main()
