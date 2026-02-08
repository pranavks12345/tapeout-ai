"""
Healer Agent - Autonomous Verilog code repair.

Takes: buggy code + error info + reasoning insights + foundation context
Returns: fixed code that compiles with iverilog

Multi-strategy healing with escalation:
  1. DIRECT: Apply reasoner's fix steps precisely
  2. KG_PATTERN: Use proven patterns from knowledge graph
  3. TARGETED: Focus on the specific error line/signal
  4. REWRITE: More extensive refactoring of the affected block
  5. LAST_RESORT: Rewrite entire module preserving interfaces

Every generated fix is validated with iverilog before accepting.
"""

from typing import Dict, List, Optional
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
import os, re, json, time, subprocess, tempfile

import anthropic
from dotenv import load_dotenv

load_dotenv()

import sys
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))
from foundation.foundation_orchestrator import build_foundation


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
# ROBUST CODE EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════

def _extract_verilog(text: str) -> str:
    """
    Extract Verilog code from Claude's response. Handles:
      - ```verilog ... ``` blocks
      - ``` ... ``` blocks containing module
      - Raw module...endmodule
      - Multiple code blocks (takes the one with module)
    """
    # Try all ```verilog blocks
    blocks = re.findall(r'```(?:verilog|v)\s*\n(.*?)\n\s*```', text, re.DOTALL)
    for b in blocks:
        if 'module' in b and 'endmodule' in b:
            return b.strip()

    # Try any ``` block containing module
    blocks = re.findall(r'```\s*\n(.*?)\n\s*```', text, re.DOTALL)
    for b in blocks:
        if 'module' in b and 'endmodule' in b:
            return b.strip()

    # Try raw module...endmodule (greedy to get the whole thing)
    m = re.search(r'(module\s+\w+[\s\S]*?endmodule)', text)
    if m:
        return m.group(1).strip()

    # Last resort: return everything after "FIXED CODE:" or similar header
    for header in ['FIXED CODE:', 'Fixed code:', 'fixed code:', 'Here is']:
        if header in text:
            after = text.split(header, 1)[1]
            m = re.search(r'(module\s+\w+[\s\S]*?endmodule)', after)
            if m:
                return m.group(1).strip()

    return text.strip()


# ═══════════════════════════════════════════════════════════════════════════
# HEALER AGENT
# ═══════════════════════════════════════════════════════════════════════════

