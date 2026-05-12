"""
═══════════════════════════════════════════════════════════════════════════
HEALER AGENT — TAPEOUT AI
═══════════════════════════════════════════════════════════════════════════

Takes: buggy code + error info + reasoning insights + foundation context
Returns: fixed code that compiles with iverilog

Multi-strategy healing with adaptive escalation:
  1. DIRECT: Apply reasoner's fix steps precisely  
  2. KG_PATTERN: Use proven patterns from knowledge graph
  3. TARGETED: Focus on the specific error line/signal
  4. REWRITE: More extensive refactoring of the affected block
  5. LAST_RESORT: Rewrite entire module preserving interfaces

Strategy order is adaptive — selected based on error type, not sequential.
Every generated fix is validated with shared.validation before accepting.

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════
"""

from typing import Dict, List, Optional
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
import os, re, json, time, logging

# ── Shared utilities (single source of truth) ──
from shared.config import (
    get_ai_client, AI_MODEL,
    AI_TOKENS_CODE_GEN, AI_TOKENS_LARGE_CODE,
    extract_verilog_from_response,
)
from shared.validation import (
    validate_modified_verilog,
)
from kg.auto_updater import record_successful_fix

# ── Foundation ──
import sys
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from foundation.foundation_orchestrator import build_foundation

logger = logging.getLogger("tapeout_ai.healer")


# Sliding window: how many prior failed attempts to include in each prompt.
# Bounds prompt size on long iteration loops (mirrors AutoChip's pattern of
# dropping oldest messages — the most recent failures are most relevant).
PREVIOUS_ATTEMPTS_WINDOW = 3


# ═══════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════

class HealingStrategy(Enum):
    DIRECT = "direct"
    KG_PATTERN = "kg_pattern"
    TARGETED = "targeted"
    REWRITE = "rewrite"
    LAST_RESORT = "last_resort"


@dataclass
class HealingAttempt:
    iteration: int
    strategy: HealingStrategy
    generated_code: str
    reasoning: str
    confidence: float
    validation_passed: bool = False
    validation_errors: List[str] = field(default_factory=list)
    generation_time_ms: float = 0.0


@dataclass
class HealingResult:
    success: bool
    iterations_used: int
    healed_code: str
    healing_strategy: HealingStrategy = HealingStrategy.DIRECT
    attempts: List[HealingAttempt] = field(default_factory=list)
    confidence: float = 0.0
    why_it_works: str = ""
    warnings: List[str] = field(default_factory=list)


# ═══════════════════════════════════════════════════════════════════════════
# HEALER AGENT
# ═══════════════════════════════════════════════════════════════════════════

