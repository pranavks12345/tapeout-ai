#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║           PHYSICAL HEALER AGENT TEST SUITE - RTL-AUTOPILOT                   ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import sys
import time
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from physical_healer_agent import (
    PhysicalHealerAgent,
    FixType, FixStrategy, FixConfidence,
    VerilogAnalyzer,
    heal_timing_violation, heal_area_violation, generate_pipeline_fix
)


# ═══════════════════════════════════════════════════════════════════════════════
# TEST VERILOG DESIGNS
# ═══════════════════════════════════════════════════════════════════════════════

SIMPLE_COUNTER = """
module counter(
    input clk,
    input rst,
    input enable,
    output reg [7:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 8'b0;
        else if (enable)
            count <= count + 1;
    end
endmodule
"""

COMPLEX_COMBINATIONAL = """
module complex_math(
    input clk,
    input rst,
    input [15:0] a, b, c, d, e, f, g, h,
    output reg [31:0] result
);
    // Deep combinational logic - timing critical
    wire [31:0] sum1 = a + b + c + d;
    wire [31:0] sum2 = e + f + g + h;
    wire [31:0] product = sum1 * sum2;
    wire [31:0] final_sum = product + sum1 + sum2 + a + b;
    
    always @(posedge clk or posedge rst) begin
        if (rst)
            result <= 32'b0;
        else
            result <= final_sum;
    end
endmodule
"""

WIDE_DATAPATH = """
module wide_adder(
    input clk,
    input [63:0] data_in,
    output reg [63:0] data_out
);
    wire [63:0] processed = data_in + 64'h1234567890ABCDEF;
    
    always @(posedge clk) begin
        data_out <= processed;
    end
endmodule
"""

FSM_DESIGN = """
module fsm_controller(
    input clk,
    input rst,
    input start,
    input done,
    output reg [1:0] state,
    output reg busy
);
    localparam IDLE = 2'b00;
    localparam RUN  = 2'b01;
    localparam WAIT = 2'b10;
    
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            state <= IDLE;
            busy <= 1'b0;
        end else begin
            case (state)
                IDLE: begin
                    if (start) begin
                        state <= RUN;
                        busy <= 1'b1;
                    end
                end
                RUN: begin
                    if (done) begin
                        state <= WAIT;
                    end
                end
                WAIT: begin
                    state <= IDLE;
                    busy <= 1'b0;
                end
            endcase
        end
    end
endmodule
"""

MULTI_STAGE_PIPE = """
module existing_pipeline(
    input clk,
    input [7:0] in_data,
    output reg [7:0] out_data
);
    reg [7:0] stage1, stage2;
    
    always @(posedge clk) begin
        stage1 <= in_data + 8'd1;
        stage2 <= stage1 * 8'd2;
        out_data <= stage2 - 8'd3;
    end
endmodule
"""


