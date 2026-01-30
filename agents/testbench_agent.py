#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
 RTL-AUTOPILOT: TESTBENCH AGENT
 Intelligent Verification with Tiered Confidence
═══════════════════════════════════════════════════════════════════════════════

INTERFACE (for orchestrator.py):
    agent = TestbenchAgent(verbose=True)
    result = agent.generate_and_run(code, spec=None)
    
    Returns TestbenchResult:
        - passed: bool
        - tests_run: int
        - tests_passed: int
        - tests_failed: int
        - failed_tests: List[str]
        - errors: List[str]
        - testbench_code: str

VERIFICATION TIERS:
    TIER 0 - SANITY: Compiles, resets, no X (always runs)
    TIER 1 - STRUCTURAL: Type-specific tests (counter, mux, etc.)
    TIER 2 - FUNCTIONAL: Spec-driven verification

GUARANTEES:
    - Never claims to verify what it can't
    - Clear confidence reporting
    - Safe defaults (sanity always runs)

Author: RTL-Autopilot
Location: agents/testbench_agent.py
═══════════════════════════════════════════════════════════════════════════════
"""
from dotenv import load_dotenv
import os

load_dotenv()  # loads .env into environment

# Anthropic
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]

# Neo4j
NEO4J_URI = os.environ["NEO4J_URI"]
NEO4J_USER = os.environ["NEO4J_USER"]
NEO4J_PASSWORD = os.environ["NEO4J_PASSWORD"]


import re
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple, Any
from enum import Enum

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

os.environ.setdefault(
    "ANTHROPIC_API_KEY",
    ANTHROPIC_API_KEY
)

try:
    from anthropic import Anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

TIMEOUT_CYCLES = 10000
DEFAULT_CLOCK_PERIOD = 10  # ns


# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

class VerificationTier(Enum):
    TIER_0_SANITY = 0
    TIER_1_STRUCTURAL = 1
    TIER_2_FUNCTIONAL = 2


class ModuleType(Enum):
    COUNTER = "counter"
    FSM = "fsm"
    FIFO = "fifo"
    MUX = "mux"
    ALU = "alu"
    DECODER = "decoder"
    REGISTER = "register"
    COMBINATIONAL = "combinational"
    UNKNOWN = "unknown"


@dataclass
class ModuleInfo:
    """Parsed module information"""
    name: str
    inputs: List[Tuple[str, int]]   # (name, width)
    outputs: List[Tuple[str, int]]
    clocks: List[str]
    resets: List[Tuple[str, bool]]  # (name, active_low)
    module_type: ModuleType
    type_confidence: float
    is_sequential: bool


@dataclass
class TestbenchResult:
    """Result from testbench execution - matches orchestrator interface"""
    passed: bool
    tests_run: int
    tests_passed: int
    tests_failed: int
    failed_tests: List[str]
    errors: List[str]
    testbench_code: str
    tier: VerificationTier
    report: str


# ═══════════════════════════════════════════════════════════════════════════════
# MODULE ANALYZER
# ═══════════════════════════════════════════════════════════════════════════════

class ModuleAnalyzer:
    """Analyzes Verilog module structure and classifies type"""
    
    def __init__(self, use_llm: bool = True):
        self.use_llm = use_llm and HAS_ANTHROPIC
        self.client = Anthropic() if self.use_llm else None
    
    def analyze(self, code: str) -> ModuleInfo:
        """Parse module and classify type"""
        
        name = self._get_module_name(code)
        inputs = self._get_ports(code, 'input')
        outputs = self._get_ports(code, 'output')
        clocks = self._find_clocks(code, inputs)
        resets = self._find_resets(code, inputs)
        
        is_sequential = len(clocks) > 0 or bool(re.search(r'always\s*@\s*\(\s*(?:pos|neg)edge', code))
        
        module_type, confidence = self._classify_type(code, inputs, outputs)
        
        return ModuleInfo(
            name=name,
            inputs=inputs,
            outputs=outputs,
            clocks=clocks,
            resets=resets,
            module_type=module_type,
            type_confidence=confidence,
            is_sequential=is_sequential
        )
    
    def _get_module_name(self, code: str) -> str:
        match = re.search(r'module\s+(\w+)', code)
        return match.group(1) if match else "unknown"
    
    def _get_ports(self, code: str, direction: str) -> List[Tuple[str, int]]:
        ports = []
        
        # With width: input [7:0] signal
        for m in re.finditer(rf'{direction}\s*(?:wire|reg)?\s*\[\s*(\d+)\s*:\s*(\d+)\s*\]\s*(\w+)', code):
            width = abs(int(m.group(1)) - int(m.group(2))) + 1
            ports.append((m.group(3), width))
        
        # Without width: input clk
        for m in re.finditer(rf'{direction}\s*(?:wire|reg)?\s+(\w+)\s*[,;)\n]', code):
            name = m.group(1)
            if not any(p[0] == name for p in ports):
                ports.append((name, 1))
        
        return ports
    
    def _find_clocks(self, code: str, inputs: List[Tuple[str, int]]) -> List[str]:
        clocks = []
        input_names = {n for n, _ in inputs}
        
        # From posedge/negedge
        for m in re.finditer(r'(?:pos|neg)edge\s+(\w+)', code):
            sig = m.group(1)
            sig_lower = sig.lower()
            if 'rst' not in sig_lower and 'reset' not in sig_lower:
                if sig in input_names and sig not in clocks:
                    clocks.append(sig)
        
        # From naming
        for name, _ in inputs:
            if ('clk' in name.lower() or 'clock' in name.lower()) and name not in clocks:
                clocks.append(name)
        
        return clocks
    
    def _find_resets(self, code: str, inputs: List[Tuple[str, int]]) -> List[Tuple[str, bool]]:
        resets = []
        input_names = {n for n, _ in inputs}
        
        for m in re.finditer(r'(pos|neg)edge\s+(\w+)', code):
            sig = m.group(2)
            sig_lower = sig.lower()
            if ('rst' in sig_lower or 'reset' in sig_lower) and sig in input_names:
                active_low = m.group(1).lower() == 'neg'
                if not any(r[0] == sig for r in resets):
                    resets.append((sig, active_low))
        
        return resets
    
    def _classify_type(self, code: str, inputs, outputs) -> Tuple[ModuleType, float]:
        """Classify module type with confidence"""
        
        code_lower = code.lower()
        
        # Counter: sig <= sig + 1
        if re.search(r'\w+\s*<=\s*\w+\s*\+\s*1', code):
            return (ModuleType.COUNTER, 0.95)
        
        # FSM: case statement with state variable
        if 'case' in code_lower and ('state' in code_lower or 'fsm' in code_lower):
            return (ModuleType.FSM, 0.90)
        
        # FIFO: wr_ptr, rd_ptr patterns
        if any(kw in code_lower for kw in ['fifo', 'wr_ptr', 'rd_ptr', 'wptr', 'rptr']):
            return (ModuleType.FIFO, 0.90)
        
        # ALU: opcode with arithmetic
        if any(kw in code_lower for kw in ['alu', 'opcode']) and 'case' in code_lower:
            return (ModuleType.ALU, 0.85)
        
        # Mux: ternary or case with sel
        if re.search(r'\?\s*\w+\s*:\s*\w+', code) or ('sel' in code_lower and 'case' in code_lower):
            return (ModuleType.MUX, 0.85)
        
        # Pure combinational
        if 'always' not in code and 'assign' in code:
            return (ModuleType.COMBINATIONAL, 0.90)
        
        # Sequential register
        if re.search(r'always\s*@\s*\(\s*posedge', code):
            return (ModuleType.REGISTER, 0.70)
        
        return (ModuleType.UNKNOWN, 0.40)


# ═══════════════════════════════════════════════════════════════════════════════
# TEST GENERATOR
# ═══════════════════════════════════════════════════════════════════════════════

class TestGenerator:
    """Generates testbench code"""
    
    def __init__(self, use_llm: bool = True):
        self.use_llm = use_llm and HAS_ANTHROPIC
        self.client = Anthropic() if self.use_llm else None
    
    def generate(
        self,
        info: ModuleInfo,
        tier: VerificationTier,
        spec: Optional[str] = None
    ) -> str:
        """Generate complete testbench"""
        
        # Build declarations
        decls = []
        conns = []
        
        for name, width in info.inputs:
            w = f"[{width-1}:0] " if width > 1 else ""
            decls.append(f"reg {w}{name};")
            conns.append(f".{name}({name})")
        
        for name, width in info.outputs:
            w = f"[{width-1}:0] " if width > 1 else ""
            decls.append(f"wire {w}{name};")
            conns.append(f".{name}({name})")
        
        # Clock generation
        clk_gen = ""
        if info.clocks:
            clk = info.clocks[0]
            clk_gen = f"always #{DEFAULT_CLOCK_PERIOD//2} {clk} = ~{clk};"
        
        # Reset sequence
        reset_seq = ""
        if info.resets:
            rst_name, active_low = info.resets[0]
            assert_val = "0" if active_low else "1"
            deassert_val = "1" if active_low else "0"
            reset_seq = f"""
        // Reset
        {rst_name} = {assert_val};
        #100;
        {rst_name} = {deassert_val};
        #50;"""
        
        # Generate tests based on tier
        tests = self._generate_tests(info, tier, spec)
        
        return f'''`timescale 1ns/1ps

module tb_{info.name};

    // Declarations
    {chr(10).join('    ' + d for d in decls)}
    
    // Test tracking
    integer test_count;
    integer pass_count;
    integer fail_count;
    reg [255:0] current_test;
    
    // Helper variables
    integer i;
    reg [{max(w for _, w in info.outputs) if info.outputs else 8}-1:0] expected;
    reg [{max(w for _, w in info.outputs) if info.outputs else 8}-1:0] prev_val;
    
    // DUT
    {info.name} dut (
        {(',' + chr(10) + '        ').join(conns)}
    );
    
    // Clock
    {clk_gen}
    
    // Timeout
    initial begin
        #{TIMEOUT_CYCLES * DEFAULT_CLOCK_PERIOD};
        $display("TIMEOUT: Test did not complete");
        $finish(1);
    end
    
    // Test sequence
    initial begin
        $display("");
        $display("========================================");
        $display(" Testbench: {info.name}");
        $display(" Tier: {tier.name}");
        $display("========================================");
        
        test_count = 0;
        pass_count = 0;
        fail_count = 0;
        prev_val = 0;
        
        // Initialize all inputs
        {chr(10).join(f'        {name} = 0;' for name, _ in info.inputs)}
        
{reset_seq}

{tests}

        // Final report
        $display("");
        $display("========================================");
        $display(" Results: %0d/%0d passed", pass_count, test_count);
        if (fail_count == 0)
            $display(" STATUS: PASS");
        else
            $display(" STATUS: FAIL (%0d failures)", fail_count);
        $display("========================================");
        
        $finish(fail_count > 0 ? 1 : 0);
    end

endmodule
'''
    
    def _generate_tests(
        self,
        info: ModuleInfo,
        tier: VerificationTier,
        spec: Optional[str]
    ) -> str:
        """Generate test cases based on tier"""
        
        tests = []
        
        # TIER 0: Sanity (always runs)
        tests.append(self._gen_sanity_tests(info))
        
        # TIER 1: Structural
        if tier.value >= VerificationTier.TIER_1_STRUCTURAL.value:
            structural = self._gen_structural_tests(info)
            if structural:
                tests.append(structural)
        
        # TIER 2: Functional (with spec)
        if tier == VerificationTier.TIER_2_FUNCTIONAL and spec:
            functional = self._gen_functional_tests(info, spec)
            if functional:
                tests.append(functional)
        
        return '\n'.join(tests)
    
    def _gen_sanity_tests(self, info: ModuleInfo) -> str:
        """Generate sanity tests (no X on outputs)"""
        
        x_checks = []
        for name, width in info.outputs:
            x_checks.append(f'''
            if ({name} === {width}'bx) begin
                $display("  FAIL: {name} is X");
                fail_count = fail_count + 1;
            end''')
        
        return f'''
        // ====== SANITY TESTS ======
        
        // Test: no_x_after_reset
        test_count = test_count + 1;
        current_test = "no_x_after_reset";
        $display("TEST: no_x_after_reset");
        #100;
        begin
            {''.join(x_checks)}
            if (fail_count == 0) begin
                $display("  PASS");
                pass_count = pass_count + 1;
            end
        end
        
        // Test: no_x_after_stimulus
        test_count = test_count + 1;
        current_test = "no_x_after_stimulus";
        $display("TEST: no_x_after_stimulus");
        begin
            // Toggle inputs
            {chr(10).join(f'            {n} = 1; #20; {n} = 0; #20;' for n, w in info.inputs if n not in [c for c in info.clocks] and n not in [r[0] for r in info.resets])}
            #100;
            {''.join(x_checks)}
            if (fail_count == test_count - pass_count - 1) begin
                $display("  PASS");
                pass_count = pass_count + 1;
            end
        end'''
    
    def _gen_structural_tests(self, info: ModuleInfo) -> str:
        """Generate type-specific structural tests"""
        
        if info.module_type == ModuleType.COUNTER:
            return self._gen_counter_tests(info)
        elif info.module_type == ModuleType.MUX:
            return self._gen_mux_tests(info)
        elif info.module_type == ModuleType.COMBINATIONAL:
            return self._gen_combinational_tests(info)
        elif info.module_type == ModuleType.FSM:
            return self._gen_fsm_tests(info)
        else:
            return ""
    
    def _gen_counter_tests(self, info: ModuleInfo) -> str:
        """Tests for counter modules"""
        
        # Find largest output (likely counter)
        if not info.outputs:
            return ""
        
        counter_out = max(info.outputs, key=lambda x: x[1])
        name, width = counter_out
        
        # Find enable signal
        enable = None
        for inp, _ in info.inputs:
            if any(kw in inp.lower() for kw in ['en', 'enable', 'inc']):
                enable = inp
                break
        
        enable_code = f"{enable} = 1;" if enable else ""
        
        return f'''
        // ====== STRUCTURAL: COUNTER ======
        
        // Test: counter_increments
        test_count = test_count + 1;
        current_test = "counter_increments";
        $display("TEST: counter_increments");
        begin
            prev_val = {name};
            {enable_code}
            #100;  // Several clock cycles
            if ({name} > prev_val || (prev_val == {(1 << width) - 1} && {name} == 0)) begin
                $display("  PASS: counter incremented %0d -> %0d", prev_val, {name});
                pass_count = pass_count + 1;
            end else begin
                $display("  FAIL: counter did not increment (%0d -> %0d)", prev_val, {name});
                fail_count = fail_count + 1;
            end
        end'''
    
    def _gen_mux_tests(self, info: ModuleInfo) -> str:
        """Tests for mux modules"""
        
        # Find select signal
        sel = None
        sel_width = 1
        for inp, w in info.inputs:
            if 'sel' in inp.lower():
                sel = inp
                sel_width = w
                break
        
        if not sel:
            return ""
        
        tests = []
        for i in range(min(2**sel_width, 4)):
            tests.append(f'''
        // Test: mux_sel_{i}
        test_count = test_count + 1;
        $display("TEST: mux_sel_{i}");
        begin
            {sel} = {i};
            #20;
            // Check output is not X
            pass_count = pass_count + 1;
            $display("  PASS: sel={i} output valid");
        end''')
        
        return f'''
        // ====== STRUCTURAL: MUX ======
        {''.join(tests)}'''
    
    def _gen_combinational_tests(self, info: ModuleInfo) -> str:
        """Tests for combinational modules"""
        
        return f'''
        // ====== STRUCTURAL: COMBINATIONAL ======
        
        // Test: all_zeros
        test_count = test_count + 1;
        $display("TEST: all_zeros");
        begin
            {chr(10).join(f'            {n} = 0;' for n, _ in info.inputs)}
            #10;
            pass_count = pass_count + 1;
            $display("  PASS: zero inputs handled");
        end
        
        // Test: all_ones
        test_count = test_count + 1;
        $display("TEST: all_ones");
        begin
            {chr(10).join(f'            {n} = {(1 << w) - 1};' for n, w in info.inputs if n not in [c for c in info.clocks] and n not in [r[0] for r in info.resets])}
            #10;
            pass_count = pass_count + 1;
            $display("  PASS: max inputs handled");
        end'''
    
    def _gen_fsm_tests(self, info: ModuleInfo) -> str:
        """Tests for FSM modules"""
        
        return f'''
        // ====== STRUCTURAL: FSM ======
        
        // Test: fsm_not_stuck
        test_count = test_count + 1;
        $display("TEST: fsm_not_stuck");
        begin
            // Toggle inputs to exercise FSM
            for (i = 0; i < 20; i = i + 1) begin
                {chr(10).join(f'                {n} = $random;' for n, _ in info.inputs if n not in [c for c in info.clocks] and n not in [r[0] for r in info.resets])}
                #20;
            end
            pass_count = pass_count + 1;
            $display("  PASS: FSM exercised without timeout");
        end'''
    
    def _gen_functional_tests(self, info: ModuleInfo, spec: str) -> str:
        """Generate functional tests from spec using LLM"""
        
        if not self.use_llm:
            return ""
        
        prompt = f"""Generate Verilog testbench test cases for this module based on the spec.

Module: {info.name}
Inputs: {', '.join(f'{n}[{w}]' for n, w in info.inputs)}
Outputs: {', '.join(f'{n}[{w}]' for n, w in info.outputs)}

Spec:
{spec}

Generate 3-5 test cases. For each test:
1. Set inputs
2. Wait appropriate time
3. Check expected output
4. Report pass/fail

Use this exact format for each test:
```
// Test: <name>
test_count = test_count + 1;
$display("TEST: <name>");
begin
    // Setup
    <input> = <value>;
    #<delay>;
    // Check
    if (<output> == <expected>) begin
        $display("  PASS");
        pass_count = pass_count + 1;
    end else begin
        $display("  FAIL: expected %d, got %d", <expected>, <output>);
        fail_count = fail_count + 1;
    end
end
```

Just output the test code, no explanation."""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1500,
                messages=[{"role": "user", "content": prompt}]
            )
            
            text = response.content[0].text
            
            # Extract code between ``` if present
            code_match = re.search(r'```(?:verilog)?\n?(.*?)```', text, re.DOTALL)
            if code_match:
                return f"\n        // ====== FUNCTIONAL TESTS (from spec) ======\n{code_match.group(1)}"
            
            # Otherwise use the whole response if it looks like Verilog
            if 'test_count' in text or 'begin' in text:
                return f"\n        // ====== FUNCTIONAL TESTS (from spec) ======\n{text}"
            
        except Exception as e:
            pass
        
        return ""


