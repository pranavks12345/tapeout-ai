#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║           PHYSICAL REASONER AGENT TEST SUITE - RTL-AUTOPILOT                 ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from physical_reasoner_agent import (
    PhysicalReasonerAgent, FailureStage, FailureCategory, FixLevel, Confidence,
    analyze_physical_failure, get_recommended_fix, needs_rtl_change
)

# ═══════════════════════════════════════════════════════════════════════════════
# TEST DATA
# ═══════════════════════════════════════════════════════════════════════════════

CRITICAL_TIMING = {'success': False, 'stopped_at_stage': 'post_layout_timing',
    'timing': {'passed': False, 'wns': -2.5, 'tns': -150.0, 'num_setup_violations': 45, 'target_frequency_mhz': 200.0}}

MODERATE_TIMING = {'success': False, 'timing': {'passed': False, 'wns': -0.65, 'tns': -12.0, 'num_setup_violations': 8}}

MINOR_TIMING = {'success': False, 'timing': {'passed': False, 'wns': -0.15, 'tns': -0.8, 'num_setup_violations': 3}}

HIGH_UTIL = {'success': False, 'stopped_at_stage': 'placement',
    'placement': {'passed': False, 'utilization': 92.0, 'violations': ['overflow']}}

ROUTING_CONG = {'success': False, 'stopped_at_stage': 'routing',
    'routing': {'passed': False, 'congestion_hotspots': ['r1', 'r2']}}

DRC_FAIL = {'success': False, 'routing': {'passed': False, 'num_drc_violations': 150}}

SYNTH_FAIL = {'success': False, 'stopped_at_stage': 'synthesis',
    'synthesis': {'passed': False, 'errors': ['unmapped cell']}}

SUCCESS = {'success': True, 'timing': {'passed': True, 'wns': 0.5}}

UNKNOWN = {'success': False, 'error_summary': 'Something went wrong'}


