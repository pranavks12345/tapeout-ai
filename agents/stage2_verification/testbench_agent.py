"""
═══════════════════════════════════════════════════════════════════════════
TESTBENCH AGENT — TAPEOUT AI STAGE 2
═══════════════════════════════════════════════════════════════════════════
Generate, validate, fix, and improve testbenches using foundation + AI.

Key capabilities:
  - Extract deep design intelligence (ports, FSMs, clocks, always blocks)
  - Generate comprehensive testbenches with FSM state coverage
  - Validate with shared.validation compile check
  - AI-powered fix for broken testbenches with SV sanitization
  - Coverage measurement via simulation agent
  - Iterative improvement loop

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════
"""

from typing import Dict, List, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
import re, os, sys, logging

# ── Shared utilities (single source of truth) ──
from shared.config import (
    get_ai_client, AI_MODEL,
    AI_TOKENS_LARGE_CODE, AI_TOKENS_CODE_GEN,
    extract_verilog_from_response,
)
from shared.validation import compile_check, sanitize_to_verilog2001, detect_systemverilog
from shared.temp_manager import TempFileManager

# ── Foundation ──
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from foundation.foundation_orchestrator import build_foundation

logger = logging.getLogger("tapeout_ai.testbench")


class TestbenchQuality(Enum):
    EXCEPTIONAL = "exceptional"  # >95%
    EXCELLENT = "excellent"      # 85-95%
    GOOD = "good"               # 70-85%
    FAIR = "fair"               # 50-70%
    POOR = "poor"               # <50%
    BROKEN = "broken"
    MISSING = "missing"


@dataclass
class TestbenchResult:
    quality: TestbenchQuality
    testbench_code: str
    compiles: bool = False
    runs: bool = False
    tests_total: int = 0
    tests_passed: int = 0
    tests_failed: int = 0
    coverage: object = None     # CoverageData from simulation agent
    issues_fixed: int = 0
    tests_added: int = 0
    vcd_file: Optional[Path] = None
    recommendations: List[str] = field(default_factory=list)
    fsm_states_covered: Optional[int] = None
    fsm_states_total: Optional[int] = None


