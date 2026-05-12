"""
Power Optimizer — Production Grade. Perfected.
Real tech library power model, foundation-driven opportunity detection,
AI-powered Verilog transformation, Yosys re-synthesis validation.

5 Techniques:
  1. Clock Gating         (20-40% sequential savings)
  2. Operand Isolation     (10-20% combinational savings)
  3. FSM Re-encoding       (5-15% FSM savings)
  4. Glitch Reduction      (5-10% dynamic savings)
  5. Multi-Vt Assignment   (20-30% leakage reduction)
"""

from typing import Dict, List, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass, field
import subprocess, tempfile, sys, re, logging

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from shared.config import get_ai_client, AI_MODEL, AI_TOKENS_CODE_GEN, extract_verilog_from_response
from shared.validation import compile_check, sanitize_to_verilog2001

from agents.stage3_optimization.tech_library import (
    PowerModel, TechNode, CELL_LIBRARY_45NM, PROCESS_PARAMS
)
from agents.stage3_optimization.synthesis import run_synthesis, SynthResult
from agents.stage3_optimization.ast_analyzer import analyze_ast, ASTAnalysis

logger = logging.getLogger("tapeout_ai.power")


@dataclass
class PowerBreakdown:
    total_mw: float = 0.0
    dynamic_mw: float = 0.0
    leakage_mw: float = 0.0
    clock_tree_mw: float = 0.0
    combinational_mw: float = 0.0
    sequential_mw: float = 0.0
    frequency_mhz: float = 100.0
    tech_node: str = "45nm"
    top_signals: List[Tuple[str, float]] = field(default_factory=list)
    cell_power: Dict[str, float] = field(default_factory=dict)


@dataclass
class Opportunity:
    technique: str
    target: str
    description: str
    savings_mw: float
    savings_pct: float
    confidence: float
    reasoning: str


@dataclass
class PowerResult:
    original_power: PowerBreakdown
    optimized_power: PowerBreakdown
    original_code: str
    optimized_code: str
    reduction_mw: float = 0.0
    reduction_pct: float = 0.0
    opportunities: List[Opportunity] = field(default_factory=list)
    applied: List[dict] = field(default_factory=list)
    synth_before: Optional[SynthResult] = None
    synth_after: Optional[SynthResult] = None
    compile_ok: bool = False


class PowerAnalyzer:
    """Analyze power using real tech library + Yosys synthesis."""
    def __init__(self, tech_node: TechNode = TechNode.NM_45):
        self.model = PowerModel(tech_node)
        self.process = PROCESS_PARAMS[tech_node]

    def analyze(self, unified_db, synth: SynthResult,
                frequency_mhz: float = 100.0) -> PowerBreakdown:
        pb = PowerBreakdown(frequency_mhz=frequency_mhz,
                            tech_node=self.process.node.value)
        signal_power = {}
        for sig in unified_db.get_all_signals():
            stv = sig.signal_type
            if hasattr(stv, 'value'):
                stv = stv.value
            alpha = sig.switching_activity if sig.switching_activity > 0 else self._est(sig)
            if alpha == 0:
                continue
            cell = 'DFF_X1' if stv == 'reg' else ('BUF_X2' if sig.fanout > 10 else 'NAND2_X1')
            width = max(1, sig.width)
            pwr = self.model.calculate_total_power(cell, alpha, frequency_mhz)
            sig_total = pwr['total_mw'] * width
            pb.dynamic_mw += pwr['dynamic_mw'] * width
            pb.leakage_mw += pwr['leakage_mw'] * width
            if stv == 'reg':
                pb.sequential_mw += sig_total
            else:
                pb.combinational_mw += sig_total
            signal_power[sig.name] = sig_total

        if synth and synth.success:
            for lib_cell, count in synth.mapped_cells.items():
                pb.leakage_mw += self.model.calculate_leakage_power(lib_cell) * count

        has_clk = len(unified_db.get_clock_domains()) > 0
        pb.clock_tree_mw = pb.dynamic_mw * 0.20 if has_clk else 0.0
        pb.total_mw = pb.dynamic_mw + pb.leakage_mw + pb.clock_tree_mw
        pb.top_signals = sorted(signal_power.items(), key=lambda x: x[1], reverse=True)[:10]
        return pb

    def _est(self, sig) -> float:
        n = sig.name.lower()
        stv = sig.signal_type
        if hasattr(stv, 'value'):
            stv = stv.value
        if 'clk' in n or 'clock' in n: return 1.0
        if 'rst' in n or 'reset' in n: return 0.01
        if any(k in n for k in ['data', 'addr', 'wdata', 'rdata', 'din', 'dout']): return 0.25
        if any(k in n for k in ['en', 'valid', 'ready', 'ack', 'req', 'busy', 'done']): return 0.15
        if any(k in n for k in ['count', 'cnt', 'ptr', 'index']): return 0.30
        if any(k in n for k in ['state', 'next_state']): return 0.20
        if any(k in n for k in ['shift', 'buf', 'reg']): return 0.20
        if stv == 'reg': return 0.10
        return 0.15


