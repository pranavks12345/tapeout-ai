"""
Stage 2 Orchestrator — TapeOut AI. Perfected.
Pipeline: Foundation → CDC → Testbench → Simulation → Coverage → Iteration
"""

import datetime as _dt
from typing import Optional, List
from pathlib import Path
from dataclasses import dataclass, field
import time, sys, os, tempfile, re, logging

from shared.validation import compile_check
from shared.temp_manager import TempFileManager
# Typed contract surface (stage2_typed_contract_migration).
# Stage 2 now publishes an additive `StageResult` alongside its legacy
# `Stage2Result` so the orchestrator and downstream callers can roll
# `pipeline_run_result.product_ready` up over Stage 1 AND Stage 2.
# IMPORTANT: this surface is additive — legacy callers that read
# `Stage2Result.success` / `.coverage` are unchanged.
from shared.types import (
    ClaimStrength,
    EvidenceArtifact,
    EvidenceKind,
    StageName,
    StageResult,
    StageStatus,
    Verdict,
)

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
    # ── Typed contract surface (stage2_typed_contract_migration) ─────────
    # Additive: legacy callers that read `success` / `coverage` are
    # unaffected. `stage_result` is populated by `Stage2Orchestrator.run()`
    # via `_build_stage_result()` and reflects sound verification
    # evidence (compile-clean is NOT enough — see Rule R8 in
    # docs/TEST_REALISM_STANDARD.md). The orchestrator binding consumes
    # this field to aggregate `pipeline_run_result.product_ready` over
    # Stage 1 AND Stage 2.
    stage_result: Optional[StageResult] = None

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

    # Minimum coverage that the typed contract treats as "evidence of
    # real verification effort". Anything strictly below this floor
    # surfaces UNDETERMINED rather than PASS — compile-clean + sim-ran
    # is NOT proof of verification (Rule R8 in
    # docs/TEST_REALISM_STANDARD.md, and the regression this task
    # explicitly closes: Stage 2 used to report `success=True` even
    # when `coverage_data.overall == 0.0`).
    TYPED_PASS_COVERAGE_FLOOR = 0.01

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
                # Early-return path still publishes the typed surface so
                # the orchestrator aggregate always sees a Stage 2 entry.
                _empty_r = Stage2Result(success=False, errors=["No .v files in directory"])
                _now = time.time()
                _empty_r.stage_result = self._build_stage_result(
                    _empty_r, started_at=t0, finished_at=_now,
                )
                return _empty_r
            foundation_path = design_path
            top_file = next((f for f in all_vfiles if f.stem == "top"), None)
            others = [f for f in all_vfiles if f != top_file] if top_file else all_vfiles[:-1]
            last = top_file if top_file else all_vfiles[-1]
            merged_code = ""
            for f in others + [last]:
                merged_code += f"// === {f.name} ===\n{f.read_text()}\n\n"
            # Use `content=` keyword to avoid colliding with `suffix`
            # (first positional of TempFileManager.create_file). The
            # cosmetic `prefix=` was unsupported and is dropped — the
            # constructor-time TempFileManager(prefix="stage2") already
            # differentiates tempfile names.
            merged_path = self._tmp.create_file(content=merged_code, suffix='.v')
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

        # ── Typed StageResult publication ──────────────────────────────
        # Every Stage 2 invocation publishes a typed `StageResult` —
        # success or failure, complete or partial. The orchestrator
        # binding aggregates these into `pipeline_run_result.stages`.
        # `compile-clean + 0% coverage` MUST surface UNDETERMINED (Rule
        # R8) — never PASS.
        result.stage_result = self._build_stage_result(
            result,
            started_at=t0,
            finished_at=time.time(),
        )

        if self.verbose:
            print(f"\n   ── Stage 2 Complete ({result.total_time_seconds:.1f}s, "
                  f"{result.iterations} iter) ──")
            print(f"   {result.summary}")
            if result.errors:
                for e in result.errors: print(f"   ⚠️  {e}")
            print()

        self.cleanup()
        return result

    # ───────────────────────────────────────────────────────────────────
    # Typed StageResult builder (stage2_typed_contract_migration)
    # ───────────────────────────────────────────────────────────────────

    def _build_stage_result(
        self,
        result: "Stage2Result",
        *,
        started_at: float,
        finished_at: float,
    ) -> StageResult:
        """Map Stage 2's legacy outputs to a typed `StageResult`.

        Status rules (sound-by-construction, never PASS without evidence):

          1. Any entry in `result.errors` (CDC / testbench / sim /
             coverage exception, or testbench compile failure) ⇒
             `StageStatus.ERROR`. Orchestrator MUST NOT advance to
             Stage 3 on ERROR.
          2. No coverage object at all (we never reached the coverage
             step) ⇒ `StageStatus.UNDETERMINED`. Compile/sim could
             have run but we have no verification evidence to back a
             PASS claim.
          3. `coverage_data.overall < TYPED_PASS_COVERAGE_FLOOR` (i.e.
             ~0% coverage) ⇒ `StageStatus.UNDETERMINED`. This is the
             core anti-false-PASS guard: the regression test pins
             "compile_ok=True + 0% coverage MUST NOT surface PASS".
          4. `coverage_data.overall >= floor` AND no errors ⇒
             `StageStatus.PASS`. The claim is bounded: "Stage 2 ran
             cleanly, simulation produced toggle/coverage evidence,
             and the testbench under iteration converged" — NOT a
             functional-correctness proof.

        Verdict semantics:
          - `Verdict.UNDETERMINED` is the default — Stage 2 is a sim /
            coverage stage, not a formal proof. Even a PASS here is
            UNDETERMINED at the proof-verdict level.
          - `Verdict.ERROR` is the only verdict where the typed status
            is ERROR.

        Evidence: the typed result carries pointers to the testbench
        code (if any), the VCD file (if any), the coverage summary,
        and any CDC findings. Required-marked evidence backs PASS.
        """
        evidence: List[EvidenceArtifact] = []
        metrics_dict = {}

        # Testbench evidence
        tb_code_len = len(result.testbench_code) if result.testbench_code else 0
        metrics_dict["testbench_code_chars"] = tb_code_len
        if result.testbench_code:
            evidence.append(EvidenceArtifact(
                kind=EvidenceKind.ARTIFACT,
                path="stage2/testbench.v",
                description=(
                    f"AI-generated testbench ({tb_code_len} chars) "
                    f"used to drive simulation"
                ),
                exists=True,
                metadata={"chars": tb_code_len},
            ))

        # Simulation evidence
        sim = result.simulation
        if sim is not None:
            metrics_dict["sim_compile_ok"] = bool(getattr(sim, "compile_ok", False))
            metrics_dict["sim_runtime_seconds"] = float(
                getattr(sim, "runtime_seconds", 0.0))
            metrics_dict["sim_tests_passed"] = int(getattr(sim, "tests_passed", 0))
            metrics_dict["sim_tests_failed"] = int(getattr(sim, "tests_failed", 0))
            vcd_path = getattr(sim, "vcd_file", None)
            if vcd_path is not None:
                evidence.append(EvidenceArtifact(
                    kind=EvidenceKind.SIMULATION,
                    path=str(vcd_path),
                    description="iverilog VCD waveform — signal toggle evidence",
                    exists=Path(str(vcd_path)).exists()
                    if vcd_path else False,
                ))

        # Coverage evidence + the key signal that gates PASS
        cov = result.coverage
        cd = getattr(cov, "coverage_data", None) if cov is not None else None
        overall = float(getattr(cd, "overall", 0.0)) if cd is not None else 0.0
        metrics_dict["coverage_overall"] = overall
        metrics_dict["coverage_present"] = cd is not None
        if cd is not None:
            metrics_dict["signal_toggle"] = float(getattr(cd, "signal_toggle", 0.0))
            metrics_dict["line_coverage"] = float(getattr(cd, "line_coverage", 0.0))
            fsm_cov = getattr(cd, "fsm_state_coverage", None)
            metrics_dict["fsm_state_coverage"] = (
                float(fsm_cov) if fsm_cov is not None else None)
            evidence.append(EvidenceArtifact(
                kind=EvidenceKind.COVERAGE,
                path="stage2/coverage_summary.json",
                description=(
                    f"Stage 2 coverage summary: overall={overall:.3f}, "
                    f"signals={getattr(cd, 'signals_toggled', 0)}/"
                    f"{getattr(cd, 'signals_total', 0)}"
                ),
                metadata={
                    "overall": overall,
                    "signals_total": int(getattr(cd, "signals_total", 0)),
                    "signals_toggled": int(getattr(cd, "signals_toggled", 0)),
                },
            ))

        # CDC evidence (advisory — doesn't gate PASS in this contract)
        if result.cdc is not None:
            n_cross = len(getattr(result.cdc, "crossings", []) or [])
            n_fixed = int(getattr(result.cdc, "fixes_generated", 0) or 0)
            metrics_dict["cdc_crossings"] = n_cross
            metrics_dict["cdc_fixes_generated"] = n_fixed

        metrics_dict["errors"] = list(result.errors)
        metrics_dict["iterations"] = int(result.iterations)
        metrics_dict["coverage_floor"] = self.TYPED_PASS_COVERAGE_FLOOR

        # ── Status / verdict / claim strength ───────────────────────────
        if result.errors:
            status = StageStatus.ERROR
            verdict = Verdict.ERROR
            claim_strength = ClaimStrength.ERROR
            message = "; ".join(result.errors)[:240]
            next_action = "investigate Stage 2 errors before re-running"
        elif cd is None:
            # No coverage object → no verification evidence at all.
            status = StageStatus.UNDETERMINED
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.INCONCLUSIVE
            message = (
                "Stage 2 produced no coverage data — UNDETERMINED. "
                "compile-clean is NOT sufficient evidence of verification."
            )
            next_action = (
                "regenerate testbench, ensure simulation produces VCD, "
                "and re-run coverage analysis"
            )
        elif overall < self.TYPED_PASS_COVERAGE_FLOOR:
            # The core anti-false-PASS guard. compile-clean + 0% coverage
            # used to surface `success=True` on the legacy field; the
            # typed surface refuses that claim.
            status = StageStatus.UNDETERMINED
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.INCONCLUSIVE
            message = (
                f"Coverage {overall:.3f} below floor "
                f"{self.TYPED_PASS_COVERAGE_FLOOR:.2f} — UNDETERMINED. "
                "Sim ran but did not exercise the design."
            )
            next_action = (
                "improve testbench stimulus or extend simulation runtime "
                "before claiming verification PASS"
            )
            # Mark coverage evidence as required-and-not-met so the
            # orchestrator / dashboard can surface the gap.
            for ev in evidence:
                if ev.kind == EvidenceKind.COVERAGE:
                    ev.required = True
                    ev.exists = False
        else:
            status = StageStatus.PASS
            # Stage 2 is sim/coverage, not formal — the proof-level
            # verdict stays UNDETERMINED even on PASS. The FEC engine
            # in Stage 1 is the only stage that can claim EQUIVALENT.
            verdict = Verdict.UNDETERMINED
            claim_strength = ClaimStrength.INCONCLUSIVE
            message = (
                f"Stage 2 PASS: coverage {overall:.3f} ≥ floor "
                f"{self.TYPED_PASS_COVERAGE_FLOOR:.2f}, "
                f"{int(result.iterations)} iter, "
                f"no errors. Verification PASS — not a formal proof."
            )
            next_action = "advance to Stage 3"
            # Mark coverage evidence as required-and-met (it backs the PASS).
            for ev in evidence:
                if ev.kind == EvidenceKind.COVERAGE:
                    ev.required = True
                    ev.exists = True

        return StageResult(
            stage=StageName.STAGE_2,
            status=status,
            verdict=verdict,
            claim_strength=claim_strength,
            message=message,
            started_at=_dt.datetime.fromtimestamp(started_at, tz=_dt.timezone.utc).isoformat(),
            finished_at=_dt.datetime.fromtimestamp(finished_at, tz=_dt.timezone.utc).isoformat(),
            runtime_seconds=round(finished_at - started_at, 4),
            timed_out=False,
            evidence=evidence,
            counterexample=None,
            metrics=metrics_dict,
            next_recommended_action=next_action,
        )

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
            # Use `content=` keyword to avoid colliding with `suffix`
            # (first positional). Closes the kwarg-collision bug from
            # `end_to_end_real_corpus_validation`.
            return self._tmp.create_file(content=tb_code, suffix='.v')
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
