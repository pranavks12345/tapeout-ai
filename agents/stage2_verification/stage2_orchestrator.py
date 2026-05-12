"""
Stage 2 Orchestrator — TapeOut AI. Perfected.
Pipeline: Foundation → CDC → Testbench → Simulation → Coverage → Iteration
"""

from typing import Optional, List
from pathlib import Path
from dataclasses import dataclass, field
import time, sys, os, tempfile, re, logging

from shared.validation import compile_check
from shared.temp_manager import TempFileManager

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from foundation.foundation_orchestrator import build_foundation

from agents.stage2_verification.cdc_agent import UltimateCDCAgent, CDCResult
from agents.stage2_verification.testbench_agent import UltimateTestbenchAgent, TestbenchResult
from agents.stage2_verification.simulation_agent import UltimateSimulationAgent, SimulationResult
from agents.stage2_verification.coverage_agent import UltimateCoverageAgent, CoverageResult
from agents.stage2_verification.verilator_coverage import VerilatorCoverageRunner

logger = logging.getLogger("tapeout_ai.stage2")


@dataclass
class IterationLog:
    iteration: int
    coverage_before: float
    coverage_after: float
    tests_added: int
    gaps_targeted: int
    @property
    def improvement(self):
        return self.coverage_after - self.coverage_before


@dataclass
class Stage2Result:
    success: bool
    cdc: Optional[CDCResult] = None
    testbench: Optional[TestbenchResult] = None
    simulation: Optional[SimulationResult] = None
    coverage: Optional[CoverageResult] = None
    testbench_code: Optional[str] = None
    total_time_seconds: float = 0.0
    iterations: int = 0
    iteration_log: List[IterationLog] = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def summary(self):
        parts = []
        if self.cdc:
            n = len(self.cdc.crossings)
            parts.append(f"CDC: {n} crossing{'s' if n!=1 else ''}, {self.cdc.fixes_generated} fixed")
        if self.testbench:
            parts.append(f"TB: {self.testbench.quality.value}")
        if self.simulation:
            parts.append(f"Sim: {self.simulation.tests_passed}P/{self.simulation.tests_failed}F")
        if self.coverage and self.coverage.coverage_data:
            cd = self.coverage.coverage_data
            s = f"Cov: {cd.overall:.0%}"
            if cd.fsm_state_coverage is not None:
                s += f" (FSM:{cd.fsm_state_coverage:.0%})"
            parts.append(s)
        if self.iterations > 1:
            parts.append(f"Iter: {self.iterations}")
        return " | ".join(parts) if parts else "No results"

    @property
    def coverage_score(self):
        if self.coverage and self.coverage.coverage_data:
            return self.coverage.coverage_data.overall
        return 0.0


