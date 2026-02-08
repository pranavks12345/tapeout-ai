"""
Verilator Real Coverage — Production Grade.
Auto-generates C++ testbench from foundation intel, runs verilator --coverage,
parses real line + branch coverage data. Replaces proxy estimates with actual numbers.
"""

from typing import Dict, List, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass, field
import subprocess, tempfile, shutil, os, sys, re

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))


@dataclass
class VerilatorCovResult:
    success: bool = False
    line_coverage: float = 0.0
    branch_coverage: float = 0.0
    total_lines: int = 0
    covered_lines: int = 0
    total_branches: int = 0
    covered_branches: int = 0
    line_details: Dict[str, int] = field(default_factory=dict)   # line_num -> hit_count
    branch_details: Dict[str, int] = field(default_factory=dict) # "Ln:if/else" -> hit_count
    uncovered_lines: List[int] = field(default_factory=list)
    uncovered_branches: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


class VerilatorCoverageRunner:
    """
    Generate C++ harness from foundation intel, run verilator --coverage,
    parse real line+branch data.
    """

    def __init__(self, verbose=True):
        self.verbose = verbose
        self._verilator = shutil.which("verilator")

    @property
    def available(self) -> bool:
        return self._verilator is not None

    def run(self, design_path: Path, unified_db,
            sim_cycles: int = 2000, timeout: int = 60) -> VerilatorCovResult:
        if self.verbose:
            print("      📐 Verilator coverage:", end=" ", flush=True)

        if not self.available:
            if self.verbose: print("❌ verilator not installed")
            return VerilatorCovResult(errors=["verilator not found"])

        # Extract intel from foundation
        intel = self._extract_intel(unified_db)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)

            # Copy design
            design_copy = tmpdir / design_path.name
            shutil.copy(design_path, design_copy)

            # Generate C++ harness
            cpp_path = tmpdir / "tb.cpp"
            cpp_code = self._generate_cpp(intel, design_path.stem, sim_cycles)
            cpp_path.write_text(cpp_code)

            # Verilator compile
            try:
                comp = subprocess.run(
                    [self._verilator, "--cc", "--coverage",
                     str(design_copy), "--exe", str(cpp_path),
                     "--build", "-j", "2",
                     "--Mdir", str(tmpdir / "obj_dir")],
                    capture_output=True, text=True, timeout=timeout,
                    cwd=str(tmpdir))
            except subprocess.TimeoutExpired:
                if self.verbose: print("⏰ compile timeout")
                return VerilatorCovResult(errors=["compile timeout"])

            if comp.returncode != 0:
                if self.verbose: print("❌ compile")
                return VerilatorCovResult(errors=[comp.stderr[:200]])

            # Find executable
            top_name = design_path.stem
            # Verilator names the executable V<filename>
            exe_name = f"V{top_name}"
            exe_path = tmpdir / "obj_dir" / exe_name
            if not exe_path.exists():
                # Try alternate naming
                for candidate in (tmpdir / "obj_dir").glob("V*"):
                    if candidate.is_file() and os.access(candidate, os.X_OK):
                        exe_path = candidate
                        break

            if not exe_path.exists():
                if self.verbose: print("❌ no executable")
                return VerilatorCovResult(errors=["executable not found"])

            # Run simulation
            try:
                run = subprocess.run(
                    [str(exe_path)], capture_output=True, text=True,
                    timeout=timeout, cwd=str(tmpdir))
            except subprocess.TimeoutExpired:
                if self.verbose: print("⏰ sim timeout")
                return VerilatorCovResult(errors=["simulation timeout"])

            # Parse coverage data
            cov_file = tmpdir / "coverage.dat"
            if not cov_file.exists():
                if self.verbose: print("❌ no coverage.dat")
                return VerilatorCovResult(errors=["no coverage data"])

            result = self._parse_coverage(cov_file)

            if self.verbose:
                print(f"✅ line={result.line_coverage:.0%} "
                      f"({result.covered_lines}/{result.total_lines}), "
                      f"branch={result.branch_coverage:.0%} "
                      f"({result.covered_branches}/{result.total_branches})")

            return result

    def _extract_intel(self, unified_db) -> dict:
        inputs = [(p.name, p.width) for p in unified_db.get_input_ports()]
        outputs = [(p.name, p.width) for p in unified_db.get_output_ports()]
        fsms = unified_db.enriched.fsms

        clock = None
        reset = None
        reset_active_low = False
        data_inputs = []

        for name, w in inputs:
            nl = name.lower()
            if 'clk' in nl or 'clock' in nl:
                clock = name
            elif 'rst' in nl or 'reset' in nl:
                reset = name
                reset_active_low = 'n' in nl or nl.endswith('_b')
            else:
                data_inputs.append((name, w))

        fsm_info = []
        for f in fsms:
            var = f.state_signal.rsplit('.', 1)[-1] if '.' in f.state_signal else f.state_signal
            fsm_info.append({
                'var': var,
                'num_states': f.num_states,
                'transitions': [(t.from_state, t.to_state) for t in f.transitions],
            })

        return {
            'clock': clock or 'clk',
            'reset': reset,
            'reset_active_low': reset_active_low,
            'data_inputs': data_inputs,
            'inputs': inputs,
            'outputs': outputs,
            'fsms': fsm_info,
        }

    def _generate_cpp(self, intel, module_name: str, sim_cycles: int) -> str:
        top_class = f"V{module_name}"
        clk = intel['clock']
        rst = intel['reset']
        rst_val_assert = '0' if intel['reset_active_low'] else '1'
        rst_val_deassert = '1' if intel['reset_active_low'] else '0'
        has_fsm = len(intel['fsms']) > 0
        num_states = intel['fsms'][0]['num_states'] if has_fsm else 1

        # Build stimulus
        stim_lines = []
        data_inputs = intel['data_inputs']

        # Normal FSM traversals
        for cycle in range(min(6, sim_cycles // (num_states + 5))):
            for name, w in data_inputs:
                max_val = (1 << w) - 1
                val = (cycle * 37 + 13) % (max_val + 1)
                stim_lines.append(f"    top->{name} = {val};")
            # Assert triggers (1-bit data inputs)
            for name, w in data_inputs:
                if w == 1:
                    stim_lines.append(f"    top->{name} = 1;")
            stim_lines.append(f"    tick(top);")
            for name, w in data_inputs:
                if w == 1:
                    stim_lines.append(f"    top->{name} = 0;")
            stim_lines.append(f"    for(int j=0;j<{num_states+3};j++) tick(top);")

        # Repeated operations for counter overflow / error states
        stim_lines.append(f"    // Repeated ops for error states")
        for rep in range(15):
            for name, w in data_inputs:
                val = (rep * 17 + 5) % ((1 << w) - 1) if w > 1 else 1
                stim_lines.append(f"    top->{name} = {val};")
            stim_lines.append(f"    tick(top);")
            for name, w in data_inputs:
                if w == 1:
                    stim_lines.append(f"    top->{name} = 0;")
            stim_lines.append(f"    for(int j=0;j<{num_states+2};j++) tick(top);")

        # Edge cases
        for name, w in data_inputs:
            max_val = (1 << w) - 1
            if w > 1:
                stim_lines.append(f"    top->{name} = {max_val};")
            else:
                stim_lines.append(f"    top->{name} = 1;")
        stim_lines.append(f"    for(int i=0;i<{num_states*5};i++) tick(top);")
        for name, w in data_inputs:
            stim_lines.append(f"    top->{name} = 0;")
        stim_lines.append(f"    for(int i=0;i<{num_states*5};i++) tick(top);")

        stim_block = "\n".join(stim_lines)

        # Build zero-init for all inputs
        init_lines = []
        for name, w in intel['inputs']:
            if name != clk and name != rst:
                init_lines.append(f"    top->{name} = 0;")
        init_block = "\n".join(init_lines)

        return f"""#include "{top_class}.h"
#include "verilated.h"
#include "verilated_cov.h"

void tick({top_class}* top) {{
    top->{clk} = 0; top->eval();
    top->{clk} = 1; top->eval();
}}

int main(int argc, char** argv) {{
    Verilated::commandArgs(argc, argv);
    {top_class}* top = new {top_class};

    // Init
{init_block}
    top->{rst} = {rst_val_assert};
    for(int i=0;i<10;i++) tick(top);
    top->{rst} = {rst_val_deassert};
    for(int i=0;i<5;i++) tick(top);

    // Stimulus
{stim_block}

    VerilatedCov::write("coverage.dat");
    delete top;
    return 0;
}}
"""

    def _parse_coverage(self, cov_file: Path) -> VerilatorCovResult:
        raw = cov_file.read_bytes()
        line_hits = {}
        branch_hits = {}

        for line in raw.split(b'\n'):
            if not line.startswith(b"C '"):
                continue
            try:
                data_start = line.index(b"'") + 1
                data_end = line.rindex(b"'")
                count = int(line[data_end + 2:].strip())
                data = line[data_start:data_end]
            except (ValueError, IndexError):
                continue

            fields = {}
            for part in data.split(b'\x01'):
                if b'\x02' in part:
                    k, v = part.split(b'\x02', 1)
                    fields[k.decode(errors='replace')] = v.decode(errors='replace')

            page = fields.get('page', '')
            lineno = fields.get('l', '?')
            operation = fields.get('o', '')

            if 'v_line' in page:
                ln = int(lineno) if lineno.isdigit() else 0
                line_hits[ln] = line_hits.get(ln, 0) + count
            elif 'v_branch' in page:
                key = f"L{lineno}:{operation}"
                branch_hits[key] = count

        result = VerilatorCovResult(success=True)
        result.line_details = line_hits
        result.branch_details = branch_hits

        result.total_lines = len(line_hits)
        result.covered_lines = sum(1 for c in line_hits.values() if c > 0)
        result.line_coverage = result.covered_lines / result.total_lines if result.total_lines > 0 else 0

        result.total_branches = len(branch_hits)
        result.covered_branches = sum(1 for c in branch_hits.values() if c > 0)
        result.branch_coverage = result.covered_branches / result.total_branches if result.total_branches > 0 else 0

        result.uncovered_lines = [ln for ln, c in line_hits.items() if c == 0]
        result.uncovered_branches = [k for k, c in branch_hits.items() if c == 0]

        return result