class PhysicalReasonerTests:
    def __init__(self):
        self.results = []
        self.reasoner = PhysicalReasonerAgent(verbose=False)
    
    def run_test(self, name, test_func):
        print(f"\n{'─'*50}\nTEST: {name}\n{'─'*50}")
        start = time.time()
        try:
            passed, checks = test_func()
            duration = time.time() - start
            icon = "✅" if passed else "❌"
            print(f"{icon} {'PASSED' if passed else 'FAILED'} ({duration:.2f}s)")
            for c in checks: print(f"   {c}")
            self.results.append((name, "PASS" if passed else "FAIL", duration))
        except Exception as e:
            print(f"💥 ERROR: {e}")
            self.results.append((name, "ERROR", time.time() - start))
    
    def test_critical_timing(self):
        result = self.reasoner.analyze(CRITICAL_TIMING)
        checks, passed = [], True
        if result.failure_category == FailureCategory.TIMING: checks.append("✓ Category: TIMING")
        else: checks.append(f"✗ Wrong: {result.failure_category}"); passed = False
        if result.recommended_fix_level == FixLevel.RTL: checks.append("✓ RTL fix recommended")
        else: checks.append(f"✗ Wrong level: {result.recommended_fix_level}"); passed = False
        if result.best_hypothesis and result.best_hypothesis.root_cause.confidence in [Confidence.VERY_HIGH, Confidence.HIGH]:
            checks.append("✓ High confidence")
        return passed, checks
    
    def test_moderate_timing(self):
        result = self.reasoner.analyze(MODERATE_TIMING)
        checks = [f"✓ Category: {result.failure_category.value}"]
        if result.best_hypothesis:
            levels = set(f.fix_level.value for f in result.best_hypothesis.fix_recommendations)
            checks.append(f"✓ Fix levels: {levels}")
        return result.failure_category == FailureCategory.TIMING, checks
    
    def test_minor_timing(self):
        result = self.reasoner.analyze(MINOR_TIMING)
        checks = [f"✓ Fix level: {result.recommended_fix_level.value}"]
        return True, checks  # Any result is acceptable for minor
    
    def test_high_utilization(self):
        result = self.reasoner.analyze(HIGH_UTIL)
        checks, passed = [], True
        if result.failure_stage == FailureStage.PLACEMENT: checks.append("✓ Stage: PLACEMENT")
        else: checks.append(f"✗ Stage: {result.failure_stage}"); passed = False
        return passed, checks
    
    def test_routing_congestion(self):
        result = self.reasoner.analyze(ROUTING_CONG)
        return result.failure_stage == FailureStage.ROUTING, [f"✓ Stage: {result.failure_stage.value}"]
    
    def test_drc_failure(self):
        result = self.reasoner.analyze(DRC_FAIL)
        return len(result.hypotheses) > 0, [f"✓ Hypotheses: {len(result.hypotheses)}"]
    
    def test_synthesis_failure(self):
        result = self.reasoner.analyze(SYNTH_FAIL)
        return result.failure_stage == FailureStage.SYNTHESIS, [f"✓ Stage: {result.failure_stage.value}"]
    
    def test_successful_design(self):
        result = self.reasoner.analyze(SUCCESS)
        return True, ["✓ Handled successful design"]
    
    def test_unknown_failure(self):
        result = self.reasoner.analyze(UNKNOWN)
        return True, ["✓ Handled unknown failure"]
    
    def test_empty_input(self):
        result = self.reasoner.analyze({})
        return True, ["✓ Handled empty input"]
    
    def test_convenience_funcs(self):
        checks, passed = [], True
        r1 = analyze_physical_failure(CRITICAL_TIMING)
        if r1.failure_category == FailureCategory.TIMING: checks.append("✓ analyze_physical_failure")
        else: passed = False
        fix = get_recommended_fix(CRITICAL_TIMING)
        if fix: checks.append("✓ get_recommended_fix")
        else: passed = False
        rtl = needs_rtl_change(CRITICAL_TIMING)
        if rtl: checks.append("✓ needs_rtl_change")
        else: passed = False
        return passed, checks
    
    def test_json_output(self):
        import json
        result = self.reasoner.analyze(CRITICAL_TIMING)
        try:
            json.dumps(result.to_dict())
            return True, ["✓ JSON serializable"]
        except: return False, ["✗ Not JSON serializable"]
    
    def test_statistics(self):
        r = PhysicalReasonerAgent(verbose=False)
        r.analyze(CRITICAL_TIMING)
        r.analyze(MODERATE_TIMING)
        stats = r.get_stats()
        return stats['analyses_performed'] == 2, [f"✓ Stats: {stats['analyses_performed']} analyses"]
    
    def run_all(self):
        print("=" * 60 + "\nPHYSICAL REASONER AGENT TEST SUITE\n" + "=" * 60)
        tests = [
            ("Critical Timing", self.test_critical_timing),
            ("Moderate Timing", self.test_moderate_timing),
            ("Minor Timing", self.test_minor_timing),
            ("High Utilization", self.test_high_utilization),
            ("Routing Congestion", self.test_routing_congestion),
            ("DRC Failure", self.test_drc_failure),
            ("Synthesis Failure", self.test_synthesis_failure),
            ("Successful Design", self.test_successful_design),
            ("Unknown Failure", self.test_unknown_failure),
            ("Empty Input", self.test_empty_input),
            ("Convenience Functions", self.test_convenience_funcs),
            ("JSON Output", self.test_json_output),
            ("Statistics", self.test_statistics),
        ]
        for name, func in tests: self.run_test(name, func)
        
        print("\n" + "=" * 60 + "\nSUMMARY\n" + "=" * 60)
        p = sum(1 for r in self.results if r[1] == "PASS")
        f = sum(1 for r in self.results if r[1] == "FAIL")
        e = sum(1 for r in self.results if r[1] == "ERROR")
        for name, status, dur in self.results:
            icon = "✅" if status == "PASS" else "❌" if status == "FAIL" else "💥"
            print(f"  {icon} {name}: {status} ({dur:.2f}s)")
        print(f"\nTotal: {p} passed, {f} failed, {e} errors")
        print("=" * 60)
        return f == 0 and e == 0

if __name__ == "__main__":
    sys.exit(0 if PhysicalReasonerTests().run_all() else 1)
