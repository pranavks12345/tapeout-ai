"""
Tests for the Physical Design Knowledge Graph System

Tests:
1. Log parser - All stages
2. Knowledge Graph - Schema, queries, feedback
3. Integration - End-to-end pattern extraction

Author: Sriya
Date: February 3, 2026
"""

import unittest
import json
from datetime import datetime

from openroad_log_parser import (
    OpenROADLogMiner,
    YosysSynthesisParser,
    OpenSTATimingParser,
    OpenROADLogParser,
    MagicLogParser,
    PDStage,
    ErrorCategory,
    ErrorSeverity,
    FixLevel,
)


# ═══════════════════════════════════════════════════════════════════════════════
# TEST LOG SAMPLES
# ═══════════════════════════════════════════════════════════════════════════════

SAMPLE_YOSYS_LOG = """
-- Running synthesis --
read_verilog counter.v
synth -top counter

Number of wires:                 25
Number of wire bits:             89
Number of public wires:          10
Number of public wire bits:      42
Number of memories:               0
Number of memory bits:            0
Number of processes:              0
Number of cells:                 45
  sky130_fd_sc_hd__and2_1        5
  sky130_fd_sc_hd__dfxtp_1       8
  sky130_fd_sc_hd__inv_1         3
  sky130_fd_sc_hd__nand2_1      10
  sky130_fd_sc_hd__nor2_1        4
  sky130_fd_sc_hd__or2_1         5
  sky130_fd_sc_hd__xor2_1       10

Synthesis complete.
"""

SAMPLE_YOSYS_ERROR_LOG = """
-- Running synthesis --
read_verilog broken.v
broken.v:10: error: undefined signal 'count_next'
broken.v:15: warning: latch inferred for 'state'
synth failed
"""

SAMPLE_TIMING_LOG_PASS = """
OpenSTA 2.5.0

Startpoint: clk (input port clocked by clk)
Endpoint: count[0] (rising edge-triggered flip-flop clocked by clk)
Path Group: clk
Path Type: max

  Delay    Time   Description
---------------------------------------------------------
   0.00    0.00   clock clk (rise edge)
   0.00    0.00   input external delay
   0.06    0.06 ^ clk (in)
   0.42    0.48 v _123_/Y (sky130_fd_sc_hd__nand2_1)
   0.32    0.80 ^ _124_/Y (sky130_fd_sc_hd__inv_1)
          2.50   data arrival time

  10.00   10.00   clock clk (rise edge)
   0.00   10.00   clock network delay (ideal)
  -0.25    9.75   clock uncertainty
   0.00    9.75   clock reconvergence pessimism
          9.75   data required time
---------------------------------------------------------
          9.75   data required time
         -2.50   data arrival time
---------------------------------------------------------
          7.25   slack (MET)

wns 0.00
tns 0.00
"""

SAMPLE_TIMING_LOG_FAIL = """
OpenSTA 2.5.0

Startpoint: a[0] (input port clocked by clk)
Endpoint: result[15] (rising edge-triggered flip-flop clocked by clk)
Path Group: clk
Path Type: max

  Delay    Time   Description
---------------------------------------------------------
   0.00    0.00   clock clk (rise edge)
   0.00    0.00   input external delay
   0.06    0.06 ^ a[0] (in)
   0.42    0.48 v _2343_/Y (sky130_fd_sc_hd__nand2_1)
   0.55    1.03 ^ _2389_/X (sky130_fd_sc_hd__xor3_1)
   0.48    1.51 v _2401_/X (sky130_fd_sc_hd__maj3_1)
   0.52    2.03 ^ _2415_/Y (sky130_fd_sc_hd__nand2_1)
   0.61    2.64 v _2428_/X (sky130_fd_sc_hd__xor2_1)
   0.55    3.19 ^ _2445_/Y (sky130_fd_sc_hd__and2_1)
   0.48    3.67 v _2459_/X (sky130_fd_sc_hd__maj3_1)
   0.52    4.19 ^ _2473_/Y (sky130_fd_sc_hd__nand2_1)
   0.61    4.80 v _2487_/X (sky130_fd_sc_hd__xor2_1)
   0.55    5.35 ^ _2501_/Y (sky130_fd_sc_hd__and2_1)
   0.48    5.83 v _2515_/X (sky130_fd_sc_hd__maj3_1)
   0.52    6.35 ^ _2529_/Y (sky130_fd_sc_hd__nand2_1)
   0.45    6.80 v _2545_/D (sky130_fd_sc_hd__dfxtp_1)
          6.80   data arrival time

   2.00    2.00   clock clk (rise edge)
   0.00    2.00   clock network delay (ideal)
  -0.25    1.75   clock uncertainty
   0.00    1.75   clock reconvergence pessimism
   0.08    1.83   library setup time
          1.83   data required time
---------------------------------------------------------
          1.83   data required time
         -6.80   data arrival time
---------------------------------------------------------
         -4.97   slack (VIOLATED)

wns -4.97
tns -127.53
"""