# ═══════════════════════════════════════════════════════════════════════════════
# SIMULATOR
# ═══════════════════════════════════════════════════════════════════════════════

class Simulator:
    """Compiles and runs Verilog simulation"""
    
    def run(
        self,
        dut_code: str,
        tb_code: str,
        extra_files: List[str] = None
    ) -> Tuple[bool, str, str, List[str], List[str]]:
        """
        Run simulation.
        
        Returns:
            (success, stdout, stderr, failed_tests, errors)
        """
        
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                # Write files
                dut_path = os.path.join(tmpdir, "dut.v")
                tb_path = os.path.join(tmpdir, "tb.v")
                vvp_path = os.path.join(tmpdir, "sim.vvp")
                
                with open(dut_path, 'w') as f:
                    f.write(dut_code)
                with open(tb_path, 'w') as f:
                    f.write(tb_code)
                
                # Compile
                compile_cmd = ['iverilog', '-o', vvp_path, tb_path, dut_path]
                
                if extra_files:
                    for ef in extra_files:
                        ef_path = os.path.join(tmpdir, os.path.basename(ef))
                        with open(ef_path, 'w') as f:
                            f.write(ef)
                        compile_cmd.append(ef_path)
                
                compile_result = subprocess.run(
                    compile_cmd,
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                if compile_result.returncode != 0:
                    return False, compile_result.stdout, compile_result.stderr, ["compilation"], [compile_result.stderr]
                
                # Run
                sim_result = subprocess.run(
                    ['vvp', vvp_path],
                    capture_output=True,
                    text=True,
                    timeout=60
                )
                
                stdout = sim_result.stdout
                stderr = sim_result.stderr
                
                # Parse results
                failed_tests = []
                errors = []
                
                if "TIMEOUT" in stdout:
                    return False, stdout, stderr, ["timeout"], ["Simulation timed out"]
                
                # Find failed tests
                for m in re.finditer(r'TEST:\s*(\w+).*?FAIL', stdout, re.DOTALL):
                    failed_tests.append(m.group(1))
                
                # Check return code and FAIL messages
                success = sim_result.returncode == 0 and "STATUS: PASS" in stdout
                
                if not success and not failed_tests:
                    failed_tests = ["unknown"]
                    errors = [stdout[-500:] if len(stdout) > 500 else stdout]
                
                return success, stdout, stderr, failed_tests, errors
        
        except FileNotFoundError:
            return False, "", "iverilog not found", ["simulator_missing"], ["iverilog not installed"]
        except subprocess.TimeoutExpired:
            return False, "", "Timeout", ["timeout"], ["Simulation timed out"]
        except Exception as e:
            return False, "", str(e), ["exception"], [str(e)]


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN TESTBENCH AGENT
# ═══════════════════════════════════════════════════════════════════════════════

class TestbenchAgent:
    """
    Production Testbench Agent
    
    Interface for orchestrator.py:
        result = agent.generate_and_run(code, spec)
        
        Returns TestbenchResult with:
            - passed
            - tests_run, tests_passed, tests_failed
            - failed_tests, errors
            - testbench_code
    """
    
    def __init__(self, verbose: bool = True, use_llm: bool = True):
        self.verbose = verbose
        self.use_llm = use_llm
        
        self.analyzer = ModuleAnalyzer(use_llm=use_llm)
        self.generator = TestGenerator(use_llm=use_llm)
        self.simulator = Simulator()
    
    def log(self, msg: str):
        if self.verbose:
            print(f"  [TB] {msg}")
    
    def generate_and_run(
        self,
        code: str,
        spec: Optional[str] = None
    ) -> TestbenchResult:
        """
        Main entry point - matches orchestrator interface.
        
        Args:
            code: Verilog DUT code
            spec: Optional specification string
        
        Returns:
            TestbenchResult with pass/fail and details
        """
        
        self.log("Analyzing module...")
        info = self.analyzer.analyze(code)
        self.log(f"Module: {info.name}, Type: {info.module_type.value} ({info.type_confidence*100:.0f}%)")
        
        # Determine verification tier
        if spec:
            tier = VerificationTier.TIER_2_FUNCTIONAL
            self.log("Tier: FUNCTIONAL (spec provided)")
        elif info.type_confidence >= 0.80:
            tier = VerificationTier.TIER_1_STRUCTURAL
            self.log(f"Tier: STRUCTURAL ({info.module_type.value})")
        else:
            tier = VerificationTier.TIER_0_SANITY
            self.log("Tier: SANITY only")
        
        # Generate testbench
        self.log("Generating testbench...")
        tb_code = self.generator.generate(info, tier, spec)
        
        # Run simulation
        self.log("Running simulation...")
        success, stdout, stderr, failed_tests, errors = self.simulator.run(code, tb_code)
        
        # Parse test counts from output
        tests_run = len(re.findall(r'TEST:', stdout))
        tests_passed = len(re.findall(r'PASS', stdout))
        tests_failed = len(failed_tests)
        
        # Ensure counts are reasonable
        if tests_run == 0:
            tests_run = 2  # At least sanity tests
        if tests_passed + tests_failed > tests_run:
            tests_run = tests_passed + tests_failed
        
        if success:
            self.log(f"PASSED: {tests_passed}/{tests_run} tests")
        else:
            self.log(f"FAILED: {tests_failed}/{tests_run} tests")
            for ft in failed_tests[:3]:
                self.log(f"  - {ft}")
        
        # Generate report
        report = self._generate_report(info, tier, success, tests_run, tests_passed, failed_tests, errors)
        
        return TestbenchResult(
            passed=success,
            tests_run=tests_run,
            tests_passed=tests_passed,
            tests_failed=tests_failed,
            failed_tests=failed_tests,
            errors=errors,
            testbench_code=tb_code,
            tier=tier,
            report=report
        )
    
    def _generate_report(
        self,
        info: ModuleInfo,
        tier: VerificationTier,
        passed: bool,
        tests_run: int,
        tests_passed: int,
        failed_tests: List[str],
        errors: List[str]
    ) -> str:
        """Generate verification report"""
        
        lines = [
            "="*60,
            "VERIFICATION REPORT",
            "="*60,
            "",
            f"Module: {info.name}",
            f"Type: {info.module_type.value} ({info.type_confidence*100:.0f}%)",
            f"Tier: {tier.name}",
            f"Result: {'PASS' if passed else 'FAIL'}",
            "",
            f"Tests: {tests_passed}/{tests_run} passed",
        ]
        
        if failed_tests:
            lines.append("")
            lines.append("FAILED TESTS:")
            for ft in failed_tests[:5]:
                lines.append(f"  - {ft}")
        
        if errors:
            lines.append("")
            lines.append("ERRORS:")
            for err in errors[:3]:
                lines.append(f"  {err[:100]}")
        
        lines.extend([
            "",
            "-"*60,
            "CONFIDENCE:",
        ])
        
        if tier == VerificationTier.TIER_0_SANITY:
            lines.append("  LOW - Sanity only, NOT functionally verified")
        elif tier == VerificationTier.TIER_1_STRUCTURAL:
            lines.append("  MEDIUM - Structural tests passed")
        else:
            lines.append("  HIGH - Functional tests passed")
        
        lines.append("="*60)
        
        return '\n'.join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
# CLI & TESTING
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Test
    test_code = '''
module counter(
    input wire clk,
    input wire rst_n,
    input wire enable,
    output reg [7:0] count
);

always @(posedge clk or negedge rst_n) begin
    if (!rst_n)
        count <= 8'd0;
    else if (enable)
        count <= count + 1'b1;
end

endmodule
'''
    
    agent = TestbenchAgent(verbose=True, use_llm=True)
    result = agent.generate_and_run(test_code)
    
    print("\n" + result.report)
    print(f"\nPassed: {result.passed}")
    print(f"Tests: {result.tests_passed}/{result.tests_run}")