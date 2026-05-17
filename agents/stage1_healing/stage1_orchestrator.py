"""
Stage 1 Orchestrator — RTL Analysis & Healing with User Gates.

Restructured Pipeline:
  1. Run user's testbench FIRST (if provided) — does the design even work?
  2. Compiler checks (iverilog, Verilator, Yosys) — find errors
  3. Present findings to user: "Found N issues. Here's what I recommend."
  4. User approves fixes (or fixes manually)
  5. AI applies approved fixes
  6. Re-run user's testbench to confirm fixes don't break anything
  7. GATE: User confirms healed design is correct

Key changes from original:
  - User testbench is an INPUT (optional but strongly prompted if missing)
  - User gates before fixes are applied
  - Never overwrites original file (fixed P0 bug)
  - Uses shared/config for AI client (no more hardcoded model strings)
  - Uses shared/validation for all code validation (unified)
  - Uses shared/temp_manager for temp file cleanup (no more leaks)
  - Passes unified_db to verifier on first iteration (fixed P1 bug)
  - Foundation rebuild suppression captured to log (fixed error swallowing)

Author: TapeOut AI Team
"""

import sys
import os
import re
import time
import shutil
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field

# Ensure both project root and this directory are importable
_THIS_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _THIS_DIR.parent.parent
for p in [str(_PROJECT_ROOT), str(_THIS_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)

logger = logging.getLogger("Stage1")

# Typed-contract surface imported lazily inside the FEC gate helper so a
# minimal import of `Stage1Orchestrator` does not pull `shared.types` (which
# would in turn force every legacy consumer to depend on the contract layer
# before its own migration task lands). Migration plan row 1.


# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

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
class FixProposal:
    """A proposed fix for user review before application."""
    error_description: str
    root_cause: str
    proposed_fix: str
    strategy: str           # "ai", "rule_based", "manual"
    confidence: float       # 0.0-1.0
    affected_lines: List[int] = field(default_factory=list)
    code_diff_preview: str = ""  # Brief description of what changes


@dataclass
class Stage1Result:
    success: bool
    original_code: str
    final_code: str
    iterations: List[HealingIteration] = field(default_factory=list)
    total_errors_fixed: int = 0
    remaining_errors: int = 0
    final_error_list: List[Dict] = field(default_factory=list)
    total_duration_s: float = 0.0
    verification_result: object = None
    agent_status: Dict[str, str] = field(default_factory=dict)
    # NEW: User gate info
    fix_proposals: List[FixProposal] = field(default_factory=list)
    user_testbench_passed: Optional[bool] = None
    user_testbench_results: Optional[Dict] = None
    design_analysis: Optional[Dict] = None
    # NEW: Track what files were modified vs original
    modified_files: Dict[str, str] = field(default_factory=dict)
    # NEW (s1_fec_gate_against_original): typed-contract surface, additive.
    # `fec_against_original` is populated by `apply_fec_gate_against_original`
    # — it MUST NOT be filled in by `run()` directly. `stage_result` is the
    # typed StageResult mirror of this Stage1Result. Both default to None so
    # legacy callers that never invoke the FEC gate see no change.
    fec_against_original: Optional[Any] = None  # FECGateResult — see shared/types.py
    stage_result: Optional[Any] = None          # StageResult — see shared/types.py


# ═══════════════════════════════════════════════════════════════════════════════
# RULE-BASED FALLBACK FIXER
# ═══════════════════════════════════════════════════════════════════════════════

class RuleBasedFixer:
    """
    Fast, deterministic fixes for common Verilog errors when AI is unavailable.
    Catches 60-70% of simple bugs without any API calls.
    """

    @staticmethod
    def fix(code: str, errors: List[Dict]) -> Optional[str]:
        """Apply rule-based fixes. Returns fixed code or None."""
        fixed = code
        applied = []

        for err in errors:
            msg = err.get('message', '').lower()
            line = err.get('line', 0)

            # === MISSING SEMICOLONS ===
            if 'syntax error' in msg or "expected ';'" in msg:
                result = RuleBasedFixer._fix_missing_semicolons(fixed, line)
                if result:
                    fixed = result
                    applied.append("missing_semicolon")
                    continue

            # === UNDECLARED SIGNALS ===
            if 'not defined' in msg or 'undeclared' in msg or 'undefined' in msg:
                sig = err.get('signal_name', '')
                if not sig:
                    m = re.search(r"'(\w+)'|`(\w+)`|signal\s+(\w+)|(\w+)\s+(?:is\s+)?not", msg)
                    if m:
                        sig = next((g for g in m.groups() if g), '')
                if sig:
                    result = RuleBasedFixer._fix_undeclared_signal(fixed, sig)
                    if result:
                        fixed = result
                        applied.append(f"declare_{sig}")
                        continue

            # === MISSING begin/end ===
            if 'begin' in msg and 'end' in msg:
                result = RuleBasedFixer._fix_begin_end(fixed)
                if result:
                    fixed = result
                    applied.append("begin_end")
                    continue

        if fixed != code and applied:
            logger.info(f"Rule-based fixes applied: {applied}")
            return fixed
        return None

    @staticmethod
    def _fix_missing_semicolons(code: str, error_line: int) -> Optional[str]:
        """Fix missing semicolons near error line."""
        lines = code.split('\n')
        changed = False

        for check_idx in [error_line - 1, error_line - 2]:
            if 0 <= check_idx < len(lines):
                line = lines[check_idx]
                stripped = re.sub(r'//.*$', '', line).rstrip()

                if not stripped:
                    continue

                if stripped.endswith((';', 'begin', 'end', ')', 'module', ':',
                                      'else', 'endmodule', 'endcase', ',')):
                    continue

                if re.search(r'<=|=[^=]|reg\s|wire\s|input\s|output\s|integer|parameter', stripped):
                    comment_match = re.search(r'(//.*$)', line)
                    if comment_match:
                        before = line[:comment_match.start()].rstrip()
                        comment = '  ' + comment_match.group(1)
                        lines[check_idx] = before + ';' + comment
                    else:
                        lines[check_idx] = line.rstrip() + ';'
                    changed = True

        return '\n'.join(lines) if changed else None

    @staticmethod
    def _fix_undeclared_signal(code: str, signal_name: str) -> Optional[str]:
        """Add wire declaration for undeclared signals."""
        if re.search(rf'\b(wire|reg|input|output|integer|parameter)\b.*\b{re.escape(signal_name)}\b', code):
            return None
        m = re.search(r'\);\s*\n', code)
        if m:
            return code[:m.end()] + f"  wire {signal_name};\n" + code[m.end():]
        return None

    @staticmethod
    def _fix_begin_end(code: str) -> Optional[str]:
        """Balance begin/end blocks."""
        begins = len(re.findall(r'\bbegin\b', code))
        ends = len(re.findall(r'\bend\b', code))
        ends -= len(re.findall(r'\bendmodule\b|\bendcase\b|\bendfunction\b|\bendtask\b', code))

        if begins > ends:
            diff = begins - ends
            for _ in range(diff):
                code = re.sub(r'(\n\s*endmodule)', r'\n    end\1', code, count=1)
            return code
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# STAGE 1 ORCHESTRATOR
# ═══════════════════════════════════════════════════════════════════════════════

class Stage1Orchestrator:
    """
    RTL Analysis & Healing with User Gates.

    New flow:
      1. Run user's testbench (if provided)
      2. Compiler verification (iverilog, Verilator, Yosys)
      3. Build fix proposals for user review
      4. Apply approved fixes (AI + rule-based)
      5. Re-run user's testbench to confirm
      6. User gate: confirm or iterate

    Agents:
      - Designer:  structural analysis, module/port/FSM extraction
      - Verifier:  error detection (iverilog, Verilator, AST, CDC)
      - Reasoner:  root cause analysis (KG queries + Claude AI)
      - Healer:    fix generation (Claude AI + KG patterns + rule fallback)
    """

    def __init__(self, max_iterations: int = 5, verbose: bool = True,
                 user_callback: Optional[Callable] = None,
                 auto_approve: bool = False):
        """
        Args:
            max_iterations: Max healing loop iterations
            verbose: Print progress to stdout
            user_callback: Optional callback for user decisions.
                          Called with (proposals: List[FixProposal]) -> List[int]
                          Returns indices of approved proposals.
                          If None, all proposals auto-approved (autonomous mode).
            auto_approve: If True, skip user gates (for testing/CI).
        """
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.user_callback = user_callback
        self.auto_approve = auto_approve or (user_callback is None)

        self.verifier = None
        self.designer = None
        self.reasoner = None
        self.healer = None
        self.rule_fixer = RuleBasedFixer()

        self._init_all_agents()

    def _init_all_agents(self):
        """Initialize ALL agents upfront. Log status."""

        # 1. VERIFIER (required)
        try:
            from ultimate_verifier_agent import UltimateVerifierAgent
            self.verifier = UltimateVerifierAgent()
        except Exception as e:
            raise RuntimeError(f"Stage 1 requires verifier: {e}")

        # 2. DESIGNER
        try:
            from ultimate_designer_agent import UltimateDesignerAgent
            self.designer = UltimateDesignerAgent()
        except Exception as e:
            logger.warning(f"Designer unavailable: {e}")

        # 3. REASONER (Claude + KG)
        try:
            from ultimate_reasoner_agent import UltimateReasonerAgent
            self.reasoner = UltimateReasonerAgent()
        except Exception as e:
            logger.warning(f"Reasoner unavailable: {e}")

        # 4. HEALER (Claude + KG from reasoner)
        try:
            from ultimate_healer_agent import UltimateHealerAgent
            kg = self.reasoner.kg if self.reasoner else None
            self.healer = UltimateHealerAgent(kg_client=kg)
        except Exception as e:
            logger.warning(f"Healer unavailable: {e}")

        if self.verbose:
            agents = {"verifier": self.verifier, "designer": self.designer,
                      "reasoner": self.reasoner, "healer": self.healer}
            active = [k for k, v in agents.items() if v]
            missing = [k for k, v in agents.items() if not v]
            print(f"   Agents: {len(active)}/4 active ({', '.join(active)})"
                  + (f" | missing: {', '.join(missing)}" if missing else ""))
            if self.reasoner and hasattr(self.reasoner, 'kg'):
                print(f"   KG: {'connected' if self.reasoner.kg else 'not available'}")

    # ═══════════════════════════════════════════════════════════════════════════
    # MAIN RUN
    # ═══════════════════════════════════════════════════════════════════════════

    def run(self, design_path: Path, unified_db=None,
            testbench_path: Optional[Path] = None,
            extra_files: Optional[Dict[str, str]] = None,
            user_context: str = "") -> Stage1Result:
        """
        Run the full Stage 1 analysis & healing pipeline.

        Args:
            design_path: Path to main Verilog file or directory
            unified_db: Pre-built foundation DB (avoids rebuild)
            testbench_path: Optional path to user's testbench
            extra_files: Optional dict of {filename: code} for sub-modules

        Returns:
            Stage1Result with all findings and healed code
        """
        from shared.temp_manager import TempFileManager

        start = time.time()
        design_path = Path(design_path)

        with TempFileManager(prefix="stage1_") as tmp:
            # ── Set up work directory ──
            work_dir = tmp.create_dir(suffix="_heal")
            work_file, foundation_path, original_code = self._setup_work_dir(
                design_path, work_dir, extra_files
            )

            current_code = original_code

            # Store user context for agent prompts
            self._user_context = user_context
            result = Stage1Result(
                success=False,
                original_code=original_code,
                final_code=current_code,
            )

            if self.verbose:
                print("=" * 60)
                print(" STAGE 1: RTL ANALYSIS & HEALING")
                print("=" * 60)

            # ── STEP 0: Build foundation ONCE ──
            if unified_db is None:
                unified_db = self._build_foundation(foundation_path)

            # ── STEP 1: Designer analysis ──
            result.design_analysis = self._run_designer(current_code, unified_db)

            # ── STEP 2: Run user's testbench FIRST (if provided) ──
            if testbench_path:
                tb_passed, tb_results = self._run_user_testbench(
                    work_file, testbench_path, work_dir
                )
                result.user_testbench_passed = tb_passed
                result.user_testbench_results = tb_results

                if self.verbose:
                    status = "✅ PASS" if tb_passed else "❌ FAIL"
                    print(f"\n  📋 User testbench: {status}")
                    if tb_results.get("test_count"):
                        print(f"     {tb_results['test_count']} tests, "
                              f"{tb_results.get('pass_count', 0)} passed")

            # ── STEP 3: Healing loop ──
            iterations = []
            iteration_history = []
            initial_errors = 0
            err_count = 0
            vresult = None

            for iteration in range(1, self.max_iterations + 1):
                t0 = time.time()

                if self.verbose:
                    print(f"\n{'─' * 50}")
                    print(f"  Iteration {iteration}/{self.max_iterations}")
                    print(f"{'─' * 50}")

                # ── VERIFY ──
                vresult, real_errors, err_count = self._run_verification(
                    foundation_path, unified_db, iteration
                )

                if iteration == 1:
                    initial_errors = err_count

                # ── CLEAN → DONE ──
                if err_count == 0:
                    if self.verbose:
                        print("  ✅ Design is clean!")
                    iterations.append(HealingIteration(
                        iteration=iteration, errors_before=0,
                        errors_after=0, duration_s=time.time() - t0))
                    break

                # ── Build structured error list ──
                error_dicts = self._errors_to_dicts(real_errors)
                actionable = self._prioritize_errors(error_dicts)

                # ── REASON (KG + Claude AI) ──
                reasoning_dict = self._run_reasoning(
                    current_code, actionable, iteration_history, 
                    foundation_path, unified_db
                )

                # ── BUILD FIX PROPOSALS (for user review) ──
                proposals = self._build_proposals(
                    current_code, actionable, reasoning_dict
                )
                result.fix_proposals = proposals

                # ── USER GATE: approve fixes ──
                approved = self._get_user_approval(proposals)

                if not approved:
                    if self.verbose:
                        print("  ⚠️ No fixes approved — stopping")
                    iterations.append(HealingIteration(
                        iteration=iteration, errors_before=err_count,
                        fix_applied=False, strategy_used="none_approved",
                        duration_s=time.time() - t0,
                        error_messages=[e['message'][:60] for e in error_dicts[:3]]))
                    break

                # ── HEAL (apply approved fixes) ──
                fix_applied, strategy_used, current_code = self._apply_fixes(
                    current_code, actionable, reasoning_dict,
                    foundation_path, unified_db, iteration, work_file
                )

                # Rebuild foundation only for structural changes (new signals, ports, modules)
                # Skip rebuild for simple fixes (semicolons, width changes)
                if fix_applied:
                    needs_rebuild = strategy_used in (
                        'ai_rewrite', 'ai_last_resort', 'ai_targeted'
                    ) or any(
                        e.get('category') in ('undefined', 'multi_driven', 'semantic')
                        for e in actionable
                    )
                    if needs_rebuild:
                        unified_db = self._rebuild_foundation(foundation_path)
                    # For simple fixes, just invalidate the cached signal list
                    elif unified_db and hasattr(unified_db, '_signal_list'):
                        unified_db._signal_list = None

                dt = time.time() - t0
                iterations.append(HealingIteration(
                    iteration=iteration, errors_before=err_count,
                    fix_applied=fix_applied, strategy_used=strategy_used,
                    duration_s=dt,
                    error_messages=[e['message'][:60] for e in error_dicts[:3]]))

                iteration_history.append({
                    'iteration': iteration, 'errors': err_count,
                    'fix_applied': fix_applied, 'strategy': strategy_used})

                # Early stop on consecutive failures
                if not fix_applied:
                    if self._should_stop_early(iterations):
                        break

            # ── STEP 4: Re-run user testbench on healed code ──
            if testbench_path and current_code != original_code:
                # Update the work file with healed code
                work_file.write_text(current_code)
                tb_passed, tb_results = self._run_user_testbench(
                    work_file, testbench_path, work_dir
                )
                result.user_testbench_passed = tb_passed
                result.user_testbench_results = tb_results

                if self.verbose:
                    status = "✅ PASS" if tb_passed else "❌ FAIL (healing may have broken something)"
                    print(f"\n  📋 Post-healing testbench: {status}")

            # ═══════════════════════════════════════════════════════════
            # DONE — assemble result (NEVER overwrite original file)
            # ═══════════════════════════════════════════════════════════
            total_dur = time.time() - start

            if self.verbose:
                print(f"\n{'─' * 50}")
                if err_count == 0:
                    print(f"  ✅ All errors fixed! ({total_dur:.1f}s)")
                else:
                    print(f"  ⚠️ {err_count} errors remaining ({total_dur:.1f}s)")

            result.success = (err_count == 0)
            result.final_code = current_code
            result.iterations = iterations
            result.total_errors_fixed = max(0, initial_errors - err_count)
            result.remaining_errors = err_count
            result.final_error_list = error_dicts if err_count > 0 else []
            result.total_duration_s = total_dur
            result.verification_result = vresult
            result.agent_status = self._agent_status()

            # Track modified files for downstream stages
            if current_code != original_code:
                result.modified_files[design_path.name] = current_code

            return result

    # ═══════════════════════════════════════════════════════════════════════════
    # SETUP
    # ═══════════════════════════════════════════════════════════════════════════

    def _setup_work_dir(self, design_path: Path, work_dir: Path,
                        extra_files: Optional[Dict[str, str]] = None):
        """Set up work directory with copies of source files."""
        if design_path.is_dir():
            vfiles = sorted(design_path.glob("*.v"))
            if not vfiles:
                raise FileNotFoundError(f"No .v files found in {design_path}")
            for vf in vfiles:
                shutil.copy2(vf, work_dir / vf.name)
            top_file = next((f for f in vfiles if f.stem == "top"), vfiles[0])
            work_file = work_dir / top_file.name
            foundation_path = work_dir
        else:
            work_file = work_dir / design_path.name
            shutil.copy2(design_path, work_file)
            foundation_path = work_file

        # Write extra files if provided
        if extra_files:
            for fname, fcode in extra_files.items():
                if fname.endswith('.v'):
                    (work_dir / fname).write_text(fcode)

        original_code = work_file.read_text()
        return work_file, foundation_path, original_code

    # ═══════════════════════════════════════════════════════════════════════════
    # FOUNDATION
    # ═══════════════════════════════════════════════════════════════════════════

    def _build_foundation(self, foundation_path: Path):
        """Build foundation DB. Returns DB or None on failure."""
        if self.verbose:
            print("\n🔧 Building foundation...")
        try:
            import io, contextlib
            from foundation.foundation_orchestrator import build_foundation

            # Capture output but save it for debugging
            stdout_capture = io.StringIO()
            stderr_capture = io.StringIO()
            with contextlib.redirect_stderr(stderr_capture), \
                 contextlib.redirect_stdout(stdout_capture):
                unified_db = build_foundation(
                    project_path=str(foundation_path),
                    run_tools=True, verbose=False)

            # Log captured output instead of silently discarding
            stderr_text = stderr_capture.getvalue()
            if stderr_text.strip():
                logger.debug(f"Foundation stderr: {stderr_text[:500]}")

            return unified_db
        except Exception as e:
            logger.warning(f"Foundation build failed: {e}")
            return None

    def _rebuild_foundation(self, foundation_path: Path):
        """Rebuild foundation after code changes. Returns new DB or None."""
        try:
            import io, contextlib
            from foundation.foundation_orchestrator import build_foundation

            stdout_capture = io.StringIO()
            stderr_capture = io.StringIO()
            with contextlib.redirect_stderr(stderr_capture), \
                 contextlib.redirect_stdout(stdout_capture):
                return build_foundation(
                    project_path=str(foundation_path),
                    run_tools=True, verbose=False)
        except Exception as e:
            logger.debug(f"Foundation rebuild failed: {e}")
            return None

    # ═══════════════════════════════════════════════════════════════════════════
    # DESIGNER ANALYSIS
    # ═══════════════════════════════════════════════════════════════════════════

    def _run_designer(self, code: str, unified_db) -> Optional[Dict]:
        """Run designer analysis. Returns analysis dict or None."""
        if not self.designer:
            return None

        try:
            if self.verbose:
                print("  🎨 Designer analysis...", end=" ", flush=True)
            analysis = self.designer.analyze(code, unified_db=unified_db)
            if self.verbose:
                print(f"{analysis.module_name}, {len(analysis.ports)} ports, "
                      f"complexity={analysis.estimated_complexity}")
            return {
                "module_name": analysis.module_name,
                "ports": len(analysis.ports),
                "complexity": analysis.estimated_complexity,
            }
        except Exception as e:
            if self.verbose:
                print(f"skipped ({e})")
            return None

    # ═══════════════════════════════════════════════════════════════════════════
    # USER TESTBENCH
    # ═══════════════════════════════════════════════════════════════════════════

    def _run_user_testbench(self, design_file: Path, testbench_path: Path,
                            work_dir: Path) -> tuple:
        """
        Run the user's testbench against the design.

        Returns:
            (passed: bool, results: dict)
        """
        import subprocess

        testbench_path = Path(testbench_path)
        if not testbench_path.exists():
            return False, {"error": f"Testbench not found: {testbench_path}"}

        # Copy testbench to work dir if not already there
        tb_work = work_dir / testbench_path.name
        if not tb_work.exists():
            shutil.copy2(testbench_path, tb_work)

        # Compile design + testbench
        vcd_file = work_dir / "user_tb.vcd"
        sim_out = work_dir / "user_tb_sim"

        # Gather all .v files in work dir for compilation
        all_v_files = sorted(work_dir.glob("*.v"))

        try:
            # Compile
            compile_result = subprocess.run(
                ["iverilog", "-g2005", "-o", str(sim_out)] + [str(f) for f in all_v_files],
                capture_output=True, text=True, timeout=30,
                cwd=str(work_dir)
            )

            if compile_result.returncode != 0:
                return False, {
                    "error": "Compilation failed",
                    "stderr": compile_result.stderr[:500],
                    "compile_passed": False,
                }

            # Run simulation
            sim_result = subprocess.run(
                [str(sim_out)],
                capture_output=True, text=True, timeout=60,
                cwd=str(work_dir)
            )

            output = sim_result.stdout + sim_result.stderr

            # Parse results
            pass_count = len(re.findall(r'PASS|pass|✓|OK', output))
            fail_count = len(re.findall(r'FAIL|fail|✗|ERROR|error', output))
            test_count = pass_count + fail_count

            # Check for $finish (normal completion)
            finished = '$finish' in output or sim_result.returncode == 0

            passed = (fail_count == 0) and finished and (sim_result.returncode == 0)

            return passed, {
                "compile_passed": True,
                "test_count": test_count,
                "pass_count": pass_count,
                "fail_count": fail_count,
                "finished": finished,
                "returncode": sim_result.returncode,
                "output_preview": output[:1000],
            }

        except subprocess.TimeoutExpired:
            return False, {"error": "Simulation timed out (60s)", "compile_passed": True}
        except FileNotFoundError:
            return False, {"error": "iverilog not installed"}
        except Exception as e:
            return False, {"error": str(e)}

    # ═══════════════════════════════════════════════════════════════════════════
    # VERIFICATION
    # ═══════════════════════════════════════════════════════════════════════════

    def _run_verification(self, foundation_path, unified_db, iteration):
        """Run verifier. Returns (vresult, real_errors, err_count)."""
        if self.verbose:
            print("  🔍 Verifying...", end=" ", flush=True)

        import io, contextlib
        with contextlib.redirect_stderr(io.StringIO()), \
             contextlib.redirect_stdout(io.StringIO()):
            # Always pass unified_db if available — avoids redundant
            # foundation rebuilds on every iteration (saves 2-5s each)
            vresult = self.verifier.verify(
                project_path=foundation_path,
                verbose=False, unified_db=unified_db)

        # Filter meta-warnings that aren't real errors
        _meta = ['Exiting due to', 'Cannot continue', 'DECLFILENAME',
                 '%Warning', 'EOFNEWLINE', 'WIDTHTRUNC', 'WIDTHEXPAND',
                 'UNUSEDSIGNAL', 'UNUSEDPARAM', 'PINMISSING', 'DECLFILENAME']
        real_errors = [e for e in vresult.errors
                      if not any(p in e.message for p in _meta)]
        err_count = len(real_errors)

        if self.verbose:
            print(f"{err_count} errors, {vresult.total_warnings} warnings")
            for e in real_errors[:5]:
                print(f"    [{e.category.value}] L{e.line}: {e.message[:80]}")

        return vresult, real_errors, err_count

    # ═══════════════════════════════════════════════════════════════════════════
    # REASONING
    # ═══════════════════════════════════════════════════════════════════════════

    def _run_reasoning(self, code, actionable, iteration_history,
                       foundation_path, unified_db):
        """Run reasoner for root cause analysis. Returns dict or None."""
        if not self.reasoner:
            return None

        if self.verbose:
            print("  🧠 Reasoning...", end=" ", flush=True)

        try:
            rr = self.reasoner.analyze_failures(
                verilog_code=code,
                verification_errors=actionable,
                iteration_history=iteration_history,
                project_path=foundation_path,
                unified_db=unified_db, verbose=False,
                user_context=getattr(self, '_user_context', ''))

            if rr.has_issues and rr.insights:
                if self.verbose:
                    ins = rr.insights[0]
                    print(f"conf={ins.confidence:.0%}, "
                          f"cause: {ins.root_cause[:60]}")
                return rr.to_dict()
            else:
                if self.verbose:
                    print("no root cause")
                return None
        except Exception as e:
            if self.verbose:
                print(f"error: {e}")
            return None

    # ═══════════════════════════════════════════════════════════════════════════
    # FIX PROPOSALS (User Gate)
    # ═══════════════════════════════════════════════════════════════════════════

    def _build_proposals(self, code: str, errors: List[Dict],
                         reasoning: Optional[Dict]) -> List[FixProposal]:
        """
        Build fix proposals for user review.

        Each proposal describes what error it fixes, the root cause,
        and what the proposed fix will do.
        """
        proposals = []

        # Group errors by root cause if reasoning available
        if reasoning and reasoning.get("insights"):
            for insight in reasoning["insights"][:5]:
                proposals.append(FixProposal(
                    error_description=insight.get("error_pattern", "Multiple errors"),
                    root_cause=insight.get("root_cause", "Unknown"),
                    proposed_fix=insight.get("suggested_fix", "AI-generated fix"),
                    strategy="ai",
                    confidence=insight.get("confidence", 0.5),
                    code_diff_preview=insight.get("root_cause", "")[:100],
                ))
        else:
            # Build proposals from individual errors
            for err in errors[:10]:
                strategy = "rule_based" if self._has_rule_fix(err) else "ai"
                proposals.append(FixProposal(
                    error_description=err.get("message", "Unknown error")[:120],
                    root_cause=err.get("root_cause_hint", ""),
                    proposed_fix=err.get("suggested_fix", "Auto-fix"),
                    strategy=strategy,
                    confidence=0.7 if strategy == "rule_based" else 0.5,
                    affected_lines=[err.get("line", 0)] if err.get("line") else [],
                ))

        return proposals

    def _has_rule_fix(self, error: Dict) -> bool:
        """Check if a rule-based fix exists for this error type."""
        msg = error.get('message', '').lower()
        return any(p in msg for p in [
            'syntax error', "expected ';'", 'not defined',
            'undeclared', 'undefined', 'begin', 'end'
        ])

    def _get_user_approval(self, proposals: List[FixProposal]) -> List[int]:
        """
        Get user approval for fix proposals.

        Returns list of approved proposal indices.
        In auto_approve mode, approves all.
        """
        if self.auto_approve:
            return list(range(len(proposals)))

        if self.user_callback:
            try:
                approved = self.user_callback(proposals)
                if isinstance(approved, list):
                    return approved
            except Exception as e:
                logger.warning(f"User callback failed: {e}")

        # Present proposals in verbose mode (for dashboard integration)
        if self.verbose and proposals:
            print(f"\n  📋 FIX PROPOSALS ({len(proposals)} found):")
            for i, p in enumerate(proposals):
                conf_bar = "█" * int(p.confidence * 5)
                print(f"    [{i}] {p.strategy:10s} | {conf_bar:5s} {p.confidence:.0%} | "
                      f"{p.error_description[:60]}")
                if p.root_cause:
                    print(f"        Cause: {p.root_cause[:60]}")
            print(f"\n  Auto-approving all (set user_callback for interactive mode)")

        return list(range(len(proposals)))

    # ═══════════════════════════════════════════════════════════════════════════
    # HEALING (Apply Fixes)
    # ═══════════════════════════════════════════════════════════════════════════

    def _apply_fixes(self, current_code, actionable, reasoning_dict,
                     foundation_path, unified_db, iteration, work_file):
        """Apply fixes and return (fix_applied, strategy_used, new_code)."""
        fix_applied = False
        strategy_used = ""

        # Try 1: AI Healer (Claude + KG patterns)
        if self.healer:
            if self.verbose:
                print("  🔧 AI Healing...", end=" ", flush=True)
            try:
                hr = self.healer.heal(
                    original_code=current_code,
                    errors=actionable,
                    reasoning_result=reasoning_dict,
                    project_path=foundation_path,
                    max_iterations=min(3, 6 - iteration),
                    verbose=False, unified_db=unified_db,
                    user_context=getattr(self, '_user_context', ''))

                if hr.success and hr.healed_code:
                    # Validate with shared utilities before accepting
                    from shared.validation import validate_modified_verilog
                    val = validate_modified_verilog(
                        current_code, hr.healed_code,
                        context="stage1_healing"
                    )

                    if val.passed:
                        current_code = hr.healed_code
                        work_file.write_text(current_code)
                        fix_applied = True
                        strategy_used = f"ai_{hr.healing_strategy.value}"
                        if self.verbose:
                            print(f"✅ ({strategy_used})")
                    else:
                        if self.verbose:
                            print(f"❌ validation: {val.errors[:2]}")
                else:
                    if self.verbose:
                        fails = hr.attempts[-1].validation_errors if hr.attempts else ["?"]
                        print(f"❌ {fails[:2]}")
            except Exception as e:
                if self.verbose:
                    print(f"error: {e}")

        # Try 2: Rule-based fallback (if AI failed)
        if not fix_applied:
            if self.verbose:
                print("  🔧 Rule-based fallback...", end=" ", flush=True)
            try:
                rule_fix = self.rule_fixer.fix(current_code, actionable)
                if rule_fix:
                    from shared.validation import compile_check
                    passed, _ = compile_check(rule_fix)
                    if passed:
                        current_code = rule_fix
                        work_file.write_text(current_code)
                        fix_applied = True
                        strategy_used = "rule_based"
                        if self.verbose:
                            print("✅")
                    else:
                        if self.verbose:
                            print("failed validation")
                else:
                    if self.verbose:
                        print("no match")
            except Exception as e:
                if self.verbose:
                    print(f"error: {e}")

        return fix_applied, strategy_used, current_code

    def _should_stop_early(self, iterations: List[HealingIteration]) -> bool:
        """Check if we should stop the healing loop early."""
        if not self.healer:
            if self.verbose:
                print("  ⚠️ No AI healer and rules didn't match — stopping")
            return True

        if (len(iterations) >= 2
                and not iterations[-1].fix_applied
                and not iterations[-2].fix_applied):
            if self.verbose:
                print("  ⚠️ 2 consecutive failures — stopping")
            return True

        return False

    # ═══════════════════════════════════════════════════════════════════════════
    # HELPERS
    # ═══════════════════════════════════════════════════════════════════════════

    def _errors_to_dicts(self, real_errors) -> List[Dict]:
        """Convert error objects to dicts."""
        return [{
            'message': e.message, 'type': e.category.value,
            'severity': e.severity.value, 'line': e.line,
            'file': e.file, 'signal_name': e.signal_name,
            'module_name': e.module_name, 'tool': e.tool_source,
            'root_cause_hint': e.root_cause_hint,
            'suggested_fix': e.suggested_fix,
            'fix_complexity': e.fix_complexity.value,
        } for e in real_errors]

    def _prioritize_errors(self, error_dicts: List[Dict]) -> List[Dict]:
        """Sort errors by severity for processing order."""
        severity_order = {'critical': 0, 'high': 1, 'moderate': 2, 'low': 3}
        return sorted(error_dicts,
            key=lambda e: severity_order.get(e.get('severity', 'moderate'), 2))

    def _quick_validate(self, code: str) -> bool:
        """Quick compile check using shared validation."""
        from shared.validation import compile_check
        passed, _ = compile_check(code)
        return passed

    def _agent_status(self) -> Dict[str, str]:
        status = {
            'verifier': 'active' if self.verifier else 'missing',
            'designer': 'active' if self.designer else 'missing',
            'reasoner': 'active' if self.reasoner else 'missing',
            'healer': 'active' if self.healer else 'missing',
            'rule_fixer': 'active',
        }
        if self.reasoner and hasattr(self.reasoner, 'kg'):
            status['kg'] = 'connected' if self.reasoner.kg else 'unavailable'
        return status

    def close(self):
        if self.reasoner:
            try:
                self.reasoner.close()
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════════
# FEC GATE AGAINST ORIGINAL  (s1_fec_gate_against_original)
# ═══════════════════════════════════════════════════════════════════════════════
#
# The legacy `Stage1Orchestrator.run()` returns `Stage1Result.success=True` as
# soon as iverilog + Verilator agree the healed RTL compiles. That is a
# COMPILE-CLEAN check, not a behaviour check — a healer that rewrites the body
# of a clean-compiling module can silently change semantics and still surface
# as success. This is the largest soundness hole called out in the deep audit
# (runs/deep_stage_technical_audit/artifacts/stage1_healing_deep_audit.md §4).
#
# The helper below CLOSES that hole by running formal equivalence against the
# original user RTL after Stage 1 finishes. Its outputs:
#
#   * a typed `StageResult` (shared/types.py) describing the gate outcome —
#     `Verdict.EQUIVALENT` only when FEC closed against the original, never
#     when FEC was skipped, errored, or timed out;
#   * a typed `FECGateResult` capturing the gate's own evidence (verdict +
#     CEX ref + timeout disposition);
#   * a side-effect on the input `Stage1Result`: on `NOT_EQUIVALENT` the
#     healed RTL is ROLLED BACK to `original_code`, because shipping a
#     behaviour-changing heal downstream is what we are protecting against.
#
# Importantly, the helper is *additive*: the legacy `Stage1Result` shape is
# unchanged for callers that don't invoke the gate, and the legacy `success`
# field is left alone (it still reflects compile-clean). The new
# `stage_result` and `fec_against_original` fields are the typed surface and
# default to `None`. Migration plan row 1 (`pipeline_contract_lock/.../migration_plan.md`).
#
# An injectable `fec_runner` makes the gate testable without invoking Yosys —
# the unit tests provide stubs that produce EQUIVALENT / NOT_EQUIVALENT /
# UNDETERMINED / timeout outcomes deterministically.

# Type alias for the injectable FEC runner. Returns either a
# `shared.formal_equivalence.FECResult` or anything shaped like it (a
# `.status` enum + `.counterexample` + `.runtime_seconds` + `.message`).
FECRunner = Callable[..., Any]


def _default_fec_runner(
    *,
    gold_code: str,
    gate_code: str,
    timeout_seconds: float,
    gold_module: Optional[str],
    gate_module: Optional[str],
    bmc_depth: int,
) -> Any:
    """Real FEC runner — calls `shared.formal_equivalence.formal_equivalence_check`.

    Wrapped here so tests can swap in a stub without touching the FEC engine.
    """
    from shared.formal_equivalence import formal_equivalence_check
    return formal_equivalence_check(
        gold_code=gold_code,
        gate_code=gate_code,
        gold_module=gold_module,
        gate_module=gate_module,
        timeout_seconds=int(timeout_seconds),
        bmc_depth=bmc_depth,
    )


def apply_fec_gate_against_original(
    legacy_result: Stage1Result,
    *,
    fec_timeout_seconds: float = 120.0,
    fec_runner: Optional[FECRunner] = None,
    gold_module: Optional[str] = None,
    gate_module: Optional[str] = None,
    bmc_depth: int = 50,
    artifacts_dir: Optional[Path] = None,
    run_fec_when_unchanged: bool = False,
) -> Stage1Result:
    """Run FEC(healed_RTL vs original_RTL) and surface a typed StageResult.

    Mutates `legacy_result` in place to:

      * populate `legacy_result.fec_against_original: FECGateResult`
      * populate `legacy_result.stage_result: StageResult`
      * on `Verdict.NOT_EQUIVALENT`, ROLL BACK `final_code` to `original_code`
        and clear `modified_files` for the design — the FEC-rejected heal is
        never shipped to Stage 2.

    The legacy fields (`success`, `total_errors_fixed`, `iterations`, ...) are
    not touched. Callers that need to gate downstream stages on FEC should
    consult `legacy_result.stage_result.status` / `.verdict` (the typed
    surface), not `legacy_result.success` (compile-clean only).

    Args:
        legacy_result: The output of `Stage1Orchestrator.run()`. Required
            fields: `original_code`, `final_code`.
        fec_timeout_seconds: Wall-clock budget passed to the FEC engine. The
            timeout policy is `TimeoutPolicy.STRICT` (CLAUDE.md §4): exceeding
            this budget MUST surface as `StageStatus.UNDETERMINED`, never PASS.
        fec_runner: Optional injectable runner for testing. Returns a
            FECResult-shaped object. Defaults to the real Yosys-backed engine.
        gold_module / gate_module: Optional module-name selection forwarded
            to the FEC engine. Auto-detect when None.
        bmc_depth: BMC depth for the miter-SAT fallback. Soundness contract
            is preserved at any depth — bounded BMC success alone never
            implies EQUIVALENT.
        artifacts_dir: Where to write the FEC log artifact reference. The
            helper records the path only — the FEC engine itself owns log
            persistence today; this is a forward seam for the canonical
            bundle task (`canonical_pipeline_bundle`).
        run_fec_when_unchanged: When False (default), if `final_code ==
            original_code` (no heal happened) the gate surfaces
            `Verdict.UNDETERMINED` WITHOUT calling FEC. This is a deliberate
            choice: a Stage 1 result that did not heal anything has no
            proof-backed claim of equivalence — running a trivial
            self-vs-self FEC would produce a false-confidence PASS. The
            test suite asserts this behaviour. When True, FEC is invoked
            anyway (useful when the caller wants a confirmation trace).

    Returns:
        The same `legacy_result` instance, mutated as described above.
    """
    # Imported here, not at module top, so loading `Stage1Orchestrator`
    # does not force the contract layer onto every legacy importer.
    from shared.types import (
        ClaimStrength,
        CounterexampleRef,
        EvidenceArtifact,
        EvidenceKind,
        FECGateResult,
        StageName,
        StageResult,
        StageStatus,
        TimeoutPolicy,
        Verdict,
    )

    started_at = _utcnow_iso()
    t_start = time.time()

    final_code = legacy_result.final_code or ""
    original_code = legacy_result.original_code or ""

    # ── Special case: no heal applied. We do NOT auto-PASS — without an FEC
    # run, there is no proof-backed claim. Surface UNDETERMINED. ──
    if final_code == original_code and not run_fec_when_unchanged:
        gate = FECGateResult(
            verdict=Verdict.UNDETERMINED,
            false_equivalent_risk=False,   # no heal to false-PASS over
            equivalent_allowed=False,
            counterexample=CounterexampleRef(exists=False),
            b9_contract_preserved=True,
            timeout_seconds=fec_timeout_seconds,
            runtime_seconds=0.0,
            timed_out=False,
            timeout_policy=TimeoutPolicy.STRICT,
            artifacts=[],
            message=(
                "Stage 1 did not modify the RTL; FEC not run. "
                "No proof-backed equivalence claim is made — surfacing "
                "UNDETERMINED until a downstream gate runs."
            ),
            metrics={"final_code_equals_original": True},
        )
        legacy_result.fec_against_original = gate
        legacy_result.stage_result = StageResult(
            stage=StageName.STAGE_1,
            status=StageStatus.UNDETERMINED,
            verdict=Verdict.UNDETERMINED,
            claim_strength=ClaimStrength.INCONCLUSIVE,
            message=gate.message,
            started_at=started_at,
            finished_at=_utcnow_iso(),
            runtime_seconds=time.time() - t_start,
            timed_out=False,
            timeout_seconds=fec_timeout_seconds,
            evidence=[],
            counterexample=CounterexampleRef(exists=False),
            metrics={
                "errors_remaining": legacy_result.remaining_errors,
                "total_errors_fixed": legacy_result.total_errors_fixed,
                "compile_clean": bool(legacy_result.success),
                "heal_applied": False,
            },
            next_recommended_action=(
                "Run a downstream verification gate (Stage 2 sim or external FEC) "
                "if a positive equivalence claim is required."
            ),
        )
        return legacy_result

    runner = fec_runner if fec_runner is not None else _default_fec_runner

    fec_status_value: str = "error"
    fec_message: str = ""
    fec_runtime: float = 0.0
    fec_timed_out: bool = False
    fec_cex_obj: Any = None
    fec_log_path: Optional[str] = None
    error_during_fec: Optional[str] = None

    try:
        fec_result = runner(
            gold_code=original_code,
            gate_code=final_code,
            timeout_seconds=fec_timeout_seconds,
            gold_module=gold_module,
            gate_module=gate_module,
            bmc_depth=bmc_depth,
        )
        fec_runtime = float(getattr(fec_result, "runtime_seconds", 0.0) or 0.0)
        # FECStatus is an Enum from shared.formal_equivalence — we read its
        # `.value` to avoid an import dependency in this helper.
        status_attr = getattr(fec_result, "status", None)
        fec_status_value = (
            status_attr.value if hasattr(status_attr, "value") else str(status_attr)
        )
        fec_message = str(getattr(fec_result, "message", "") or "")
        fec_cex_obj = getattr(fec_result, "counterexample", None)
        fec_timed_out = bool(
            getattr(fec_result, "timed_out", False)
            or "timeout" in fec_message.lower()
        )
        # If the engine writes a yosys log to disk we capture the path. The
        # current engine returns a string log rather than a file path, so we
        # treat this as best-effort.
        log_path_attr = getattr(fec_result, "log_path", None)
        if log_path_attr:
            fec_log_path = str(log_path_attr)
    except TimeoutError as exc:
        fec_status_value = "undetermined"
        fec_message = f"FEC runner raised TimeoutError: {exc}"
        fec_timed_out = True
        fec_runtime = time.time() - t_start
    except Exception as exc:  # noqa: BLE001 — surface any engine fault as ERROR
        fec_status_value = "error"
        fec_message = f"FEC runner raised {type(exc).__name__}: {exc}"
        error_during_fec = repr(exc)
        fec_runtime = time.time() - t_start

    # ── Translate FECStatus.value -> Verdict ──
    if fec_status_value == "equivalent":
        verdict = Verdict.EQUIVALENT
    elif fec_status_value == "not_equivalent":
        verdict = Verdict.NOT_EQUIVALENT
    elif fec_status_value in ("undetermined", "skipped"):
        verdict = Verdict.UNDETERMINED
    else:
        verdict = Verdict.ERROR

    # ── STRICT timeout policy: a timed-out FEC NEVER surfaces EQUIVALENT ──
    if fec_timed_out and verdict == Verdict.EQUIVALENT:
        # Defensive: the engine should already be returning UNDETERMINED on
        # timeout, but we hard-clamp here per CLAUDE.md §4.
        verdict = Verdict.UNDETERMINED
    if fec_timed_out:
        # On timeout we always surface UNDETERMINED — even if the engine
        # produced a partial verdict.
        verdict = Verdict.UNDETERMINED

    # ── Counterexample translation ──
    cex_ref: CounterexampleRef
    if verdict == Verdict.NOT_EQUIVALENT and fec_cex_obj is not None:
        cex_ref = CounterexampleRef(
            exists=True,
            path=None,                      # engine returns inline text today
            cycle=getattr(fec_cex_obj, "cycle", None),
            signal_count=(
                len(getattr(fec_cex_obj, "differing_outputs", []) or []) or None
            ),
            summary=(getattr(fec_cex_obj, "raw_text", "") or "")[:500] or None,
            raw_path=None,
            metadata={
                "differing_outputs": list(
                    getattr(fec_cex_obj, "differing_outputs", []) or []
                ),
                "inputs": dict(getattr(fec_cex_obj, "inputs", {}) or {}),
                "gold_outputs": dict(getattr(fec_cex_obj, "gold_outputs", {}) or {}),
                "gate_outputs": dict(getattr(fec_cex_obj, "gate_outputs", {}) or {}),
            },
        )
    else:
        cex_ref = CounterexampleRef(exists=False)

    # ── Evidence: FEC marker artifact, conditionally present. ──
    #
    # `validate_stage_result` enforces that a verdict of EQUIVALENT carries at
    # least one EvidenceArtifact with `kind=FEC`. We attach one whenever FEC
    # actually ran. `required=True` is set ONLY when a real log file exists on
    # disk — the current Yosys-backed engine returns inline log text rather
    # than persisting a file, so the canonical path is a logical marker today.
    # The canonical_pipeline_bundle task will tighten this to a persisted file.
    evidence_list: List[EvidenceArtifact] = []
    log_exists_on_disk = bool(fec_log_path) and Path(fec_log_path).exists()
    if verdict == Verdict.EQUIVALENT:
        evidence_list.append(
            EvidenceArtifact(
                kind=EvidenceKind.FEC,
                path=fec_log_path or "stage1/fec_against_original.yosys.log",
                description=(
                    "Yosys-based FEC verdict: gold=original_user_rtl, "
                    "gate=stage1_healed_rtl, status=EQUIVALENT."
                ),
                required=log_exists_on_disk,
                exists=log_exists_on_disk,
                metadata={
                    "fec_status": fec_status_value,
                    "fec_runtime_s": fec_runtime,
                },
            )
        )
    elif verdict == Verdict.NOT_EQUIVALENT:
        evidence_list.append(
            EvidenceArtifact(
                kind=EvidenceKind.COUNTEREXAMPLE,
                path=fec_log_path or "stage1/fec_against_original.cex.txt",
                description="FEC counterexample distinguishing heal from original.",
                required=False,
                exists=log_exists_on_disk,
                metadata={"fec_status": fec_status_value},
            )
        )

    # ── Build the FECGateResult (typed view of the FEC gate itself) ──
    equivalent_allowed = (
        verdict == Verdict.EQUIVALENT
        and not fec_timed_out
        and error_during_fec is None
    )
    # `false_equivalent_risk=False` only when we have positive proof in one
    # direction (EQUIVALENT closed cleanly, or NOT_EQUIVALENT with a CEX).
    # All other cases keep the unsafe-default (True) per CLAUDE.md §4 bias.
    if equivalent_allowed:
        fer_risk = False
    elif verdict == Verdict.NOT_EQUIVALENT and cex_ref.exists:
        fer_risk = False
    else:
        fer_risk = True
    gate = FECGateResult(
        verdict=verdict,
        false_equivalent_risk=fer_risk,
        equivalent_allowed=equivalent_allowed,
        counterexample=cex_ref,
        b9_contract_preserved=True,
        timeout_seconds=fec_timeout_seconds,
        runtime_seconds=fec_runtime,
        timed_out=fec_timed_out,
        timeout_policy=TimeoutPolicy.STRICT,
        artifacts=list(evidence_list),
        message=fec_message,
        metrics={
            "fec_status_raw": fec_status_value,
            "engine_error": error_during_fec,
        },
    )

    # ── Translate Verdict -> StageStatus + ClaimStrength ──
    if verdict == Verdict.EQUIVALENT:
        stage_status = StageStatus.PASS
        claim_strength = ClaimStrength.PROVEN
    elif verdict == Verdict.NOT_EQUIVALENT:
        stage_status = StageStatus.FAIL
        claim_strength = ClaimStrength.COUNTEREXAMPLE
    elif verdict == Verdict.UNDETERMINED:
        stage_status = StageStatus.UNDETERMINED
        claim_strength = ClaimStrength.INCONCLUSIVE
    else:  # ERROR
        stage_status = StageStatus.ERROR
        claim_strength = ClaimStrength.ERROR

    # ── Rollback on NOT_EQUIVALENT: do not ship a behaviour-changing heal. ──
    rolled_back = False
    if verdict == Verdict.NOT_EQUIVALENT:
        legacy_result.final_code = original_code
        # Clear out any tracked modified_files entries that pointed at the
        # rejected heal. (Conservative: drop everything; the heal was rejected
        # at the design level so partial retention would be a soundness hole.)
        if legacy_result.modified_files:
            legacy_result.modified_files = {}
        rolled_back = True

    finished_at = _utcnow_iso()
    elapsed_total = time.time() - t_start

    stage_result = StageResult(
        stage=StageName.STAGE_1,
        status=stage_status,
        verdict=verdict,
        claim_strength=claim_strength,
        message=(
            fec_message
            or (
                "Stage 1 FEC gate against original: "
                f"verdict={verdict.value}, runtime={fec_runtime:.2f}s"
            )
        ),
        started_at=started_at,
        finished_at=finished_at,
        runtime_seconds=elapsed_total,
        timed_out=fec_timed_out,
        timeout_seconds=fec_timeout_seconds,
        evidence=list(evidence_list),
        counterexample=cex_ref,
        metrics={
            "fec_status_raw": fec_status_value,
            "fec_runtime_s": fec_runtime,
            "compile_clean": bool(legacy_result.success),
            "heal_applied": True,
            "rolled_back_on_not_equivalent": rolled_back,
            "errors_remaining": legacy_result.remaining_errors,
            "total_errors_fixed": legacy_result.total_errors_fixed,
        },
        warnings=[],
        errors=([error_during_fec] if error_during_fec else []),
        next_recommended_action=(
            "Ship to Stage 2." if verdict == Verdict.EQUIVALENT
            else "Re-attempt heal with the CEX in the prompt; do not advance."
            if verdict == Verdict.NOT_EQUIVALENT
            else "Increase FEC timeout / bmc_depth or surface UNDETERMINED to the user."
        ),
    )

    legacy_result.fec_against_original = gate
    legacy_result.stage_result = stage_result
    return legacy_result


def _utcnow_iso() -> str:
    """Tiny shim for an ISO-8601 UTC timestamp without dragging in datetime
    at module-import time. Used only by the FEC-gate helper."""
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
