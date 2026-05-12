"""
Area Optimizer — Production Grade. Perfected.
Real tech library, Yosys synthesis for gate counts,
AI-powered Verilog transformation, before/after validation.
6 optimization techniques.
"""

from typing import Dict, List, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass, field
import sys, re, tempfile, logging

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from shared.config import get_ai_client, AI_MODEL, AI_TOKENS_CODE_GEN, extract_verilog_from_response
from shared.validation import compile_check, sanitize_to_verilog2001

from agents.stage3_optimization.tech_library import AreaModel, TechNode, CELL_LIBRARY_45NM
from agents.stage3_optimization.synthesis import run_synthesis, SynthResult
from agents.stage3_optimization.ast_analyzer import analyze_ast, ASTAnalysis

logger = logging.getLogger("tapeout_ai.area")


def _sig_type_str(sig) -> str:
    st = sig.signal_type
    return st.value if hasattr(st, 'value') else str(st)


@dataclass
class AreaBreakdown:
    total_um2: float = 0.0
    cell_area_um2: float = 0.0
    wire_area_um2: float = 0.0
    routing_um2: float = 0.0
    total_gates: int = 0
    total_dff: int = 0
    total_comb: int = 0
    gate_equivalents: float = 0.0
    tech_node: str = "45nm"
    cell_counts: Dict[str, int] = field(default_factory=dict)


@dataclass
class AreaOpportunity:
    technique: str
    target: str
    description: str
    reduction_gates: int
    reduction_pct: float
    confidence: float
    reasoning: str


@dataclass
class AreaResult:
    original_area: AreaBreakdown
    optimized_area: AreaBreakdown
    original_code: str
    optimized_code: str
    reduction_gates: int = 0
    reduction_pct: float = 0.0
    reduction_um2: float = 0.0
    opportunities: List[AreaOpportunity] = field(default_factory=list)
    applied: List[dict] = field(default_factory=list)
    synth_before: Optional[SynthResult] = None
    synth_after: Optional[SynthResult] = None
    compile_ok: bool = False


class AreaAnalyzer:
    def __init__(self, tech_node: TechNode = TechNode.NM_45):
        self.model = AreaModel(tech_node)
        self.tech_node = tech_node

    def analyze(self, unified_db, synth: SynthResult) -> AreaBreakdown:
        ab = AreaBreakdown(tech_node=self.tech_node.value)
        if synth and synth.success and synth.mapped_cells:
            ab.cell_counts = dict(synth.mapped_cells)
            ab.total_gates = synth.total_cells
            ab.total_dff = synth.total_dff
            ab.total_comb = synth.total_comb
            ab.gate_equivalents = synth.total_gate_equivalents
            area_data = self.model.calculate_total_area(synth.mapped_cells)
            ab.total_um2 = area_data['total_um2']
            ab.cell_area_um2 = area_data['cell_area_um2']
            ab.wire_area_um2 = area_data['wire_area_um2']
            ab.routing_um2 = area_data['routing_overhead_um2']
        else:
            est_cells = {}
            for s in unified_db.get_all_signals():
                stv = _sig_type_str(s)
                if stv == 'reg':
                    est_cells['DFF_X1'] = est_cells.get('DFF_X1', 0) + max(1, s.width)
                elif stv not in ('input', 'output'):
                    est_cells['NAND2_X1'] = est_cells.get('NAND2_X1', 0) + max(1, s.width)
            ab.cell_counts = est_cells
            ab.total_gates = sum(est_cells.values())
            ab.total_dff = est_cells.get('DFF_X1', 0)
            ab.total_comb = ab.total_gates - ab.total_dff
            area_data = self.model.calculate_total_area(est_cells)
            ab.total_um2 = area_data['total_um2']
            ab.cell_area_um2 = area_data['cell_area_um2']
            ab.wire_area_um2 = area_data['wire_area_um2']
            ab.routing_um2 = area_data['routing_overhead_um2']
        return ab


