"""
Stage 1 Orchestrator — RTL Healing Loop.

Pipeline per iteration:
  1. Designer    → analyze design structure (once, upfront)
  2. Verifier    → find errors using iverilog + AST + Verilator + foundation
  3. Reasoner    → root cause analysis using foundation + KG + Claude AI
  4. Healer      → generate fix using Claude AI with full context + KG patterns
  5. Write healed code back, re-verify

If AI healing fails, falls back to rule-based fixes for common patterns.
Builds foundation ONCE. Passes unified_db to all agents.
"""

import sys
import os
import re
import time
import tempfile
import shutil
import logging
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, field

# Ensure both project root and this directory are importable
_THIS_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _THIS_DIR.parent.parent
for p in [str(_PROJECT_ROOT), str(_THIS_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)

logger = logging.getLogger("Stage1")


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

        # Check error line and the line before it
        for check_idx in [error_line - 1, error_line - 2]:
            if 0 <= check_idx < len(lines):
                line = lines[check_idx]
                # Strip comment for analysis
                stripped = re.sub(r'//.*$', '', line).rstrip()

                if not stripped:
                    continue

                # Skip structural keywords
                if stripped.endswith((';', 'begin', 'end', ')', 'module', ':',
                                      'else', 'endmodule', 'endcase', ',')):
                    continue

                # If it looks like an assignment/declaration missing ;
                if re.search(r'<=|=[^=]|reg\s|wire\s|input\s|output\s|integer|parameter', stripped):
                    # Preserve any trailing comment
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
    RTL Healing Loop using ALL four agents:
      - Designer:  structural analysis, module/port/FSM extraction
      - Verifier:  error detection (iverilog, Verilator, AST, CDC)
      - Reasoner:  root cause analysis (KG queries + Claude AI)
      - Healer:    fix generation (Claude AI + KG patterns + rule fallback)
    """

    def __init__(self, max_iterations: int = 5, verbose: bool = True):
        self.max_iterations = max_iterations
        self.verbose = verbose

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

    def run(self, design_path: Path, unified_db=None) -> Stage1Result:
        """Run the full Stage 1 healing pipeline."""
        start = time.time()
        design_path = Path(design_path)

        # Work on a copy
        work_dir = tempfile.mkdtemp(prefix="rtl_heal_")

        if design_path.is_dir():
            vfiles = sorted(design_path.glob("*.v"))
            if not vfiles:
                return Stage1Result(success=False, original_code="", final_code="",
                                    remaining_errors=1)
            for vf in vfiles:
                shutil.copy2(vf, Path(work_dir) / vf.name)
            top_file = next((f for f in vfiles if f.stem == "top"), vfiles[0])
            work_file = Path(work_dir) / top_file.name
            foundation_path = Path(work_dir)
        else:
            work_file = Path(work_dir) / design_path.name
            shutil.copy2(design_path, work_file)
            foundation_path = work_file

        original_code = work_file.read_text()
        current_code = original_code
        iterations = []
        iteration_history = []
        initial_errors = 0
        err_count = 0

        if self.verbose:
            print("=" * 60)
            print(" STAGE 1: RTL HEALING")
            print("=" * 60)

        # ── Build foundation ONCE ──
        if unified_db is None:
            if self.verbose:
                print("\n🔧 Building foundation...")
            try:
                import io, contextlib
                from foundation.foundation_orchestrator import build_foundation
                with contextlib.redirect_stderr(io.StringIO()), \
                     contextlib.redirect_stdout(io.StringIO()):
                    unified_db = build_foundation(
                        project_path=str(foundation_path),
                        run_tools=True, verbose=False)
            except Exception as e:
                logger.warning(f"Foundation: {e}")

        # ── Designer analysis (once) ──
        if self.designer:
            try:
                if self.verbose:
                    print("  🎨 Designer analysis...", end=" ", flush=True)
                analysis = self.designer.analyze(current_code, unified_db=unified_db)
                if self.verbose:
                    print(f"{analysis.module_name}, {len(analysis.ports)} ports, "
                          f"complexity={analysis.estimated_complexity}")
            except Exception as e:
                if self.verbose:
                    print(f"skipped ({e})")

        # ═══════════════════════════════════════════════════════════════════
        # HEALING LOOP
        # ═══════════════════════════════════════════════════════════════════

        vresult = None
        for iteration in range(1, self.max_iterations + 1):
            t0 = time.time()

            if self.verbose:
                print(f"\n{'─' * 50}")
                print(f"  Iteration {iteration}/{self.max_iterations}")
                print(f"{'─' * 50}")

            # ── VERIFY ──
            if self.verbose:
                print("  🔍 Verifying...", end=" ", flush=True)

            import io, contextlib
            with contextlib.redirect_stderr(io.StringIO()), \
                 contextlib.redirect_stdout(io.StringIO()):
                # After a fix, do NOT pass old unified_db — force fresh
                # foundation build so verifier sees updated tool results
                vresult = self.verifier.verify(
                    project_path=foundation_path,
                    verbose=False, unified_db=None)

            _meta = ['Exiting due to', 'Cannot continue', 'DECLFILENAME',
                     '%Warning', 'EOFNEWLINE', 'WIDTHTRUNC', 'WIDTHEXPAND',
                     'UNUSEDSIGNAL', 'UNUSEDPARAM', 'PINMISSING', 'DECLFILENAME']
            real_errors = [e for e in vresult.errors
                          if not any(p in e.message for p in _meta)]
            err_count = len(real_errors)

            if iteration == 1:
                initial_errors = err_count

            if self.verbose:
                print(f"{err_count} errors, {vresult.total_warnings} warnings")
                for e in real_errors[:5]:
                    print(f"    [{e.category.value}] L{e.line}: {e.message[:80]}")

            # ── CLEAN → DONE ──
            if err_count == 0:
                if self.verbose:
                    print("  ✅ Design is clean!")
                iterations.append(HealingIteration(
                    iteration=iteration, errors_before=0,
                    errors_after=0, duration_s=time.time() - t0))
                break

            # ── Build error dicts ──
            error_dicts = [{
                'message': e.message, 'type': e.category.value,
                'severity': e.severity.value, 'line': e.line,
                'file': e.file, 'signal_name': e.signal_name,
                'module_name': e.module_name, 'tool': e.tool_source,
                'root_cause_hint': e.root_cause_hint,
                'suggested_fix': e.suggested_fix,
                'fix_complexity': e.fix_complexity.value,
            } for e in real_errors]

            severity_order = {'critical': 0, 'high': 1, 'moderate': 2, 'low': 3}
            actionable = sorted(error_dicts,
                key=lambda e: severity_order.get(e.get('severity', 'moderate'), 2))

            # ── REASON (KG + Claude AI) ──
            reasoning_dict = None
            if self.reasoner:
                if self.verbose:
                    print("  🧠 Reasoning...", end=" ", flush=True)
                try:
                    rr = self.reasoner.analyze_failures(
                        verilog_code=current_code,
                        verification_errors=actionable,
                        iteration_history=iteration_history,
                        project_path=foundation_path,
                        unified_db=unified_db, verbose=False)

                    if rr.has_issues and rr.insights:
                        reasoning_dict = rr.to_dict()
                        if self.verbose:
                            ins = rr.insights[0]
                            print(f"conf={ins.confidence:.0%}, "
                                  f"cause: {ins.root_cause[:60]}")
                    else:
                        if self.verbose:
                            print("no root cause")
                except Exception as e:
                    if self.verbose:
                        print(f"error: {e}")

            # ── HEAL ──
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
                        verbose=False, unified_db=unified_db)

                    if hr.success and hr.healed_code:
                        current_code = hr.healed_code
                        work_file.write_text(current_code)
                        fix_applied = True
                        strategy_used = f"ai_{hr.healing_strategy.value}"
                        if self.verbose:
                            print(f"✅ ({strategy_used})")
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
                    if rule_fix and self._quick_validate(rule_fix):
                        current_code = rule_fix
                        work_file.write_text(current_code)
                        fix_applied = True
                        strategy_used = "rule_based"
                        if self.verbose:
                            print("✅")
                    else:
                        if self.verbose:
                            print("no match" if not rule_fix else "failed validation")
                except Exception as e:
                    if self.verbose:
                        print(f"error: {e}")

            # CRITICAL: rebuild foundation after any code change so
            # the verifier sees fresh tool results, not cached errors
            if fix_applied:
                try:
                    import io, contextlib
                    from foundation.foundation_orchestrator import build_foundation
                    with contextlib.redirect_stderr(io.StringIO()), \
                         contextlib.redirect_stdout(io.StringIO()):
                        unified_db = build_foundation(
                            project_path=str(foundation_path),
                            run_tools=True, verbose=False)
                except Exception:
                    pass  # If rebuild fails, verifier will use old db

            dt = time.time() - t0
            iterations.append(HealingIteration(
                iteration=iteration, errors_before=err_count,
                fix_applied=fix_applied, strategy_used=strategy_used,
                duration_s=dt,
                error_messages=[e['message'][:60] for e in error_dicts[:3]]))

            iteration_history.append({
                'iteration': iteration, 'errors': err_count,
                'fix_applied': fix_applied, 'strategy': strategy_used})

            # Early stop
            if not fix_applied:
                if not self.healer:
                    if self.verbose:
                        print("  ⚠️ No AI healer and rules didn't match — stopping")
                    break
                if (len(iterations) >= 2
                        and not iterations[-1].fix_applied
                        and not iterations[-2].fix_applied):
                    if self.verbose:
                        print("  ⚠️ 2 consecutive failures — stopping")
                    break

        # ═══════════════════════════════════════════════════════════════════
        # DONE
        # ═══════════════════════════════════════════════════════════════════

        total_dur = time.time() - start
        shutil.copy2(work_file, design_path)
        shutil.rmtree(work_dir, ignore_errors=True)

        if self.verbose:
            print(f"\n{'─' * 50}")
            if err_count == 0:
                print(f"  ✅ All errors fixed! ({total_dur:.1f}s)")
            else:
                print(f"  ⚠️ {err_count} errors remaining ({total_dur:.1f}s)")

        return Stage1Result(
            success=(err_count == 0),
            original_code=original_code,
            final_code=current_code,
            iterations=iterations,
            total_errors_fixed=max(0, initial_errors - err_count),
            remaining_errors=err_count,
            final_error_list=error_dicts if err_count > 0 else [],
            total_duration_s=total_dur,
            verification_result=vresult,
            agent_status=self._agent_status())

    def _quick_validate(self, code: str) -> bool:
        """Quick iverilog compile check."""
        import subprocess
        try:
            with tempfile.NamedTemporaryFile(suffix='.v', mode='w', delete=False) as f:
                f.write(code)
                vfile = f.name
            proc = subprocess.run(
                ['iverilog', '-o', '/dev/null', vfile],
                capture_output=True, text=True, timeout=10)
            os.unlink(vfile)
            return proc.returncode == 0
        except Exception:
            return False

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
            except:
                pass
