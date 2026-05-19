#!/usr/bin/env python3
"""Verify that the Stage 2 testbench-gen fix lets the pipeline advance
past Stage 2 on REAL FSM RTL.

Pre-fix behaviour (from `end_to_end_real_corpus_validation`):
  - Stage 1 publishes typed PASS / EQUIVALENT.
  - Stage 2 publishes typed ERROR with message
    "Testbench: TempFileManager.create_file() got multiple values
     for argument 'suffix'".
  - Pipeline halts. Stage 3 / Timing / Stage 4 never publish.

Post-fix expected behaviour:
  - Stage 1 PASS.
  - Stage 2 publishes (PASS / UNDETERMINED / ERROR — but NOT the
    kwarg-collision ERROR).
  - Stage 3 + Timing publish typed entries.
  - Stage 4 — out of scope here (OpenROAD Docker is slow on macOS).
    We stub `_run_stage4` so the run terminates promptly.

This driver bypasses Stage 4 entirely so we have concrete evidence
that Stage 3 + Timing now publish on real RTL. The next task,
`linux_sign_off_validation`, drives Stage 4 end-to-end on a Linux
host with Magic + netgen installed.

Usage:
    python runs/stage2_testbench_gen_fix/scripts/verify_stage2_advance.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

import orchestrator.pipeline_orchestrator as po  # noqa: E402
from shared.types import to_json_dict  # noqa: E402


FSM_FIXTURES = [
    REPO_ROOT / "benchmarks" / "designs" / "fsms" / "FSM1" / "2012_q2b.v",
    REPO_ROOT / "benchmarks" / "designs" / "fsms" / "FSM2" / "2012_q2fsm.v",
]


def _stub_stage4(self, code, top, db, result, *a, **kw):
    """Stub Stage 4 — out of scope here. We only verify that the
    Stage 2 fix lets Stage 3 + Timing publish."""
    result.stage4 = None


def run_one(rtl_path: Path, per_stage_timeout_s: float = 240.0) -> Dict[str, Any]:
    # Stub Stage 4 before invoking the orchestrator.
    orig_run_stage4 = po.PipelineOrchestrator._run_stage4
    po.PipelineOrchestrator._run_stage4 = _stub_stage4
    try:
        orch = po.PipelineOrchestrator(
            target_freq_mhz=50.0,
            optimize_power=False, optimize_area=False,
            verbose=False,
            fec_gate_timeout_seconds=per_stage_timeout_s,
        )
        result = orch.run(rtl_path)
    finally:
        po.PipelineOrchestrator._run_stage4 = orig_run_stage4

    return {
        "input_path": str(rtl_path.relative_to(REPO_ROOT)),
        "stages_typed": [to_json_dict(s) for s in result.stages_typed],
        "pipeline_run_result": to_json_dict(result.pipeline_run_result),
        "errors": list(result.errors),
        "warnings": list(result.warnings)[:10],
        "stage1_typed_present": bool(getattr(result.stage1, "stage_result", None)),
        "stage2_typed_present": bool(getattr(result.stage2, "stage_result", None)),
        "stage3_typed_present": bool(getattr(result.stage3, "stage_result", None)),
        "timing_typed_present": bool(
            getattr(result.timing, "stage_result", None) if result.timing else False
        ),
    }


def main() -> int:
    out_path = (Path(__file__).resolve().parent.parent
                / "results" / "verify_stage2_advance.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    records: List[Dict[str, Any]] = []
    for rtl in FSM_FIXTURES:
        if not rtl.exists():
            print(f"  [SKIP] {rtl} not found")
            continue
        print(f"  Driving end-to-end (Stage 4 stubbed): {rtl.name}")
        try:
            rec = run_one(rtl)
            records.append(rec)
        except Exception as e:
            print(f"     ERROR: {type(e).__name__}: {str(e)[:200]}")
            records.append({
                "input_path": str(rtl.relative_to(REPO_ROOT)),
                "harness_error": f"{type(e).__name__}: {str(e)[:200]}",
            })
            continue

        kinds = [s.get("metrics", {}).get("stage_kind", s.get("stage"))
                 for s in rec["stages_typed"]]
        prr = rec.get("pipeline_run_result") or {}
        print(f"     stages_typed = {kinds}")
        print(f"     product_ready = {prr.get('product_ready')}")
        print(f"     status        = {prr.get('status')}")
        for s in rec["stages_typed"]:
            stage = s.get("metrics", {}).get("stage_kind", s.get("stage"))
            print(f"       - {stage:<14s} status={s.get('status'):<13s} "
                  f"verdict={s.get('verdict')}")

    # Pass/fail gates.
    stage2_advance_proven = False
    stage3_published_count = 0
    timing_published_count = 0
    s2_kwarg_collision_count = 0
    for rec in records:
        if rec.get("harness_error"):
            continue
        if rec.get("stage3_typed_present"):
            stage3_published_count += 1
        if rec.get("timing_typed_present"):
            timing_published_count += 1
        for s in rec.get("stages_typed", []):
            msg = s.get("message", "") or ""
            if "multiple values for argument 'suffix'" in msg:
                s2_kwarg_collision_count += 1
        # Stage 2 advance: at least one stages_typed entry beyond
        # Stage 1 / Stage 2 (i.e. Stage 3 or Timing).
        for s in rec.get("stages_typed", []):
            stage = s.get("stage")
            kind = s.get("metrics", {}).get("stage_kind", "")
            if stage == "STAGE_3" or kind == "TIMING" or stage == "STAGE_4":
                stage2_advance_proven = True
                break

    rollup = {
        "n_modules": len(records),
        "stage2_advance_proven": stage2_advance_proven,
        "stage3_published_count": stage3_published_count,
        "timing_published_count": timing_published_count,
        "stage2_kwarg_collision_resurfaced_count": s2_kwarg_collision_count,
        "records": records,
    }
    out_path.write_text(json.dumps(rollup, indent=2))

    print()
    print(f"  stage2_advance_proven                 = {stage2_advance_proven}")
    print(f"  stage3_published_count                = {stage3_published_count}")
    print(f"  timing_published_count                = {timing_published_count}")
    print(f"  s2_kwarg_collision_resurfaced_count   = {s2_kwarg_collision_count}")
    print(f"  wrote {out_path}")

    if s2_kwarg_collision_count > 0:
        print("  FAIL: kwarg collision resurfaced — fix has regressed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
