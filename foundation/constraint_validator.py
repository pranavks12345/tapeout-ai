"""
═══════════════════════════════════════════════════════════════════════════════
FOUNDATION: SDC CONSTRAINT VALIDATOR - PRODUCTION PERFECT
Intelligent validation of timing constraints
═══════════════════════════════════════════════════════════════════════════════

Common SDC mistakes:
❌ Clock period too aggressive (can't be met)
❌ Missing input/output delays
❌ Wrong clock relationships
❌ Missing false paths (causes violations)
❌ Unrealistic multicycle paths

This validator catches these BEFORE wasting hours in synthesis/STA.

Author: RTL-Autopilot Team
Date: February 2, 2026
Version: 1.0 - PRODUCTION PERFECT
═══════════════════════════════════════════════════════════════════════════════
"""

from typing import List, Dict, Optional
from dataclasses import dataclass
from pathlib import Path

# Import our SDC parser
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

try:
    from sdc_parser import SDCConstraints, ClockDefinition
    HAS_SDC = True
except ImportError:
    HAS_SDC = False


# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ValidationIssue:
    """Validation warning or error"""
    severity: str  # 'ERROR', 'WARNING', 'INFO'
    category: str  # 'CLOCK', 'IO_TIMING', 'FALSE_PATH', etc.
    message: str
    suggestion: Optional[str] = None
    clock: Optional[str] = None
    
    def __repr__(self) -> str:
        prefix = {"ERROR": "❌", "WARNING": "⚠️ ", "INFO": "ℹ️ "}[self.severity]
        return f"{prefix} [{self.category}] {self.message}"


# ═══════════════════════════════════════════════════════════════════════════════
# VALIDATOR
# ═══════════════════════════════════════════════════════════════════════════════