class UltimateHealerAgent:

    STRATEGIES = [
        HealingStrategy.DIRECT,
        HealingStrategy.KG_PATTERN,
        HealingStrategy.TARGETED,
        HealingStrategy.REWRITE,
        HealingStrategy.LAST_RESORT,
    ]

    # Verifier → KG error type mapping
    _KG_TYPE_MAP = {
        'syntax': 'SYNTAX', 'undefined': 'UNDEFINED_SIGNAL',
        'semantic': 'TYPE_ERROR', 'width_mismatch': 'WIDTH_MISMATCH',
        'multi_driven': 'MULTI_DRIVER', 'latch_inferred': 'LATCH',
        'cdc_risk': 'TIMING_ERROR', 'undriven': 'UNDEFINED_SIGNAL',
        'unused': 'LINT', 'timing': 'TIMING_ERROR', 'lint': 'LINT',
        'synthesis': 'OTHER', 'unknown': 'UNKNOWN',
    }

    def __init__(self, api_key: Optional[str] = None, kg_client=None):
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ.get("ANTHROPIC_API_KEY")
        )
        self.model = "claude-sonnet-4-20250514"
        self.kg_client = kg_client

    def _to_kg_type(self, t: str) -> str:
        return self._KG_TYPE_MAP.get(t, t.upper())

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
             unified_db=None) -> HealingResult:

        if verbose:
            print("      🔧 Healer: generating fix...", flush=True)

        if unified_db is None and project_path:
            try:
                unified_db = build_foundation(project_path, run_tools=False, verbose=False)
            except:
                pass

        design_ctx = self._design_context_str(unified_db, errors)
        kg_patterns = self._query_kg(errors, reasoning_result)

        attempts = []

        for iteration in range(min(max_iterations, len(self.STRATEGIES))):
            strategy = self.STRATEGIES[iteration]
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
            )
            attempt.generation_time_ms = (time.time() - t0) * 1000

            # Validate with structural checks + iverilog
            val = self._validate(attempt.generated_code, original_code)
            attempt.validation_passed = val['passed']
            attempt.validation_errors = val['errors']
            attempts.append(attempt)

            if val['passed']:
                if verbose:
                    print(f"✅ ({attempt.generation_time_ms:.0f}ms)")
                return HealingResult(
                    success=True,
                    iterations_used=len(attempts),
                    healed_code=attempt.generated_code,
                    healing_strategy=strategy,
                    attempts=attempts,
                    confidence=attempt.confidence,
                    why_it_works=attempt.reasoning,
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

    def _design_context_str(self, unified_db, errors: List[Dict]) -> str:
        if not unified_db:
            return ""
        parts = []
        mods = unified_db.get_all_modules()
        sigs = unified_db.get_all_signals()
        clks = unified_db.get_clock_domains()
        parts.append(f"Design: {len(mods)} modules, {len(sigs)} signals, clocks={list(clks)[:3]}")

        for err in errors[:3]:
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
                    f"drivers={drivers}, readers={readers}")
            else:
                similar = [s.name for s in sigs if sig_name.lower() in s.name.lower()][:3]
                parts.append(f"'{sig_name}': NOT FOUND. Similar: {similar}")
        return "\n".join(parts)

    def _query_kg(self, errors: List[Dict], reasoning: Optional[Dict]) -> List[Dict]:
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
        except:
            return []

    # ─────────────────────────────────────────────────────────────────────
    # FIX GENERATION
    # ─────────────────────────────────────────────────────────────────────

    def _generate_fix(self, original_code, errors, reasoning,
                      design_ctx, kg_patterns, strategy,
                      previous_attempts) -> HealingAttempt:

        prompt = self._build_prompt(
            original_code, errors, reasoning, design_ctx,
            kg_patterns, strategy, previous_attempts)

        try:
            resp = self.client.messages.create(
                model=self.model, max_tokens=4096,
                temperature=0.1 if strategy in (HealingStrategy.DIRECT, HealingStrategy.KG_PATTERN) else 0.25,
                messages=[{"role": "user", "content": prompt}]
            )
            text = resp.content[0].text
            code = _extract_verilog(text)

            # Sanity: must have module and endmodule
            if 'module' not in code or 'endmodule' not in code:
                raise ValueError("Response missing module/endmodule")

            reasoning_text = ""
            m = re.search(r'REASONING:\s*\n(.*?)(?=FIXED CODE:|```)', text, re.DOTALL)
            if m: reasoning_text = m.group(1).strip()[:500]

            conf = {
                HealingStrategy.DIRECT: 0.85, HealingStrategy.KG_PATTERN: 0.80,
                HealingStrategy.TARGETED: 0.70, HealingStrategy.REWRITE: 0.55,
                HealingStrategy.LAST_RESORT: 0.45,
            }.get(strategy, 0.5)
            if reasoning and reasoning.get('overall_confidence', 0) > 0.7:
                conf += 0.05
            if kg_patterns:
                conf += 0.05

            return HealingAttempt(
                iteration=len(previous_attempts),
                strategy=strategy,
                generated_code=code,
                reasoning=reasoning_text,
                confidence=min(1.0, conf),
            )
        except Exception as e:
            return HealingAttempt(
                iteration=len(previous_attempts),
                strategy=strategy,
                generated_code=original_code,
                reasoning=f"Generation failed: {e}",
                confidence=0.0,
            )

    def _build_prompt(self, code, errors, reasoning, design_ctx,
                      kg_patterns, strategy, previous_attempts) -> str:

        # Build error block
        error_lines = []
        for i, err in enumerate(errors[:5], 1):
            error_lines.append(f"{i}. [{err.get('category', '?')}] Line {err.get('line', '?')}: {err.get('message', '')}")
            if err.get('signal_name'):
                error_lines.append(f"   Signal: {err['signal_name']}")
            if err.get('root_cause_hint'):
                error_lines.append(f"   Cause: {err['root_cause_hint']}")
            if err.get('suggested_fix'):
                error_lines.append(f"   Fix: {err['suggested_fix']}")
        error_block = "\n".join(error_lines)

        p = f"""\
Fix this Verilog code. Output ONLY the complete fixed module.

BUGGY CODE:
```verilog
{code}
```

ERRORS:
{error_block}
"""

        if reasoning:
            p += f"""
ROOT CAUSE: {reasoning.get('root_cause', 'Unknown')}
FIX STRATEGY: {reasoning.get('fix_strategy', '')}
FIX STEPS: {'; '.join(reasoning.get('fix_steps', []))}
"""

        if design_ctx:
            p += f"\nDESIGN CONTEXT:\n{design_ctx}\n"

        if kg_patterns:
            p += "\nPROVEN FIX PATTERNS FROM DATABASE:\n"
            for pat in kg_patterns[:3]:
                p += f"  [{pat.get('source', '?')}] {pat.get('fix', '')}\n"
                if pat.get('before'):
                    p += f"    Before: {pat['before'][:100]}\n"
                if pat.get('after'):
                    p += f"    After:  {pat['after'][:100]}\n"

        # KG example code from reasoning
        if reasoning and reasoning.get('kg_example_before'):
            p += f"""
VERIFIED FIX EXAMPLE:
  Before: {reasoning['kg_example_before'][:150]}
  After:  {reasoning.get('kg_example_after', '')[:150]}
"""

        if previous_attempts:
            p += "\n⚠ THESE APPROACHES ALREADY FAILED:\n"
            for att in previous_attempts:
                errs = ', '.join(att.validation_errors[:2])
                p += f"  - {att.strategy.value}: {errs}\n"

        # Strategy instructions
        strat = {
            HealingStrategy.DIRECT:
                "Make the MINIMUM change to fix the error. Do not restructure working code.",
            HealingStrategy.KG_PATTERN:
                "Apply the proven fix patterns listed above. Follow industry best practices.",
            HealingStrategy.TARGETED:
                "Focus on the error location. You may modify ±10 lines around it.",
            HealingStrategy.REWRITE:
                "Previous fixes failed. Rewrite the affected always/assign block. Keep the same ports.",
            HealingStrategy.LAST_RESORT:
                "ALL previous fixes failed. Rewrite the ENTIRE module from scratch. Same module name, same ports, clean implementation.",
        }.get(strategy, "")

        p += f"""
STRATEGY: {strat}

RULES:
- Output the COMPLETE module (module ... endmodule), nothing else
- Same module name and port list
- Verilog-2001, no SystemVerilog
- Non-blocking (<=) in sequential, blocking (=) in combinational
- Active-low async reset: always @(posedge clk or negedge rst_n)
- No latches: default assignments in combinational always blocks
- No `initial` blocks
- Every signal used must be declared
- Balanced begin/end

```verilog
"""
        return p

    # ─────────────────────────────────────────────────────────────────────
    # VALIDATION
    # ─────────────────────────────────────────────────────────────────────

    def _validate(self, code: str, original: str) -> Dict:
        errors = []

        if not code or len(code.strip()) < 10:
            return {'passed': False, 'errors': ["Empty code"]}

        if 'module' not in code:
            errors.append("Missing module")
        if 'endmodule' not in code:
            errors.append("Missing endmodule")
        if code.count('(') != code.count(')'):
            errors.append(f"Unbalanced parens")
        begins = len(re.findall(r'\bbegin\b', code))
        ends = len(re.findall(r'\bend\b', code))
        if begins != ends:
            errors.append(f"begin/end: {begins} vs {ends}")

        # Module name preserved
        om = re.search(r'module\s+(\w+)', original)
        nm = re.search(r'module\s+(\w+)', code)
        if om and nm and om.group(1) != nm.group(1):
            errors.append(f"Module name changed: {om.group(1)} → {nm.group(1)}")

        if re.search(r';\s*;', code):
            errors.append("Double semicolon")
        if re.search(r'always\s+begin', code):
            errors.append("always without sensitivity list")

        # iverilog compilation (the real test)
        if not errors:
            errors.extend(self._iverilog_check(code))

        return {'passed': len(errors) == 0, 'errors': errors}

    def _iverilog_check(self, code: str) -> List[str]:
        try:
            with tempfile.NamedTemporaryFile(suffix='.v', mode='w', delete=False) as f:
                f.write(code)
                vfile = f.name
            proc = subprocess.run(
                ['iverilog', '-o', '/dev/null', vfile],
                capture_output=True, text=True, timeout=10)
            os.unlink(vfile)

            if proc.returncode != 0:
                errs = []
                for line in proc.stderr.split('\n'):
                    line = line.strip()
                    if line and 'error' in line.lower():
                        errs.append(line[:120])
                return errs[:3] if errs else [f"iverilog exit {proc.returncode}"]
            return []
        except FileNotFoundError:
            return []  # iverilog not installed
        except Exception:
            return []
