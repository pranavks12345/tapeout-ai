"""
Stage 1 Orchestrator — RTL Healing Loop.

Pipeline per iteration:
  1. Verify (find errors using iverilog + AST + CDC)
  2. Reason (root cause analysis using foundation + KG + AI)
  3. Heal (generate fix using AI with full context)
  4. Write healed code back, re-verify

Builds foundation ONCE. Passes unified_db to all agents.
"""

import sys
import os
import time
import tempfile
import shutil
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, field

sys.path.insert(0, str(Path(__file__).parent.parent.parent))


@dataclass
class HealingIteration:
    iteration: int
    errors_before: int
    errors_after: int = 0
    strategy_used: str = ""
    fix_applied: bool = False
    reasoning_confidence: str = ""
    duration_s: float = 0.0
    error_messages: List[str] = field(default_factory=list)


@dataclass
class Stage1Result:
    success: bool
    original_code: str
    final_code: str
    iterations: List[HealingIteration] = field(default_factory=list)
    total_errors_fixed: int = 0
    remaining_errors: int = 0
    total_duration_s: float = 0.0
    verification_result: object = None  # VerificationResult


class Stage1Orchestrator:
    """
    RTL Healing Loop:
      Verify → Reason → Heal → re-Verify (repeat up to max_iterations)
    """

    def __init__(self, max_iterations: int = 5, verbose: bool = True):
        self.max_iterations = max_iterations
        self.verbose = verbose

        # Import agents
        from ultimate_verifier_agent import UltimateVerifierAgent
        self.verifier = UltimateVerifierAgent()
        self.reasoner = None
        self.healer = None
        self.designer = None

    def _init_ai_agents(self):
        """Lazy-init agents that need API keys."""
        if self.reasoner is None:
            try:
                from ultimate_reasoner_agent import UltimateReasonerAgent
                self.reasoner = UltimateReasonerAgent()
            except Exception as e:
                if self.verbose:
                    print(f"   ⚠️  Reasoner init: {e}")

        if self.healer is None:
            try:
                from ultimate_healer_agent import UltimateHealerAgent
                # Share reasoner's KG connection if available
                kg = self.reasoner.kg if self.reasoner else None
                self.healer = UltimateHealerAgent(kg_client=kg)
            except Exception as e:
                if self.verbose:
                    print(f"   ⚠️  Healer init: {e}")

        if self.designer is None:
            try:
                from ultimate_designer_agent import UltimateDesignerAgent
                self.designer = UltimateDesignerAgent()
            except Exception as e:
                if self.verbose:
                    print(f"   ⚠️  Designer init: {e}")

    def run(self, design_path: Path, unified_db=None) -> Stage1Result:
        """
        Run the full Stage 1 healing pipeline.

        Args:
            design_path: Path to Verilog file
            unified_db: Pre-built foundation (builds one if None)
        """
        start = time.time()
        design_path = Path(design_path)
        
        # Work on a copy so we don't destroy the original
        work_dir = tempfile.mkdtemp(prefix="rtl_heal_")
        work_file = Path(work_dir) / design_path.name
        shutil.copy2(design_path, work_file)
        
        original_code = work_file.read_text()
        current_code = original_code
        iterations = []
        iteration_history = []
        initial_errors = 0

        if self.verbose:
            print("=" * 60)
            print(" STAGE 1: RTL HEALING")
            print("=" * 60)

        # ── Build foundation ONCE ──
        if unified_db is None:
            if self.verbose:
                print("\n🔧 Building foundation...")
            try:
                from foundation.foundation_orchestrator import build_foundation
                unified_db = build_foundation(
                    project_path=str(work_file),
                    run_tools=True,
                    verbose=self.verbose
                )
            except Exception as e:
                if self.verbose:
                    print(f"   ⚠️  Foundation: {e}")

        # ── Design analysis (one-time) ──
        design_analysis = {}
        self._init_ai_agents()
        if self.designer:
            try:
                analysis = self.designer.analyze(current_code, unified_db=unified_db)
                design_analysis = {
                    'module_name': analysis.module_name,
                    'modules': analysis.modules,
                    'ports': analysis.ports,
                    'complexity': analysis.estimated_complexity,
                }
            except:
                pass

        for iteration in range(1, self.max_iterations + 1):
            t0 = time.time()

            if self.verbose:
                print(f"\n{'─' * 50}")
                print(f"  Iteration {iteration}/{self.max_iterations}")
                print(f"{'─' * 50}")

            # ── VERIFY ──
            if self.verbose:
                print("  🔍 Verifying...", end=" ", flush=True)

            vresult = self.verifier.verify(
                project_path=work_file,
                verbose=False,
                unified_db=unified_db,
            )

            err_count = vresult.total_errors
            if iteration == 1:
                initial_errors = err_count

            if self.verbose:
                print(f"{err_count} errors, {vresult.total_warnings} warnings")
                for e in vresult.errors[:3]:
                    print(f"    [{e.category.value}] {e.message[:70]}")

            # ── CLEAN → DONE ──
            if err_count == 0:
                if self.verbose:
                    print("  ✅ Design is clean!")

                iterations.append(HealingIteration(
                    iteration=iteration, errors_before=err_count,
                    errors_after=0, duration_s=time.time() - t0))

                # Copy healed file back to original location
                shutil.copy2(work_file, design_path)
                shutil.rmtree(work_dir, ignore_errors=True)

                return Stage1Result(
                    success=True,
                    original_code=original_code,
                    final_code=current_code,
                    iterations=iterations,
                    total_errors_fixed=initial_errors,
                    remaining_errors=0,
                    total_duration_s=time.time() - start,
                    verification_result=vresult,
                )

            # ── Convert errors to dicts for reasoner/healer ──
            error_dicts = []
            for err in vresult.errors:
                error_dicts.append({
                    'message': err.message,
                    'type': err.category.value,
                    'severity': err.severity.value,
                    'line': err.line,
                    'file': err.file,
                    'signal_name': err.signal_name,
                    'module_name': err.module_name,
                    'tool': err.tool_source,
                    'root_cause_hint': err.root_cause_hint,
                    'suggested_fix': err.suggested_fix,
                    'fix_complexity': err.fix_complexity.value,
                })

            # ── REASON ──
            reasoning_dict = None
            if self.reasoner:
                if self.verbose:
                    print("  🧠 Reasoning...", end=" ", flush=True)

                try:
                    reasoning_result = self.reasoner.analyze_failures(
                        verilog_code=current_code,
                        design_analysis=design_analysis,
                        verification_results={'errors': error_dicts},
                        iteration_history=iteration_history,
                        project_path=work_file,
                        unified_db=unified_db,
                    )

                    # Convert ReasoningResult → dict for healer
                    if reasoning_result.has_issues and reasoning_result.insights:
                        insight = reasoning_result.insights[0]
                        reasoning_dict = {
                            'primary_hypothesis': {
                                'root_cause': insight.root_cause,
                                'explanation': insight.why_happened,
                            },
                            'overall_confidence': insight.confidence,
                            'recommended_fix': insight.fix_strategy,
                            'fix_steps': insight.fix_steps,
                            'fix_priority': insight.fix_complexity,
                        }

                        if self.verbose:
                            print(f"confidence={insight.confidence}")
                    else:
                        if self.verbose:
                            print("no issues found")

                except Exception as e:
                    if self.verbose:
                        print(f"failed ({e})")

            # ── HEAL ──
            fix_applied = False
            strategy_used = ""

            if self.healer:
                if self.verbose:
                    print("  🔧 Healing...", end=" ", flush=True)

                target_error = error_dicts[0]

                try:
                    heal_result = self.healer.heal(
                        original_code=current_code,
                        error=target_error,
                        reasoning_result=reasoning_dict,
                        project_path=work_file,
                        max_iterations=1,
                        verbose=False,
                        unified_db=unified_db,
                    )

                    if heal_result.success and heal_result.healed_code:
                        current_code = heal_result.healed_code
                        work_file.write_text(current_code)
                        fix_applied = True
                        strategy_used = heal_result.healing_strategy.value

                        if self.verbose:
                            print(f"✅ ({strategy_used})")
                    else:
                        if self.verbose:
                            fails = heal_result.attempts[-1].validation_errors if heal_result.attempts else []
                            print(f"❌ validation: {fails[:2]}")

                except Exception as e:
                    if self.verbose:
                        print(f"failed ({e})")

            dt = time.time() - t0
            iterations.append(HealingIteration(
                iteration=iteration, errors_before=err_count,
                fix_applied=fix_applied, strategy_used=strategy_used,
                duration_s=dt, error_messages=[e['message'][:60] for e in error_dicts[:3]],
            ))

            iteration_history.append({
                'iteration': iteration,
                'errors': err_count,
                'fix_applied': fix_applied,
                'result': {'success': fix_applied},
            })

            # If nothing changed, don't keep looping
            if not fix_applied and iteration > 1:
                prev = iterations[-2] if len(iterations) > 1 else None
                if prev and prev.errors_before == err_count and not prev.fix_applied:
                    if self.verbose:
                        print("  ⚠️  No progress — stopping early")
                    break

        # ── Max iterations or early stop ──
        total_dur = time.time() - start

        # Copy whatever we have back
        shutil.copy2(work_file, design_path)
        shutil.rmtree(work_dir, ignore_errors=True)

        if self.verbose:
            print(f"\n{'─' * 50}")
            print(f"  Remaining errors: {err_count}")
            print(f"  Total time: {total_dur:.1f}s")

        return Stage1Result(
            success=(err_count == 0),
            original_code=original_code,
            final_code=current_code,
            iterations=iterations,
            total_errors_fixed=max(0, initial_errors - err_count),
            remaining_errors=err_count,
            total_duration_s=total_dur,
            verification_result=vresult,
        )

    def close(self):
        if self.reasoner:
            try:
                self.reasoner.close()
            except:
                pass