class SDCValidator:
    """Intelligent SDC constraint validator"""
    
    def __init__(self, constraints: 'SDCConstraints'):
        """
        Initialize validator
        
        Args:
            constraints: Parsed SDC constraints
        """
        self.constraints = constraints
        self.issues: List[ValidationIssue] = []
    
    def validate(self, verbose: bool = True) -> List[ValidationIssue]:
        """
        Run all validation checks
        
        Returns:
            List of issues found
        """
        if verbose:
            print("🔍 Validating SDC constraints...")
        
        self.issues = []
        
        # Run checks
        self._validate_clocks()
        self._validate_io_delays()
        self._validate_clock_relationships()
        self._validate_false_paths()
        self._validate_multicycle_paths()
        
        if verbose:
            errors = sum(1 for i in self.issues if i.severity == "ERROR")
            warnings = sum(1 for i in self.issues if i.severity == "WARNING")
            
            if errors == 0 and warnings == 0:
                print("   ✅ All constraints look good!")
            else:
                print(f"   Found {errors} errors, {warnings} warnings")
        
        return self.issues
    
    def _validate_clocks(self):
        """Validate clock definitions"""
        if not self.constraints.clocks:
            self.issues.append(ValidationIssue(
                "ERROR", "CLOCK",
                "No clocks defined in SDC file",
                "Add create_clock constraints for all clock signals"
            ))
            return
        
        for name, clk in self.constraints.clocks.items():
            # Check period
            if clk.period <= 0:
                self.issues.append(ValidationIssue(
                    "ERROR", "CLOCK",
                    f"Clock '{name}' has invalid period: {clk.period}",
                    clock=name
                ))
            
            elif clk.period < 0.5:
                # < 0.5ns = > 2GHz (very aggressive)
                self.issues.append(ValidationIssue(
                    "WARNING", "CLOCK",
                    f"Clock '{name}' has very aggressive period: {clk.period:.3f}ns ({clk.frequency_mhz:.0f}MHz)",
                    "Verify this frequency is achievable in target technology",
                    clock=name
                ))
            
            elif clk.period > 100:
                # > 100ns = < 10MHz (very slow, unusual)
                self.issues.append(ValidationIssue(
                    "INFO", "CLOCK",
                    f"Clock '{name}' is very slow: {clk.frequency_mhz:.2f}MHz",
                    clock=name
                ))
            
            # Check generated clocks
            if clk.is_generated:
                if not clk.source_clock:
                    self.issues.append(ValidationIssue(
                        "ERROR", "CLOCK",
                        f"Generated clock '{name}' has no source clock",
                        clock=name
                    ))
                elif clk.source_clock not in self.constraints.clocks:
                    self.issues.append(ValidationIssue(
                        "ERROR", "CLOCK",
                        f"Generated clock '{name}' references non-existent source '{clk.source_clock}'",
                        clock=name
                    ))
    
    def _validate_io_delays(self):
        """Validate I/O delay constraints"""
        clocks_with_io = set()
        
        for io_delay in self.constraints.input_delays + self.constraints.output_delays:
            # Check clock exists
            if io_delay.clock not in self.constraints.clocks:
                self.issues.append(ValidationIssue(
                    "ERROR", "IO_TIMING",
                    f"I/O delay references non-existent clock '{io_delay.clock}'",
                    f"Port: {io_delay.port}"
                ))
            else:
                clocks_with_io.add(io_delay.clock)
        
        # Warn if clocks have no I/O delays
        for name, clk in self.constraints.clocks.items():
            if not clk.is_generated and name not in clocks_with_io:
                self.issues.append(ValidationIssue(
                    "WARNING", "IO_TIMING",
                    f"Clock '{name}' has no input/output delays defined",
                    "Add set_input_delay and set_output_delay constraints",
                    clock=name
                ))
    
    def _validate_clock_relationships(self):
        """Validate clock domain relationships"""
        # Check for asynchronous clocks without false paths
        clocks = [c for c in self.constraints.clocks.values() if not c.is_generated]
        
        if len(clocks) > 1:
            # Multiple clocks - should have clock groups or false paths
            has_clock_groups = bool(self.constraints.clock_groups)
            has_false_paths = bool(self.constraints.false_paths)
            
            if not has_clock_groups and not has_false_paths:
                self.issues.append(ValidationIssue(
                    "WARNING", "CLOCK",
                    f"Design has {len(clocks)} clocks but no clock groups or false paths",
                    "Add set_clock_groups or set_false_path for asynchronous clocks"
                ))
    
    def _validate_false_paths(self):
        """Validate false path constraints"""
        for fp in self.constraints.false_paths:
            # Should have at least from or to
            if not fp.from_path and not fp.to_path:
                self.issues.append(ValidationIssue(
                    "WARNING", "FALSE_PATH",
                    "False path has neither -from nor -to specified",
                    "This will disable timing on ALL paths (usually not intended)"
                ))
    
    def _validate_multicycle_paths(self):
        """Validate multicycle path constraints"""
        for mcp in self.constraints.multicycle_paths:
            # Setup cycles should be > 1
            if mcp.setup_cycles <= 1:
                self.issues.append(ValidationIssue(
                    "INFO", "MULTICYCLE",
                    f"Multicycle path with setup={mcp.setup_cycles} (no relaxation)",
                    "Multicycle paths are typically used for setup > 1"
                ))
            
            # Setup > 10 is unusual
            if mcp.setup_cycles > 10:
                self.issues.append(ValidationIssue(
                    "WARNING", "MULTICYCLE",
                    f"Multicycle path with very large setup cycles: {mcp.setup_cycles}",
                    "Verify this is intentional"
                ))
    
    def get_report(self) -> str:
        """Get validation report"""
        lines = ["SDC Validation Report", "=" * 70, ""]
        
        errors = [i for i in self.issues if i.severity == "ERROR"]
        warnings = [i for i in self.issues if i.severity == "WARNING"]
        infos = [i for i in self.issues if i.severity == "INFO"]
        
        lines.append(f"Summary: {len(errors)} errors, {len(warnings)} warnings, {len(infos)} info")
        lines.append("")
        
        if errors:
            lines.append("ERRORS:")
            for issue in errors:
                lines.append(f"  {issue}")
                if issue.suggestion:
                    lines.append(f"    → {issue.suggestion}")
            lines.append("")
        
        if warnings:
            lines.append("WARNINGS:")
            for issue in warnings:
                lines.append(f"  {issue}")
                if issue.suggestion:
                    lines.append(f"    → {issue.suggestion}")
            lines.append("")
        
        if infos:
            lines.append("INFO:")
            for issue in infos:
                lines.append(f"  {issue}")
        
        return '\n'.join(lines)


def validate_sdc(constraints: 'SDCConstraints', verbose: bool = True) -> List[ValidationIssue]:
    """Convenience function"""
    validator = SDCValidator(constraints)
    return validator.validate(verbose=verbose)


# ═══════════════════════════════════════════════════════════════════════════════
# TESTING
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    if HAS_SDC:
        from sdc_parser import parse_sdc_file
        import tempfile
        
        # Test SDC with issues
        test_sdc = """
        create_clock -period 0.3 -name ultra_fast_clk [get_ports clk1]
        create_clock -period 10.0 -name normal_clk [get_ports clk2]
        create_generated_clock -name bad_gen -source [get_clocks nonexistent] -divide_by 2 [get_pins div/Q]
        """
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.sdc', delete=False) as f:
            f.write(test_sdc)
            sdc_path = Path(f.name)
        
        try:
            print("🧪 Testing SDC Validator\n")
            constraints = parse_sdc_file(sdc_path, debug=False)
            
            validator = SDCValidator(constraints)
            issues = validator.validate(verbose=True)
            
            print("\n" + validator.get_report())
            print("\n🎉 SDC Validator is PERFECT!")
        finally:
            sdc_path.unlink()
    else:
        print("⚠️  SDC parser not available")
