"""
Yosys Synthesis Runner — Real gate-level analysis.
Runs actual synthesis, extracts real cell counts, maps to tech library.
"""

from typing import Dict, Optional, List
from pathlib import Path
from dataclasses import dataclass, field
import subprocess, tempfile, json, shutil


@dataclass
class SynthResult:
    success: bool = False
    cell_counts: Dict[str, int] = field(default_factory=dict)
    total_cells: int = 0
    mapped_cells: Dict[str, int] = field(default_factory=dict)
    total_dff: int = 0
    total_comb: int = 0
    raw_json: dict = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)

    @property
    def total_gate_equivalents(self) -> float:
        ge = 0.0
        for ct, n in self.cell_counts.items():
            if 'DFF' in ct:
                ge += n * 6.67
            elif 'MUX' in ct:
                ge += n * 2.67
            elif 'XOR' in ct or 'XNOR' in ct:
                ge += n * 3.0
            else:
                ge += n * 1.0
        return ge


# Yosys internal cell -> FreePDK45 library cell
_CELL_MAP = {
    '$_NOT_': 'INV_X1', '$_AND_': 'AND2_X1', '$_ANDNOT_': 'NAND2_X1',
    '$_NAND_': 'NAND2_X1', '$_OR_': 'OR2_X1', '$_ORNOT_': 'NOR2_X1',
    '$_NOR_': 'NOR2_X1', '$_XOR_': 'XOR2_X1', '$_XNOR_': 'XNOR2_X1',
    '$_MUX_': 'MUX2_X1', '$_BUF_': 'BUF_X1',
    '$_DFF_P_': 'DFF_X1', '$_DFF_N_': 'DFF_X1',
    '$_DFF_PP0_': 'DFF_X1', '$_DFF_PP1_': 'DFF_X1',
    '$_DFF_PN0_': 'DFF_X1', '$_DFF_PN1_': 'DFF_X1',
    '$_DFFE_PP_': 'DFF_X1', '$_DFFE_PN_': 'DFF_X1',
    '$_DFFE_PP0P_': 'DFF_X1', '$_DFFE_PP1P_': 'DFF_X1',
    '$_DFFE_PN0P_': 'DFF_X1', '$_DFFE_PN1P_': 'DFF_X1',
    '$_DFFE_PN0N_': 'DFF_X1',
}


def run_synthesis(design_path, top_module: Optional[str] = None,
                  extra_files: Optional[List[Path]] = None,
                  timeout: int = 30) -> SynthResult:
    """Run Yosys synthesis and extract real cell counts.
    
    Args:
        design_path: Single .v file OR directory of .v files
        top_module: Optional top module name
        extra_files: Optional additional .v files to include
        timeout: Synthesis timeout in seconds
        
    IMPORTANT: Single file = ONLY that file. No sibling auto-discovery.
    """
    if not shutil.which("yosys"):
        return SynthResult(errors=["yosys not found"])

    # Resolve file list — STRICT: only what's explicitly given
    if isinstance(design_path, (list, tuple)):
        verilog_files = [Path(f) for f in design_path]
    else:
        design_path = Path(design_path)
        if design_path.is_dir():
            verilog_files = sorted(design_path.glob("*.v"))
            if not verilog_files:
                return SynthResult(errors=[f"No .v files in {design_path}"])
        else:
            # Single file: ONLY this file. No sibling discovery.
            verilog_files = [design_path]
    
    # Add extra files if provided
    if extra_files:
        existing = set(str(f) for f in verilog_files)
        for ef in extra_files:
            if str(ef) not in existing:
                verilog_files.append(Path(ef))

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        json_out = tmpdir / "stats.json"

        top_cmd = f"-top {top_module}" if top_module else ""
        read_cmds = "\n".join(f"read_verilog {f}" for f in verilog_files)
        script = f"{read_cmds}\nsynth {top_cmd}\nstat\nwrite_json {json_out}\n"
        script_path = tmpdir / "synth.ys"
        script_path.write_text(script)

        try:
            r = subprocess.run(
                ["yosys", "-q", str(script_path)],
                capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return SynthResult(errors=["synthesis timeout"])

        if not json_out.exists():
            return SynthResult(errors=[r.stderr[:300] if r.stderr else "no output"])

        try:
            data = json.loads(json_out.read_text())
        except json.JSONDecodeError as e:
            return SynthResult(errors=[f"JSON parse: {e}"])

        result = SynthResult(success=True, raw_json=data)

        # Extract cell counts from JSON
        modules = data.get("modules", {})
        for mname, mdata in modules.items():
            cells = mdata.get("cells", {})
            for cname, cdata in cells.items():
                ct = cdata.get("type", "unknown")
                result.cell_counts[ct] = result.cell_counts.get(ct, 0) + 1

        result.total_cells = sum(result.cell_counts.values())

        # Map to tech library
        for yosys_cell, count in result.cell_counts.items():
            lib_cell = _CELL_MAP.get(yosys_cell, 'NAND2_X1')
            result.mapped_cells[lib_cell] = result.mapped_cells.get(lib_cell, 0) + count
            if 'DFF' in yosys_cell:
                result.total_dff += count
            else:
                result.total_comb += count

        return result