def find_resource_sharing(db, ab, ast_data=None):
    opps = []
    if ast_data and ast_data.shareable_groups:
        for g in ast_data.shareable_groups:
            gate_cost = {'multiplier': 8, 'divider': 10, 'adder': 2, 'subtractor': 2, 'modulo': 10}
            per_bit = gate_cost.get(g.operator, 3)
            widths = [db.get_signal(op.target).width for op in g.ops if db.get_signal(op.target)]
            w = max(widths) if widths else 8
            saved = (g.num_branches - 1) * per_bit * w
            reduction = max(0, saved - g.num_branches * 3)
            if reduction > 0:
                exprs = [f"br{op.in_case_branch}:{op.expression}" for op in g.ops[:4]]
                opps.append(AreaOpportunity("resource_sharing", f"{g.operator}_on_{g.case_signal}",
                    f"Share {g.operator} across {g.num_branches} case branches ({w}b)",
                    reduction, (reduction / ab.total_gates * 100) if ab.total_gates > 0 else 0,
                    0.85, f"AST: {g.num_branches} exclusive {g.operator}s: {'; '.join(exprs)}"))
    else:
        wide_regs = [s for s in db.get_all_signals() if _sig_type_str(s) == 'reg' and s.width >= 4]
        if len(wide_regs) >= 2:
            reduction = int(ab.total_gates * 0.08 * min(len(wide_regs), 5))
            if reduction > 0:
                opps.append(AreaOpportunity("resource_sharing", "arithmetic_units",
                    f"Potential sharing across {len(wide_regs)} wide registers",
                    reduction, (reduction / ab.total_gates * 100) if ab.total_gates > 0 else 0,
                    0.50, f"Heuristic: {len(wide_regs)} wide regs"))
    return opps


def find_cse(db, ab, ast_data=None):
    opps = []
    if ast_data and ast_data.cse_candidates:
        for c in ast_data.cse_candidates:
            gate_cost = {'adder': 2, 'subtractor': 2, 'multiplier': 8, 'divider': 10}
            per_bit = gate_cost.get(c.operator, 3)
            widths = [db.get_signal(t).width for t in c.targets if db.get_signal(t)]
            w = max(widths) if widths else 8
            reduction = (c.count - 1) * per_bit * w
            if reduction > 0:
                opps.append(AreaOpportunity("cse", c.expression,
                    f"Extract '{c.expression}' ({c.operator}, {c.count}x, {w}b)",
                    reduction, (reduction / ab.total_gates * 100) if ab.total_gates > 0 else 0,
                    0.90, f"AST: '{c.expression}' duplicated {c.count}x in: {c.targets}"))
    else:
        for mname, mod in db.enriched.db.modules.items():
            for ablock in mod.always_blocks:
                reads = set(ablock.signals_read)
                if len(reads) > 4:
                    reduction = int(ab.total_comb * 0.05 * (len(reads) / 10))
                    if reduction > 0:
                        opps.append(AreaOpportunity("cse", mname,
                            f"Potential common expressions ({len(reads)} shared inputs)",
                            reduction, (reduction / ab.total_gates * 100) if ab.total_gates > 0 else 0,
                            0.60, f"Heuristic: {len(reads)} shared signals"))
    return opps[:5]


def find_constant_prop(db, ab):
    consts = [s for s in db.get_all_signals()
              if len(getattr(s, 'drivers', [])) == 0 and not s.is_port and _sig_type_str(s) not in ('input', 'output')]
    if not consts: return []
    reduction = len(consts) * 2
    return [AreaOpportunity("constant_propagation", ",".join(s.name for s in consts[:5]),
        f"Propagate {len(consts)} constant signals", reduction,
        (reduction / ab.total_gates * 100) if ab.total_gates > 0 else 0,
        0.70, f"{len(consts)} non-port signals with no drivers")]


def find_unused_removal(db, ab):
    unused = [s for s in db.get_all_signals()
              if len(getattr(s, 'readers', [])) == 0 and not s.is_port and _sig_type_str(s) not in ('input', 'output')]
    if not unused: return []
    reduction = sum(max(1, s.width) for s in unused)
    return [AreaOpportunity("unused_removal", ",".join(s.name for s in unused[:5]),
        f"Remove {len(unused)} unused internal signals", reduction,
        (reduction / ab.total_gates * 100) if ab.total_gates > 0 else 0,
        0.90, f"{len(unused)} internal signals have no readers")]


def find_logic_min(db, ab):
    opps = []
    for mname, mod in db.enriched.db.modules.items():
        for ablock in mod.always_blocks:
            if not ablock.is_sequential and len(ablock.signals_assigned) > 3:
                reduction = int(ab.total_comb * 0.10)
                opps.append(AreaOpportunity("logic_minimization", mname,
                    f"Minimize combinational logic ({len(ablock.signals_assigned)} outputs)",
                    reduction, (reduction / ab.total_gates * 100) if ab.total_gates > 0 else 0,
                    0.60, "Complex combinational block"))
    return opps[:1]


def find_retiming(db, ab):
    regs = [s for s in db.get_all_signals() if _sig_type_str(s) == 'reg']
    if len(regs) <= 5: return []
    return [AreaOpportunity("retiming", "pipeline", f"Retime {len(regs)} registers", 0, 0.0, 0.50, "Retiming enables better resource sharing")]


