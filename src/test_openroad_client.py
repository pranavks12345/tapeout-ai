#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║               OPENROAD CLIENT TEST SUITE - RTL-AUTOPILOT                     ║
║                                                                              ║
║  Comprehensive tests for the OpenROAD Docker client                          ║
║  Run: python test_openroad_client.py                                         ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import sys
import os
import time
import json
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from openroad_client import (
    OpenROADClient,
    PhysicalVerifierAgent,
    DesignConstraints,
    quick_synthesis,
    quick_timing_check
)


# ═══════════════════════════════════════════════════════════════════════════════
# TEST DESIGNS
# ═══════════════════════════════════════════════════════════════════════════════

SIMPLE_COUNTER = """
module counter (
    input clk,
    input rst,
    output reg [7:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 8'b0;
        else
            count <= count + 1;
    end
endmodule
"""

COMBINATIONAL_ADDER = """
module adder (
    input [7:0] a,
    input [7:0] b,
    output [8:0] sum
);
    assign sum = a + b;
endmodule
"""

DEEP_LOGIC_PATH = """
// Intentionally deep combinational path for timing test
module deep_logic (
    input clk,
    input rst,
    input [7:0] data_in,
    output reg [7:0] data_out
);
    wire [7:0] stage1, stage2, stage3, stage4, stage5;
    wire [7:0] stage6, stage7, stage8, stage9, stage10;
    
    // Deep combinational chain
    assign stage1 = data_in + 8'd1;
    assign stage2 = stage1 * 8'd2;
    assign stage3 = stage2 + stage1;
    assign stage4 = stage3 ^ stage2;
    assign stage5 = stage4 + stage3;
    assign stage6 = stage5 * 8'd3;
    assign stage7 = stage6 + stage5;
    assign stage8 = stage7 ^ stage6;
    assign stage9 = stage8 + stage7;
    assign stage10 = stage9 * 8'd2;
    
    always @(posedge clk or posedge rst) begin
        if (rst)
            data_out <= 8'b0;
        else
            data_out <= stage10;
    end
endmodule
"""

FSM_DESIGN = """
module fsm (
    input clk,
    input rst,
    input start,
    input stop,
    output reg [1:0] state,
    output reg running
);
    localparam IDLE = 2'b00;
    localparam RUN  = 2'b01;
    localparam DONE = 2'b10;
    
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            state <= IDLE;
            running <= 1'b0;
        end else begin
            case (state)
                IDLE: begin
                    running <= 1'b0;
                    if (start) state <= RUN;
                end
                RUN: begin
                    running <= 1'b1;
                    if (stop) state <= DONE;
                end
                DONE: begin
                    running <= 1'b0;
                    state <= IDLE;
                end
                default: state <= IDLE;
            endcase
        end
    end
endmodule
"""

BUGGY_SYNTAX = """
module buggy (
    input clk
    input rst,  // Missing comma above!
    output reg out
);
    always @(posedge clk)
        out <= rst
endmodule
"""