class UltimateHealerAgent:

    # Strategy order templates (overridden per-error in _select_strategies)
    STRATEGIES = [
        HealingStrategy.DIRECT,
        HealingStrategy.KG_PATTERN,
        HealingStrategy.TARGETED,
        HealingStrategy.REWRITE,
        HealingStrategy.LAST_RESORT,
    ]

    # Verifier error category → KG error type mapping
    _KG_TYPE_MAP = {
        'syntax': 'SYNTAX', 'undefined': 'UNDEFINED_SIGNAL',
        'semantic': 'TYPE_ERROR', 'width_mismatch': 'WIDTH_MISMATCH',
        'multi_driven': 'MULTI_DRIVER', 'latch_inferred': 'LATCH',
        'cdc_risk': 'TIMING_ERROR', 'undriven': 'UNDEFINED_SIGNAL',
        'unused': 'LINT', 'timing': 'TIMING_ERROR', 'lint': 'LINT',
        'synthesis': 'OTHER', 'unknown': 'UNKNOWN',
    }

    def __init__(self, kg_client=None):
        """
        Initialize healer. Uses shared.config for AI client — no hardcoded keys.
        
        Args:
            kg_client: Optional Neo4j knowledge graph client for proven fix patterns
        """
        self.client = get_ai_client()  # From shared.config — singleton, None-safe
        self.model = AI_MODEL          # From shared.config — env-overridable
        self.kg_client = kg_client

    def _to_kg_type(self, t: str) -> str:
        return self._KG_TYPE_MAP.get(t, t.upper())

    # ─────────────────────────────────────────────────────────────────────
    # ADAPTIVE STRATEGY SELECTION
    # ─────────────────────────────────────────────────────────────────────

    def _select_strategies(self, errors: List[Dict]) -> List[HealingStrategy]:
        """
        Select strategy order based on error types.
        Different errors need different approaches — don't waste API calls
        on strategies unlikely to work for a given error class.
        """
        if not errors:
            return list(self.STRATEGIES)

        primary_cat = errors[0].get('category', errors[0].get('type', 'unknown'))

        if primary_cat in ('syntax',):
            # Syntax errors: direct fix is usually right
            return [HealingStrategy.DIRECT, HealingStrategy.TARGETED,
                    HealingStrategy.KG_PATTERN, HealingStrategy.REWRITE,
                    HealingStrategy.LAST_RESORT]

        elif primary_cat in ('multi_driven',):
            # Multi-driver: need structural rewrite, DIRECT rarely works
            return [HealingStrategy.REWRITE, HealingStrategy.TARGETED,
                    HealingStrategy.KG_PATTERN, HealingStrategy.DIRECT,
                    HealingStrategy.LAST_RESORT]

        elif primary_cat in ('undefined', 'undeclared'):
            # Missing signal: targeted insertion near error
            return [HealingStrategy.TARGETED, HealingStrategy.DIRECT,
                    HealingStrategy.KG_PATTERN, HealingStrategy.REWRITE,
                    HealingStrategy.LAST_RESORT]

        elif primary_cat in ('latch_inferred',):
            # Latch: needs default assignment — direct or targeted
            return [HealingStrategy.DIRECT, HealingStrategy.TARGETED,
                    HealingStrategy.KG_PATTERN, HealingStrategy.REWRITE,
                    HealingStrategy.LAST_RESORT]

        elif primary_cat in ('width_mismatch',):
            # Width: usually a simple targeted fix
            return [HealingStrategy.TARGETED, HealingStrategy.DIRECT,
                    HealingStrategy.KG_PATTERN, HealingStrategy.REWRITE,
                    HealingStrategy.LAST_RESORT]

        elif primary_cat in ('semantic',):
            # Semantic: could be duplicate decl, port mismatch, etc.
            return [HealingStrategy.TARGETED, HealingStrategy.DIRECT,
                    HealingStrategy.REWRITE, HealingStrategy.KG_PATTERN,
                    HealingStrategy.LAST_RESORT]

        # Default: standard escalation
        return list(self.STRATEGIES)

    # ─────────────────────────────────────────────────────────────────────
    # MAIN HEALING
    # ─────────────────────────────────────────────────────────────────────

    def heal(self,
             original_code: str,
             errors: List[Dict],
             reasoning_result: Optional[Dict] = None,
             project_path: Optional[Path] = None,
             max_iterations: int = 5,
             verbose: bool = False,
             unified_db=None,
             extra_files: Optional[Dict[str, str]] = None,
             user_context: str = "") -> HealingResult:
        """
        Attempt to fix Verilog code using multiple strategies.
        
        Args:
            original_code: The buggy Verilog code
            errors: List of error dicts from VerifierAgent
            reasoning_result: Analysis from ReasonerAgent (optional)
            project_path: Path to project for foundation building (optional)
            max_iterations: Max fix attempts
            verbose: Print progress
            unified_db: Foundation database (avoids rebuild if provided)
            extra_files: Dict of {filename: code} for multi-file compile checks
        """
        self._user_context = user_context
        if verbose:
            print("      🔧 Healer: generating fix...", flush=True)

        if not self.client:
            return HealingResult(
                success=False, iterations_used=0,
                healed_code=original_code,
                warnings=["No API key — AI healing unavailable"])

        # Build foundation context if not provided
        if unified_db is None and project_path:
            try:
                unified_db = build_foundation(project_path, run_tools=False, verbose=False)
            except Exception as e:
                logger.debug(f"Foundation build failed in healer: {e}")

        # Get design context for AI prompt
        design_ctx = self._get_design_context(unified_db, errors)

        # Query knowledge graph for proven fix patterns
        kg_patterns = self._query_kg(errors, reasoning_result)

        # Adaptive strategy order based on error type
        strategies = self._select_strategies(errors)
        attempts = []

        # Scale token limit to code size
        code_lines = len(original_code.split('\n'))
        base_tokens = max(AI_TOKENS_CODE_GEN, int(code_lines * 7.5))
        token_limit = min(base_tokens, AI_TOKENS_LARGE_CODE)

        for iteration in range(min(max_iterations, len(strategies))):
            strategy = strategies[iteration]
            t0 = time.time()

            if verbose:
                print(f"         Attempt {iteration+1}/{max_iterations} ({strategy.value})...",
                      end=" ", flush=True)

            attempt = self._generate_fix(
                original_code=original_code,
                errors=errors,
                reasoning=reasoning_result,
                design_ctx=design_ctx,
                kg_patterns=kg_patterns,
                strategy=strategy,
                previous_attempts=attempts,
                token_limit=token_limit,
            )
            attempt.generation_time_ms = (time.time() - t0) * 1000

            # Validate with shared.validation (structural + compile)
            val_result = validate_modified_verilog(
                original_code, attempt.generated_code,
                extra_files=extra_files,
                compile=True,
                context=f"healing_{strategy.value}",
            )
            attempt.validation_passed = val_result.passed
            attempt.validation_errors = val_result.errors
            attempts.append(attempt)

            if val_result.passed:
                if verbose:
                    print(f"✅ ({attempt.generation_time_ms:.0f}ms)")
                    if val_result.warnings:
                        for w in val_result.warnings[:2]:
                            print(f"           ⚠ {w}")

                # ── Auto-update KG with successful fix ──
                err_type = errors[0].get("error_type", "UNKNOWN") if errors else "UNKNOWN"
                err_msg = errors[0].get("message", "") if errors else ""
                record_successful_fix(
                    original_code=original_code,
                    fixed_code=attempt.generated_code,
                    error_type=err_type,
                    error_message=err_msg,
                    fix_strategy=strategy.value,
                    tool=errors[0].get("tool", "iverilog") if errors else "iverilog",
                    confidence=attempt.confidence,
                    stage="stage1",
                    iteration=len(attempts),
                    reasoning=attempt.reasoning,
                )

                return HealingResult(
                    success=True,
                    iterations_used=len(attempts),
                    healed_code=attempt.generated_code,
                    healing_strategy=strategy,
                    attempts=attempts,
                    confidence=attempt.confidence,
                    why_it_works=attempt.reasoning,
                    warnings=[str(w) for w in val_result.warnings],
                )
            else:
                if verbose:
                    print(f"❌ {attempt.validation_errors[:2]}")

        if verbose:
            print(f"         ⚠️  All {len(attempts)} attempts failed")

        # Return best attempt even on failure
        best = max(attempts, key=lambda a: a.confidence) if attempts else None
        return HealingResult(
            success=False,
            iterations_used=len(attempts),
            healed_code=best.generated_code if best else original_code,
            healing_strategy=HealingStrategy.LAST_RESORT,
            attempts=attempts,
            confidence=0.0,
            warnings=["All healing attempts failed validation"],
        )

    # ─────────────────────────────────────────────────────────────────────
    # CONTEXT BUILDING
    # ─────────────────────────────────────────────────────────────────────

    def _get_design_context(self, unified_db, errors: List[Dict]) -> str:
        """
        Get rich design context for AI prompt.
        Priority: foundation AI summary > manual context > empty.
        """
        # Try foundation's optimized AI summary first
        if unified_db and hasattr(unified_db, 'get_design_summary_for_ai'):
            try:
                summary = unified_db.get_design_summary_for_ai()
                if summary and len(summary) > 20:
                    return summary
            except Exception:
                pass

        # Fallback: build context manually from foundation queries
        return self._manual_design_context(unified_db, errors)

    def _manual_design_context(self, unified_db, errors: List[Dict]) -> str:
        """Build design context manually from foundation queries."""
        if not unified_db:
            return ""
        parts = []
        try:
            mods = unified_db.get_all_modules()
            sigs = unified_db.get_all_signals()
            clks = unified_db.get_clock_domains()
            parts.append(f"Design: {len(mods)} modules, {len(sigs)} signals, clocks={list(clks)[:3]}")

            # FSM info if available
            if hasattr(unified_db, 'get_fsm_info'):
                try:
                    fsm_info = unified_db.get_fsm_info()
                    if fsm_info:
                        for fsm in (fsm_info if isinstance(fsm_info, list) else []):
                            states = fsm.get('states', [])
                            if states:
                                parts.append(f"FSM '{fsm.get('name', '?')}': states={states[:8]}")
                except Exception:
                    pass

            # Signal context for error-related signals
            for err in errors[:5]:
                sig_name = err.get('signal_name')
                if not sig_name:
                    continue
                sig = unified_db.get_signal(sig_name)
                if sig:
                    drivers = unified_db.get_signal_drivers(sig_name)
                    readers = unified_db.get_signal_readers(sig_name)
                    stype = str(getattr(sig.signal_type, 'value', sig.signal_type))
                    parts.append(
                        f"'{sig_name}': {stype}[{sig.width-1}:0] in {sig.module}, "
                        f"drivers={drivers[:5]}, readers={readers[:5]}")
                else:
                    similar = [s.name for s in sigs if sig_name.lower() in s.name.lower()][:3]
                    parts.append(f"'{sig_name}': NOT FOUND. Similar: {similar}")
        except Exception as e:
            logger.debug(f"Context building failed: {e}")

        return "\n".join(parts)

    def _query_kg(self, errors: List[Dict], reasoning: Optional[Dict]) -> List[Dict]:
        """Query knowledge graph for proven fix patterns."""
        if not self.kg_client:
            return []
        try:
            primary = errors[0] if errors else {}
            msg = primary.get('message', '')
            cat = primary.get('category', primary.get('type', 'UNKNOWN'))
            cat = self._to_kg_type(cat)
            results = self.kg_client.get_comprehensive_fix_context(msg, cat)
            patterns = []
            if results.get('manual_gold_standard'):
                g = results['manual_gold_standard']
                patterns.append({
                    'source': 'gold_standard',
                    'fix': g.get('fix_description', ''),
                    'before': g.get('fix_before', ''),
                    'after': g.get('fix_after', ''),
                })
            for sim in results.get('similar_errors', [])[:3]:
                if sim.get('fix_description'):
                    patterns.append({
                        'source': 'similar',
                        'fix': sim['fix_description'],
                        'before': sim.get('fix_before', ''),
                        'after': sim.get('fix_after', ''),
                    })
            return patterns
        except Exception:
            return []

    # ─────────────────────────────────────────────────────────────────────
    # FIX GENERATION
    # ─────────────────────────────────────────────────────────────────────

    def _generate_fix(self, original_code, errors, reasoning,
                      design_ctx, kg_patterns, strategy,
                      previous_attempts, token_limit) -> HealingAttempt:

        prompt = self._build_prompt(
            original_code, errors, reasoning, design_ctx,
            kg_patterns, strategy, previous_attempts)

        try:
            resp = self.client.messages.create(
                model=self.model, max_tokens=token_limit,
                temperature=0.1 if strategy in (HealingStrategy.DIRECT, HealingStrategy.KG_PATTERN) else 0.25,
                messages=[{"role": "user", "content": prompt}]
            )

            # Check for truncation — retry with more tokens
            text = resp.content[0].text
            if resp.stop_reason == "max_tokens" and token_limit < AI_TOKENS_LARGE_CODE:
                logger.info(f"Response truncated at {token_limit} tokens, retrying with {AI_TOKENS_LARGE_CODE}")
                resp = self.client.messages.create(
                    model=self.model, max_tokens=AI_TOKENS_LARGE_CODE,
                    temperature=0.15,
                    messages=[{"role": "user", "content": prompt}]
                )
                text = resp.content[0].text

            # Extract Verilog using shared utility
            code = extract_verilog_from_response(text)

            # Must have complete module
            if 'module' not in code or 'endmodule' not in code:
                raise ValueError("Response missing module/endmodule — likely truncated")

            # Extract reasoning if Claude provided it
            reasoning_text = ""
            m = re.search(r'REASONING:\s*\n(.*?)(?=FIXED CODE:|```)', text, re.DOTALL)
            if m:
                reasoning_text = m.group(1).strip()[:500]

            # Confidence based on strategy + context quality
            conf = {
                HealingStrategy.DIRECT: 0.85, HealingStrategy.KG_PATTERN: 0.80,
                HealingStrategy.TARGETED: 0.70, HealingStrategy.REWRITE: 0.55,
                HealingStrategy.LAST_RESORT: 0.45,
            }.get(strategy, 0.5)
            if reasoning and reasoning.get('overall_confidence', 0) > 0.7:
                conf += 0.05
            if kg_patterns:
                conf += 0.05
            if design_ctx and len(design_ctx) > 100:
                conf += 0.03  # Better context = better fix

            return HealingAttempt(
                iteration=len(previous_attempts),
                strategy=strategy,
                generated_code=code,
                reasoning=reasoning_text,
                confidence=min(1.0, conf),
            )
        except Exception as e:
            logger.warning(f"Fix generation failed ({strategy.value}): {e}")
            return HealingAttempt(
                iteration=len(previous_attempts),
                strategy=strategy,
                generated_code=original_code,
                reasoning=f"Generation failed: {e}",
                confidence=0.0,
            )

    def _build_prompt(self, code, errors, reasoning, design_ctx,
                      kg_patterns, strategy, previous_attempts) -> str:

        # Build error block with full context
        error_lines = []
        for i, err in enumerate(errors[:8], 1):
            error_lines.append(f"{i}. [{err.get('category', '?')}] Line {err.get('line', '?')}: {err.get('message', '')}")
            if err.get('signal_name'):
                error_lines.append(f"   Signal: {err['signal_name']}")
            if err.get('root_cause_hint'):
                error_lines.append(f"   Root cause: {err['root_cause_hint']}")
            if err.get('suggested_fix'):
                error_lines.append(f"   Suggested fix: {err['suggested_fix']}")
        error_block = "\n".join(error_lines)

        # Show code with line numbers + error markers
        numbered_lines = []
        err_lines = {e.get('line', 0) for e in errors}
        for i, line in enumerate(code.split('\n'), 1):
            marker = ">>>" if i in err_lines else "   "
            numbered_lines.append(f"{marker} {i:4d} | {line}")
        numbered_code = "\n".join(numbered_lines)

        p = f"""\
You are an expert ASIC design engineer fixing Verilog-2001 code.

BUGGY CODE (lines marked >>> have errors):
{numbered_code}

ERRORS TO FIX:
{error_block}
"""

        if reasoning:
            p += f"""
ANALYSIS:
  Root cause: {reasoning.get('root_cause', 'Unknown')}
  Fix strategy: {reasoning.get('fix_strategy', '')}
  Fix steps: {'; '.join(reasoning.get('fix_steps', []))}
  Confidence: {reasoning.get('overall_confidence', 'N/A')}
"""

        if design_ctx:
            p += f"\nDESIGN CONTEXT (from AST analysis):\n{design_ctx}\n"

        # User requirements injection
        if hasattr(self, '_user_context') and self._user_context:
            p += f"\nUSER REQUIREMENTS (prioritize these):\n{self._user_context}\n"

        if kg_patterns:
            p += "\nPROVEN FIX PATTERNS FROM DATABASE:\n"
            for pat in kg_patterns[:3]:
                p += f"  [{pat.get('source', '?')}] {pat.get('fix', '')}\n"
                if pat.get('before'):
                    p += f"    Before: {pat['before'][:120]}\n"
                if pat.get('after'):
                    p += f"    After:  {pat['after'][:120]}\n"

        if reasoning and reasoning.get('kg_example_before'):
            p += f"""
VERIFIED FIX EXAMPLE:
  Before: {reasoning['kg_example_before'][:150]}
  After:  {reasoning.get('kg_example_after', '')[:150]}
"""

        if previous_attempts:
            # Sliding window: only show the last N failed attempts to keep
            # prompt size bounded across long iteration loops. The most
            # recent failures are most relevant; old ones drop off.
            recent_attempts = previous_attempts[-PREVIOUS_ATTEMPTS_WINDOW:]
            p += "\n⚠ THESE APPROACHES ALREADY FAILED — DO NOT REPEAT:\n"
            for att in recent_attempts:
                errs = ', '.join(att.validation_errors[:3])
                p += f"  - {att.strategy.value}: {errs}\n"
                # Show what was wrong with the generated code
                if att.generated_code and att.generated_code != code:
                    diff_lines = self._brief_diff(code, att.generated_code)
                    if diff_lines:
                        p += f"    Changes tried: {diff_lines}\n"

        strat = {
            HealingStrategy.DIRECT:
                "Make the MINIMUM change to fix the error. Change only the lines that have errors. Do not restructure working code.",
            HealingStrategy.KG_PATTERN:
                "Apply the proven fix patterns listed above. These are verified fixes from our database.",
            HealingStrategy.TARGETED:
                "Focus on the error location. You may modify ±15 lines around the error.",
            HealingStrategy.REWRITE:
                "Previous minimal fixes failed. Rewrite the affected always/assign block completely. Keep the same module interface.",
            HealingStrategy.LAST_RESORT:
                "ALL previous fixes failed. Rewrite the ENTIRE module from scratch. Same module name, same ports, clean implementation.",
        }.get(strategy, "")

        p += f"""
STRATEGY: {strat}

ABSOLUTE RULES (violations = immediate rejection):
1. Output the COMPLETE module (module ... endmodule), nothing else
2. Same module name — preserve exactly
3. Same port list — do not add, remove, or rename ports
4. Verilog-2001 ONLY (no logic, no always_ff, no always_comb, no unique case)
5. Non-blocking (<=) in sequential always, blocking (=) in combinational
6. Active-low async reset: always @(posedge clk or negedge rst_n) begin if (!rst_n) ...
7. No latches: default assignments at top of every combinational always block
8. No `initial` blocks
9. Every signal used must be declared
10. Balanced begin/end blocks

Output ONLY the fixed Verilog code:
```verilog
"""
        return p

    def _brief_diff(self, original: str, modified: str) -> str:
        """Show a brief summary of what changed between original and modified."""
        orig_lines = set(original.strip().split('\n'))
        mod_lines = set(modified.strip().split('\n'))
        added = mod_lines - orig_lines
        removed = orig_lines - mod_lines
        parts = []
        if removed:
            parts.append(f"removed {len(removed)} lines")
        if added:
            parts.append(f"added {len(added)} lines")
        return ", ".join(parts) if parts else ""