def _stv(sig) -> str:
    st = sig.signal_type
    return st.value if hasattr(st, 'value') else str(st)


def _split_modules(code: str) -> list:
    """
    Split Verilog source into individual modules.
    Handles real-world Verilog with multi-line parameter blocks,
    nested parentheses, and complex port declarations.

    Returns list of (module_code, module_name, start_idx, end_idx)
    where code[start_idx:end_idx] == module_code exactly.
    """
    modules = []
    lines = code.split('\n')
    current_start_line = -1
    current_name = ""
    # Precompute cumulative line offsets for O(1) index lookup
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line) + 1)  # +1 for '\n'

    for i, line in enumerate(lines):
        stripped = line.strip()
        m = re.match(r'module\s+(\w+)', stripped)
        if m and current_start_line == -1:
            current_start_line = i
            current_name = m.group(1)
        elif stripped == 'endmodule' and current_start_line >= 0:
            start_idx = offsets[current_start_line]
            end_idx = offsets[i + 1]
            # Use the original code slice so splice is byte-exact:
            # code[:start] + mod_code + code[end:] == code
            mod_code = code[start_idx:end_idx]
            modules.append((mod_code, current_name, start_idx, end_idx))
            current_start_line = -1
            current_name = ""

    return modules


def find_clock_gating(db, pb: PowerBreakdown) -> List[Opportunity]:
    opps = []
    for sig in db.get_all_signals():
        if _stv(sig) != 'reg': continue
        alpha = sig.switching_activity if sig.switching_activity > 0 else 0.1
        if alpha >= 0.3: continue
        enable = None
        for d in getattr(sig, 'drivers', []):
            if any(k in d.lower() for k in ['enable', 'en', 'valid', 'wr', 'load']):
                enable = d; break
        savings = pb.sequential_mw * 0.02 * max(1, sig.width)
        if savings < 0.00001: continue
        opps.append(Opportunity(
            technique="clock_gating", target=sig.name,
            description=f"Clock gate '{sig.name}' ({sig.width}b, a={alpha:.0%})" + (f", en='{enable}'" if enable else ""),
            savings_mw=savings,
            savings_pct=(savings / pb.total_mw * 100) if pb.total_mw > 0 else 0,
            confidence=0.85 if enable else 0.60,
            reasoning=f"Low activity register ({alpha:.0%})" + (f", enable '{enable}' found" if enable else "")))
    return opps[:5]


def find_operand_isolation(db, pb: PowerBreakdown) -> List[Opportunity]:
    opps = []
    for sig in db.get_all_signals():
        if _stv(sig) == 'reg' or sig.width < 4: continue
        alpha = sig.switching_activity if sig.switching_activity > 0 else 0.1
        if alpha < 0.3: continue
        savings = pb.combinational_mw * 0.01 * sig.width
        if savings < 0.00001: continue
        opps.append(Opportunity(
            technique="operand_isolation", target=sig.name,
            description=f"Isolate '{sig.name}' ({sig.width}b, a={alpha:.0%})",
            savings_mw=savings,
            savings_pct=(savings / pb.total_mw * 100) if pb.total_mw > 0 else 0,
            confidence=0.70, reasoning=f"High-switching {sig.width}-bit signal"))
    return opps[:3]