# ═══════════════════════════════════════════════════════════════════════════════
# TEST CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class OpenROADClientTests:
    """Test suite for OpenROAD client"""
    
    def __init__(self):
        self.results = []
        self.work_dir = Path.home() / "openroad-test"
        self.work_dir.mkdir(exist_ok=True)
    
    def run_test(self, name: str, test_func):
        """Run a single test and record result"""
        print(f"\n{'─'*60}")
        print(f"TEST: {name}")
        print(f"{'─'*60}")
        
        start = time.time()
        try:
            result = test_func()
            duration = time.time() - start
            
            if result:
                print(f"✅ PASSED ({duration:.1f}s)")
                self.results.append((name, "PASS", duration, None))
            else:
                print(f"❌ FAILED ({duration:.1f}s)")
                self.results.append((name, "FAIL", duration, "Test returned False"))
                
        except Exception as e:
            duration = time.time() - start
            print(f"💥 ERROR ({duration:.1f}s): {e}")
            self.results.append((name, "ERROR", duration, str(e)))
    
    def test_docker_available(self) -> bool:
        """Test that Docker is available"""
        import subprocess
        result = subprocess.run(["docker", "--version"], capture_output=True, text=True)
        print(f"  Docker version: {result.stdout.strip()}")
        return result.returncode == 0
    
    def test_image_exists(self) -> bool:
        """Test that OpenLane image exists"""
        import subprocess
        result = subprocess.run(
            ["docker", "images", "-q", "efabless/openlane:latest"],
            capture_output=True, text=True
        )
        exists = bool(result.stdout.strip())
        print(f"  Image exists: {exists}")
        if not exists:
            print("  ⚠️  Run: docker pull efabless/openlane:latest")
        return exists
    
    def test_client_initialization(self) -> bool:
        """Test client can be initialized"""
        client = OpenROADClient(work_dir=str(self.work_dir), verbose=False)
        print(f"  Work dir: {client.work_dir}")
        print(f"  Image: {client.docker_image}")
        client.cleanup()
        return True
    
    def test_simple_synthesis(self) -> bool:
        """Test synthesis of simple counter"""
        client = OpenROADClient(work_dir=str(self.work_dir), verbose=False)
        try:
            report = client.synthesize(SIMPLE_COUNTER, "counter")
            print(f"  Passed: {report.passed}")
            print(f"  Cells: {report.num_cells}")
            print(f"  Wires: {report.num_wires}")
            return report.passed and report.num_cells > 0
        finally:
            client.cleanup()
    
    def test_combinational_synthesis(self) -> bool:
        """Test synthesis of combinational logic"""
        report = quick_synthesis(COMBINATIONAL_ADDER, "adder")
        print(f"  Passed: {report.passed}")
        print(f"  Cells: {report.num_cells}")
        return report.passed
    
    def test_timing_analysis_passing(self) -> bool:
        """Test timing analysis with easy target (10 MHz)"""
        client = OpenROADClient(work_dir=str(self.work_dir), verbose=False)
        try:
            synth, timing = client.synthesize_and_analyze(
                SIMPLE_COUNTER, "counter", target_freq_mhz=10.0
            )
            print(f"  Synthesis passed: {synth.passed}")
            print(f"  Timing passed: {timing.passed}")
            print(f"  WNS: {timing.wns:.3f} ns")
            print(f"  Target: 10 MHz, Achieved: {timing.achieved_frequency_mhz:.1f} MHz")
            return synth.passed
        finally:
            client.cleanup()
    
    def test_timing_analysis_challenging(self) -> bool:
        """Test timing analysis with challenging target (500 MHz)"""
        client = OpenROADClient(work_dir=str(self.work_dir), verbose=False)
        try:
            synth, timing = client.synthesize_and_analyze(
                DEEP_LOGIC_PATH, "deep_logic", target_freq_mhz=500.0
            )
            print(f"  Synthesis passed: {synth.passed}")
            print(f"  Timing passed: {timing.passed}")
            print(f"  WNS: {timing.wns:.3f} ns")
            print(f"  Violations: {timing.num_setup_violations}")
            # We expect this to likely fail timing at 500MHz
            return synth.passed  # Synthesis should pass, timing might not
        finally:
            client.cleanup()
    
    def test_fsm_synthesis(self) -> bool:
        """Test synthesis of FSM design"""
        report = quick_synthesis(FSM_DESIGN, "fsm")
        print(f"  Passed: {report.passed}")
        print(f"  Cells: {report.num_cells}")
        return report.passed
    
    def test_design_check(self) -> bool:
        """Test quick design check"""
        client = OpenROADClient(work_dir=str(self.work_dir), verbose=False)
        try:
            result = client.check_design(SIMPLE_COUNTER, "counter")
            print(f"  Valid: {result['valid']}")
            print(f"  Errors: {len(result['errors'])}")
            print(f"  Warnings: {len(result['warnings'])}")
            return result['valid']
        finally:
            client.cleanup()
    
    def test_buggy_design_detection(self) -> bool:
        """Test that buggy design is detected"""
        client = OpenROADClient(work_dir=str(self.work_dir), verbose=False)
        try:
            result = client.check_design(BUGGY_SYNTAX, "buggy")
            print(f"  Valid: {result['valid']}")
            print(f"  Errors: {result['errors'][:2] if result['errors'] else 'None'}")
            # Should NOT be valid
            return not result['valid']
        finally:
            client.cleanup()
    
    def test_area_estimation(self) -> bool:
        """Test area estimation"""
        client = OpenROADClient(work_dir=str(self.work_dir), verbose=False)
        try:
            result = client.estimate_area(SIMPLE_COUNTER, "counter")
            print(f"  Cells: {result['num_cells']}")
            print(f"  Wires: {result['num_wires']}")
            print(f"  Est. Area: {result['estimated_area_um2']:.1f} µm²")
            return result['synthesis_passed']
        finally:
            client.cleanup()
    
    def test_constraints_sdc_generation(self) -> bool:
        """Test SDC constraint generation"""
        constraints = DesignConstraints(
            target_frequency_mhz=100.0,
            clock_name="clk",
            reset_name="rst",
            input_delay_ns=0.5,
            output_delay_ns=0.5
        )
        sdc = constraints.to_sdc()
        print(f"  Clock period: {constraints.clock_period_ns:.3f} ns")
        print(f"  SDC lines: {len(sdc.splitlines())}")
        has_clock = "create_clock" in sdc
        has_input_delay = "set_input_delay" in sdc
        print(f"  Has clock: {has_clock}")
        print(f"  Has input delay: {has_input_delay}")
        return has_clock and has_input_delay
    
    def test_agent_interface(self) -> bool:
        """Test PhysicalVerifierAgent interface"""
        agent = PhysicalVerifierAgent(work_dir=str(self.work_dir), verbose=False)
        try:
            result = agent.verify(SIMPLE_COUNTER, "counter", target_freq_mhz=50.0)
            print(f"  Success: {result['success']}")
            print(f"  Synthesis: {result['synthesis_passed']}")
            print(f"  Timing: {result['timing_passed']}")
            print(f"  Cells: {result.get('num_cells', 'N/A')}")
            return result['synthesis_passed']
        finally:
            agent.close()
    
    def test_timing_violations_extraction(self) -> bool:
        """Test extraction of timing violations"""
        agent = PhysicalVerifierAgent(work_dir=str(self.work_dir), verbose=False)
        try:
            # Use challenging design at high frequency
            violations = agent.get_timing_violations(
                DEEP_LOGIC_PATH, "deep_logic", target_freq_mhz=500.0
            )
            print(f"  Violations found: {len(violations)}")
            if violations:
                v = violations[0]
                print(f"  First violation: {v['startpoint']} -> {v['endpoint']}")
                print(f"  Slack: {v['slack']:.3f} ns")
                print(f"  Suggestion: {v['fix_suggestion'][:60]}...")
            return True  # Test passes if extraction works
        finally:
            agent.close()
    
    def test_quick_functions(self) -> bool:
        """Test convenience functions"""
        # Test quick_synthesis
        synth = quick_synthesis(SIMPLE_COUNTER, "counter")
        print(f"  quick_synthesis passed: {synth.passed}")
        
        # Test quick_timing_check
        timing = quick_timing_check(SIMPLE_COUNTER, "counter", 50.0)
        print(f"  quick_timing_check passed: {timing.passed}")
        print(f"  WNS: {timing.wns:.3f} ns")
        
        return synth.passed
    
    def run_all(self):
        """Run all tests"""
        print("=" * 70)
        print("OPENROAD CLIENT TEST SUITE")
        print("=" * 70)
        
        tests = [
            ("Docker Available", self.test_docker_available),
            ("Image Exists", self.test_image_exists),
            ("Client Initialization", self.test_client_initialization),
            ("Simple Synthesis", self.test_simple_synthesis),
            ("Combinational Synthesis", self.test_combinational_synthesis),
            ("Timing Analysis (Easy)", self.test_timing_analysis_passing),
            ("Timing Analysis (Hard)", self.test_timing_analysis_challenging),
            ("FSM Synthesis", self.test_fsm_synthesis),
            ("Design Check", self.test_design_check),
            ("Buggy Design Detection", self.test_buggy_design_detection),
            ("Area Estimation", self.test_area_estimation),
            ("SDC Generation", self.test_constraints_sdc_generation),
            ("Agent Interface", self.test_agent_interface),
            ("Timing Violations", self.test_timing_violations_extraction),
            ("Quick Functions", self.test_quick_functions),
        ]
        
        for name, test_func in tests:
            self.run_test(name, test_func)
        
        # Summary
        print("\n" + "=" * 70)
        print("SUMMARY")
        print("=" * 70)
        
        passed = sum(1 for r in self.results if r[1] == "PASS")
        failed = sum(1 for r in self.results if r[1] == "FAIL")
        errors = sum(1 for r in self.results if r[1] == "ERROR")
        total_time = sum(r[2] for r in self.results)
        
        for name, status, duration, error in self.results:
            icon = "✅" if status == "PASS" else "❌" if status == "FAIL" else "💥"
            print(f"  {icon} {name}: {status} ({duration:.1f}s)")
        
        print(f"\n{'─'*60}")
        print(f"Total: {passed} passed, {failed} failed, {errors} errors")
        print(f"Time: {total_time:.1f}s")
        print("=" * 70)
        
        return failed == 0 and errors == 0


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    tests = OpenROADClientTests()
    success = tests.run_all()
    sys.exit(0 if success else 1)
