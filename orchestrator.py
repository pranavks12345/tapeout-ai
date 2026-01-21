"""
RTL-Autopilot Orchestrator - Multi-Agent Coordination

The Master Coordinator that brings everything together:
- DesignerAgent: Analyzes code structure
- VerifierAgent: Runs all verification tools
- ReasonerAgent: Queries KG + AI analysis
- HealerAgent: Generates fixes with Claude

Iteration loop (max 5):
  1. Design analysis (once at start)
  2. Verify code
  3. If all pass → SUCCESS!
  4. If failures → Reason → Heal → Loop back to step 2

This is Level 4 autonomy for hardware design!

Author: Pranav
Date: January 21, 2026
"""

from typing import Dict, List, Optional
from dataclasses import dataclass
from enum import Enum
import time
import sys
import os

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from agents.designer_agent import DesignerAgent
from agents.verifier_agent import VerifierAgent
from agents.reasoner_agent import ReasonerAgent
from agents.healer_agent import HealerAgent


class FixStatus(Enum):
    """Status of healing attempt"""
    SUCCESS = "success"
    FAILED = "failed"
    MAX_ITERATIONS = "max_iterations"


@dataclass
class HealingResult:
    """Result of healing process"""
    status: FixStatus
    iterations: int
    final_code: str
    original_errors: int
    errors_fixed: int
    history: List[Dict]
    time_seconds: float
    total_tokens: int


class Orchestrator:
    """Master coordinator for multi-agent healing"""
    
    def __init__(self, max_iterations: int = 5, verbose: bool = True):
        """
        Initialize orchestrator
        
        Args:
            max_iterations: Maximum fix attempts
            verbose: Print progress
        """
        self.max_iterations = max_iterations
        self.verbose = verbose
        
        # Initialize all agents
        self.designer = DesignerAgent()
        self.verifier = VerifierAgent()
        self.reasoner = ReasonerAgent()
        self.healer = HealerAgent()
    
    def heal(self, verilog_code: str, spec: Optional[str] = None,
            target_freq_mhz: Optional[float] = None) -> HealingResult:
        """
        Autonomous healing loop
        
        Args:
            verilog_code: Buggy Verilog code
            spec: Optional user description
            target_freq_mhz: Target clock frequency for timing
        
        Returns:
            HealingResult with final code and metrics
        """
        
        start_time = time.time()
        
        if self.verbose:
            print("\n" + "="*70)
            print("🔥 RTL-AUTOPILOT - AUTONOMOUS HEALING AGENT")
            print("="*70)
            print(f"Max iterations: {self.max_iterations}")
            if target_freq_mhz:
                print(f"Target frequency: {target_freq_mhz} MHz")
            print("="*70)
        
        # STEP 1: DESIGN ANALYSIS (once at start)
        if self.verbose:
            print("\n📐 STEP 1: DESIGN ANALYSIS")
            print("-"*70)
        
        design_analysis = self.designer.analyze(verilog_code, spec)
        
        if self.verbose:
            print(f"✅ {self.designer.get_summary(design_analysis)}")
            
            if design_analysis.get('potential_issues'):
                print(f"\n⚠️  Potential issues detected:")
                for issue in design_analysis['potential_issues'][:3]:
                    print(f"   - {issue}")
        
        # Initialize state
        current_code = verilog_code
        iteration_history = []
        original_error_count = 0
        total_tokens = 0
        
        # ITERATION LOOP
        for iteration in range(1, self.max_iterations + 1):
            
            if self.verbose:
                print(f"\n{'='*70}")
                print(f"🔄 ITERATION {iteration}/{self.max_iterations}")
                print('='*70)
            
            # STEP 2: VERIFICATION
            if self.verbose:
                print("\n🔍 STEP 2: VERIFICATION")
                print("-"*70)
            
            verification_results = self.verifier.verify_all(
                current_code,
                design_analysis,
                target_freq_mhz
            )
            
            if self.verbose:
                print(f"\n   {self.verifier.get_summary(verification_results)}")
            
            # Track original error count
            if iteration == 1:
                original_error_count = len(verification_results.get('all_issues', []))
            
            # Check if all passed
            if verification_results['success']:
                # SUCCESS!
                elapsed = time.time() - start_time
                
                if self.verbose:
                    print(f"\n{'='*70}")
                    print("🎉 SUCCESS! ALL CHECKS PASSED!")
                    print('='*70)
                    print(f"✅ Iterations: {iteration}")
                    print(f"✅ Time: {elapsed:.1f} seconds")
                    print(f"✅ Original errors: {original_error_count}")
                    print(f"✅ Tokens used: {total_tokens:,}")
                
                return HealingResult(
                    status=FixStatus.SUCCESS,
                    iterations=iteration,
                    final_code=current_code,
                    original_errors=original_error_count,
                    errors_fixed=original_error_count,
                    history=iteration_history,
                    time_seconds=elapsed,
                    total_tokens=total_tokens
                )
            
            # STEP 3: REASONING
            if self.verbose:
                print("\n🧠 STEP 3: REASONING (AI + Knowledge Graph)")
                print("-"*70)
            
            reasoning = self.reasoner.analyze_failures(
                current_code,
                design_analysis,
                verification_results,
                iteration_history
            )
            
            if self.verbose:
                print(f"\n   Strategy: {reasoning['overall_strategy']}")
                if reasoning.get('insights'):
                    print(f"   Confidence: {reasoning['insights'][0]['confidence']}")
            
            # STEP 4: HEALING
            if self.verbose:
                print("\n🩹 STEP 4: HEALING (Generate Fix)")
                print("-"*70)
            
            healing_result = self.healer.generate_fix(
                current_code,
                design_analysis,
                reasoning,
                iteration_history
            )
            
            if self.verbose:
                if healing_result['success']:
                    print(f"\n   ✅ Fix generated")
                    print(f"   Changes:")
                    for change in healing_result['changes_made']:
                        print(f"      - {change}")
                else:
                    print(f"\n   ❌ Fix generation failed: {healing_result.get('error', 'Unknown')}")
            
            # Track tokens
            total_tokens += healing_result.get('tokens_used', 0)
            
            # Update code
            if healing_result['success']:
                current_code = healing_result['fixed_code']
            
            # Save to history
            iteration_history.append({
                'iteration': iteration,
                'verification': verification_results,
                'reasoning': reasoning,
                'healing': healing_result,
                'code': current_code
            })
        
        # Max iterations reached
        elapsed = time.time() - start_time
        remaining_errors = len(verification_results.get('all_issues', []))
        
        if self.verbose:
            print(f"\n{'='*70}")
            print(f"⚠️  MAX ITERATIONS REACHED ({self.max_iterations})")
            print('='*70)
            print(f"Original errors: {original_error_count}")
            print(f"Remaining errors: {remaining_errors}")
            print(f"Errors fixed: {original_error_count - remaining_errors}")
            print(f"Time: {elapsed:.1f} seconds")
            print(f"Tokens: {total_tokens:,}")
        
        return HealingResult(
            status=FixStatus.MAX_ITERATIONS,
            iterations=self.max_iterations,
            final_code=current_code,
            original_errors=original_error_count,
            errors_fixed=original_error_count - remaining_errors,
            history=iteration_history,
            time_seconds=elapsed,
            total_tokens=total_tokens
        )
    
    def close(self):
        """Close agent connections"""
        self.reasoner.close()