# ═══════════════════════════════════════════════════════════════════════════════
# TEST CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class PhysicalHealerTests:
    """Test suite for PhysicalHealerAgent"""
    
    def __init__(self):
        self.results = []
        self.healer = PhysicalHealerAgent(verbose=False)
    
    def run_test(self, name: str, test_func):
        """Run a single test"""
        print(f"\n{'─'*50}\nTEST: {name}\n{'─'*50}")
        start = time.time()
        try:
            passed, checks = test_func()
            duration = time.time() - start
            icon = "✅" if passed else "❌"
            print(f"{icon} {'PASSED' if passed else 'FAILED'} ({duration:.2f}s)")
            for c in checks:
                print(f"   {c}")
            self.results.append((name, "PASS" if passed else "FAIL", duration))
        except Exception as e:
            duration = time.time() - start
            print(f"💥 ERROR ({duration:.2f}s): {e}")
            import traceback
            traceback.print_exc()
            self.results.append((name, "ERROR", duration))
    
    # ─────────────────────────────────────────────────────────────────────────
    # VERILOG ANALYZER TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def test_find_always_blocks(self):
        """Test finding always blocks in Verilog"""
        blocks = VerilogAnalyzer.find_always_blocks(SIMPLE_COUNTER)
        checks = []
        passed = True
        
        if len(blocks) >= 1:
            checks.append(f"✓ Found {len(blocks)} always block(s)")
        else:
            checks.append("✗ No always blocks found")
            passed = False
        
        if blocks and blocks[0]['is_sequential']:
            checks.append("✓ Correctly identified as sequential")
        else:
            checks.append("✗ Should be sequential (has posedge)")
            passed = False
        
        return passed, checks
    
    def test_find_assignments(self):
        """Test finding assignments"""
        assignments = VerilogAnalyzer.find_assignments(COMPLEX_COMBINATIONAL)
        checks = []
        passed = True
        
        continuous = [a for a in assignments if a['type'] == 'continuous']
        non_blocking = [a for a in assignments if a['type'] == 'non_blocking']
        
        if len(continuous) >= 4:
            checks.append(f"✓ Found {len(continuous)} continuous assignments")
        else:
            checks.append(f"✗ Expected 4+ continuous, found {len(continuous)}")
            passed = False
        
        if len(non_blocking) >= 1:
            checks.append(f"✓ Found {len(non_blocking)} non-blocking assignment(s)")
        else:
            checks.append("✗ Expected non-blocking assignments")
            passed = False
        
        return passed, checks
    
    def test_find_signals(self):
        """Test finding signal declarations"""
        signals = VerilogAnalyzer.find_signals(SIMPLE_COUNTER)
        checks = []
        passed = True
        
        if 'clk' in signals['inputs']:
            checks.append("✓ Found input 'clk'")
        else:
            checks.append("✗ Missing input 'clk'")
            passed = False
        
        if 'count' in signals['outputs'] or 'count' in signals['regs']:
            checks.append("✓ Found output/reg 'count'")
        else:
            checks.append("✗ Missing output 'count'")
            passed = False
        
        return passed, checks
    
    def test_estimate_depth(self):
        """Test combinational depth estimation"""
        # Simple expression
        simple = "a + b"
        simple_depth = VerilogAnalyzer.estimate_combinational_depth(simple)
        
        # Complex expression
        complex_expr = "((a + b) * (c + d)) + ((e + f) * (g + h))"
        complex_depth = VerilogAnalyzer.estimate_combinational_depth(complex_expr)
        
        checks = []
        passed = True
        
        if simple_depth < complex_depth:
            checks.append(f"✓ Complex ({complex_depth}) > Simple ({simple_depth})")
        else:
            checks.append(f"✗ Depth estimation incorrect")
            passed = False
        
        return passed, checks
    
    # ─────────────────────────────────────────────────────────────────────────
    # PIPELINE INSERTION TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def test_pipeline_insertion_basic(self):
        """Test basic pipeline insertion"""
        analysis = {
            'fix_strategy': 'pipeline_insertion',
            'recommended_fix_level': 'rtl'
        }
        
        result = self.healer.heal(SIMPLE_COUNTER, analysis, {})
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ Healing succeeded")
        else:
            checks.append("✗ Healing failed")
            passed = False
        
        if result.strategy == FixStrategy.PIPELINE_INSERTION:
            checks.append("✓ Correct strategy: PIPELINE_INSERTION")
        else:
            checks.append(f"✗ Wrong strategy: {result.strategy}")
            passed = False
        
        if result.modified_rtl:
            checks.append("✓ Modified RTL generated")
        else:
            checks.append("✗ No modified RTL")
            passed = False
        
        return passed, checks
    
    def test_pipeline_insertion_complex(self):
        """Test pipeline insertion on complex design"""
        analysis = {
            'fix_strategy': 'pipeline_insertion',
            'recommended_fix_level': 'rtl'
        }
        
        result = self.healer.heal(COMPLEX_COMBINATIONAL, analysis, {'wns': -2.0})
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ Healing succeeded")
        else:
            checks.append("✗ Healing failed")
            passed = False
        
        if result.code_changes:
            change = result.code_changes[0]
            if change.latency_added_cycles > 0:
                checks.append(f"✓ Adds {change.latency_added_cycles} cycle(s) latency")
            if change.signals_added:
                checks.append(f"✓ Added signals: {change.signals_added}")
        
        return passed, checks
    
    # ─────────────────────────────────────────────────────────────────────────
    # FREQUENCY REDUCTION TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def test_frequency_reduction(self):
        """Test frequency reduction constraint generation"""
        analysis = {
            'fix_strategy': 'frequency_reduction',
            'recommended_fix_level': 'constraints'
        }
        
        context = {
            'wns': -1.0,
            'target_frequency_mhz': 200.0,
            'clock_name': 'clk'
        }
        
        result = self.healer.heal(SIMPLE_COUNTER, analysis, context)
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ Healing succeeded")
        else:
            checks.append("✗ Healing failed")
            passed = False
        
        if result.fix_type == FixType.CONSTRAINT_UPDATE:
            checks.append("✓ Correct fix type: CONSTRAINT_UPDATE")
        else:
            checks.append(f"✗ Wrong fix type: {result.fix_type}")
            passed = False
        
        if result.modified_sdc:
            checks.append("✓ SDC generated")
            if 'create_clock' in result.modified_sdc:
                checks.append("✓ Contains clock definition")
        else:
            checks.append("✗ No SDC generated")
            passed = False
        
        if result.constraint_changes:
            checks.append(f"✓ {len(result.constraint_changes)} constraint change(s)")
        
        return passed, checks
    
    # ─────────────────────────────────────────────────────────────────────────
    # PLACEMENT OPTIMIZATION TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def test_placement_optimization(self):
        """Test placement parameter optimization"""
        analysis = {
            'fix_strategy': 'placement_optimization',
            'recommended_fix_level': 'placement'
        }
        
        context = {'utilization': 75.0}
        
        result = self.healer.heal(SIMPLE_COUNTER, analysis, context)
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ Healing succeeded")
        else:
            checks.append("✗ Healing failed")
            passed = False
        
        if result.fix_type == FixType.PARAMETER_CHANGE:
            checks.append("✓ Correct fix type: PARAMETER_CHANGE")
        else:
            checks.append(f"✗ Wrong fix type: {result.fix_type}")
            passed = False
        
        if result.parameter_changes:
            checks.append(f"✓ {len(result.parameter_changes)} parameter change(s)")
            for pc in result.parameter_changes:
                checks.append(f"   - {pc.parameter_name}: {pc.original_value} → {pc.new_value}")
        
        return passed, checks
    
    # ─────────────────────────────────────────────────────────────────────────
    # AREA INCREASE TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def test_area_increase(self):
        """Test die area increase generation"""
        analysis = {
            'fix_strategy': 'die_area_increase',
            'recommended_fix_level': 'floorplan'
        }
        
        context = {'utilization': 85.0}
        
        result = self.healer.heal(SIMPLE_COUNTER, analysis, context)
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ Healing succeeded")
        else:
            checks.append("✗ Healing failed")
            passed = False
        
        if result.fix_type == FixType.FLOORPLAN_CHANGE:
            checks.append("✓ Correct fix type: FLOORPLAN_CHANGE")
        else:
            checks.append(f"✗ Wrong fix type: {result.fix_type}")
            passed = False
        
        if result.floorplan_changes:
            checks.append(f"✓ {len(result.floorplan_changes)} floorplan change(s)")
        
        return passed, checks
    
    # ─────────────────────────────────────────────────────────────────────────
    # ROUTING OPTIMIZATION TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def test_routing_optimization(self):
        """Test routing parameter optimization"""
        analysis = {
            'fix_strategy': 'routing_optimization',
            'recommended_fix_level': 'routing'
        }
        
        result = self.healer.heal(SIMPLE_COUNTER, analysis, {})
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ Healing succeeded")
        else:
            checks.append("✗ Healing failed")
            passed = False
        
        if result.strategy == FixStrategy.ROUTING_OPTIMIZATION:
            checks.append("✓ Correct strategy")
        
        if result.modified_config:
            checks.append("✓ Config generated")
        
        return passed, checks
    
    # ─────────────────────────────────────────────────────────────────────────
    # CONVENIENCE FUNCTION TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def test_convenience_heal_timing(self):
        """Test heal_timing_violation convenience function"""
        result = heal_timing_violation(COMPLEX_COMBINATIONAL, wns=-1.5, target_frequency_mhz=150)
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ heal_timing_violation succeeded")
        else:
            checks.append("✗ heal_timing_violation failed")
            passed = False
        
        return passed, checks
    
    def test_convenience_heal_area(self):
        """Test heal_area_violation convenience function"""
        result = heal_area_violation(SIMPLE_COUNTER, utilization=90.0)
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ heal_area_violation succeeded")
        else:
            checks.append("✗ heal_area_violation failed")
            passed = False
        
        if result.fix_type == FixType.FLOORPLAN_CHANGE:
            checks.append("✓ Correct fix type for area")
        
        return passed, checks
    
    def test_convenience_pipeline(self):
        """Test generate_pipeline_fix convenience function"""
        result = generate_pipeline_fix(COMPLEX_COMBINATIONAL)
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ generate_pipeline_fix succeeded")
        else:
            checks.append("✗ generate_pipeline_fix failed")
            passed = False
        
        if result.modified_rtl:
            checks.append("✓ Modified RTL generated")
        
        return passed, checks
    
    # ─────────────────────────────────────────────────────────────────────────
    # INTEGRATION TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def test_heal_with_reasoner_output(self):
        """Test healing with PhysicalReasonerAgent output format"""
        # Simulate reasoner output
        reasoner_output = {
            'success': True,
            'failure_stage': 'post_layout_timing',
            'failure_category': 'timing',
            'recommended_fix_level': 'rtl',
            'best_hypothesis': {
                'root_cause': {
                    'description': 'Critical timing violation',
                    'category': 'timing'
                },
                'fix_recommendations': [
                    {
                        'strategy': 'pipeline_insertion',
                        'fix_level': 'rtl',
                        'description': 'Insert pipeline registers'
                    }
                ]
            },
            'metrics_analyzed': {
                'wns': -2.0,
                'tns': -50.0
            }
        }
        
        result = self.healer.heal(COMPLEX_COMBINATIONAL, reasoner_output, {'target_frequency_mhz': 200})
        checks = []
        passed = True
        
        if result.success:
            checks.append("✓ Healed from reasoner output")
        else:
            checks.append("✗ Failed to heal from reasoner output")
            passed = False
        
        return passed, checks
    
    def test_json_serialization(self):
        """Test that results are JSON serializable"""
        result = self.healer.heal(SIMPLE_COUNTER, {'fix_strategy': 'pipeline_insertion'}, {})
        checks = []
        passed = True
        
        try:
            json_str = json.dumps(result.to_dict())
            checks.append("✓ Result is JSON serializable")
            if len(json_str) > 100:
                checks.append(f"✓ JSON size: {len(json_str)} chars")
        except Exception as e:
            checks.append(f"✗ JSON serialization failed: {e}")
            passed = False
        
        return passed, checks
    
    def test_statistics_tracking(self):
        """Test that statistics are properly tracked"""
        healer = PhysicalHealerAgent(verbose=False)
        
        # Run several heals
        healer.heal(SIMPLE_COUNTER, {'fix_strategy': 'pipeline_insertion'}, {})
        healer.heal(SIMPLE_COUNTER, {'fix_strategy': 'frequency_reduction'}, {'wns': -0.5, 'target_frequency_mhz': 100})
        healer.heal(SIMPLE_COUNTER, {'fix_strategy': 'placement_optimization'}, {})
        
        stats = healer.get_stats()
        checks = []
        passed = True
        
        if stats['heals_attempted'] == 3:
            checks.append("✓ Heals attempted: 3")
        else:
            checks.append(f"✗ Wrong heal count: {stats['heals_attempted']}")
            passed = False
        
        if stats['heals_successful'] >= 2:
            checks.append(f"✓ Heals successful: {stats['heals_successful']}")
        
        return passed, checks
    
    def test_fallback_handling(self):
        """Test fallback when no specific generator matches"""
        analysis = {
            'fix_strategy': 'unknown_strategy_xyz',
            'recommended_fix_level': 'unknown'
        }
        
        result = self.healer.heal(SIMPLE_COUNTER, analysis, {})
        checks = []
        passed = True
        
        # Should not crash, should provide some result
        if result is not None:
            checks.append("✓ Fallback handled gracefully")
        else:
            checks.append("✗ Fallback returned None")
            passed = False
        
        return passed, checks
    
    # ─────────────────────────────────────────────────────────────────────────
    # RUN ALL TESTS
    # ─────────────────────────────────────────────────────────────────────────
    
    def run_all(self):
        """Run all tests"""
        print("=" * 60)
        print("PHYSICAL HEALER AGENT TEST SUITE")
        print("=" * 60)
        
        tests = [
            # Verilog Analyzer
            ("Find Always Blocks", self.test_find_always_blocks),
            ("Find Assignments", self.test_find_assignments),
            ("Find Signals", self.test_find_signals),
            ("Estimate Depth", self.test_estimate_depth),
            
            # Pipeline Insertion
            ("Pipeline Basic", self.test_pipeline_insertion_basic),
            ("Pipeline Complex", self.test_pipeline_insertion_complex),
            
            # Constraint Changes
            ("Frequency Reduction", self.test_frequency_reduction),
            
            # Physical Changes
            ("Placement Optimization", self.test_placement_optimization),
            ("Area Increase", self.test_area_increase),
            ("Routing Optimization", self.test_routing_optimization),
            
            # Convenience Functions
            ("Convenience: Timing", self.test_convenience_heal_timing),
            ("Convenience: Area", self.test_convenience_heal_area),
            ("Convenience: Pipeline", self.test_convenience_pipeline),
            
            # Integration
            ("Reasoner Integration", self.test_heal_with_reasoner_output),
            ("JSON Serialization", self.test_json_serialization),
            ("Statistics Tracking", self.test_statistics_tracking),
            ("Fallback Handling", self.test_fallback_handling),
        ]
        
        for name, func in tests:
            self.run_test(name, func)
        
        # Summary
        print("\n" + "=" * 60)
        print("SUMMARY")
        print("=" * 60)
        
        passed = sum(1 for r in self.results if r[1] == "PASS")
        failed = sum(1 for r in self.results if r[1] == "FAIL")
        errors = sum(1 for r in self.results if r[1] == "ERROR")
        total_time = sum(r[2] for r in self.results)
        
        for name, status, duration in self.results:
            icon = "✅" if status == "PASS" else "❌" if status == "FAIL" else "💥"
            print(f"  {icon} {name}: {status} ({duration:.2f}s)")
        
        print(f"\n{'─'*60}")
        print(f"Total: {passed} passed, {failed} failed, {errors} errors")
        print(f"Time: {total_time:.2f}s")
        print("=" * 60)
        
        return failed == 0 and errors == 0


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    tests = PhysicalHealerTests()
    success = tests.run_all()
    sys.exit(0 if success else 1)