def find_fsm_reencoding(db, pb: PowerBreakdown) -> List[Opportunity]:
    opps = []
    for fsm in db.enriched.fsms:
        n = fsm.num_states
        if n < 3: continue
        bit_ratio = 1.0 / max(1, n.bit_length() * 0.5)
        savings = pb.sequential_mw * bit_ratio * 0.5
        if savings < 0.00001: continue
        opps.append(Opportunity(
            technique="fsm_reencoding", target=fsm.state_signal,
            description=f"Re-encode FSM '{fsm.state_signal}' ({n} states) to Gray",
            savings_mw=savings,
            savings_pct=(savings / pb.total_mw * 100) if pb.total_mw > 0 else 0,
            confidence=0.80, reasoning=f"Gray encoding reduces bit transitions for {n}-state FSM"))
    return opps


def find_glitch_reduction(db, pb: PowerBreakdown) -> List[Opportunity]:
    opps = []
    for sig in db.get_all_signals():
        gc = getattr(sig, 'glitch_count', 0)
        if gc < 5:
            continue
        savings = pb.dynamic_mw * 0.005 * gc
        if savings < 0.00001:
            continue
        opps.append(Opportunity(
            technique="glitch_reduction", target=sig.name,
            description=f"Reduce glitches on '{sig.name}' ({gc} observed)",
            savings_mw=savings,
            savings_pct=(savings / pb.total_mw * 100) if pb.total_mw > 0 else 0,
            confidence=0.65, reasoning=f"{gc} glitches — unbalanced logic tree"))
    return opps[:3]


def find_multi_vt(db, pb: PowerBreakdown) -> List[Opportunity]:
    non_crit = [s for s in db.get_all_signals() if not getattr(s, 'is_on_critical_path', False)]
    total = len(db.get_all_signals())
    if len(non_crit) < 3: return []
    frac = len(non_crit) / max(1, total)
    savings = pb.leakage_mw * frac * 0.30
    if savings < 0.000001: return []
    return [Opportunity(
        technique="multi_vt", target="non_critical_paths",
        description=f"High-Vt cells for {len(non_crit)}/{total} non-critical signals",
        savings_mw=savings,
        savings_pct=(savings / pb.total_mw * 100) if pb.total_mw > 0 else 0,
        confidence=0.85, reasoning=f"{frac:.0%} signals non-critical")]


