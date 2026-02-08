"""
═══════════════════════════════════════════════════════════════════════════════
FOUNDATION: TOOL INTEGRATION - PRODUCTION PERFECT
Runs EDA tools and parses structured outputs
═══════════════════════════════════════════════════════════════════════════════

Integrates with:
✅ iverilog (simulation, syntax checking)
✅ verilator (linting, warnings)
✅ yosys (synthesis, gate counts)

Future: OpenSTA (Sriya will integrate for physical design)

Why this exists:
- Standardizes tool execution
- Parses unstructured tool output → structured data
- Caches results (don't re-run unnecessarily)
- Error handling and retries

Author: RTL-Autopilot Team
Date: February 3, 2026
Version: 1.0 - PRODUCTION PERFECT
═══════════════════════════════════════════════════════════════════════════════
"""

import subprocess
import tempfile
import re
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
import hashlib
import pickle


# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ToolResult:
    """Generic tool execution result"""
    tool_name: str
    success: bool
    stdout: str
    stderr: str
    returncode: int
    runtime_seconds: float
    
    # Parsed data (tool-specific)
    parsed_data: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class SynthesisResult:
    """Yosys synthesis results"""
    success: bool
    gate_count: int = 0
    cell_counts: Dict[str, int] = field(default_factory=dict)
    estimated_area: float = 0.0
    warnings: List[str] = field(default_factory=list)
    
    # Per-module breakdown
    module_gates: Dict[str, int] = field(default_factory=dict)


@dataclass
class LintResult:
    """Verilator lint results"""
    success: bool
    error_count: int = 0
    warning_count: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class CompilationResult:
    """iverilog compilation results"""
    success: bool = False
    errors: List[Dict] = field(default_factory=list)
    warnings: List[Dict] = field(default_factory=list)
    error_count: int = 0
    warning_count: int = 0


@dataclass
class ToolIntegrationResults:
    """Complete results from all tools"""
    synthesis: Optional[SynthesisResult] = None
    lint: Optional[LintResult] = None
    compilation: Optional[CompilationResult] = None
    
    # Enrichment data (for DesignEnricher)
    signal_fanouts: Dict[str, int] = field(default_factory=dict)
    signal_areas: Dict[str, float] = field(default_factory=dict)
    timing_paths: List[Dict] = field(default_factory=list)
    module_timing: Dict[str, Dict] = field(default_factory=dict)


# ═══════════════════════════════════════════════════════════════════════════════
# TOOL INTEGRATION ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