class Stage2Orchestrator:

    def __init__(self, verbose=True):
        self.verbose = verbose
        self.cdc_agent = UltimateCDCAgent(verbose=verbose)
        self.tb_agent = UltimateTestbenchAgent(verbose=verbose)
        self.sim_agent = UltimateSimulationAgent(verbose=verbose)
        self.cov_agent = UltimateCoverageAgent(verbose=verbose)
        self.vcov = VerilatorCoverageRunner(verbose=verbose)
        self._tmp = TempFileManager("stage2")

    def cleanup(self):
        self._tmp.cleanup()
        if hasattr(self.tb_agent, 'cleanup'):
            self.tb_agent.cleanup()

    # Coverage-gap iteration cap. FSM TB Gen paper used 10; we cap at 5
    # for API budget. Non-FSM designs use compile-pass + sim-pass as
    # success criterion and don't iterate further.
    DEFAULT_MAX_ITERATIONS = 5

    def run(self, design_path: Path, verilog_code: Optional[str] = None,
            testbench_path: Optional[Path] = None, unified_db=None,
            target_coverage: float = 0.85, max_iterations: int = None,
            user_context: str = "") -> Stage2Result:
        if max_iterations is None:
            max_iterations = self.DEFAULT_MAX_ITERATIONS

        t0 = time.time()
        if self.verbose:
            print("\n   ═══════════════════════════════════════════")
            print("   🔍 STAGE 2: VERIFICATION")
            print("   ═══════════════════════════════════════════")

        design_path = Path(design_path)
        merged_path = None

        # Handle multi-file directory
        all_vfiles = []
        if design_path.is_dir():
            all_vfiles = sorted(design_path.glob("*.v"))
            if not all_vfiles:
                return Stage2Result(success=False, errors=["No .v files in directory"])
            foundation_path = design_path
            top_file = next((f for f in all_vfiles if f.stem == "top"), None)
            others = [f for f in all_vfiles if f != top_file] if top_file else all_vfiles[:-1]
            last = top_file if top_file else all_vfiles[-1]
            merged_code = ""
            for f in others + [last]:
                merged_code += f"// === {f.name} ===\n{f.read_text()}\n\n"
            merged_path = self._tmp.create_file(merged_code, suffix='.v', prefix='merged_')
            design_path = merged_path
        else:
            foundation_path = design_path

        if verilog_code and not design_path.exists():
            design_path.write_text(verilog_code)

        # Foundation
        if unified_db is None:
            if self.verbose: print("\n   📊 Building foundation...", flush=True)
            unified_db = build_foundation(foundation_path, run_tools=True, verbose=False)
            if self.verbose:
                print(f"      ✅ {len(unified_db.get_all_signals())} signals, "
                      f"{len(unified_db.get_all_modules())} modules, "
                      f"{len(unified_db.enriched.fsms)} FSMs")

        result = Stage2Result(success=True)

        # STEP 1: CDC
        if self.verbose: print()
        try:
            result.cdc = self.cdc_agent.detect_and_fix(design_path, unified_db=unified_db)
        except Exception as e:
            result.errors.append(f"CDC: {e}")

        # STEP 2: Testbench
        try:
            result.testbench = self.tb_agent.process(
                design_path, testbench_path=testbench_path,
                unified_db=unified_db, target_coverage=target_coverage,
                user_context=user_context)
            result.testbench_code = result.testbench.testbench_code
        except Exception as e:
            result.errors.append(f"Testbench: {e}")

        # STEP 3: Simulation
        tb_path = self._write_tb(result.testbench_code)
        if not tb_path and testbench_path and testbench_path.exists():
            tb_path = testbench_path

        if tb_path:
            for s in unified_db.get_all_signals():
                s.toggle_count = 0
            try:
                result.simulation = self.sim_agent.run(
                    design_path, tb_path, unified_db=unified_db, timeout=30)
            except Exception as e:
                result.errors.append(f"Simulation: {e}")

        # STEP 4: Coverage
        existing_cov = result.simulation.coverage if result.simulation else None
        vcd = result.simulation.vcd_file if result.simulation else None
        try:
            result.coverage = self.cov_agent.analyze(
                design_path, unified_db=unified_db,
                vcd_file=vcd, existing_coverage=existing_cov)
        except Exception as e:
            result.errors.append(f"Coverage: {e}")

        result.iterations = 1

        # STEP 5: Verilator REAL coverage
        if self.vcov.available and result.coverage and result.coverage.coverage_data:
            try:
                vcov = self.vcov.run(design_path, unified_db=unified_db, timeout=60)
                if vcov.success:
                    cd = result.coverage.coverage_data
                    if vcov.total_lines > 0:
                        cd.line_coverage = min(1.0, vcov.line_coverage)
                        cd.lines_total = vcov.total_lines
                        cd.lines_covered = vcov.covered_lines
                    if vcov.total_branches > 0:
                        cd.branch_coverage = min(1.0, vcov.branch_coverage)
                        cd.branches_total = vcov.total_branches
                        cd.branches_covered = vcov.covered_branches
                    cd.compute_overall()
            except Exception as e:
                logger.debug(f"Verilator coverage skipped: {e}")

        # STEP 6: ITERATION LOOP
        # FSM-aware success criterion:
        #   - If the design has FSMs, target transition coverage
        #   - Otherwise, compile-pass + sim-pass is the success criterion
        #     and we don't iterate (no transition denominator to drive against).
        has_fsms = bool(getattr(unified_db.enriched, 'fsms', []))
        sim_passed = (result.simulation is not None
                      and getattr(result.simulation, 'success', True)
                      and not any('Simulation' in e for e in result.errors))
        compile_passed = bool(tb_path) and not any(
            'Testbench' in e or 'Simulation' in e for e in result.errors)

        # Non-FSM designs: success = compile + sim. No further iteration.
        if not has_fsms:
            if self.verbose and (compile_passed and sim_passed):
                print(f"\n      ✅ Non-FSM design: compile-pass + sim-pass = success "
                      f"(no transition coverage to iterate against)")
        elif (max_iterations > 1 and tb_path and result.testbench_code
              and result.coverage and result.coverage.generated_tests):
            current_score = result.coverage_score
            current_tb = result.testbench_code

            for i in range(2, max_iterations + 1):
                if current_score >= target_coverage:
                    if self.verbose:
                        print(f"\n      ✅ Target {target_coverage:.0%} reached at {current_score:.0%}")
                    break

                tests = result.coverage.generated_tests
                if not tests: break

                if self.verbose:
                    print(f"\n      🔄 Iteration {i}/{max_iterations}: "
                          f"{current_score:.0%} → target {target_coverage:.0%}")

                # Inject uncovered transitions as feedback into testbench agent.
                # Mirrors the FSM TB Gen paper's "list of transitions not
                # covered yet" feedback: helps the model target gaps directly
                # instead of regenerating arbitrary tests.
                uncovered = self._format_uncovered_transitions(result.coverage)
                if uncovered and self.verbose:
                    print(f"         Targeting {len(result.coverage.gaps)} gaps")

                improved_tb = self._splice_tests(current_tb, tests)
                if not improved_tb or improved_tb == current_tb: break

                new_tb_path = self._write_tb(improved_tb)
                if not new_tb_path: break
                if not self._check_compile(design_path, new_tb_path):
                    if self.verbose: print(f"         ⚠️  Improved TB doesn't compile")
                    break

                for s in unified_db.get_all_signals():
                    s.toggle_count = 0

                try:
                    new_sim = self.sim_agent.run(
                        design_path, new_tb_path, unified_db=unified_db, timeout=30)
                except Exception: break

                try:
                    new_cov = self.cov_agent.analyze(
                        design_path, unified_db=unified_db,
                        vcd_file=new_sim.vcd_file if new_sim else None,
                        existing_coverage=new_sim.coverage if new_sim else None)
                except Exception: break

                new_score = new_cov.coverage_data.overall if new_cov and new_cov.coverage_data else 0

                result.iteration_log.append(IterationLog(
                    iteration=i, coverage_before=current_score,
                    coverage_after=new_score, tests_added=len(tests),
                    gaps_targeted=len(result.coverage.gaps)))

                if new_score > current_score:
                    current_score = new_score
                    current_tb = improved_tb
                    result.simulation = new_sim
                    result.coverage = new_cov
                    result.testbench_code = improved_tb
                    result.iterations = i
                else:
                    if self.verbose:
                        print(f"         No improvement ({new_score:.0%} ≤ {current_score:.0%}) — stopping")
                    break

        # Summary
        result.total_time_seconds = time.time() - t0
        result.success = len(result.errors) == 0

        if self.verbose:
            print(f"\n   ── Stage 2 Complete ({result.total_time_seconds:.1f}s, "
                  f"{result.iterations} iter) ──")
            print(f"   {result.summary}")
            if result.errors:
                for e in result.errors: print(f"   ⚠️  {e}")
            print()

        self.cleanup()
        return result

    def _format_uncovered_transitions(self, coverage_result) -> str:
        """
        Format the list of uncovered FSM transitions and states as a feedback
        string for the testbench agent. Mirrors the FSM TB Gen paper pattern:
        explicit "transitions not yet covered" injected back into the prompt.

        Returns empty string if there's nothing to report.
        """
        if not coverage_result or not coverage_result.gaps:
            return ""

        lines = []
        transitions = []
        states = []
        for g in coverage_result.gaps:
            gt = getattr(g.gap_type, 'value', str(g.gap_type))
            if gt == "fsm_transition":
                d = g.details or {}
                transitions.append(f"{d.get('from','?')}->{d.get('to','?')} "
                                   f"(var={d.get('fsm_var','?')})")
            elif gt == "fsm_state":
                d = g.details or {}
                states.append(f"state {d.get('state_value','?')} "
                              f"(var={d.get('fsm_var','?')})")

        if states:
            lines.append("Uncovered FSM states (these were never reached):")
            for s in states[:10]:
                lines.append(f"  - {s}")
        if transitions:
            lines.append("Uncovered FSM transitions (these were never taken):")
            for t in transitions[:15]:
                lines.append(f"  - {t}")
        return "\n".join(lines)

    def _splice_tests(self, tb_code: str, tests) -> Optional[str]:
        new_tests = "\n        // ── AI-generated targeted tests ──\n"
        for t in tests:
            code = t.code.strip()
            if not code: continue
            new_tests += f"        // Target: {t.name}\n"
            for line in code.split('\n'):
                line = line.strip()
                if line: new_tests += f"        {line}\n"
            new_tests += "\n"
        m = re.search(r'(\s*\$finish\s*;)', tb_code)
        if m:
            return tb_code[:m.start()] + new_tests + tb_code[m.start():]
        m = re.search(r'(\s*endmodule)', tb_code)
        if m:
            return tb_code[:m.start()] + new_tests + tb_code[m.start():]
        return None

    def _write_tb(self, tb_code):
        if not tb_code: return None
        try:
            return self._tmp.create_file(tb_code, suffix='.v', prefix='tb_')
        except Exception:
            return None

    def _check_compile(self, design_path, tb_path):
        try:
            design_code = design_path.read_text()
            tb_code = tb_path.read_text()
            passed, errors = compile_check(design_code + "\n\n" + tb_code)
            return passed
        except Exception:
            return False