class PowerOptimizer:
    """Production power optimizer: 5 techniques + AI code generation."""
    def __init__(self, tech_node: TechNode = TechNode.NM_45, verbose=True):
        self.verbose = verbose
        self.analyzer = PowerAnalyzer(tech_node)
        self.ai = get_ai_client()

    def optimize(self, design_path: Path, unified_db=None,
                 frequency_mhz: float = 100.0) -> PowerResult:
        if self.verbose:
            print("      ⚡ Power: analyzing...", end=" ", flush=True)
        code = design_path.read_text()
        synth = run_synthesis(design_path)
        original = self.analyzer.analyze(unified_db, synth, frequency_mhz)
        opps = []
        opps.extend(find_clock_gating(unified_db, original))
        opps.extend(find_operand_isolation(unified_db, original))
        opps.extend(find_fsm_reencoding(unified_db, original))
        opps.extend(find_glitch_reduction(unified_db, original))
        opps.extend(find_multi_vt(unified_db, original))
        opps.sort(key=lambda o: o.savings_mw, reverse=True)
        if self.verbose:
            print(f"{original.total_mw:.4f}mW, {len(opps)} opps", flush=True)

        optimized_code = code
        applied = []
        synth_after = None
        compile_ok = False

        if self.ai and opps:
            # Apply optimizations one at a time on targeted code regions.
            # Each optimization modifies only the relevant always block or
            # signal declaration — never rewrites the entire file.
            current_code = code
            for opp in opps[:5]:
                ai_code = self._ai_optimize_targeted(current_code, opp)
                if ai_code and ai_code != current_code and 'module' in ai_code:
                    ai_code = sanitize_to_verilog2001(ai_code)
                    ok, errors = compile_check(ai_code)
                    if ok:
                        current_code = ai_code
                        applied.append({
                            'technique': opp.technique,
                            'target': opp.target,
                            'savings_mw': opp.savings_mw,
                        })
                        if self.verbose:
                            print(f"      ⚡ Applied: {opp.technique} on '{opp.target}'")
                    else:
                        if self.verbose:
                            logger.debug(f"Power opt '{opp.technique}' on '{opp.target}' "
                                         f"failed compile: {errors[:1]}")

            if applied:
                optimized_code = current_code
                compile_ok = True
                with tempfile.NamedTemporaryFile(suffix='.v', mode='w', delete=False) as f:
                    f.write(current_code)
                    opt_path = Path(f.name)
                try:
                    synth_after = run_synthesis(opt_path)
                finally:
                    opt_path.unlink(missing_ok=True)

        # Re-analyze actual optimized code through the same analysis pipeline
        # instead of fabricating numbers from hardcoded ratios
        if applied and synth_after and synth_after.success:
            # Real measurement: analyze the actual optimized netlist
            opt_power = self.analyzer.analyze(unified_db, synth_after, frequency_mhz)
        elif applied:
            # Synth failed on optimized code but compile passed —
            # re-run synthesis on the optimized code to get real numbers
            with tempfile.NamedTemporaryFile(suffix='.v', mode='w', delete=False) as f:
                f.write(optimized_code)
                retry_path = Path(f.name)
            try:
                retry_synth = run_synthesis(retry_path)
                if retry_synth.success:
                    synth_after = retry_synth
                    opt_power = self.analyzer.analyze(unified_db, retry_synth, frequency_mhz)
                else:
                    # Cannot measure — use original (no claimed savings)
                    opt_power = PowerBreakdown(
                        total_mw=original.total_mw, dynamic_mw=original.dynamic_mw,
                        leakage_mw=original.leakage_mw, clock_tree_mw=original.clock_tree_mw,
                        combinational_mw=original.combinational_mw, sequential_mw=original.sequential_mw,
                        frequency_mhz=frequency_mhz, tech_node=original.tech_node,
                        top_signals=original.top_signals)
            finally:
                retry_path.unlink(missing_ok=True)
        else:
            # No optimizations applied — power unchanged
            opt_power = PowerBreakdown(
                total_mw=original.total_mw, dynamic_mw=original.dynamic_mw,
                leakage_mw=original.leakage_mw, clock_tree_mw=original.clock_tree_mw,
                combinational_mw=original.combinational_mw, sequential_mw=original.sequential_mw,
                frequency_mhz=frequency_mhz, tech_node=original.tech_node,
                top_signals=original.top_signals)

        reduction = original.total_mw - opt_power.total_mw
        pct = (reduction / original.total_mw * 100) if original.total_mw > 0 else 0
        if self.verbose:
            if applied:
                print(f"      ⚡ Power: {original.total_mw:.4f}->{opt_power.total_mw:.4f}mW (-{pct:.0f}%, {len(applied)} applied)")
            else:
                print(f"      ⚡ Power: {original.total_mw:.4f}mW (no AI changes)")
        return PowerResult(
            original_power=original, optimized_power=opt_power,
            original_code=code, optimized_code=optimized_code,
            reduction_mw=reduction, reduction_pct=pct,
            opportunities=opps, applied=applied,
            synth_before=synth, synth_after=synth_after, compile_ok=compile_ok)

    def _extract_module_containing_signal(self, code: str, signal_name: str) -> tuple:
        """
        Extract the single module that contains the target signal.
        Uses module/endmodule markers (not regex on port lists) to handle
        real-world Verilog with multi-line parameter blocks.
        Returns (module_code, module_name, start_idx, end_idx) or (None,...) if not found.
        """
        modules = _split_modules(code)

        # First pass: match by signal declaration or assignment
        sig_pattern = re.compile(
            r'(?:input|output|inout|wire|reg|localparam|parameter)\s+.*?\b'
            + re.escape(signal_name) + r'\b'
            r'|\b' + re.escape(signal_name) + r'\s*<=\s*'
            r'|\b' + re.escape(signal_name) + r'\s*=\s*',
        )
        for mod_code, mod_name, start, end in modules:
            if sig_pattern.search(mod_code):
                return mod_code, mod_name, start, end

        # Second pass: any word-boundary match in module body
        word_pattern = re.compile(r'\b' + re.escape(signal_name) + r'\b')
        for mod_code, mod_name, start, end in modules:
            if word_pattern.search(mod_code):
                return mod_code, mod_name, start, end

        return None, None, -1, -1

    def _ai_optimize_targeted(self, code: str, opp: Opportunity) -> Optional[str]:
        """
        Apply a SINGLE optimization to a SINGLE module.

        Instead of sending the entire multi-module file to Claude,
        extract just the module containing the target signal, send
        that module with the specific optimization instruction, and
        splice the result back into the full file.
        """
        if not self.ai:
            return None

        # Extract the module containing the target signal
        module_code, module_name, start, end = self._extract_module_containing_signal(
            code, opp.target)

        if module_code is None:
            logger.debug(f"Could not find module containing '{opp.target}'")
            return None

        # Query KG for similar successful optimizations
        kg_context = self._get_kg_context(opp)

        prompt = f"""You are an expert RTL power optimization engineer.
Apply exactly ONE optimization to this Verilog module:

OPTIMIZATION: {opp.technique} — {opp.description}
REASONING: {opp.reasoning}
TARGET SIGNAL: {opp.target}
{kg_context}
MODULE TO OPTIMIZE:
```verilog
{module_code}
```

RULES:
1. Output ONLY the complete optimized module (from 'module' to 'endmodule'). No explanations.
2. Apply ONLY the single optimization described above. Do not change anything else.
3. Preserve the EXACT module name and port list — do NOT add, remove, or rename ports.
4. Maintain functional equivalence — same behavior for all inputs.
5. Add a comment like "// POWER OPT: {opp.technique}" at each changed line.
6. Must be syntactically valid Verilog-2001.
7. Do NOT use SystemVerilog constructs (no logic, always_ff, always_comb, ++, enum, etc).

Output the optimized module:"""

        try:
            resp = self.ai.messages.create(
                model=AI_MODEL,
                max_tokens=AI_TOKENS_CODE_GEN,
                messages=[{"role": "user", "content": prompt}],
            )
            optimized_module = extract_verilog_from_response(resp.content[0].text)

            if not optimized_module or 'module' not in optimized_module:
                return None

            optimized_module = sanitize_to_verilog2001(optimized_module)

            # Verify the module name wasn't changed
            m = re.search(r'module\s+(\w+)', optimized_module)
            if not m or m.group(1) != module_name:
                logger.debug(f"Module name changed from '{module_name}' to "
                             f"'{m.group(1) if m else '?'}' — rejecting")
                return None

            # Splice the optimized module back into the full file.
            # Ensure the optimized module ends with a newline so the
            # next module (or EOF) starts on a fresh line.
            if not optimized_module.endswith('\n'):
                optimized_module += '\n'
            result = code[:start] + optimized_module + code[end:]
            return result

        except Exception as e:
            logger.debug(f"Power AI optimization failed for {opp.target}: {e}")
            return None

    def _get_kg_context(self, opp: Opportunity) -> str:
        """Retrieve relevant KG examples for this optimization type."""
        try:
            from utils.neo4j_client import Neo4jKnowledgeGraph
            kg = Neo4jKnowledgeGraph()
            results = kg.find_similar_errors(
                f"{opp.technique} {opp.description}", limit=2)
            kg.close()

            if results:
                lines = ["REFERENCE EXAMPLES FROM KNOWLEDGE GRAPH:"]
                for r in results[:2]:
                    before = r.get('fix_before', '')
                    after = r.get('fix_after', '')
                    if before and after and len(before) > 20:
                        lines.append(f"  Example ({r.get('error_type', '?')}):")
                        lines.append(f"    Before: {before[:150]}")
                        lines.append(f"    After:  {after[:150]}")
                return "\n".join(lines) + "\n"
        except Exception:
            pass
        return ""
