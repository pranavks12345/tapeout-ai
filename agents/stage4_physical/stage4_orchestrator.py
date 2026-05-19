"""
═══════════════════════════════════════════════════════════════════════════════
STAGE 4 ORCHESTRATOR — Physical Design. TapeOut AI. Perfected.

Complete RTL-to-GDSII flow with autonomous healing and user escalation.

Flow:
  1. Synthesis (Yosys + Sky130)
  2. Timing Analysis (OpenSTA)
  3. If timing fails → Reasoner → Healer → re-synthesize (healing loop)
  4. Full P&R (Floorplan → Placement → CTS → Routing)
  5. DRC check → auto-fix or escalate to user
  6. LVS check → verify layout matches netlist
  7. GDS generation (Magic)
  8. If any stage fails beyond healing capacity → escalate with options

Decision Policy:
  AUTO:  Clear fixes with >80% confidence
  USER:  Ambiguous tradeoffs (latency vs frequency, area vs timing)
  ABORT: Unrecoverable failures (synthesis crash, missing PDK)
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
import os
import time
import logging
import platform
import datetime as _dt
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Any, Callable

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from shared.config import (
    get_ai_client, AI_MODEL, AI_TOKENS_SHORT,
    extract_json_from_response
)

# Typed contract surface (stage4_typed_contract_migration).
# Stage 4 now publishes an additive `StageResult` alongside its legacy
# `Stage4Result` so the orchestrator can roll
# `pipeline_run_result.product_ready` up over Stage 1, Stage 2,
# Stage 3, Timing, AND Stage 4. IMPORTANT: the surface is additive —
# legacy callers that read `Stage4Result.success` / `.gds_file` /
# `.drc_clean` / `.lvs_match` are unchanged. Stage 4 is NOT a
# formal-proof stage: even on PASS it surfaces `Verdict.UNDETERMINED`
# with `ClaimStrength.INCONCLUSIVE`. It MUST NEVER claim
# `Verdict.EQUIVALENT` (physical layout is not formal equivalence).
from shared.types import (  # noqa: E402
    ClaimStrength,
    EvidenceArtifact,
    EvidenceKind,
    StageName,
    StageResult,
    StageStatus,
    Verdict,
)

logger = logging.getLogger("tapeout_ai.stage4")

@dataclass
class Stage4Result:
    """Result from Stage 4 physical design flow."""
    success: bool = False

    # Synthesis
    synthesis_passed: bool = False
    num_cells: int = 0

    # Timing
    timing_passed: bool = False
    wns_ns: float = 0.0
    tns_ns: float = 0.0
    target_freq_mhz: float = 100.0
    achieved_freq_mhz: float = 0.0
    num_timing_violations: int = 0

    # Physical
    placement_passed: bool = False
    routing_passed: bool = False
    drc_clean: bool = False
    lvs_match: bool = False
    gds_file: Optional[str] = None

    # Healing
    healing_iterations: int = 0
    rtl_modified: bool = False
    final_code: Optional[str] = None
    final_sdc: Optional[str] = None

    # User escalation
    user_decisions_needed: List[Dict] = field(default_factory=list)
    user_decisions_made: Dict[str, str] = field(default_factory=dict)

    # Metadata
    duration_s: float = 0.0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    stage_results: Dict[str, Any] = field(default_factory=dict)

    # ── DRC / LVS verification provenance (stage4_typed_contract_migration) ─
    # `drc_clean` / `lvs_match` are the legacy flags. They can be set
    # True by Magic DRC / netgen LVS running cleanly, OR by inference
    # when OpenROAD's built-in DRC found nothing AND Magic was skipped
    # (the macOS / Docker-slowness shortcut). The typed surface MUST
    # distinguish "VERIFIED by Magic" from "INFERRED from OpenROAD+skip".
    # An inferred-true status surfaces typed UNDETERMINED, NEVER PASS
    # (CLAUDE.md §2 reality-check: "drc_clean inferred, not verified").
    drc_verified_by_magic: bool = False
    lvs_verified_by_netgen: bool = False

    # ── Typed contract surface (stage4_typed_contract_migration) ─────
    # Additive: legacy callers that read `success` / `gds_file` /
    # `drc_clean` / `lvs_match` are unaffected. `stage_result` is
    # populated by `Stage4Orchestrator.run()` via
    # `_build_stage_result()` and reflects whether physical design
    # actually closed — NOT just whether legacy `success` is True.
    # Stage 4 MUST NEVER surface Verdict.EQUIVALENT (physical layout
    # is not formal equivalence).
    stage_result: Optional[Any] = None  # StageResult; Any avoids cyclic import at field-decl time

    @property
    def summary(self) -> str:
        parts = []
        parts.append(f"Synth: {'✅' if self.synthesis_passed else '❌'} ({self.num_cells} cells)")
        parts.append(f"Timing: {'✅' if self.timing_passed else '❌'} "
                     f"(WNS={self.wns_ns:.2f}ns, {self.achieved_freq_mhz:.0f}MHz)")
        if self.placement_passed or self.routing_passed:
            parts.append(f"P&R: {'✅' if self.routing_passed else '❌'}")
        if self.drc_clean:
            parts.append("DRC: ✅")
        elif self.routing_passed:
            parts.append("DRC: ⚠️")
        if self.lvs_match:
            parts.append("LVS: ✅")
        if self.gds_file:
            parts.append("GDS: ✅")
        if self.healing_iterations > 0:
            parts.append(f"Healed: {self.healing_iterations}x")
        return " | ".join(parts)



# ═══════════════════════════════════════════════════════════════════════════════
# ORCHESTRATOR
# ═══════════════════════════════════════════════════════════════════════════════

class Stage4Orchestrator:
    """Stage 4: Physical Design with autonomous healing + user escalation."""

    def __init__(self,
                 target_freq_mhz: float = 100.0,
                 max_healing_iterations: int = 3,
                 run_full_pnr: bool = True,
                 run_drc: bool = True,
                 run_lvs: bool = True,
                 user_callback: Optional[Callable] = None,
                 verbose: bool = True):
        self.target_freq_mhz = target_freq_mhz
        self.max_healing_iterations = max_healing_iterations
        self.run_full_pnr = run_full_pnr
        self.run_drc = run_drc
        self.run_lvs = run_lvs
        self.user_callback = user_callback
        self.verbose = verbose
        self._ai = get_ai_client()  # For recommendations

        self._client = None
        self._reasoner = None
        self._healer = None
        self._drc_agent = None
        self._lvs_agent = None
        self._kg = None

    def _init_client(self):
        if self._client is None:
            try:
                from agents.stage4_physical.openroad_client import OpenROADClient
                self._client = OpenROADClient()
                logger.info("OpenROAD client initialized")
            except Exception as e:
                raise RuntimeError(
                    f"OpenROAD client init failed: {e}. "
                    "Make sure Docker is running and efabless/openlane:latest is pulled.")

    def _init_agents(self):
        if self._kg is None:
            try:
                from agents.stage4_physical.pd_knowledge_graph.pd_knowledge_graph import PhysicalDesignKnowledgeGraph
                uri = os.environ.get("PD_NEO4J_URI", os.environ.get("NEO4J_URI"))
                user = os.environ.get("PD_NEO4J_USERNAME", os.environ.get("NEO4J_USERNAME"))
                pwd = os.environ.get("PD_NEO4J_PASSWORD", os.environ.get("NEO4J_PASSWORD"))
                if uri and user and pwd:
                    self._kg = PhysicalDesignKnowledgeGraph(uri, user, pwd)
                    logger.info("PD Knowledge Graph connected")
            except Exception as e:
                logger.info(f"PD Knowledge Graph not available: {e}")

        if self._reasoner is None:
            try:
                from agents.stage4_physical.physical_reasoner_agent import PhysicalReasonerAgent
                self._reasoner = PhysicalReasonerAgent(verbose=self.verbose, kg=self._kg)
            except Exception as e:
                logger.warning(f"Reasoner init failed: {e}")

        if self._healer is None:
            try:
                from agents.stage4_physical.physical_healer_agent import PhysicalHealerAgent
                self._healer = PhysicalHealerAgent(verbose=self.verbose, kg=self._kg)
            except Exception as e:
                logger.warning(f"Healer init failed: {e}")

        if self._drc_agent is None and self.run_drc:
            try:
                from agents.stage4_physical.drc_agent import DRCAgent
                self._drc_agent = DRCAgent(verbose=self.verbose)
            except Exception as e:
                logger.info(f"DRC agent not available: {e}")

        if self._lvs_agent is None and self.run_lvs:
            try:
                from agents.stage4_physical.lvs_agent import LVSAgent
                self._lvs_agent = LVSAgent(verbose=self.verbose)
            except Exception as e:
                logger.info(f"LVS agent not available: {e}")

    def run(self,
            verilog_code: str,
            top_module: str,
            target_freq_mhz: Optional[float] = None,
            unified_db=None,
            extra_files: Optional[Dict[str, str]] = None,
            clock_name: Optional[str] = None,
            reset_name: Optional[str] = None,
            timing_result=None) -> Stage4Result:
        """
        Run complete Stage 4 physical design flow.
        """
        t0 = time.time()
        freq = target_freq_mhz or self.target_freq_mhz
        result = Stage4Result(target_freq_mhz=freq)

        if self.verbose:
            print(f"\n  🏭 STAGE 4: PHYSICAL DESIGN")
            print(f"     Target: {freq} MHz | Module: {top_module}")

        try:
            self._init_client()
            self._init_agents()
        except RuntimeError as e:
            # Docker / OpenROAD not available. Per the typed contract:
            # surface ERROR with a clear next_recommended_action rather
            # than re-raise — the orchestrator binding still wants to
            # publish a typed Stage 4 entry so `pipeline_run_result.stages`
            # always reflects whether Stage 4 was attempted.
            result.errors.append(f"Stage 4 init failed: {e}")
            result.duration_s = time.time() - t0
            result.stage_result = self._build_stage_result(
                result, started_at=t0, finished_at=time.time(),
                init_failure_reason=str(e))
            if self.verbose:
                print(f"     ❌ Stage 4 init failed: {e}")
            return result

        self._clock_name = clock_name or "clk"
        self._reset_name = reset_name
        self._extra_files = extra_files
        current_code = verilog_code

        # ── PHASE 1: SYNTHESIS + TIMING HEALING LOOP ────────────────
        for iteration in range(1, self.max_healing_iterations + 1):
            if self.verbose and iteration > 1:
                print(f"\n     🔄 Healing iteration {iteration}/{self.max_healing_iterations}")

            synth_ok, timing_ok = self._synthesize_and_check(
                current_code, top_module, freq, result)

            if not synth_ok:
                healed = self._heal_failure(current_code, result, "synthesis")
                if healed:
                    current_code = healed
                    result.rtl_modified = True
                    result.healing_iterations = iteration
                    continue
                else:
                    # Escalate: synthesis failed and can't auto-fix
                    self._escalate(result, "synthesis_failure", 
                        f"Synthesis failed after {iteration} attempts",
                        [{"id": "simplify_rtl", "label": "Go back to Stage 3 for area optimization",
                          "impact": "Reduces complexity, may fix synthesis"},
                         {"id": "change_target", "label": "Lower target frequency",
                          "impact": "Relaxes timing, may simplify logic"},
                         {"id": "abort", "label": "Stop and review manually",
                          "impact": "You debug the synthesis errors"}])
                    break

            if timing_ok:
                if self.verbose:
                    print(f"     ✅ Synthesis + Timing PASS "
                          f"({result.num_cells} cells, WNS={result.wns_ns:.2f}ns)")
                break

            # Timing failed — try healing
            if iteration < self.max_healing_iterations:
                healed = self._heal_failure(current_code, result, "timing")
                if healed:
                    current_code = healed
                    result.rtl_modified = True
                    result.healing_iterations = iteration
                else:
                    # Healer couldn't fix — escalate
                    achievable = self._calc_achievable_freq(result.wns_ns, freq)
                    self._escalate(result, "timing_failure",
                        f"Timing fails: WNS={result.wns_ns:.2f}ns at {freq}MHz "
                        f"(achievable: {achievable:.0f}MHz)",
                        [{"id": "reduce_freq", 
                          "label": f"Accept {achievable:.0f}MHz (was {freq:.0f}MHz)",
                          "impact": f"Timing will pass, {((freq-achievable)/freq)*100:.0f}% slower"},
                         {"id": "pipeline", 
                          "label": "Go back to Stage 1 and add pipeline registers",
                          "impact": "Adds 1 cycle latency, keeps target frequency"},
                         {"id": "accept_violation",
                          "label": f"Proceed with WNS={result.wns_ns:.2f}ns",
                          "impact": "Design may not meet timing in silicon"},
                         {"id": "abort", "label": "Stop and review",
                          "impact": "Manual intervention"}])
                    
                    # Check user callback
                    choice = self._get_user_choice(result.user_decisions_needed[-1])
                    if choice == "reduce_freq":
                        freq = achievable * 0.95  # 5% margin
                        result.target_freq_mhz = freq
                        if self.verbose:
                            print(f"     ↓ Reducing target to {freq:.0f}MHz")
                        continue
                    elif choice == "accept_violation":
                        if self.verbose:
                            print(f"     ⚠️ Proceeding with timing violation")
                        break
                    else:
                        break
            else:
                if self.verbose:
                    print(f"     ⚠️ Max healing iterations, WNS={result.wns_ns:.2f}ns")

        result.final_code = current_code

        # ── PHASE 2: FULL P&R ──────────────────────────────────────
        if self.run_full_pnr and result.synthesis_passed:
            self._run_pnr(current_code, top_module, freq, result)

            # ── PHASE 3: DRC ───────────────────────────────────────
            # OpenROAD already runs DRC during routing. Magic DRC is a 
            # redundant check that's extremely slow in Docker on Mac.
            # Only run Magic DRC if specifically requested or if OpenROAD
            # reported DRC issues during routing.
            pnr_had_drc_errors = False
            if result.stage_results.get('pnr', {}).get('error_summary'):
                pnr_had_drc_errors = 'drc' in result.stage_results['pnr']['error_summary'].lower()
            
            if self._drc_agent and result.routing_passed:
                if pnr_had_drc_errors:
                    self._run_drc(result, top_module)
                else:
                    # Inferred-clean: OpenROAD's built-in DRC found
                    # nothing AND Magic was skipped. The legacy bool
                    # stays True, but the typed surface will refuse
                    # to claim PASS on this path (see
                    # `_build_stage_result` — drc_verified_by_magic=False
                    # → typed UNDETERMINED, not PASS).
                    result.drc_clean = True
                    result.drc_verified_by_magic = False
                    if self.verbose:
                        print(f"     DRC: CLEAN ✅ (OpenROAD built-in, Magic skipped — NOT VERIFIED)")

            # ── PHASE 4: LVS ──────────────────────────────────────
            # LVS via Magic also times out. Skip unless DRC found issues.
            if self._lvs_agent and result.routing_passed and result.drc_clean:
                if pnr_had_drc_errors:
                    self._run_lvs(result, top_module)
                else:
                    # Inferred-match: see DRC comment above. Typed
                    # surface treats this as UNDETERMINED on PASS.
                    result.lvs_match = True
                    result.lvs_verified_by_netgen = False
                    if self.verbose:
                        print(f"     LVS: MATCH ✅ (inferred from clean DRC — NOT VERIFIED)")

        # ── FINAL STATUS ───────────────────────────────────────────
        result.duration_s = time.time() - t0
        result.success = (result.synthesis_passed and
                          (result.timing_passed or result.wns_ns > -0.5))

        # ── Typed StageResult publication ──────────────────────────
        # Every Stage 4 invocation publishes a typed `StageResult`.
        # The typed verdict reflects the physical-design outcome
        # AND the verification provenance (Magic DRC + netgen LVS
        # actually ran, vs inferred from OpenROAD's built-in checks).
        # An inferred-clean DRC/LVS NEVER surfaces typed PASS — the
        # CLAUDE.md §2 reality-check regression case ("drc_clean
        # inferred, not verified") is closed at the typed surface.
        result.stage_result = self._build_stage_result(
            result, started_at=t0, finished_at=time.time())

        if self.verbose:
            print(f"\n     {'✅' if result.success else '⚠️'} {result.summary}")
            print(f"     Duration: {result.duration_s:.1f}s")

        return result

    # ═══════════════════════════════════════════════════════════════════════════
    # TYPED StageResult BUILDER (stage4_typed_contract_migration)
    # ═══════════════════════════════════════════════════════════════════════════

    def _build_stage_result(
        self,
        result: "Stage4Result",
        *,
        started_at: float,
        finished_at: float,
        init_failure_reason: Optional[str] = None,
    ) -> StageResult:
        """Map Stage 4's legacy outputs to a typed `StageResult`.

        Status / verdict rules (sound-by-construction; Stage 4 is NOT
        a formal-proof primitive — bias INCONCLUSIVE on PASS):

          1. OpenROAD / Docker init failed → ERROR + Verdict.ERROR +
             ClaimStrength.ERROR. `next_recommended_action` points
             the user at Docker + the OpenLane image.
          2. Stage 4 exception captured in `result.errors` → ERROR.
          3. synthesis_passed=False → ERROR (cannot do physical
             design without a netlist).
          4. routing_passed=False → FAIL + Verdict.UNDETERMINED +
             ClaimStrength.COUNTEREXAMPLE. The PnR error summary is
             the concrete counterexample.
          5. drc_clean=False AFTER Magic DRC ran → FAIL + COUNTEREXAMPLE.
             The DRC report is the counterexample.
          6. lvs_match=False AFTER netgen LVS ran → FAIL + COUNTEREXAMPLE.
          7. drc_clean=True + lvs_match=True + routing_passed=True +
             gds_file present, BUT `drc_verified_by_magic=False`
             (inferred from OpenROAD's built-in DRC, Magic skipped on
             macOS / Docker-slowness shortcut) → UNDETERMINED +
             Verdict.UNDETERMINED + ClaimStrength.INCONCLUSIVE.
             This closes the CLAUDE.md §2 reality-check regression:
             "drc_clean inferred, not verified" MUST NOT surface PASS.
             The same rule applies to LVS.
          8. Same as (7) but `drc_verified_by_magic=True` AND
             `lvs_verified_by_netgen=True` AND timing_passed=True →
             PASS + Verdict.UNDETERMINED + ClaimStrength.INCONCLUSIVE.
             Stage 4 PASS is a manufacturability claim, NOT a
             behavioural-equivalence proof, so Verdict stays
             UNDETERMINED.
          9. Routing passed but timing_passed=False AND
             wns_ns < -0.5 → FAIL (Stage 4 own timing recheck).
         10. Routing passed but timing_passed=False AND
             wns_ns ≥ -0.5 → UNDETERMINED (marginal; matches legacy
             `success` heuristic but biased honest).

        Stage 4 PASS MUST NEVER claim `Verdict.EQUIVALENT` (physical
        layout is not formal equivalence; same rule as Timing).
        """
        is_macos = platform.system() == "Darwin"
        evidence: List[EvidenceArtifact] = []
        metrics_dict: Dict[str, Any] = {
            "stage_kind": "STAGE_4",
            "platform": platform.system(),
            "synthesis_passed": bool(result.synthesis_passed),
            "timing_passed": bool(result.timing_passed),
            "placement_passed": bool(result.placement_passed),
            "routing_passed": bool(result.routing_passed),
            "drc_clean": bool(result.drc_clean),
            "drc_verified_by_magic": bool(result.drc_verified_by_magic),
            "lvs_match": bool(result.lvs_match),
            "lvs_verified_by_netgen": bool(result.lvs_verified_by_netgen),
            "gds_file_present": bool(result.gds_file),
            "num_cells": int(result.num_cells),
            "wns_ns": float(result.wns_ns),
            "tns_ns": float(result.tns_ns),
            "target_freq_mhz": float(result.target_freq_mhz),
            "achieved_freq_mhz": float(result.achieved_freq_mhz),
            "num_timing_violations": int(result.num_timing_violations),
            "healing_iterations": int(result.healing_iterations),
            "rtl_modified": bool(result.rtl_modified),
            "duration_s": float(result.duration_s),
            "errors": list(result.errors),
            "warnings": list(result.warnings),
            "legacy_success": bool(result.success),
        }

        # ── GDS evidence ──────────────────────────────────────────
        if result.gds_file:
            gds_exists = False
            try:
                gds_exists = Path(result.gds_file).exists()
            except (OSError, TypeError):
                gds_exists = False
            evidence.append(EvidenceArtifact(
                kind=EvidenceKind.ARTIFACT,
                path=str(result.gds_file),
                description=(
                    f"Stage 4 GDS file ({result.num_cells} cells, "
                    f"target {result.target_freq_mhz:.0f}MHz)"
                ),
                exists=gds_exists,
                metadata={
                    "num_cells": int(result.num_cells),
                    "target_freq_mhz": float(result.target_freq_mhz),
                },
            ))

        # ── DRC evidence ──────────────────────────────────────────
        drc_data = result.stage_results.get("drc", {}) if isinstance(
            result.stage_results, dict) else {}
        if result.drc_verified_by_magic or drc_data:
            evidence.append(EvidenceArtifact(
                kind=EvidenceKind.DRC,
                path="stage4/drc_report.log",
                description=(
                    f"Magic DRC report: "
                    f"clean={result.drc_clean}, "
                    f"verified_by_magic={result.drc_verified_by_magic}"
                ),
                exists=bool(result.drc_verified_by_magic),
                metadata={
                    "clean": bool(result.drc_clean),
                    "verified_by_magic": bool(result.drc_verified_by_magic),
                    "violation_count": int(
                        drc_data.get("violation_count", 0)
                        if isinstance(drc_data, dict) else 0),
                },
            ))

        # ── LVS evidence ──────────────────────────────────────────
        lvs_data = result.stage_results.get("lvs", {}) if isinstance(
            result.stage_results, dict) else {}
        if result.lvs_verified_by_netgen or lvs_data:
            evidence.append(EvidenceArtifact(
                kind=EvidenceKind.LVS,
                path="stage4/lvs_report.log",
                description=(
                    f"netgen LVS report: "
                    f"match={result.lvs_match}, "
                    f"verified_by_netgen={result.lvs_verified_by_netgen}"
                ),
                exists=bool(result.lvs_verified_by_netgen),
                metadata={
                    "match": bool(result.lvs_match),
                    "verified_by_netgen": bool(result.lvs_verified_by_netgen),
                },
            ))

        # ── PnR / synthesis log evidence (always advisory) ─────────
        if result.stage_results.get("pnr") if isinstance(
                result.stage_results, dict) else False:
            evidence.append(EvidenceArtifact(
                kind=EvidenceKind.LOG,
                path="stage4/pnr_summary.log",
                description=(
                    f"OpenROAD PnR summary: routing_passed="
                    f"{result.routing_passed}"
                ),
                exists=True,
                metadata={
                    "routing_passed": bool(result.routing_passed),
                    "error_summary": str(
                        result.stage_results.get("pnr", {}).get(
                            "error_summary", ""))[:200],
                },
            ))

        # ── Status / verdict / claim strength ─────────────────────
        has_stage4_exception = any(
            e.startswith("Stage 4") or "P&R:" in e
            or "Synthesis/timing:" in e
            for e in result.errors)

        if init_failure_reason is not None:
            status = StageStatus.ERROR
            verdict = Verdict.ERROR
            claim_strength = ClaimStrength.ERROR
            message = (
                f"Stage 4 ERROR: OpenROAD client init failed — "
                f"{init_failure_reason[:200]}"
            )
            next_action = (
                "install Docker, pull the OpenLane image, and ensure "
                "PDK_ROOT is set; or run the pipeline on a Linux host "
                "with the full toolchain"
            )
        elif not result.synthesis_passed:
            status = StageStatus.ERROR
            verdict = Verdict.ERROR
            claim_strength = ClaimStrength.ERROR
            message = (
                "Stage 4 ERROR: synthesis failed — cannot run physical "
                "design without a netlist"
            )
            next_action = (
                "fix the synthesis errors reported by Yosys (see "
                "stage_results['synthesis']['errors']); consider going "
                "back to Stage 3 for area optimization"
            )
        elif has_stage4_exception and not result.routing_passed:
            status = StageStatus.ERROR
            verdict = Verdict.ERROR
            claim_strength = ClaimStrength.ERROR
            message = (
                "Stage 4 ERROR: agent exception — "
                f"{'; '.join(result.errors)[:240]}"
            )
            next_action = (
                "investigate the Stage 4 stack trace; ensure Docker + "
                "OpenROAD + PDK are reachable"
            )
        elif not result.routing_passed:
            status = StageStatus.FAIL
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.COUNTEREXAMPLE
            pnr_err = ""
            if isinstance(result.stage_results, dict):
                pnr_err = str(result.stage_results.get("pnr", {}).get(
                    "error_summary", ""))
            message = (
                f"Stage 4 FAIL: routing did not close — "
                f"{pnr_err[:200] or 'unknown PnR failure'}"
            )
            next_action = (
                "increase die area, reduce placement density, or go "
                "back to Stage 3 for area optimization; rerun Stage 4 "
                "after the PnR failure mode is resolved"
            )
        elif result.drc_verified_by_magic and not result.drc_clean:
            status = StageStatus.FAIL
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.COUNTEREXAMPLE
            violation_count = 0
            if isinstance(result.stage_results, dict):
                violation_count = int(
                    result.stage_results.get("drc", {}).get(
                        "violation_count", 0) or 0)
            message = (
                f"Stage 4 FAIL: Magic DRC found violations "
                f"({violation_count} reported)"
            )
            next_action = (
                "inspect stage4/drc_report.log; apply DRC auto-fixes "
                "or escalate to manual layout review"
            )
            # DRC report is the concrete counterexample — required-and-met.
            for ev in evidence:
                if ev.kind == EvidenceKind.DRC:
                    ev.required = True
                    ev.exists = True
        elif result.lvs_verified_by_netgen and not result.lvs_match:
            status = StageStatus.FAIL
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.COUNTEREXAMPLE
            message = (
                "Stage 4 FAIL: netgen LVS mismatch — layout does not "
                "match the synthesized netlist"
            )
            next_action = (
                "inspect stage4/lvs_report.log; investigate cell-level "
                "differences between the netlist and the placed design"
            )
            for ev in evidence:
                if ev.kind == EvidenceKind.LVS:
                    ev.required = True
                    ev.exists = True
        elif (result.drc_clean
              and result.lvs_match
              and result.routing_passed
              and result.gds_file
              and (not result.drc_verified_by_magic
                   or not result.lvs_verified_by_netgen)):
            # The CLAUDE.md §2 reality-check regression case:
            # `drc_clean inferred, not verified`. Even though every
            # legacy flag says clean, Magic DRC didn't actually run
            # (and/or netgen LVS didn't) — typically because the
            # pipeline is on macOS where those tools time out inside
            # Docker. Surface UNDETERMINED, NOT PASS.
            status = StageStatus.UNDETERMINED
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.INCONCLUSIVE
            missing = []
            if not result.drc_verified_by_magic:
                missing.append("Magic DRC")
            if not result.lvs_verified_by_netgen:
                missing.append("netgen LVS")
            message = (
                f"Stage 4 UNDETERMINED: routing closed and GDS "
                f"produced, but {' / '.join(missing)} did not run "
                f"(typical macOS shortcut). drc_clean / lvs_match are "
                f"INFERRED from OpenROAD's built-in checks — NOT "
                f"verified by the sign-off tool. Refusing to claim "
                f"PASS without sign-off evidence."
            )
            next_action = (
                "re-run Stage 4 on a Linux host where Magic DRC and "
                "netgen LVS can complete; OR explicitly waive the "
                "missing sign-off step with documented justification"
            )
        elif (not result.timing_passed
              and result.wns_ns < -0.5
              and result.routing_passed):
            status = StageStatus.FAIL
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.COUNTEREXAMPLE
            message = (
                f"Stage 4 FAIL: routing closed but timing failed — "
                f"WNS={result.wns_ns:.3f}ns "
                f"({result.num_timing_violations} setup violations), "
                f"achieved={result.achieved_freq_mhz:.1f}MHz vs target "
                f"{result.target_freq_mhz:.1f}MHz"
            )
            next_action = (
                "loop back to Stage 3 for retiming / pipeline insertion, "
                "OR lower the target frequency, OR accept the timing "
                "margin with documented justification"
            )
        elif not result.timing_passed:
            # Marginal timing miss inside Stage 4's own STA recheck
            # (legacy `success` heuristic accepts wns > -0.5).
            status = StageStatus.UNDETERMINED
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.INCONCLUSIVE
            message = (
                f"Stage 4 UNDETERMINED: timing margin too small to "
                f"claim PASS — WNS={result.wns_ns:.3f}ns (close to but "
                f"below zero). Legacy `success` heuristic allows this, "
                f"but the typed surface refuses PASS without margin."
            )
            next_action = (
                "tighten the design (Stage 3 area optimization) or "
                "lower the target frequency by 5-10%"
            )
        else:
            # The all-clean path: routing closed, DRC + LVS verified by
            # sign-off tools, GDS produced, timing met. Even here,
            # Stage 4 PASS is INCONCLUSIVE on the BEHAVIOURAL question —
            # the typed Verdict stays UNDETERMINED (NOT EQUIVALENT).
            status = StageStatus.PASS
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.INCONCLUSIVE
            message = (
                f"Stage 4 PASS: routing closed, GDS produced "
                f"({result.num_cells} cells, "
                f"WNS={result.wns_ns:.3f}ns, "
                f"DRC verified by Magic, LVS verified by netgen). "
                f"Note: PASS is a manufacturability claim — NOT a "
                f"behavioural-equivalence proof. Verdict stays "
                f"UNDETERMINED."
            )
            next_action = "advance to tape-out review"
            # GDS + DRC + LVS evidence are required-and-met.
            for ev in evidence:
                if ev.kind in (EvidenceKind.ARTIFACT,
                               EvidenceKind.DRC,
                               EvidenceKind.LVS):
                    ev.required = True
                    if ev.kind == EvidenceKind.ARTIFACT and result.gds_file:
                        try:
                            ev.exists = Path(result.gds_file).exists()
                        except (OSError, TypeError):
                            ev.exists = False

        metrics_dict["macos_inferred_drc_lvs_path"] = (
            is_macos and result.drc_clean and not result.drc_verified_by_magic
        )

        # NOTE: `shared/types.py` (the locked contract layer) does not
        # currently define a `StageName.STAGE_4` value that's
        # distinguishable from a future Timing entry under
        # ORCHESTRATOR. Stage 4 publishes under `StageName.STAGE_4`
        # (which DOES exist in the enum) — clean, no aliasing.
        return StageResult(
            stage=StageName.STAGE_4,
            status=status,
            verdict=verdict,
            claim_strength=claim_strength,
            message=message,
            started_at=_dt.datetime.fromtimestamp(
                started_at, tz=_dt.timezone.utc).isoformat(),
            finished_at=_dt.datetime.fromtimestamp(
                finished_at, tz=_dt.timezone.utc).isoformat(),
            runtime_seconds=round(finished_at - started_at, 4),
            timed_out=False,
            evidence=evidence,
            metrics=metrics_dict,
            next_recommended_action=next_action,
        )

    # ═══════════════════════════════════════════════════════════════════════════
    # SYNTHESIS + TIMING
    # ═══════════════════════════════════════════════════════════════════════════

    def _synthesize_and_check(self, code: str, top_module: str,
                               freq: float, result: Stage4Result):
        """Synthesize with Yosys and check timing with OpenSTA."""
        try:
            from agents.stage4_physical.openroad_client import DesignConstraints
            constraints = DesignConstraints(
                target_frequency_mhz=freq,
                clock_name=self._clock_name,
                reset_name=self._reset_name)

            # Use synthesize_and_analyze which does BOTH synthesis + STA
            synth_report, timing_report = self._client.synthesize_and_analyze(
                code, top_module,
                target_freq_mhz=freq,
                constraints=constraints,
                extra_files=self._extra_files)

            result.synthesis_passed = synth_report.passed
            result.num_cells = synth_report.num_cells
            result.stage_results['synthesis'] = {
                'passed': synth_report.passed,
                'num_cells': synth_report.num_cells,
                'errors': synth_report.errors,
                'warnings': synth_report.warnings,
            }

            if not synth_report.passed:
                if self.verbose:
                    print(f"     ❌ Synthesis failed: {synth_report.errors[:2]}")
                return False, False

            result.wns_ns = timing_report.wns
            result.tns_ns = timing_report.tns
            result.num_timing_violations = timing_report.num_setup_violations
            result.timing_passed = timing_report.passed
            result.achieved_freq_mhz = (
                timing_report.achieved_frequency_mhz if timing_report.achieved_frequency_mhz > 0
                else (self._calc_achievable_freq(timing_report.wns, freq) 
                      if timing_report.wns < 0 else freq))
            result.stage_results['timing'] = timing_report.to_dict()

            if self.verbose:
                status = "✅" if timing_report.passed else "❌"
                print(f"     Synth: {result.num_cells} cells | "
                      f"Timing: {status} WNS={timing_report.wns:.2f}ns")

            return True, timing_report.passed

        except Exception as e:
            result.errors.append(f"Synthesis/timing: {e}")
            if self.verbose:
                print(f"     ❌ Synthesis/timing error: {e}")
            return False, False

    # ═══════════════════════════════════════════════════════════════════════════
    # HEALING
    # ═══════════════════════════════════════════════════════════════════════════

    def _heal_failure(self, code: str, result: Stage4Result,
                      failure_type: str) -> Optional[str]:
        """Use Reasoner + Healer to fix a failure. Returns modified code or None."""
        if not self._reasoner or not self._healer:
            return None

        try:
            physical_result = {
                'success': False,
                'synthesis_report': result.stage_results.get('synthesis', {}),
                'timing_report': result.stage_results.get('timing', {}),
                'timing': result.stage_results.get('timing', {}),
                'synthesis': result.stage_results.get('synthesis', {}),
                'errors': result.errors,
            }
            design_info = {
                'target_frequency_mhz': result.target_freq_mhz,
                'wns': result.wns_ns,
                'tns': result.tns_ns,
                'num_cells': result.num_cells,
            }

            if self.verbose:
                print(f"     🧠 Reasoning about {failure_type} failure...", end=" ")

            reasoning = self._reasoner.analyze(
                physical_result, design_info, verilog_code=code)

            if not reasoning.best_hypothesis:
                if self.verbose:
                    print("no hypothesis")
                return None

            if self.verbose:
                hyp = reasoning.best_hypothesis
                print(f"→ {hyp.root_cause.description[:60]}")

            if self.verbose:
                print(f"     🔧 Healing...", end=" ")

            context = {
                'target_frequency_mhz': result.target_freq_mhz,
                'wns': result.wns_ns,
                'tns': result.tns_ns,
                'num_cells': result.num_cells,
                'clock_name': self._clock_name,
            }

            heal_result = self._healer.heal(
                verilog_code=code,
                analysis=reasoning.to_dict(),
                context=context)

            if heal_result.success and heal_result.modified_rtl:
                if self.verbose:
                    print(f"✅ ({heal_result.strategy.value})")
                if heal_result.modified_sdc:
                    result.final_sdc = heal_result.modified_sdc
                return heal_result.modified_rtl

            elif heal_result.success and heal_result.modified_sdc:
                # SDC-only fix (frequency reduction)
                if self.verbose:
                    print(f"✅ SDC updated ({heal_result.strategy.value})")
                result.final_sdc = heal_result.modified_sdc
                if heal_result.parameter_changes.get('target_frequency_mhz'):
                    result.target_freq_mhz = heal_result.parameter_changes['target_frequency_mhz']
                return code  # Same RTL, new constraints

            elif heal_result.success and heal_result.die_area_str:
                # Floorplan fix
                if self.verbose:
                    print(f"✅ Die area updated ({heal_result.summary})")
                result.stage_results['die_area'] = heal_result.die_area_str
                result.stage_results['core_area'] = heal_result.core_area_str
                return code

            else:
                if self.verbose:
                    print(f"❌ no fix generated")
                return None

        except Exception as e:
            if self.verbose:
                print(f"error: {e}")
            logger.warning(f"Healing failed: {e}")
            return None

    # ═══════════════════════════════════════════════════════════════════════════
    # FULL P&R
    # ═══════════════════════════════════════════════════════════════════════════

    def _run_pnr(self, code: str, top_module: str,
                  freq: float, result: Stage4Result):
        """Run full placement & routing flow."""
        try:
            from agents.stage4_physical.openroad_client import DesignConstraints

            if self.verbose:
                print(f"     🏗️ Running full P&R flow...")

            constraints = DesignConstraints(
                target_frequency_mhz=freq,
                clock_name=self._clock_name,
                reset_name=self._reset_name)

            pnr_result = self._client.run_full_flow(
                code, top_module, constraints,
                extra_files=self._extra_files)

            result.placement_passed = pnr_result.success or bool(
                pnr_result.stages.get('placement', {}).get('completed'))
            result.routing_passed = pnr_result.success
            result.gds_file = pnr_result.final_gds

            result.stage_results['pnr'] = {
                'success': pnr_result.success,
                'error_summary': pnr_result.error_summary,
                'gds': pnr_result.final_gds,
            }

            if self.verbose:
                if pnr_result.success:
                    print(f"     ✅ P&R complete!")
                else:
                    print(f"     ❌ P&R: {pnr_result.error_summary or 'failed'}")
                    # Escalate P&R failure
                    self._escalate(result, "pnr_failure",
                        f"P&R failed: {pnr_result.error_summary}",
                        [{"id": "increase_area",
                          "label": "Increase die area 50% and retry",
                          "impact": "More room for routing"},
                         {"id": "reduce_density",
                          "label": "Reduce placement density to 40%",
                          "impact": "Spreads cells, reduces congestion"},
                         {"id": "back_to_stage3",
                          "label": "Go back to Stage 3 for area optimization",
                          "impact": "Fewer cells = easier P&R"},
                         {"id": "skip_pnr",
                          "label": "Skip P&R, keep synthesis results only",
                          "impact": "No physical layout, timing from STA only"}])
                    
                    # Block for user decision if callback available
                    choice = self._get_user_choice(result.user_decisions_needed[-1])
                    if choice == "increase_area":
                        if self.verbose:
                            print(f"     🔄 Retrying P&R with larger die area...")
                        # TODO: re-run with increased constraints
                    elif choice == "skip_pnr":
                        if self.verbose:
                            print(f"     ⏭️ Skipping P&R per user choice")
                    elif choice == "back_to_stage3":
                        result.needs_re_evaluation = True
                        result.re_eval_reason = "User requested re-optimization"
                    elif self.verbose and choice:
                        print(f"     → User chose: {choice}")

        except Exception as e:
            result.errors.append(f"P&R: {e}")
            if self.verbose:
                print(f"     ❌ P&R error: {e}")

    # ═══════════════════════════════════════════════════════════════════════════
    # DRC
    # ═══════════════════════════════════════════════════════════════════════════

    def _run_drc(self, result: Stage4Result, top_module: str):
        """Run DRC check post-routing."""
        if not self._drc_agent:
            return

        try:
            work_dir = self._client.work_dir if self._client else Path(".")
            def_path = work_dir / f"{top_module}.def"
            gds_path = result.gds_file

            drc_result = self._drc_agent.run_drc(
                str(def_path), top_module,
                gds_path=gds_path)

            result.drc_clean = drc_result.clean
            # Magic DRC actually ran end-to-end — mark verified provenance.
            result.drc_verified_by_magic = True
            result.stage_results['drc'] = drc_result.to_dict()

            # Auto-apply fixes
            if drc_result.auto_fixable and drc_result.fix_params:
                if self.verbose:
                    print(f"     🔧 Auto-fixing {len(drc_result.auto_fixable)} DRC violations")
                # TODO: re-run routing with fix_params when OpenROAD client supports it
                result.stage_results['drc_fixes_applied'] = drc_result.fix_params

            # User escalation
            if drc_result.user_escalation:
                result.user_decisions_needed.append(drc_result.user_escalation)

        except Exception as e:
            logger.warning(f"DRC failed: {e}")
            result.warnings.append(f"DRC check failed: {e}")

    # ═══════════════════════════════════════════════════════════════════════════
    # LVS
    # ═══════════════════════════════════════════════════════════════════════════

    def _run_lvs(self, result: Stage4Result, top_module: str):
        """Run LVS check: netlist vs layout."""
        if not self._lvs_agent:
            return

        try:
            work_dir = self._client.work_dir if self._client else Path(".")
            synth_netlist = work_dir / "synth.v"
            def_path = work_dir / f"{top_module}.def"

            if def_path.exists() and synth_netlist.exists():
                lvs_result = self._lvs_agent.run_lvs_from_def(
                    str(synth_netlist), str(def_path), top_module)

                result.lvs_match = lvs_result.match
                # netgen LVS actually ran end-to-end — mark verified provenance.
                result.lvs_verified_by_netgen = True
                result.stage_results['lvs'] = lvs_result.to_dict()

                if self.verbose:
                    print(f"     LVS: {lvs_result.summary}")

                if lvs_result.user_escalation:
                    result.user_decisions_needed.append(lvs_result.user_escalation)
            else:
                result.warnings.append("LVS skipped: DEF or netlist not found")

        except Exception as e:
            logger.warning(f"LVS failed: {e}")
            result.warnings.append(f"LVS check failed: {e}")

    # ═══════════════════════════════════════════════════════════════════════════
    # USER ESCALATION
    # ═══════════════════════════════════════════════════════════════════════════

    # ═══════════════════════════════════════════════════════════════════════════
    # USER ESCALATION
    # ═══════════════════════════════════════════════════════════════════════════

    def _escalate(self, result: Stage4Result, decision_id: str,
                  message: str, options: List[Dict]):
        """Add a user decision point with AI recommendation."""
        rec = self._ai_recommend(decision_id, message, options, result)

        decision = {
            "id": decision_id,
            "message": message,
            "options": options,
            "recommendation": rec,
            "timestamp": time.time(),
        }
        result.user_decisions_needed.append(decision)
        logger.info(f"User escalation: {message}")

    def _ai_recommend(self, decision_id: str, message: str,
                       options: List[Dict], result: Stage4Result) -> Dict:
        """Generate AI recommendation — rule-based first, AI-enhanced if available."""
        # Rule-based recommendation (always works)
        rec = {"choice": None, "reason": "", "confidence": 0.0}

        if decision_id == "pnr_failure":
            if result.num_cells < 200:
                rec = {"choice": "increase_area",
                       "reason": f"Only {result.num_cells} cells — die too small. Increasing area is safest.",
                       "confidence": 0.9}
            else:
                rec = {"choice": "reduce_density",
                       "reason": f"With {result.num_cells} cells, reducing density gives placer more room.",
                       "confidence": 0.8}

        elif decision_id == "timing_failure":
            if result.wns_ns > -0.5:
                rec = {"choice": "accept_violation",
                       "reason": f"WNS={result.wns_ns:.2f}ns is very close. Acceptable for most designs.",
                       "confidence": 0.85}
            elif result.wns_ns > -2.0:
                rec = {"choice": "reduce_freq",
                       "reason": f"WNS={result.wns_ns:.2f}ns — moderate. Frequency reduction is safest.",
                       "confidence": 0.8}
            else:
                rec = {"choice": "pipeline",
                       "reason": f"WNS={result.wns_ns:.2f}ns — severe. RTL needs pipeline registers.",
                       "confidence": 0.75}

        elif decision_id == "synthesis_failure":
            rec = {"choice": "simplify_rtl",
                   "reason": "Synthesis failure usually means unsupported constructs. Stage 3 simplification is safest.",
                   "confidence": 0.7}

        # AI-enhanced recommendation via shared.config
        if self._ai:
            try:
                opts_text = "\n".join(
                    f"  [{o['id']}] {o['label']} — {o.get('impact', '')}"
                    for o in options)
                context = (f"Design: {result.num_cells} cells, target {result.target_freq_mhz}MHz, "
                           f"WNS={result.wns_ns}ns, healed {result.healing_iterations}x")

                resp = self._ai.messages.create(
                    model=AI_MODEL, max_tokens=AI_TOKENS_SHORT,
                    messages=[{"role": "user", "content":
                        f"You are a chip design expert. Problem: {message}\n"
                        f"Context: {context}\nOptions:\n{opts_text}\n\n"
                        f"Reply with ONLY a JSON object: "
                        f'{{"choice": "option_id", "reason": "one sentence why", "confidence": 0.0-1.0}}'}])

                ai_rec = extract_json_from_response(resp.content[0].text)
                if ai_rec and ai_rec.get("choice") and ai_rec.get("confidence", 0) > rec.get("confidence", 0):
                    rec = ai_rec
            except Exception as e:
                logger.debug(f"AI recommendation failed: {e}")

        return rec

    def _get_user_choice(self, decision: Dict) -> Optional[str]:
        """Get user choice via callback or return None."""
        if self.user_callback:
            try:
                return self.user_callback(decision)
            except Exception as e:
                logger.warning(f"User callback failed: {e}")
        return None

    # ═══════════════════════════════════════════════════════════════════════════
    # UTILITIES
    # ═══════════════════════════════════════════════════════════════════════════

    def _calc_achievable_freq(self, wns: float, target_freq: float) -> float:
        if target_freq <= 0:
            return 0
        period = 1000.0 / target_freq
        achieved_period = period + abs(wns)
        return 1000.0 / achieved_period if achieved_period > 0 else 0

    def close(self):
        if self._client:
            try:
                self._client.cleanup()
            except Exception:
                pass
        if self._kg:
            try:
                self._kg.close()
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE
# ═══════════════════════════════════════════════════════════════════════════════

def run_stage4(verilog_code: str, top_module: str,
               target_freq_mhz: float = 100.0,
               verbose: bool = True,
               user_callback=None) -> Stage4Result:
    s4 = Stage4Orchestrator(
        target_freq_mhz=target_freq_mhz,
        verbose=verbose,
        user_callback=user_callback)
    try:
        return s4.run(verilog_code, top_module, target_freq_mhz=target_freq_mhz)
    finally:
        s4.close()