# CLI Interface
def main():
    """Command-line interface"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="RTL-Autopilot: Autonomous Verilog Healing Agent"
    )
    parser.add_argument('file', help='Verilog file to fix')
    parser.add_argument('--spec', help='Optional module specification')
    parser.add_argument('--freq', type=float, help='Target frequency in MHz')
    parser.add_argument('--max-iter', type=int, default=5, help='Max iterations')
    parser.add_argument('--output', '-o', help='Output file for fixed code')
    parser.add_argument('--quiet', '-q', action='store_true', help='Quiet mode')
    
    args = parser.parse_args()
    
    # Read input file
    try:
        with open(args.file, 'r') as f:
            verilog_code = f.read()
    except FileNotFoundError:
        print(f"❌ Error: File '{args.file}' not found")
        return 1
    
    # Run orchestrator
    orchestrator = Orchestrator(
        max_iterations=args.max_iter,
        verbose=not args.quiet
    )
    
    result = orchestrator.heal(
        verilog_code,
        spec=args.spec,
        target_freq_mhz=args.freq
    )
    
    orchestrator.close()
    
    # Save output
    if args.output:
        with open(args.output, 'w') as f:
            f.write(result.final_code)
        print(f"\n💾 Fixed code saved to: {args.output}")
    elif result.status == FixStatus.SUCCESS:
        print(f"\n{'='*70}")
        print("FIXED CODE:")
        print('='*70)
        print(result.final_code)
    
    return 0 if result.status == FixStatus.SUCCESS else 1


if __name__ == "__main__":
    exit(main())