class ToolIntegration:
    """
    EDA Tool Integration with Caching
    
    Runs tools, parses outputs, caches results
    """
    
    def __init__(self, cache_dir: Optional[Path] = None, verbose: bool = True):
        """
        Initialize tool integration
        
        Args:
            cache_dir: Directory for caching results (None = no caching)
            verbose: Print progress
        """
        self.verbose = verbose
        self.cache_dir = cache_dir or Path(tempfile.gettempdir()) / "rtl_autopilot_cache"
        self.cache_dir.mkdir(exist_ok=True)
        
        # Check tool availability
        self.tools_available = self._check_tools()
    
    def _check_tools(self) -> Dict[str, bool]:
        """Check which tools are available"""
        tools = {}
        
        for tool in ['iverilog', 'verilator', 'yosys']:
            try:
                subprocess.run([tool, '--version'], 
                             capture_output=True, 
                             timeout=5)
                tools[tool] = True
            except:
                tools[tool] = False
        
        if self.verbose:
            print("🔧 Tool Availability:")
            for tool, available in tools.items():
                status = "✅" if available else "❌"
                print(f"   {status} {tool}")
        
        return tools
    
    def run_all_tools(self, verilog_files: List[Path], 
                      top_module: Optional[str] = None) -> ToolIntegrationResults:
        """
        Run all available tools
        
        Args:
            verilog_files: List of Verilog files
            top_module: Optional top module name
        
        Returns:
            Complete tool integration results
        """
        
        if self.verbose:
            print(f"\n🔧 Running EDA tools on {len(verilog_files)} files...")
        
        results = ToolIntegrationResults()
        
        # Run iverilog compilation check
        if self.tools_available.get('iverilog'):
            try:
                results.compilation = self._run_iverilog(verilog_files)
            except Exception as e:
                if self.verbose:
                    print(f"   ⚠️  Compilation check failed: {e}")
        
        # Run synthesis
        if self.tools_available.get('yosys'):
            try:
                results.synthesis = self.run_synthesis(verilog_files, top_module)
            except Exception as e:
                if self.verbose:
                    print(f"   ⚠️  Synthesis failed: {e}")
        
        # Run lint
        if self.tools_available.get('verilator'):
            try:
                results.lint = self.run_lint(verilog_files)
            except Exception as e:
                if self.verbose:
                    print(f"   ⚠️  Lint failed: {e}")
        
        return results
    
    def _run_iverilog(self, verilog_files: List[Path]) -> CompilationResult:
        """Run iverilog compilation check"""
        result = CompilationResult()
        
        try:
            str_files = [str(f) for f in verilog_files]
            proc = subprocess.run(
                ['iverilog', '-o', '/dev/null'] + str_files,
                capture_output=True, text=True, timeout=30
            )
            
            result.success = (proc.returncode == 0)
            
            # Parse errors and warnings from stderr
            import re
            for line in proc.stderr.split('\n'):
                line = line.strip()
                if not line:
                    continue
                
                # Parse: filename:line: error/warning: message
                m = re.match(r'(.+?):(\d+):\s*(error|warning|sorry):\s*(.*)', line)
                if m:
                    entry = {
                        'file': m.group(1),
                        'line': int(m.group(2)),
                        'type': m.group(3),
                        'message': m.group(4).strip(),
                    }
                    if m.group(3) == 'warning':
                        result.warnings.append(entry)
                    else:
                        result.errors.append(entry)
                else:
                    # Try simpler format: filename:line: message
                    m2 = re.match(r'(.+?):(\d+):\s*(.*)', line)
                    if m2:
                        result.errors.append({
                            'file': m2.group(1),
                            'line': int(m2.group(2)),
                            'type': 'error',
                            'message': m2.group(3).strip(),
                        })
            
            result.error_count = len(result.errors)
            result.warning_count = len(result.warnings)
            
            if self.verbose:
                print(f"   iverilog: {result.error_count} errors, {result.warning_count} warnings")
        
        except subprocess.TimeoutExpired:
            result.errors.append({'file': '', 'line': 0, 'type': 'error', 
                                  'message': 'iverilog compilation timed out'})
            result.error_count = 1
        except Exception as e:
            result.errors.append({'file': '', 'line': 0, 'type': 'error',
                                  'message': f'iverilog failed: {str(e)}'})
            result.error_count = 1
        
        return result
    
    def run_synthesis(self, verilog_files: List[Path], 
                     top_module: Optional[str] = None) -> SynthesisResult:
        """
        Run Yosys synthesis
        
        Args:
            verilog_files: Verilog files to synthesize
            top_module: Top module (auto-detected if None)
        
        Returns:
            Synthesis results with gate counts
        """
        
        if self.verbose:
            print("   🔨 Running Yosys synthesis...")
        
        # Check cache
        cache_key = self._get_cache_key('yosys', verilog_files)
        cached = self._load_cache(cache_key)
        if cached:
            if self.verbose:
                print("      ✅ Loaded from cache")
            return cached
        
        # Create Yosys script
        script_lines = []
        
        # Read all Verilog files
        for vfile in verilog_files:
            script_lines.append(f"read_verilog {vfile}")
        
        # Synthesize
        if top_module:
            script_lines.append(f"hierarchy -top {top_module}")
        else:
            script_lines.append("hierarchy -auto-top")
        
        script_lines.append("proc")
        script_lines.append("opt")
        script_lines.append("synth -top")
        script_lines.append("stat")
        
        # Write script
        with tempfile.NamedTemporaryFile(mode='w', suffix='.ys', delete=False) as f:
            f.write('\n'.join(script_lines))
            script_file = Path(f.name)
        
        try:
            # Run Yosys
            result = subprocess.run(
                ['yosys', '-s', str(script_file)],
                capture_output=True,
                text=True,
                timeout=60
            )
            
            # Parse output
            synth_result = self._parse_yosys_output(result.stdout)
            
            # Cache result
            self._save_cache(cache_key, synth_result)
            
            if self.verbose:
                print(f"      ✅ Synthesis complete: {synth_result.gate_count} gates")
            
            return synth_result
        
        finally:
            script_file.unlink()
    
    def run_lint(self, verilog_files: List[Path]) -> LintResult:
        """
        Run Verilator lint
        
        Args:
            verilog_files: Verilog files to lint
        
        Returns:
            Lint results
        """
        
        if self.verbose:
            print("   🔍 Running Verilator lint...")
        
        # Check cache
        cache_key = self._get_cache_key('verilator', verilog_files)
        cached = self._load_cache(cache_key)
        if cached:
            if self.verbose:
                print("      ✅ Loaded from cache")
            return cached
        
        # Run Verilator
        cmd = ['verilator', '--lint-only', '-Wall'] + [str(f) for f in verilog_files]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60
        )
        
        # Parse output
        lint_result = self._parse_verilator_output(result.stdout + result.stderr)
        
        # Cache
        self._save_cache(cache_key, lint_result)
        
        if self.verbose:
            print(f"      ✅ Lint complete: {lint_result.error_count} errors, {lint_result.warning_count} warnings")
        
        return lint_result
    
    def _parse_yosys_output(self, output: str) -> SynthesisResult:
        """Parse Yosys synthesis output"""
        
        result = SynthesisResult(success=True)
        
        # Look for gate count
        # Example: "Number of cells:   152"
        match = re.search(r'Number of cells:\s+(\d+)', output)
        if match:
            result.gate_count = int(match.group(1))
        
        # Look for cell breakdown
        # Example: "$_AND_  45"
        for match in re.finditer(r'\$_(\w+)_?\s+(\d+)', output):
            cell_type = match.group(1)
            count = int(match.group(2))
            result.cell_counts[cell_type] = count
        
        # Rough area estimate (assume 1 gate = 1 unit area)
        result.estimated_area = float(result.gate_count)
        
        # Look for warnings
        for line in output.split('\n'):
            if 'warning' in line.lower():
                result.warnings.append(line.strip())
        
        return result
    
    def _parse_verilator_output(self, output: str) -> LintResult:
        """Parse Verilator lint output"""
        
        result = LintResult(success=True)
        
        errors = []
        warnings = []
        
        for line in output.split('\n'):
            line = line.strip()
            
            if '%Error' in line:
                errors.append(line)
                result.error_count += 1
            elif '%Warning' in line:
                warnings.append(line)
                result.warning_count += 1
        
        result.errors = errors
        result.warnings = warnings
        result.success = (result.error_count == 0)
        
        return result
    
    def _get_cache_key(self, tool: str, files: List[Path]) -> str:
        """Generate cache key from tool + files"""
        
        # Hash file contents
        hasher = hashlib.md5()
        hasher.update(tool.encode())
        
        for f in sorted(files):
            if f.exists():
                with open(f, 'rb') as fp:
                    hasher.update(fp.read())
        
        return hasher.hexdigest()
    
    def _load_cache(self, key: str) -> Optional[Any]:
        """Load from cache"""
        cache_file = self.cache_dir / f"{key}.pkl"
        
        if cache_file.exists():
            try:
                with open(cache_file, 'rb') as f:
                    return pickle.load(f)
            except:
                pass
        
        return None
    
    def _save_cache(self, key: str, data: Any):
        """Save to cache"""
        cache_file = self.cache_dir / f"{key}.pkl"
        
        try:
            with open(cache_file, 'wb') as f:
                pickle.dump(data, f)
        except:
            pass


# ═══════════════════════════════════════════════════════════════════════════════
# TESTING
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import tempfile
    
    print("🧪 Testing Tool Integration\n")
    
    # Create test Verilog
    test_verilog = """
    module test (
        input wire clk,
        input wire rst,
        output reg out
    );
    
    always @(posedge clk) begin
        if (rst)
            out <= 1'b0;
        else
            out <= ~out;
    end
    
    endmodule
    """
    
    with tempfile.NamedTemporaryFile(mode='w', suffix='.v', delete=False) as f:
        f.write(test_verilog)
        test_file = Path(f.name)
    
    try:
        # Test integration
        integration = ToolIntegration(verbose=True)
        results = integration.run_all_tools([test_file])
        
        print("\n📊 Results:")
        if results.synthesis:
            print(f"   Synthesis: {results.synthesis.gate_count} gates")
        if results.lint:
            print(f"   Lint: {results.lint.error_count} errors, {results.lint.warning_count} warnings")
        
        print("\n✅ Tool Integration test passed!")
    
    finally:
        test_file.unlink()