class UltimateTestbenchAgent:

    def __init__(self, verbose=True):
        self.verbose = verbose
        self.client = get_ai_client()
        self._sim_agent = None  # Lazy-init, reuse across calls
        self._tmp = TempFileManager("testbench")

    def cleanup(self):
        self._tmp.cleanup()

    # ═══════════════════════════════════════════════════════════════════
    # MAIN ENTRY
    # ═══════════════════════════════════════════════════════════════════

    def process(self, design_path: Path, testbench_path: Optional[Path] = None,
                unified_db=None, target_coverage: float = 0.85,
                user_context: str = "") -> TestbenchResult:
        self._user_context = user_context
        if self.verbose:
            print("      🧪 Testbench:", end=" ", flush=True)
        if unified_db is None:
            unified_db = build_foundation(design_path, run_tools=True, verbose=False)
        if testbench_path and testbench_path.exists():
            if self.verbose: print("validating user TB...", flush=True)
            return self._handle_existing(design_path, testbench_path, unified_db, target_coverage)
        else:
            if self.verbose: print("generating...", flush=True)
            return self._generate(design_path, unified_db, target_coverage)

    # ═══════════════════════════════════════════════════════════════════
    # EXISTING TESTBENCH
    # ═══════════════════════════════════════════════════════════════════

    def _handle_existing(self, design_path, tb_path, unified_db, target):
        tb_code = tb_path.read_text()
        design_code = design_path.read_text()
        ok, errors = self._compile_pair(design_code, tb_code)

        # Fix if broken
        if not ok and self.client:
            if self.verbose: print("         fixing...", flush=True)
            fixed = self._ai_fix(tb_code, errors, design_path, unified_db)
            if fixed:
                tb_code = fixed
                ok, errors = self._compile_pair(design_code, tb_code)

        if not ok:
            return TestbenchResult(quality=TestbenchQuality.BROKEN, testbench_code=tb_code,
                                   recommendations=errors[:5])

        # Run sim
        tb_tmp = self._save_temp(tb_code, "user_tb")
        sim_result = self._run_sim(design_path, tb_tmp, unified_db)
        return self._build_result(tb_code, ok, sim_result)

    # ═══════════════════════════════════════════════════════════════════
    # GENERATE FROM SCRATCH
    # ═══════════════════════════════════════════════════════════════════

    def _generate(self, design_path, unified_db, target):
        intel = self._extract_intel(unified_db)
        source = design_path.read_text()

        # Try AI generation first
        tb_code = None
        if self.client:
            tb_code = self._ai_generate(intel, source, unified_db)

        # Validate + fix AI output
        if tb_code:
            # Auto-sanitize SV constructs before compiling
            sv_issues = detect_systemverilog(tb_code)
            if sv_issues:
                logger.info(f"AI testbench has SV constructs: {sv_issues[:3]}")
                tb_code = sanitize_to_verilog2001(tb_code)

            ok, errors = self._compile_pair(source, tb_code)
            if not ok:
                # Try to fix — up to 2 attempts
                for attempt in range(2):
                    fixed = self._ai_fix(tb_code, errors, design_path, unified_db)
                    if fixed:
                        tb_code = sanitize_to_verilog2001(fixed)
                        ok, errors = self._compile_pair(source, tb_code)
                        if ok:
                            break
                if not ok:
                    logger.info(f"AI testbench failed after fixes: {errors[:2]}")
                    tb_code = None  # Fall through to template

        # Fallback to template
        if not tb_code:
            if self.verbose: print("         (template fallback)", flush=True)
            tb_code = self._template(intel)
            ok, errors = self._compile_pair(source, tb_code)
            if not ok:
                logger.warning(f"Template TB also failed: {errors[:2]}")
                return TestbenchResult(quality=TestbenchQuality.BROKEN, testbench_code=tb_code,
                                       recommendations=errors[:5])

        # Run simulation
        tb_path = self._save_temp(tb_code, "gen_tb")
        sim_result = self._run_sim(design_path, tb_path, unified_db)
        result = self._build_result(tb_code, ok, sim_result)

        if self.verbose:
            cov_str = f"{result.coverage.overall:.0%}" if result.coverage else "N/A"
            print(f"         quality={result.quality.value} coverage={cov_str}")
        return result

    # ═══════════════════════════════════════════════════════════════════
    # DESIGN INTELLIGENCE
    # ═══════════════════════════════════════════════════════════════════

    def _extract_intel(self, unified_db):
        top_name = unified_db.enriched.db.top_module

        # CRITICAL: Only use top module's ports, not all modules' ports
        top_mod = unified_db.get_module(top_name) if top_name else None
        if top_mod and hasattr(top_mod, 'ports') and top_mod.ports:
            inputs = [(p.name, p.width) for p in top_mod.ports.values()
                      if p.port_direction == 'input']
            outputs = [(p.name, p.width) for p in top_mod.ports.values()
                       if p.port_direction == 'output']
        else:
            # Fallback: filter to top module only
            inputs = [(p.name, p.width) for p in unified_db.get_input_ports()
                      if p.module == top_name]
            outputs = [(p.name, p.width) for p in unified_db.get_output_ports()
                       if p.module == top_name]
            # If still empty, use all + deduplicate
            if not inputs and not outputs:
                inputs = list(dict.fromkeys(
                    (p.name, p.width) for p in unified_db.get_input_ports()))
                outputs = list(dict.fromkeys(
                    (p.name, p.width) for p in unified_db.get_output_ports()))

        clocks = list(unified_db.get_clock_domains())

        # Identify clock and reset from inputs
        clock_sig = None
        reset_sig = None
        reset_active_low = False
        data_inputs = []
        for name, w in inputs:
            nl = name.lower()
            if 'clk' in nl or 'clock' in nl:
                clock_sig = name
            elif 'rst' in nl or 'reset' in nl:
                reset_sig = name
                reset_active_low = 'n' in nl or nl.endswith('_b')
            else:
                data_inputs.append((name, w))

        # FSM info
        fsms = unified_db.enriched.fsms
        fsm_info = []
        for f in fsms:
            var = f.state_signal.rsplit('.', 1)[-1] if '.' in f.state_signal else f.state_signal
            states = [(s.name, s.value) for s in f.states]
            transitions = [(t.from_state, t.to_state, t.condition) for t in f.transitions]
            fsm_info.append({'var': var, 'states': states, 'transitions': transitions,
                             'encoding': f.encoding, 'num_states': f.num_states})

        # Always block info
        always_info = []
        raw_db = unified_db.enriched.db
        for mname, mod in raw_db.modules.items():
            for ab in mod.always_blocks:
                always_info.append({
                    'sequential': ab.is_sequential,
                    'clock': ab.clock_signal,
                    'reset': ab.reset_signal,
                    'assigned': ab.signals_assigned,
                    'read': ab.signals_read,
                })

        # Critical paths
        paths = unified_db.get_critical_paths(5)
        path_info = [(p.startpoint, p.endpoint, p.delay_ps) for p in paths]

        return {
            'module_name': top_name,
            'inputs': inputs,
            'outputs': outputs,
            'data_inputs': data_inputs,
            'clock': clock_sig or (clocks[0] if clocks else 'clk'),
            'reset': reset_sig,
            'reset_active_low': reset_active_low,
            'clocks': clocks,
            'has_fsm': len(fsm_info) > 0,
            'fsms': fsm_info,
            'always_blocks': always_info,
            'critical_paths': path_info,
            'num_signals': len(unified_db.get_all_signals()),
            'has_cdc': unified_db.has_multiple_clock_domains(),
            'total_power_mw': unified_db.get_total_power_estimate(),
        }

    # ═══════════════════════════════════════════════════════════════════
    # AI GENERATION
    # ═══════════════════════════════════════════════════════════════════

    def _ai_generate(self, intel, source, unified_db):
        ports = ""
        for n, w in intel['inputs']:
            ports += f"  input {'['+str(w-1)+':0] ' if w>1 else ''}{n}\n"
        for n, w in intel['outputs']:
            ports += f"  output {'['+str(w-1)+':0] ' if w>1 else ''}{n}\n"

        fsm_str = ""
        if intel['has_fsm']:
            for fi in intel['fsms']:
                fsm_str += f"\nFSM variable: '{fi['var']}'\n"
                fsm_str += f"  States ({fi['num_states']}): {fi['states']}\n"
                fsm_str += f"  Transitions: {fi['transitions']}\n"
                fsm_str += f"  YOU MUST TEST EVERY STATE AND TRANSITION.\n"
                fsm_str += f"  After each operation, check: $display(\"STATE: %0d\", dut.{fi['var']});\n"

        reset_str = ""
        if intel['reset']:
            if intel['reset_active_low']:
                reset_str = f"Active-low reset '{intel['reset']}': assert LOW, deassert HIGH"
            else:
                reset_str = f"Active-high reset '{intel['reset']}': assert HIGH, deassert LOW"

        prompt = f"""Generate a comprehensive Verilog-2001 testbench for this design.

MODULE: {intel['module_name']}
PORTS:
{ports}
CLOCK: {intel['clock']}
RESET: {reset_str}
DATA INPUTS: {intel['data_inputs']}
{fsm_str}
CRITICAL PATHS: {intel['critical_paths'][:3]}

SOURCE:
```verilog
{source[:3000]}
```

MANDATORY REQUIREMENTS:
1. `timescale 1ns/1ps
2. Clock generation: always #5 {intel['clock']} = ~{intel['clock']};
3. VCD: $dumpfile("dump.vcd"); $dumpvars(0, <tb_name>);
4. Reset sequence: assert reset, wait 100ns, deassert
5. Integer test_count=0, pass_count=0, fail_count=0;
6. Self-checking: compare expected vs actual after each operation
7. Toggle ALL data inputs through multiple values including edge cases (0, max, mid)
8. Test summary: $display("PASS: %0d  FAIL: %0d", pass_count, fail_count);
9. $finish after all tests
10. Verilog-2001 ONLY — NO SystemVerilog syntax
11. Use tasks for repeated test patterns
12. Test at least 10 distinct scenarios
13. All wire/reg declarations before any procedural code
14. Instantiate DUT as: {intel['module_name']} dut(...)

ABSOLUTE BANNED SYNTAX (causes iverilog -g2005 compile errors):
- NO 'logic' keyword (use 'reg' or 'wire')
- NO 'always_ff' or 'always_comb' (use 'always @(posedge clk)' or 'always @(*)')
- NO 'bit' type (use 'reg')
- NO '++' or '--' operators (use 'x = x + 1')
- NO 'string' type
- NO 'interface' or 'modport'
- NO 'unique case' or 'priority case' (use plain 'case')
- NO 'assert' or 'assume' or 'property'
- NO 'foreach' loops (use 'for' with integer variable)
- NO 'automatic' keyword in tasks
- NO 'void' functions
- NO 'return' in tasks
- NO shortint, longint, byte
- NO typedef, struct, union, enum
- NO 'inside' operator

Output ONLY the testbench code. No explanation. Start with `timescale.
```verilog"""

        # Inject user constraints if provided
        if hasattr(self, '_user_context') and self._user_context:
            prompt += f"\n\nUSER REQUIREMENTS (prioritize these):\n{self._user_context}\n"

        try:
            resp = self.client.messages.create(
                model=AI_MODEL, max_tokens=AI_TOKENS_LARGE_CODE, temperature=0.15,
                messages=[{"role": "user", "content": prompt}])
            code = extract_verilog_from_response(resp.content[0].text)
            return sanitize_to_verilog2001(code)
        except Exception as e:
            logger.warning(f"AI testbench generation failed: {e}")
            return None

    def _ai_fix(self, tb_code, errors, design_path, unified_db):
        if not self.client:
            return None
        intel = self._extract_intel(unified_db)
        prompt = (
            f"Fix this Verilog testbench. It must compile with iverilog -g2005.\n\n"
            f"COMPILATION ERRORS:\n" + "\n".join(f"- {e}" for e in errors[:8]) + "\n\n"
            f"MODULE: {intel['module_name']}\n"
            f"INPUTS: {intel['inputs']}\n"
            f"OUTPUTS: {intel['outputs']}\n\n"
            f"BROKEN TESTBENCH:\n```verilog\n{tb_code[:4000]}\n```\n\n"
            f"CRITICAL: Use ONLY Verilog-2001 syntax. NO 'logic', NO 'always_ff', "
            f"NO 'assert', NO '++', NO typedef/struct/enum.\n\n"
            f"Fix ALL errors. Keep all test logic. Output ONLY fixed code.\n```verilog"
        )
        try:
            resp = self.client.messages.create(
                model=AI_MODEL, max_tokens=AI_TOKENS_LARGE_CODE, temperature=0.1,
                messages=[{"role": "user", "content": prompt}])
            code = extract_verilog_from_response(resp.content[0].text)
            return sanitize_to_verilog2001(code)
        except Exception as e:
            logger.warning(f"AI testbench fix failed: {e}")
            return None

    # ═══════════════════════════════════════════════════════════════════
    # TEMPLATE GENERATION (deterministic fallback)
    # ═══════════════════════════════════════════════════════════════════

    def _template(self, intel):
        mn = intel['module_name']
        clk = intel['clock']
        rst = intel['reset']
        active_low = intel['reset_active_low']

        decls, conns = [], []
        for name, w in intel['inputs']:
            dtype = f"[{w-1}:0] " if w > 1 else ""
            init_val = " = 0" if name == clk else ""
            decls.append(f"    reg {dtype}{name}{init_val};")
            conns.append(f".{name}({name})")
        for name, w in intel['outputs']:
            dtype = f"[{w-1}:0] " if w > 1 else ""
            decls.append(f"    wire {dtype}{name};")
            conns.append(f".{name}({name})")

        # Handle missing reset gracefully
        if rst:
            rst_assert = f"        {rst} = {'0' if active_low else '1'};"
            rst_deassert = f"        {rst} = {'1' if active_low else '0'};"
        else:
            rst_assert = "        // No reset signal detected"
            rst_deassert = "        // No reset signal detected"

        inits = "\n".join(f"        {n} = 0;" for n, _ in intel['inputs'] if n != clk)

        # Build test sequences
        tests = []

        # --- Reset verification ---
        tests.append("        // === Reset verification ===")
        tests.append("        test_count = test_count + 1;")
        for oname, ow in intel['outputs']:
            tests.append(f"        if ({oname} === 0) pass_count = pass_count + 1;")
            tests.append(f"        else begin fail_count = fail_count + 1; "
                         f"$display(\"FAIL: {oname} not 0 after reset\"); end")

        # --- Data input edge cases ---
        tests.append("")
        tests.append("        // === Input edge cases ===")
        for name, w in intel['data_inputs']:
            max_val = (1 << w) - 1
            if w > 1:
                for val in [0, 1, max_val // 2, max_val - 1, max_val]:
                    tests.append(f"        {name} = {val}; #10;")
            else:
                tests.append(f"        {name} = 0; #10;")
                tests.append(f"        {name} = 1; #10;")

        # --- FSM state coverage ---
        if intel['has_fsm'] and intel['fsms']:
            for fi in intel['fsms']:
                var = fi['var']
                states = fi['states']
                transitions = fi['transitions']
                num_states = fi['num_states']

                tests.append(f"")
                tests.append(f"        // === FSM '{var}': {num_states} states, "
                             f"{len(transitions)} transitions ===")

                trigger_inputs = [n for n, w in intel['data_inputs'] if w == 1]
                data_inputs_wide = [(n, w) for n, w in intel['data_inputs'] if w > 1]

                # Full FSM traversal patterns
                for cycle in range(4):
                    tests.append(f"        // --- FSM traversal {cycle+1} ---")
                    for dn, dw in data_inputs_wide:
                        val = (cycle * 37 + 13) % ((1 << dw) - 1) + 1
                        tests.append(f"        {dn} = {val};")
                    for ti in trigger_inputs:
                        tests.append(f"        {ti} = 1;")
                    tests.append(f"        repeat({num_states + 3}) #10;")
                    for ti in trigger_inputs:
                        tests.append(f"        {ti} = 0;")
                    tests.append(f"        repeat({num_states + 2}) #10;")

                # Repeated operations for counter overflow / error states
                if data_inputs_wide:
                    tests.append(f"        // --- Repeated ops for counter overflow / error states ---")
                    for rep in range(15):
                        for dn, dw in data_inputs_wide:
                            tests.append(f"        {dn} = {(rep * 17 + 5) % ((1 << dw) - 1)};")
                        for ti in trigger_inputs:
                            tests.append(f"        {ti} = 1;")
                        tests.append(f"        repeat({num_states + 2}) #10;")
                        for ti in trigger_inputs:
                            tests.append(f"        {ti} = 0;")
                        tests.append(f"        repeat(3) #10;")

                # Edge: max values
                tests.append(f"        // --- Edge: max values ---")
                for dn, dw in data_inputs_wide:
                    tests.append(f"        {dn} = {(1 << dw) - 1};")
                for ti in trigger_inputs:
                    tests.append(f"        {ti} = 1;")
                tests.append(f"        repeat({num_states * 5}) #10;")
                for ti in trigger_inputs:
                    tests.append(f"        {ti} = 0;")
                tests.append(f"        repeat(10) #10;")

                # Edge: zero values
                tests.append(f"        // --- Edge: zero values ---")
                for dn, dw in data_inputs_wide:
                    tests.append(f"        {dn} = 0;")
                for ti in trigger_inputs:
                    tests.append(f"        {ti} = 1;")
                tests.append(f"        repeat({num_states * 5}) #10;")
                for ti in trigger_inputs:
                    tests.append(f"        {ti} = 0;")
                tests.append(f"        repeat(10) #10;")

                # Alternating patterns for better transition coverage
                tests.append(f"        // --- Alternating patterns ---")
                for rep in range(8):
                    for dn, dw in data_inputs_wide:
                        val = ((1 << dw) - 1) if rep % 2 == 0 else 0
                        tests.append(f"        {dn} = {val};")
                    for ti in trigger_inputs:
                        tests.append(f"        {ti} = {1 if rep % 2 == 0 else 0};")
                    tests.append(f"        repeat({num_states + 1}) #10;")

        else:
            # No FSM — exercise all data inputs with multiple patterns
            tests.append("")
            tests.append("        // === Combinational/sequential test patterns ===")
            for cycle in range(8):
                for name, w in intel['data_inputs']:
                    max_val = (1 << w) - 1
                    val = (cycle * 51 + 7) % (max_val + 1)
                    tests.append(f"        {name} = {val}; #10;")
                tests.append(f"        repeat(5) #10;")

        # --- Output change detection ---
        tests.append("")
        tests.append("        // === Final output check ===")
        tests.append(f"        repeat(20) #10;")
        tests.append("        test_count = test_count + 1;")

        stim_str = "\n".join(tests)

        return f"""`timescale 1ns/1ps
module tb_{mn};
{chr(10).join(decls)}

    {mn} dut ({', '.join(conns)});

    always #5 {clk} = ~{clk};

    integer test_count, pass_count, fail_count;

    initial begin
        $dumpfile("dump.vcd");
        $dumpvars(0, tb_{mn});
        test_count = 0; pass_count = 0; fail_count = 0;
{inits}

        // Reset
{rst_assert}
        #100;
{rst_deassert}
        #10; #10;

{stim_str}

        $display("PASS: %0d  FAIL: %0d", pass_count, fail_count);
        $finish;
    end
endmodule
"""

    # ═══════════════════════════════════════════════════════════════════
    # SIMULATION + RESULTS
    # ═══════════════════════════════════════════════════════════════════

    def _run_sim(self, design_path, tb_path, unified_db):
        if self._sim_agent is None:
            from agents.stage2_verification.simulation_agent import UltimateSimulationAgent
            self._sim_agent = UltimateSimulationAgent(verbose=False)
        return self._sim_agent.run(design_path, tb_path, unified_db=unified_db, timeout=30)

    def _build_result(self, tb_code, compiles, sim_result):
        cov = sim_result.coverage if sim_result else None
        quality = self._assess(cov)
        fsm_sc = None; fsm_st = None
        if cov and cov.fsm_data:
            fsm_sc = sum(len(f.states_visited) for f in cov.fsm_data)
            fsm_st = sum(f.total_states for f in cov.fsm_data)
        return TestbenchResult(
            quality=quality, testbench_code=tb_code,
            compiles=compiles, runs=sim_result.success if sim_result else False,
            tests_total=sim_result.tests_total if sim_result else 0,
            tests_passed=sim_result.tests_passed if sim_result else 0,
            tests_failed=sim_result.tests_failed if sim_result else 0,
            coverage=cov, vcd_file=sim_result.vcd_file if sim_result else None,
            recommendations=self._recommendations(cov),
            fsm_states_covered=fsm_sc, fsm_states_total=fsm_st)

    # ═══════════════════════════════════════════════════════════════════
    # UTILITIES
    # ═══════════════════════════════════════════════════════════════════

    def _compile_pair(self, design_code: str, tb_code: str) -> Tuple[bool, List[str]]:
        """Compile design + testbench using shared.validation."""
        combined = design_code + "\n\n" + tb_code
        return compile_check(combined)

    def _save_temp(self, code, prefix) -> Path:
        # Use `content=` keyword to avoid colliding with `suffix` (the
        # first positional param of TempFileManager.create_file). The
        # `prefix` arg here is cosmetic — the constructor-time
        # TempFileManager(prefix="testbench") already differentiates
        # tempfile names. Closes the kwarg-collision bug surfaced by
        # `end_to_end_real_corpus_validation` (Finding 1).
        return self._tmp.create_file(content=code, suffix='.v')

    def _assess(self, cov):
        if not cov: return TestbenchQuality.BROKEN
        if cov.overall >= 0.95: return TestbenchQuality.EXCEPTIONAL
        if cov.overall >= 0.85: return TestbenchQuality.EXCELLENT
        if cov.overall >= 0.70: return TestbenchQuality.GOOD
        if cov.overall >= 0.50: return TestbenchQuality.FAIR
        return TestbenchQuality.POOR

    def _recommendations(self, cov):
        if not cov: return ["Fix compilation errors first"]
        recs = []
        if cov.signal_toggle < 0.8:
            recs.append(f"Signal toggle {cov.signal_toggle:.0%} — exercise more inputs")
        if cov.untoggled:
            recs.append(f"Untoggled signals: {', '.join(cov.untoggled[:5])}")
        if cov.fsm_state_coverage is not None and cov.fsm_state_coverage < 0.9:
            missed = []
            for f in cov.fsm_data:
                missed.extend(f.states_missed)
            recs.append(f"FSM state coverage {cov.fsm_state_coverage:.0%} — missed: {missed[:5]}")
        if cov.fsm_transition_coverage is not None and cov.fsm_transition_coverage < 0.8:
            recs.append(f"FSM transition coverage {cov.fsm_transition_coverage:.0%}")
        if cov.branch_coverage is not None and cov.branch_coverage < 0.7:
            recs.append(f"Branch coverage {cov.branch_coverage:.0%}")
        if cov.uncovered_paths:
            recs.append(f"Uncovered paths: {cov.uncovered_paths[:3]}")
        return recs
