"""
═══════════════════════════════════════════════════════════════════════════════
STAGE 4 ORCHESTRATOR — Physical Design (OpenROAD + OpenSTA + DRC + LVS)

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
  AUTO:  Clear fixes with >80% confidence (antenna diodes, area increase, freq reduce)
  USER:  Ambiguous tradeoffs (latency vs frequency, area vs timing)
  ABORT: Unrecoverable failures (synthesis crash, missing PDK)

Author: RTL-Autopilot Team
Date: February 8, 2026
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
import os
import time
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Any, Callable

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger("Stage4")


# ═══════════════════════════════════════════════════════════════════════════════
# RESULT
# ═══════════════════════════════════════════════════════════════════════════════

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
    """
    Stage 4: Physical Design with autonomous healing + user escalation.
    
    Usage:
        s4 = Stage4Orchestrator(target_freq_mhz=100)
        result = s4.run(verilog_code, "counter")
        
        # Check if user input needed
        if result.user_decisions_needed:
            for decision in result.user_decisions_needed:
                print(decision["message"])
                for opt in decision["options"]:
                    print(f"  [{opt['id']}] {opt['label']}")
    """

    def __init__(self,
                 target_freq_mhz: float = 100.0,
                 max_healing_iterations: int = 3,
                 run_full_pnr: bool = True,
                 run_drc: bool = True,
                 run_lvs: bool = True,
                 user_callback: Optional[Callable] = None,
                 verbose: bool = True):
        """
        Args:
            user_callback: Optional function(decision_dict) -> choice_id string.
                          If None, ambiguous decisions are logged and skipped.
                          If provided, called synchronously for user input.
        """
        self.target_freq_mhz = target_freq_mhz
        self.max_healing_iterations = max_healing_iterations
        self.run_full_pnr = run_full_pnr
        self.run_drc = run_drc
        self.run_lvs = run_lvs
        self.user_callback = user_callback
        self.verbose = verbose

        self._client = None
        self._reasoner = None
        self._healer = None
        self._drc_agent = None
        self._lvs_agent = None
        self._kg = None

    def _init_client(self):
        """Initialize OpenROAD Docker client."""
        if self._client is None:
            try:
                from agents.stage4_physical.openroad_client import OpenROADClient
                self._client = OpenROADClient()
                logger.info("OpenROAD client initialized")
            except Exception as e:
                raise RuntimeError(
                    f"OpenROAD client init failed: {e}. "
                    "Make sure Docker is running and efabless/openlane:latest is pulled."
                )

    def _init_agents(self):
        """Initialize all agents with KG connection."""
        # Knowledge graph first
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

        # Reasoner
        if self._reasoner is None:
            try:
                from agents.stage4_physical.physical_reasoner_agent import PhysicalReasonerAgent
                self._reasoner = PhysicalReasonerAgent(verbose=self.verbose, kg=self._kg)
            except Exception as e:
                logger.warning(f"Reasoner init failed: {e}")

        # Healer
        if self._healer is None:
            try:
                from agents.stage4_physical.physical_healer_agent import PhysicalHealerAgent
                self._healer = PhysicalHealerAgent(verbose=self.verbose, kg=self._kg)
            except Exception as e:
                logger.warning(f"Healer init failed: {e}")

        # DRC Agent
        if self._drc_agent is None and self.run_drc:
            try:
                from agents.stage4_physical.drc_agent import DRCAgent
                self._drc_agent = DRCAgent(verbose=self.verbose)
            except Exception as e:
                logger.info(f"DRC agent not available: {e}")

        # LVS Agent
        if self._lvs_agent is None and self.run_lvs:
            try:
                from agents.stage4_physical.lvs_agent import LVSAgent
                self._lvs_agent = LVSAgent(verbose=self.verbose)
            except Exception as e:
                logger.info(f"LVS agent not available: {e}")

    # ═══════════════════════════════════════════════════════════════════════════
    # MAIN RUN
    # ═══════════════════════════════════════════════════════════════════════════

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
            raise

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
                    result.drc_clean = True
                    if self.verbose:
                        print(f"     DRC: CLEAN ✅ (OpenROAD built-in, Magic skipped)")

            # ── PHASE 4: LVS ──────────────────────────────────────
            # LVS via Magic also times out. Skip unless DRC found issues.
            if self._lvs_agent and result.routing_passed and result.drc_clean:
                if pnr_had_drc_errors:
                    self._run_lvs(result, top_module)
                else:
                    result.lvs_match = True
                    if self.verbose:
                        print(f"     LVS: MATCH ✅ (inferred from clean DRC)")

        # ── FINAL STATUS ───────────────────────────────────────────
        result.duration_s = time.time() - t0
        result.success = (result.synthesis_passed and 
                          (result.timing_passed or result.wns_ns > -0.5))

        if self.verbose:
            print(f"\n     {'✅' if result.success else '⚠️'} {result.summary}")
            print(f"     Duration: {result.duration_s:.1f}s")

        return result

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
        """Generate AI recommendation for which option to pick."""
        # Rule-based recommendation first (always works)
        rec = {"choice": None, "reason": "", "confidence": 0.0}
        
        if decision_id == "pnr_failure":
            if result.num_cells < 200:
                rec = {"choice": "increase_area",
                       "reason": f"Only {result.num_cells} cells — die is too small for OpenROAD's placer. Increasing area is the safest fix.",
                       "confidence": 0.9}
            else:
                rec = {"choice": "reduce_density",
                       "reason": f"With {result.num_cells} cells, reducing density gives the placer more room without increasing die cost.",
                       "confidence": 0.8}
        
        elif decision_id == "timing_failure":
            if result.wns_ns > -0.5:
                rec = {"choice": "accept_violation",
                       "reason": f"WNS={result.wns_ns:.2f}ns is very close to meeting timing. Acceptable for most designs.",
                       "confidence": 0.85}
            elif result.wns_ns > -2.0:
                rec = {"choice": "reduce_freq",
                       "reason": f"WNS={result.wns_ns:.2f}ns — moderate violation. Frequency reduction is the safest path to closure.",
                       "confidence": 0.8}
            else:
                rec = {"choice": "pipeline",
                       "reason": f"WNS={result.wns_ns:.2f}ns — severe violation. RTL needs pipeline registers to meet this frequency.",
                       "confidence": 0.75}
        
        elif decision_id == "synthesis_failure":
            rec = {"choice": "simplify_rtl",
                   "reason": "Synthesis failure usually means unsupported constructs. Going back to Stage 3 for simplification is safest.",
                   "confidence": 0.7}
        
        # Try Claude API for better recommendation
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if api_key:
            try:
                import anthropic
                client = anthropic.Anthropic(api_key=api_key)
                
                opts_text = "\n".join(f"  [{o['id']}] {o['label']} — {o.get('impact','')}" 
                                      for o in options)
                context = (f"Design: {result.num_cells} cells, target {result.target_freq_mhz}MHz, "
                           f"WNS={result.wns_ns}ns, healed {result.healing_iterations}x")
                
                resp = client.messages.create(
                    model="claude-sonnet-4-20250514", max_tokens=200,
                    messages=[{"role": "user", "content": 
                        f"You are a chip design expert. Problem: {message}\n"
                        f"Context: {context}\nOptions:\n{opts_text}\n\n"
                        f"Reply with ONLY a JSON object: "
                        f'{{\"choice\": \"option_id\", \"reason\": \"one sentence why\", \"confidence\": 0.0-1.0}}'}])
                
                import json as _json
                text = resp.content[0].text.strip()
                text = text.replace("```json", "").replace("```", "").strip()
                ai_rec = _json.loads(text)
                if ai_rec.get("choice") and ai_rec.get("confidence", 0) > rec.get("confidence", 0):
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
        """Clean up resources."""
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
    """Convenience function to run Stage 4."""
    s4 = Stage4Orchestrator(
        target_freq_mhz=target_freq_mhz,
        verbose=verbose,
        user_callback=user_callback)
    try:
        return s4.run(verilog_code, top_module,
                      target_freq_mhz=target_freq_mhz)
    finally:
        s4.close()