SAMPLE_OPENROAD_LOG = """
[INFO ODB-0222] Reading LEF file: sky130_fd_sc_hd.lef
[INFO ODB-0223] Finished LEF file: 56536 lines
[INFO ODB-0127] Reading DEF file: counter.def
[INFO IFP-0001] Added 125 rows of 380 sites.
[INFO GPL-0002] DBU: 1000
[INFO GPL-0003] SiteSize: (460, 2720)
[INFO GPL-0006] NumInstances: 45
[INFO GPL-0007] NumPlaceInstances: 45
[INFO GPL-0008] NumFixedInstances: 0
[INFO GPL-0009] NumDummyInstances: 0
[INFO GPL-0010] NumNets: 52
[INFO GPL-0011] NumPins: 156
[NesterovSolve] Iter: 1 overflow: 0.998 HPWL: 12500
[NesterovSolve] Iter: 50 overflow: 0.450 HPWL: 45000
[NesterovSolve] Iter: 100 overflow: 0.150 HPWL: 52000
[NesterovSolve] Iter: 150 overflow: 0.050 HPWL: 54500
[NesterovSolve] Iter: 200 overflow: 0.010 HPWL: 55000
[INFO GPL-0031] Placement finished.
Placement Analysis
---------------------------------
total displacement         30.1 u
average displacement        2.1 u
max displacement            4.8 u
Design area 153 u^2 10% utilization.
[INFO DPL-0001] Detailed placement.
[INFO GRT-0020] Running global routing...
[INFO GRT-0053] Routing resources analysis:
          Routing resource info for layer met1
          Available tracks: 250
          Available wires: 12500
[INFO DRT-0001] Running detailed routing...
[INFO DRT-0199] Number of violations = 0.
Total wire length = 248 um.
Total wire length on LAYER li1 = 0 um.
Total wire length on LAYER met1 = 86 um.
Total wire length on LAYER met2 = 158 um.
Total wire length on LAYER met3 = 4 um.
Total number of vias = 77.
"""

SAMPLE_OPENROAD_ERROR_LOG = """
[INFO ODB-0222] Reading LEF file: sky130_fd_sc_hd.lef
[ERROR GRT-0042] Pin clk does not have geometries in a valid routing layer.
[ERROR DRT-0001] Nets have open connections.
[WARNING STA-0001] Clock period too tight for design.
"""

SAMPLE_MAGIC_LOG = """
Magic 8.3 revision 483 - Compiled on Sun Jun  2 18:46:17 UTC 2024.
Starting magic under Tcl interpreter
Using the terminal as the console.
Using NULL graphics device.
Processing system .magicrc file
Input style sky130(): scaleFactor=2, multiplier=2
LEF read: Processed 56536 lines.
Reading DEF data from file counter.def.
  Processed 14 subcell instances total.
  Processed 6 pins total.
  Processed 16 nets total.
DEF read: Processed 253 lines.
DEF Read: encountered 4 errors total.
GDSII written!
"""


# ═══════════════════════════════════════════════════════════════════════════════
# TEST CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