class AreaOptimizer:
    def __init__(self, tech_node: TechNode = TechNode.NM_45, verbose=True):
        self.verbose = verbose
        self.analyzer = AreaAnalyzer(tech_node)
        self.ai = get_ai_client()

    def optimize(self, design_path: Path, unified_db=None, synth=None):
        if self.verbose:
            print("      📐 Area: analyzing...", end=" ", flush=True)
        code = design_path.read_text()
        if not synth: synth = run_synthesis(design_path)
        original = self.analyzer.analyze(unified_db, synth)
        before_used_yosys = synth and synth.success and synth.total_cells > 0
        ast_data = analyze_ast(design_path)

        opps = []
        opps.extend(find_resource_sharing(unified_db, original, ast_data))
        opps.extend(find_cse(unified_db, original, ast_data))
        opps.extend(find_constant_prop(unified_db, original))
        opps.extend(find_unused_removal(unified_db, original))
        opps.extend(find_logic_min(unified_db, original))
        opps.extend(find_retiming(unified_db, original))
        opps.sort(key=lambda o: o.reduction_gates, reverse=True)

        if self.verbose:
            src = "yosys" if before_used_yosys else "est"
            print(f"{original.total_gates} gates ({src}), {original.total_um2:.1f}um2, {len(opps)} opps", flush=True)

        optimized_code = code
        applied = []
        synth_after = None
        real_opps = [o for o in opps if o.reduction_gates > 0]

        if self.ai and real_opps:
            # Apply optimizations one at a time on targeted code regions.
            current_code = code
            for opp in real_opps[:4]:
                opt = self._ai_optimize_targeted(current_code, opp)
                if opt and opt != current_code:
                    opt = sanitize_to_verilog2001(opt)
                    ok, errors = compile_check(opt)
                    if ok and self._validate_structural_sanity(code, opt):
                        current_code = opt
                        applied.append({
                            'technique': opp.technique,
                            'target': opp.target,
                            'reduction_gates': opp.reduction_gates,
                        })
                        if self.verbose:
                            print(f"      📐 Applied: {opp.technique} on '{opp.target}'")
                    else:
                        if self.verbose:
                            logger.debug(f"Area opt '{opp.technique}' on '{opp.target}' "
                                         f"failed validation")

            if applied:
                optimized_code = current_code
                with tempfile.NamedTemporaryFile(suffix='.v', mode='w', delete=False) as f:
                    f.write(current_code)
                    opt_path = Path(f.name)
                try:
                    synth_after = run_synthesis(opt_path)
                finally:
                    opt_path.unlink(missing_ok=True)

        # Measure optimized area from actual synthesis — never fabricate numbers
        if applied and synth_after and synth_after.success and synth_after.total_cells > 0:
            # Real measurement: analyze the actual optimized netlist
            opt_area = self.analyzer.analyze(unified_db, synth_after)
        elif applied:
            # Synth didn't produce results — re-run on optimized code
            with tempfile.NamedTemporaryFile(suffix='.v', mode='w', delete=False) as f:
                f.write(optimized_code)
                retry_path = Path(f.name)
            try:
                retry_synth = run_synthesis(retry_path)
                if retry_synth.success and retry_synth.total_cells > 0:
                    synth_after = retry_synth
                    opt_area = self.analyzer.analyze(unified_db, retry_synth)
                else:
                    # Cannot measure — report no change (don't fabricate savings)
                    opt_area = AreaBreakdown(
                        total_um2=original.total_um2, cell_area_um2=original.cell_area_um2,
                        wire_area_um2=original.wire_area_um2, routing_um2=original.routing_um2,
                        total_gates=original.total_gates, total_dff=original.total_dff,
                        total_comb=original.total_comb, gate_equivalents=original.gate_equivalents,
                        tech_node=original.tech_node, cell_counts=dict(original.cell_counts))
            finally:
                retry_path.unlink(missing_ok=True)
        else:
            # No optimizations applied — area unchanged
            opt_area = AreaBreakdown(
                total_um2=original.total_um2, cell_area_um2=original.cell_area_um2,
                wire_area_um2=original.wire_area_um2, routing_um2=original.routing_um2,
                total_gates=original.total_gates, total_dff=original.total_dff,
                total_comb=original.total_comb, gate_equivalents=original.gate_equivalents,
                tech_node=original.tech_node, cell_counts=dict(original.cell_counts))

        red_gates = original.total_gates - opt_area.total_gates
        red_pct = (red_gates / original.total_gates * 100) if original.total_gates > 0 else 0
        red_um2 = original.total_um2 - opt_area.total_um2
        if self.verbose:
            if applied and red_gates > 0:
                print(f"      📐 Area: {original.total_gates}->{opt_area.total_gates} gates (-{red_pct:.0f}%, {len(applied)} applied)")
            else:
                print(f"      📐 Area: {original.total_gates} gates (no reduction)")

        compile_ok = (optimized_code != code) and bool(applied)
        return AreaResult(
            original_area=original, optimized_area=opt_area,
            original_code=code, optimized_code=optimized_code,
            reduction_gates=max(0, red_gates), reduction_pct=max(0, red_pct), reduction_um2=max(0, red_um2),
            opportunities=opps, applied=applied, synth_before=synth, synth_after=synth_after,
            compile_ok=compile_ok if applied else True)

    def _validate_structural_sanity(self, original_code: str, optimized_code: str) -> bool:
        """
        Pre-filter: reject obviously broken AI output before running FEC.
        This is NOT an equivalence check — FEC in the Stage 3 orchestrator
        is the actual hard gate. This only catches gross structural damage.
        """
        def extract_module_info(code):
            m = re.search(r'module\s+(\w+)', code)
            name = m.group(1) if m else ""
            ports = set(re.findall(r'(?:input|output|inout)\s+(?:reg\s+)?(?:\[[\d:]+\]\s*)?(\w+)', code))
            has_endmodule = 'endmodule' in code
            return name, ports, has_endmodule
        orig_name, orig_ports, _ = extract_module_info(original_code)
        opt_name, opt_ports, opt_has_end = extract_module_info(optimized_code)
        # Module name must match
        if orig_name != opt_name:
            return False
        # All original ports must be preserved
        if not orig_ports.issubset(opt_ports):
            return False
        # Must have endmodule
        if not opt_has_end:
            return False
        return True

    def _extract_module_containing_signal(self, code: str, signal_name: str) -> tuple:
        """
        Extract the module containing the target signal.
        If the target IS a module name, extract that module directly.
        Uses line-based module splitting to handle real-world Verilog.
        """
        from agents.stage3_optimization.power_optimizer import _split_modules
        modules = _split_modules(code)

        # First: check if the target is a module name
        for mod_code, mod_name, start, end in modules:
            if mod_name == signal_name:
                return mod_code, mod_name, start, end

        # Second: match by signal declaration or assignment
        sig_pattern = re.compile(
            r'(?:input|output|inout|wire|reg|localparam|parameter)\s+.*?\b'
            + re.escape(signal_name) + r'\b'
            r'|\b' + re.escape(signal_name) + r'\s*<=\s*'
            r'|\b' + re.escape(signal_name) + r'\s*=\s*',
        )
        for mod_code, mod_name, start, end in modules:
            if sig_pattern.search(mod_code):
                return mod_code, mod_name, start, end

        # Fallback: word-boundary match in body
        word_pattern = re.compile(r'\b' + re.escape(signal_name) + r'\b')
        for mod_code, mod_name, start, end in modules:
            if word_pattern.search(mod_code):
                return mod_code, mod_name, start, end

        return None, None, -1, -1

    def _ai_optimize_targeted(self, code: str, opp: AreaOpportunity) -> Optional[str]:
        """
        Apply a SINGLE area optimization to a SINGLE module.
        Extracts the target module, sends it with the specific
        optimization instruction, splices the result back.
        """
        if not self.ai:
            return None

        # Extract the module containing the target
        module_code, module_name, start, end = self._extract_module_containing_signal(
            code, opp.target)

        if module_code is None:
            logger.debug(f"Could not find module containing '{opp.target}'")
            return None

        prompt = f"""You are an expert RTL area optimization engineer.
Apply exactly ONE optimization to this Verilog module:

OPTIMIZATION: {opp.technique} — {opp.description}
REASONING: {opp.reasoning}
TARGET: {opp.target}

MODULE TO OPTIMIZE:
```verilog
{module_code}
```

RULES:
1. Output ONLY the complete optimized module (from 'module' to 'endmodule'). No explanations.
2. Apply ONLY the single optimization described above. Do not change anything else.
3. Preserve the EXACT module name and port list — do NOT add, remove, or rename ports.
4. Maintain functional equivalence — same behavior for all inputs.
5. Add a comment like "// AREA OPT: {opp.technique}" at each changed line.
6. Must be syntactically valid Verilog-2001.
7. Do NOT use SystemVerilog constructs (no logic, always_ff, always_comb, ++, enum, etc).

Output the optimized module:"""

        try:
            response = self.ai.messages.create(
                model=AI_MODEL,
                max_tokens=AI_TOKENS_CODE_GEN,
                messages=[{"role": "user", "content": prompt}],
            )
            optimized_module = extract_verilog_from_response(response.content[0].text)

            if not optimized_module or 'module' not in optimized_module:
                return None

            optimized_module = sanitize_to_verilog2001(optimized_module)

            # Verify module name wasn't changed
            m = re.search(r'module\s+(\w+)', optimized_module)
            if not m or m.group(1) != module_name:
                logger.debug(f"Module name changed — rejecting")
                return None

            # Splice back
            if not optimized_module.endswith('\n'):
                optimized_module += '\n'
            return code[:start] + optimized_module + code[end:]

        except Exception as e:
            logger.debug(f"Area AI optimization failed for {opp.target}: {e}")
            return None
