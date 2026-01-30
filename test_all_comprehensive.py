#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
 RTL-AUTOPILOT: COMPREHENSIVE TEST SUITE
 Tests the perfect orchestrator on all test cases
═══════════════════════════════════════════════════════════════════════════════

This script:
- Runs orchestrator on ALL test cases
- Tracks success/failure rates
- Measures performance metrics
- Generates detailed report
- Compares against expected results
- Identifies weak points

Author: RTL-Autopilot
Date: January 29, 2026
═══════════════════════════════════════════════════════════════════════════════
"""

import os
import sys
import time
import json
import traceback
from pathlib import Path
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
from collections import defaultdict
import glob

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import orchestrator
from core import PerfectOrchestrator, FixStatus


@dataclass
class TestCase:
    """Single test case"""
    name: str
    path: str
    buggy_file: str
    fixed_file: Optional[str]
    metadata: Dict
    category: str
    expected_to_pass: bool


@dataclass
class TestResult:
    """Result from running a test case"""
    test_name: str
    category: str
    success: bool
    status: str
    iterations: int
    time_seconds: float
    tokens_used: int
    original_errors: int
    errors_fixed: int
    cdc_violations_fixed: int
    testbench_passed: bool
    testbench_tests_passed: int
    testbench_tests_run: int
    error_message: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return asdict(self)


class TestRunner:
    """
    Comprehensive test runner
    
    Usage:
        runner = TestRunner(test_dir='golden_tests')
        results = runner.run_all()
        runner.print_report(results)
    """
    
    def __init__(
        self, 
        test_dir: str = 'golden_tests',
        max_iterations: int = 5,
        verbose: bool = False,
        enable_cdc: bool = True,
        enable_testbench: bool = False  # Disable by default for speed
    ):
        self.test_dir = test_dir
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.enable_cdc = enable_cdc
        self.enable_testbench = enable_testbench
    
    def discover_tests(self) -> List[TestCase]:
        """
        Discover all test cases in test directory
        
        Expected structure:
            golden_tests/
                test_001_syntax_error/
                    buggy.v
                    fixed.v (optional)
                    metadata.json (optional)
        """
        tests = []
        
        if not os.path.exists(self.test_dir):
            print(f"❌ Test directory not found: {self.test_dir}")
            return tests
        
        # Find all test directories
        test_dirs = sorted([
            d for d in os.listdir(self.test_dir)
            if os.path.isdir(os.path.join(self.test_dir, d))
        ])
        
        for test_name in test_dirs:
            test_path = os.path.join(self.test_dir, test_name)
            
            # Look for buggy.v
            buggy_file = os.path.join(test_path, 'buggy.v')
            if not os.path.exists(buggy_file):
                print(f"⚠️  Skipping {test_name}: no buggy.v found")
                continue
            
            # Look for fixed.v (optional)
            fixed_file = os.path.join(test_path, 'fixed.v')
            if not os.path.exists(fixed_file):
                fixed_file = None
            
            # Look for metadata.json (optional)
            metadata_file = os.path.join(test_path, 'metadata.json')
            metadata = {}
            if os.path.exists(metadata_file):
                try:
                    with open(metadata_file, 'r') as f:
                        metadata = json.load(f)
                except:
                    pass
            
            # Determine category from name or metadata
            category = self._determine_category(test_name, metadata)
            
            # Should it pass?
            expected_to_pass = metadata.get('expected_to_pass', True)
            
            tests.append(TestCase(
                name=test_name,
                path=test_path,
                buggy_file=buggy_file,
                fixed_file=fixed_file,
                metadata=metadata,
                category=category,
                expected_to_pass=expected_to_pass
            ))
        
        return tests
    
    def _determine_category(self, name: str, metadata: Dict) -> str:
        """Determine test category"""
        
        # From metadata
        if 'category' in metadata:
            return metadata['category']
        
        # From name
        name_lower = name.lower()
        
        if 'syntax' in name_lower or 'semicolon' in name_lower:
            return 'syntax'
        elif 'undefined' in name_lower or 'signal' in name_lower:
            return 'undefined_signal'
        elif 'width' in name_lower or 'mismatch' in name_lower:
            return 'width_mismatch'
        elif 'lint' in name_lower or 'blocking' in name_lower or 'latch' in name_lower:
            return 'lint'
        elif 'cdc' in name_lower or 'clock' in name_lower:
            return 'cdc'
        elif 'timing' in name_lower:
            return 'timing'
        elif 'synthesis' in name_lower or 'synth' in name_lower:
            return 'synthesis'
        else:
            return 'other'
    
    def run_single_test(self, test: TestCase) -> TestResult:
        """Run a single test case"""
        
        print(f"\n{'─'*70}")
        print(f"🧪 Testing: {test.name}")
        print(f"   Category: {test.category}")
        print(f"   File: {test.buggy_file}")
        print("─"*70)
        
        start_time = time.time()
        
        try:
            # Read buggy code
            with open(test.buggy_file, 'r') as f:
                buggy_code = f.read()
            
            # Get spec from metadata
            spec = test.metadata.get('spec') or test.metadata.get('description')
            target_freq = test.metadata.get('target_freq_mhz')
            
            # Create orchestrator
            orch = PerfectOrchestrator(
                max_iterations=self.max_iterations,
                verbose=self.verbose,
                enable_testbench=self.enable_testbench,
                enable_cdc=self.enable_cdc,
                interactive=False  # Always non-interactive for tests
            )
            
            # Run (orchestrator handles both old and new designer formats)
            result = orch.run(
                buggy_code,
                spec=spec,
                target_freq_mhz=target_freq
            )
            
            # Cleanup
            orch.close()
            
            # Create test result (result is HealingResult dataclass)
            test_result = TestResult(
                test_name=test.name,
                category=test.category,
                success=(result.status == FixStatus.SUCCESS),
                status=result.status.value,
                iterations=result.iterations,
                time_seconds=result.time_seconds,
                tokens_used=result.total_tokens,
                original_errors=result.original_errors,
                errors_fixed=result.errors_fixed,
                cdc_violations_fixed=result.cdc_violations_fixed,
                testbench_passed=result.testbench_passed,
                testbench_tests_passed=result.testbench_tests_passed,
                testbench_tests_run=result.testbench_tests_run
            )
            
            # Print result
            if test_result.success:
                print(f"✅ PASSED in {test_result.iterations} iterations ({test_result.time_seconds:.1f}s)")
            else:
                print(f"❌ FAILED after {test_result.iterations} iterations ({test_result.time_seconds:.1f}s)")
            
            return test_result
            
        except Exception as e:
            elapsed = time.time() - start_time
            error_msg = f"{type(e).__name__}: {str(e)}"
            
            print(f"💥 EXCEPTION: {error_msg}")
            
            if self.verbose:
                traceback.print_exc()
            
            return TestResult(
                test_name=test.name,
                category=test.category,
                success=False,
                status='EXCEPTION',
                iterations=0,
                time_seconds=elapsed,
                tokens_used=0,
                original_errors=0,
                errors_fixed=0,
                cdc_violations_fixed=0,
                testbench_passed=False,
                testbench_tests_passed=0,
                testbench_tests_run=0,
                error_message=error_msg
            )
    
    def run_all(self, test_filter: Optional[str] = None) -> List[TestResult]:
        """
        Run all tests
        
        Args:
            test_filter: Optional filter (e.g., 'syntax', 'lint')
        """
        
        # Discover tests
        tests = self.discover_tests()
        
        if not tests:
            print("❌ No tests found!")
            return []
        
        # Filter if requested
        if test_filter:
            tests = [t for t in tests if test_filter.lower() in t.category.lower() or test_filter.lower() in t.name.lower()]
            print(f"\n📋 Filtered to {len(tests)} test(s) matching '{test_filter}'")
        
        print(f"\n{'═'*70}")
        print(f"🧪 RTL-AUTOPILOT COMPREHENSIVE TEST SUITE")
        print("═"*70)
        print(f"   Total Tests: {len(tests)}")
        print(f"   Max Iterations: {self.max_iterations}")
        print(f"   CDC Detection: {'Enabled' if self.enable_cdc else 'Disabled'}")
        print(f"   Testbench: {'Enabled' if self.enable_testbench else 'Disabled'}")
        print("═"*70)
        
        # Run all tests
        results = []
        for i, test in enumerate(tests, 1):
            print(f"\n[{i}/{len(tests)}]", end=" ")
            result = self.run_single_test(test)
            results.append(result)
        
        return results
    
    def print_report(self, results: List[TestResult]):
        """Print comprehensive test report"""
        
        if not results:
            print("\n❌ No results to report")
            return
        
        # Calculate stats
        total = len(results)
        passed = sum(1 for r in results if r.success)
        failed = total - passed
        pass_rate = (passed / total * 100) if total > 0 else 0
        
        # Time stats
        total_time = sum(r.time_seconds for r in results)
        avg_time = total_time / total if total > 0 else 0
        
        # Token stats
        total_tokens = sum(r.tokens_used for r in results)
        avg_tokens = total_tokens / total if total > 0 else 0
        
        # Iteration stats
        avg_iterations = sum(r.iterations for r in results) / total if total > 0 else 0
        
        # Per-category stats
        category_stats = defaultdict(lambda: {'passed': 0, 'failed': 0})
        for r in results:
            if r.success:
                category_stats[r.category]['passed'] += 1
            else:
                category_stats[r.category]['failed'] += 1
        
        # Print report
        print(f"\n\n{'═'*70}")
        print("📊 TEST RESULTS SUMMARY")
        print("═"*70)
        
        # Overall stats
        status_emoji = "✅" if pass_rate >= 80 else "⚠️" if pass_rate >= 60 else "❌"
        print(f"\n{status_emoji} OVERALL: {passed}/{total} passed ({pass_rate:.1f}%)")
        print(f"   ✅ Passed: {passed}")
        print(f"   ❌ Failed: {failed}")
        print(f"   ⏱️  Total Time: {total_time:.1f}s")
        print(f"   ⏱️  Avg Time per Test: {avg_time:.1f}s")
        print(f"   🔄 Avg Iterations: {avg_iterations:.1f}")
        print(f"   🪙 Total Tokens: {total_tokens:,}")
        print(f"   🪙 Avg Tokens per Test: {avg_tokens:,.0f}")
        
        # Per-category breakdown
        print(f"\n📊 BY CATEGORY:")
        for category in sorted(category_stats.keys()):
            stats = category_stats[category]
            cat_total = stats['passed'] + stats['failed']
            cat_pass_rate = (stats['passed'] / cat_total * 100) if cat_total > 0 else 0
            
            emoji = "✅" if cat_pass_rate >= 80 else "⚠️" if cat_pass_rate >= 60 else "❌"
            print(f"   {emoji} {category:20s}: {stats['passed']}/{cat_total} ({cat_pass_rate:.0f}%)")
        
        # Failed tests details
        failed_tests = [r for r in results if not r.success]
        if failed_tests:
            print(f"\n❌ FAILED TESTS ({len(failed_tests)}):")
            for r in failed_tests:
                print(f"   • {r.test_name}")
                print(f"     Status: {r.status}")
                print(f"     Iterations: {r.iterations}")
                if r.error_message:
                    print(f"     Error: {r.error_message[:100]}")
        
        # Success stories
        passed_tests = [r for r in results if r.success]
        if passed_tests:
            print(f"\n✅ PASSED TESTS ({len(passed_tests)}):")
            
            # Group by iterations
            by_iterations = defaultdict(list)
            for r in passed_tests:
                by_iterations[r.iterations].append(r)
            
            for iters in sorted(by_iterations.keys()):
                tests = by_iterations[iters]
                print(f"   {iters} iteration(s): {len(tests)} tests")
                for r in tests[:5]:  # Show first 5
                    print(f"      • {r.test_name} ({r.time_seconds:.1f}s)")
                if len(tests) > 5:
                    print(f"      ... and {len(tests) - 5} more")
        
        print("═"*70)
        
        # Performance insights
        print(f"\n💡 PERFORMANCE INSIGHTS:")
        
        if passed_tests:
            fastest = min(passed_tests, key=lambda r: r.time_seconds)
            print(f"   ⚡ Fastest: {fastest.test_name} ({fastest.time_seconds:.1f}s)")
            
            slowest = max(passed_tests, key=lambda r: r.time_seconds)
            print(f"   🐌 Slowest: {slowest.test_name} ({slowest.time_seconds:.1f}s)")
            
            most_efficient = min(passed_tests, key=lambda r: r.iterations)
            print(f"   🎯 Most Efficient: {most_efficient.test_name} ({most_efficient.iterations} iter)")
        
        # Save results to JSON
        self.save_results(results)
        
        print("═"*70 + "\n")
    
    def save_results(self, results: List[TestResult]):
        """Save results to JSON file"""
        output_dir = "test_results"
        os.makedirs(output_dir, exist_ok=True)
        
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        output_file = os.path.join(output_dir, f"results_{timestamp}.json")
        
        data = {
            'timestamp': timestamp,
            'total_tests': len(results),
            'passed': sum(1 for r in results if r.success),
            'failed': sum(1 for r in results if not r.success),
            'results': [r.to_dict() for r in results]
        }
        
        with open(output_file, 'w') as f:
            json.dump(data, f, indent=2)
        
        print(f"\n💾 Results saved to: {output_file}")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description="RTL-Autopilot Comprehensive Test Suite",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                          # Run all tests
  %(prog)s --filter syntax          # Run only syntax tests
  %(prog)s --verbose                # Verbose output
  %(prog)s --max-iter 10            # More iterations
  %(prog)s --enable-testbench       # Enable testbench generation
        """
    )
    
    parser.add_argument('--test-dir', default='golden_tests', help='Test directory (default: golden_tests)')
    parser.add_argument('--filter', help='Filter tests by category or name')
    parser.add_argument('--max-iter', type=int, default=5, help='Max iterations per test (default: 5)')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')
    parser.add_argument('--no-cdc', action='store_true', help='Disable CDC detection')
    parser.add_argument('--enable-testbench', action='store_true', help='Enable testbench generation (slower)')
    
    args = parser.parse_args()
    
    # Create runner
    runner = TestRunner(
        test_dir=args.test_dir,
        max_iterations=args.max_iter,
        verbose=args.verbose,
        enable_cdc=not args.no_cdc,
        enable_testbench=args.enable_testbench
    )
    
    # Run tests
    results = runner.run_all(test_filter=args.filter)
    
    # Print report
    runner.print_report(results)
    
    # Exit code
    passed = sum(1 for r in results if r.success)
    total = len(results)
    
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())