class TestYosysSynthesisParser(unittest.TestCase):
    """Tests for Yosys synthesis log parser"""
    
    def setUp(self):
        self.parser = YosysSynthesisParser()
    
    def test_parse_successful_synthesis(self):
        """Test parsing successful synthesis log"""
        metrics, errors, warnings = self.parser.parse(SAMPLE_YOSYS_LOG)
        
        # Check metrics
        self.assertEqual(metrics.num_cells, 45)
        self.assertEqual(metrics.num_wires, 25)
        self.assertTrue(metrics.synthesis_passed)
        
        # Check cell breakdown
        self.assertEqual(metrics.cell_breakdown.get('sky130_fd_sc_hd__dfxtp_1', 0), 8)
        self.assertEqual(metrics.cell_breakdown.get('sky130_fd_sc_hd__nand2_1', 0), 10)
        
        # No errors
        self.assertEqual(len(errors), 0)
    
    def test_parse_synthesis_with_errors(self):
        """Test parsing synthesis log with errors"""
        metrics, errors, warnings = self.parser.parse(SAMPLE_YOSYS_ERROR_LOG)
        
        # Should have errors
        self.assertGreater(len(errors), 0)
        self.assertFalse(metrics.synthesis_passed)
        
        # Check error details
        error = errors[0]
        self.assertEqual(error.severity, ErrorSeverity.ERROR)
        self.assertIn('undefined', error.message.lower())
    
    def test_detect_latch(self):
        """Test detection of inferred latches"""
        metrics, errors, warnings = self.parser.parse(SAMPLE_YOSYS_ERROR_LOG)
        
        # Should detect latch warning
        latch_warnings = [w for w in warnings if 'latch' in w.message.lower()]
        self.assertGreater(len(latch_warnings), 0)


class TestOpenSTATimingParser(unittest.TestCase):
    """Tests for OpenSTA timing parser"""
    
    def setUp(self):
        self.parser = OpenSTATimingParser()
    
    def test_parse_timing_pass(self):
        """Test parsing passing timing report"""
        metrics, errors, warnings = self.parser.parse(SAMPLE_TIMING_LOG_PASS, 100.0)
        
        # Should pass
        self.assertTrue(metrics.timing_passed)
        self.assertEqual(metrics.wns, 0.0)
        self.assertEqual(metrics.tns, 0.0)
        self.assertEqual(len(errors), 0)
    
    def test_parse_timing_fail(self):
        """Test parsing failing timing report"""
        metrics, errors, warnings = self.parser.parse(SAMPLE_TIMING_LOG_FAIL, 500.0)
        
        # Should fail
        self.assertFalse(metrics.timing_passed)
        self.assertLess(metrics.wns, 0)
        self.assertLess(metrics.tns, 0)
        
        # Should have timing error
        self.assertGreater(len(errors), 0)
        self.assertEqual(errors[0].category, ErrorCategory.TIMING)
    
    def test_achieved_frequency_calculation(self):
        """Test calculation of achieved frequency"""
        metrics, errors, warnings = self.parser.parse(SAMPLE_TIMING_LOG_FAIL, 500.0)
        
        # Achieved frequency should be less than target
        self.assertLess(metrics.achieved_frequency_mhz, 500.0)
        self.assertGreater(metrics.achieved_frequency_mhz, 0)


class TestOpenROADLogParser(unittest.TestCase):
    """Tests for OpenROAD P&R log parser"""
    
    def setUp(self):
        self.parser = OpenROADLogParser()
    
    def test_parse_successful_pnr(self):
        """Test parsing successful P&R log"""
        placement, routing, errors, warnings = self.parser.parse(SAMPLE_OPENROAD_LOG)
        
        # Placement should pass
        self.assertTrue(placement.placement_passed)
        self.assertGreater(placement.hpwl_um, 0)
        
        # Routing should pass
        self.assertTrue(routing.routing_passed)
        self.assertEqual(routing.total_wire_length_um, 248.0)
        self.assertEqual(routing.total_vias, 77)
        self.assertEqual(routing.num_drc_violations, 0)
    
    def test_parse_wire_length_by_layer(self):
        """Test extraction of wire length per layer"""
        placement, routing, errors, warnings = self.parser.parse(SAMPLE_OPENROAD_LOG)
        
        # Should have wire lengths by layer
        self.assertEqual(routing.wire_length_by_layer.get('met1', 0), 86.0)
        self.assertEqual(routing.wire_length_by_layer.get('met2', 0), 158.0)
    
    def test_parse_pnr_errors(self):
        """Test parsing P&R log with errors"""
        placement, routing, errors, warnings = self.parser.parse(SAMPLE_OPENROAD_ERROR_LOG)
        
        # Should have errors
        self.assertGreater(len(errors), 0)
        
        # Check error codes are extracted
        error_codes = [e.code for e in errors if e.code]
        self.assertIn('GRT-0042', error_codes)
        self.assertIn('DRT-0001', error_codes)
    
    def test_parse_placement_iterations(self):
        """Test extraction of placement iterations"""
        placement, routing, errors, warnings = self.parser.parse(SAMPLE_OPENROAD_LOG)
        
        # Should track iterations
        self.assertEqual(placement.num_iterations, 200)
        self.assertLess(placement.final_overflow, 0.1)


class TestMagicLogParser(unittest.TestCase):
    """Tests for Magic GDSII log parser"""
    
    def setUp(self):
        self.parser = MagicLogParser()
    
    def test_parse_magic_log(self):
        """Test parsing Magic log"""
        success, errors, warnings = self.parser.parse(SAMPLE_MAGIC_LOG)
        
        # Should succeed (GDSII written)
        self.assertTrue(success)
        
        # Should have DEF read warning
        def_warnings = [w for w in warnings if 'DEF' in str(w.code or w.message)]
        self.assertGreater(len(def_warnings), 0)


class TestOpenROADLogMiner(unittest.TestCase):
    """Tests for the main log miner"""
    
    def setUp(self):
        self.miner = OpenROADLogMiner(verbose=False)
    
    def test_parse_complete_run(self):
        """Test parsing a complete run"""
        result = self.miner.parse_run(
            design_name="test_counter",
            target_freq_mhz=100.0,
            synthesis_log=SAMPLE_YOSYS_LOG,
            timing_log=SAMPLE_TIMING_LOG_PASS,
            pnr_log=SAMPLE_OPENROAD_LOG,
            magic_log=SAMPLE_MAGIC_LOG,
        )
        
        # Check result fields
        self.assertEqual(result.design_name, "test_counter")
        self.assertEqual(result.target_frequency_mhz, 100.0)
        
        # Synthesis metrics
        self.assertEqual(result.synthesis.num_cells, 45)
        
        # Timing should pass
        self.assertTrue(result.timing.timing_passed)
        
        # Routing metrics
        self.assertEqual(result.routing.total_wire_length_um, 248.0)
    
    def test_parse_failing_run(self):
        """Test parsing a failing run"""
        result = self.miner.parse_run(
            design_name="test_mult",
            target_freq_mhz=500.0,
            synthesis_log=SAMPLE_YOSYS_LOG,
            timing_log=SAMPLE_TIMING_LOG_FAIL,
            pnr_log=SAMPLE_OPENROAD_LOG,
        )
        
        # Timing should fail
        self.assertFalse(result.timing.timing_passed)
        self.assertLess(result.timing.wns, 0)
        
        # Should have errors
        self.assertGreater(len(result.errors), 0)
    
    def test_json_serialization(self):
        """Test that results can be serialized to JSON"""
        result = self.miner.parse_run(
            design_name="test",
            target_freq_mhz=100.0,
            synthesis_log=SAMPLE_YOSYS_LOG,
            timing_log=SAMPLE_TIMING_LOG_PASS,
        )
        
        # Should be JSON serializable
        json_str = result.to_json()
        self.assertIsInstance(json_str, str)
        
        # Should be valid JSON
        parsed = json.loads(json_str)
        self.assertEqual(parsed['design_name'], 'test')


class TestErrorClassification(unittest.TestCase):
    """Tests for error classification"""
    
    def test_timing_error_classification(self):
        """Test that timing errors are classified correctly"""
        parser = OpenSTATimingParser()
        metrics, errors, warnings = parser.parse(SAMPLE_TIMING_LOG_FAIL, 500.0)
        
        if errors:
            error = errors[0]
            self.assertEqual(error.category, ErrorCategory.TIMING)
            self.assertEqual(error.fix_level, FixLevel.RTL)
    
    def test_routing_error_classification(self):
        """Test that routing errors are classified correctly"""
        parser = OpenROADLogParser()
        placement, routing, errors, warnings = parser.parse(SAMPLE_OPENROAD_ERROR_LOG)
        
        # Find routing errors
        routing_errors = [e for e in errors if e.category == ErrorCategory.ROUTING or 
                         (e.code and e.code.startswith('DRT'))]
        self.assertGreater(len(routing_errors), 0)


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("Physical Design Log Mining System - Tests")
    print("=" * 60)
    
    # Run tests
    unittest.main(verbosity=2)
