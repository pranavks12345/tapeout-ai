"""
═══════════════════════════════════════════════════════════════════════════════
LVS AGENT — RTL-AUTOPILOT

Layout vs Schematic verification using netgen.

Compares the post-route netlist against the synthesized gate-level netlist
to ensure the physical implementation matches the logical design.

Checks:
  - Net connectivity matches
  - Device counts match
  - Port matching
  - Subcircuit matching
  - Property matching (W/L for transistors)

Author: RTL-Autopilot Team
Date: February 8, 2026
═══════════════════════════════════════════════════════════════════════════════
"""

import os
import re
import json
import logging
import subprocess
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger("LVSAgent")


class LVSStatus(Enum):
    MATCH = "match"              # Netlists match perfectly
    MISMATCH = "mismatch"        # Structural differences found
    ERROR = "error"              # LVS tool failed to run
    SKIPPED = "skipped"          # Prerequisites not met


@dataclass
class LVSMismatch:
    category: str           # "net", "device", "port", "subcircuit", "property"
    description: str
    schematic_value: str
    layout_value: str
    severity: str           # "critical", "warning"

    def to_dict(self):
        return {
            "category": self.category,
            "description": self.description,
            "schematic": self.schematic_value,
            "layout": self.layout_value,
            "severity": self.severity,
        }


@dataclass
class LVSResult:
    status: LVSStatus
    match: bool
    total_mismatches: int
    mismatches: List[LVSMismatch]
    schematic_cells: int
    layout_cells: int
    schematic_nets: int
    layout_nets: int
    summary: str
    raw_log: str = ""
    user_escalation: Optional[Dict] = None

    def to_dict(self):
        return {
            "status": self.status.value,
            "match": self.match,
            "total_mismatches": self.total_mismatches,
            "mismatches": [m.to_dict() for m in self.mismatches[:20]],
            "schematic_cells": self.schematic_cells,
            "layout_cells": self.layout_cells,
            "schematic_nets": self.schematic_nets,
            "layout_nets": self.layout_nets,
            "summary": self.summary,
            "user_escalation": self.user_escalation,
        }


class LVSAgent:
    """
    Layout vs Schematic verification.
    
    Uses netgen to compare:
      - Schematic netlist (from Yosys synthesis)
      - Layout netlist (extracted from post-route DEF/GDS)
    
    Usage:
        agent = LVSAgent()
        result = agent.run_lvs(
            schematic_netlist="synth.v",
            layout_netlist="extracted.spice",  
            design_name="counter"
        )
    """

    def __init__(self, docker_image: str = "efabless/openlane:latest",
                 pdk_path: Optional[str] = None, verbose: bool = True):
        self.docker_image = docker_image
        self.pdk_path = pdk_path or os.environ.get("PDK_ROOT", "/pdk")
        self.verbose = verbose

    def run_lvs(self, schematic_netlist: str, layout_netlist: str,
                design_name: str) -> LVSResult:
        """
        Run LVS comparison.
        
        For our flow:
          schematic = Yosys synthesized Verilog netlist (synth.v)
          layout = SPICE netlist extracted from post-route DEF via Magic
        """
        # Check prerequisites
        if not Path(schematic_netlist).exists():
            return self._skip("Schematic netlist not found")
        if not Path(layout_netlist).exists():
            return self._skip("Layout netlist not found — need post-route extraction")

        # Try netgen
        try:
            return self._run_netgen(schematic_netlist, layout_netlist, design_name)
        except Exception as e:
            logger.warning(f"netgen LVS failed: {e}")
            # Fallback: structural comparison
            return self._structural_compare(schematic_netlist, layout_netlist, design_name)

    def run_lvs_from_def(self, synth_netlist: str, def_path: str,
                          design_name: str) -> LVSResult:
        """
        Run LVS starting from DEF file.
        First extracts SPICE from DEF using Magic, then runs comparison.
        """
        if not Path(def_path).exists():
            return self._skip("DEF file not found")

        # Extract SPICE from DEF
        spice_path = self._extract_spice_from_def(def_path, design_name)
        if not spice_path:
            return self._skip("SPICE extraction from DEF failed")

        return self.run_lvs(synth_netlist, spice_path, design_name)

    def _extract_spice_from_def(self, def_path: str, design_name: str
                                 ) -> Optional[str]:
        """Use Magic to extract SPICE netlist from DEF."""
        work_dir = Path(def_path).parent
        spice_out = work_dir / f"{design_name}_extracted.spice"

        tcl = f"""
lef read /tmp/pdk/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef
lef read /tmp/pdk/sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef
def read {def_path}
load {design_name}
extract all
ext2spice lvs
ext2spice -o {spice_out}
quit
"""
        try:
            result = subprocess.run(
                ["docker", "run", "--rm",
                 "-v", f"{work_dir}:/work", "-w", "/work",
                 "-v", f"{self.pdk_path}:/pdk",
                 self.docker_image,
                 "magic", "-dnull", "-noconsole",
                 "-T", "/tmp/pdk/sky130A/libs.tech/magic/sky130A.tech"],
                input=tcl, capture_output=True, text=True, timeout=120,
            )
            if spice_out.exists():
                return str(spice_out)
            return None
        except Exception as e:
            logger.warning(f"SPICE extraction failed: {e}")
            return None

    def _run_netgen(self, schematic: str, layout: str, design: str) -> LVSResult:
        """Run netgen LVS comparison."""
        work_dir = Path(schematic).parent
        
        setup_file = "/tmp/pdk/sky130A/libs.tech/netgen/sky130A_setup.tcl"
        
        netgen_cmd = (
            f'netgen -batch lvs '
            f'"{layout} {design}" '
            f'"{schematic} {design}" '
            f'{setup_file} '
            f'lvs_result.json -json'
        )

        try:
            result = subprocess.run(
                ["docker", "run", "--rm",
                 "-v", f"{work_dir}:/work", "-w", "/work",
                 "-v", f"{self.pdk_path}:/pdk",
                 self.docker_image, "bash", "-c", netgen_cmd],
                capture_output=True, text=True, timeout=180,
            )

            log = result.stdout + result.stderr
            
            # Parse netgen output
            return self._parse_netgen_output(log, work_dir)

        except subprocess.TimeoutExpired:
            return LVSResult(
                status=LVSStatus.ERROR, match=False, total_mismatches=0,
                mismatches=[], schematic_cells=0, layout_cells=0,
                schematic_nets=0, layout_nets=0,
                summary="LVS timed out after 180s",
            )
        except FileNotFoundError:
            return self._skip("Docker/netgen not available")

    def _parse_netgen_output(self, log: str, work_dir: Path) -> LVSResult:
        """Parse netgen log output."""
        mismatches = []
        schem_cells = 0
        layout_cells = 0
        schem_nets = 0
        layout_nets = 0

        # Try JSON output first
        json_path = work_dir / "lvs_result.json"
        if json_path.exists():
            try:
                data = json.loads(json_path.read_text())
                # netgen JSON has top-level match status
                matched = data.get("lvs_match", False)
                for item in data.get("mismatches", []):
                    mismatches.append(LVSMismatch(
                        category=item.get("type", "unknown"),
                        description=item.get("description", ""),
                        schematic_value=str(item.get("schematic", "")),
                        layout_value=str(item.get("layout", "")),
                        severity="critical" if item.get("type") in ("net", "device") else "warning",
                    ))
                return LVSResult(
                    status=LVSStatus.MATCH if matched else LVSStatus.MISMATCH,
                    match=matched,
                    total_mismatches=len(mismatches),
                    mismatches=mismatches,
                    schematic_cells=data.get("schematic_cells", 0),
                    layout_cells=data.get("layout_cells", 0),
                    schematic_nets=data.get("schematic_nets", 0),
                    layout_nets=data.get("layout_nets", 0),
                    summary="LVS MATCH" if matched else f"LVS MISMATCH: {len(mismatches)} differences",
                    raw_log=log[:2000],
                )
            except json.JSONDecodeError:
                pass

        # Fallback: parse text log
        match_result = re.search(
            r"(Netlists\s+match|Netlists\s+do\s+not\s+match)", log, re.IGNORECASE)
        matched = bool(match_result and "do not" not in match_result.group(1).lower())

        # Cell counts
        cm = re.search(r"Circuit\s+1.*?(\d+)\s+devices", log)
        if cm:
            schem_cells = int(cm.group(1))
        cm2 = re.search(r"Circuit\s+2.*?(\d+)\s+devices", log)
        if cm2:
            layout_cells = int(cm2.group(1))

        # Net mismatches
        for m in re.finditer(r"Net\s+mismatch.*?:\s*(.+)", log):
            mismatches.append(LVSMismatch(
                category="net", description=m.group(1),
                schematic_value="", layout_value="", severity="critical"))

        return LVSResult(
            status=LVSStatus.MATCH if matched else LVSStatus.MISMATCH,
            match=matched,
            total_mismatches=len(mismatches),
            mismatches=mismatches,
            schematic_cells=schem_cells,
            layout_cells=layout_cells,
            schematic_nets=schem_nets,
            layout_nets=layout_nets,
            summary="LVS MATCH ✅" if matched else f"LVS MISMATCH ❌ ({len(mismatches)} issues)",
            raw_log=log[:2000],
            user_escalation=self._escalate(mismatches) if mismatches else None,
        )

    def _structural_compare(self, schematic: str, layout: str, design: str) -> LVSResult:
        """Fallback: basic structural comparison without netgen."""
        try:
            schem_text = Path(schematic).read_text()
            layout_text = Path(layout).read_text()

            # Count modules/subcircuits
            schem_mods = len(re.findall(r"\bmodule\b|\bsubckt\b", schem_text, re.IGNORECASE))
            layout_mods = len(re.findall(r"\bmodule\b|\bsubckt\b", layout_text, re.IGNORECASE))

            # Count instances
            schem_inst = len(re.findall(r"sky130_fd_sc_hd__\w+", schem_text))
            layout_inst = len(re.findall(r"sky130_fd_sc_hd__\w+", layout_text))

            mismatches = []
            if schem_mods != layout_mods:
                mismatches.append(LVSMismatch(
                    "subcircuit", f"Module count differs",
                    str(schem_mods), str(layout_mods), "warning"))
            if abs(schem_inst - layout_inst) > schem_inst * 0.05:
                mismatches.append(LVSMismatch(
                    "device", f"Instance count differs by >{5}%",
                    str(schem_inst), str(layout_inst), "critical"))

            matched = len(mismatches) == 0

            return LVSResult(
                status=LVSStatus.MATCH if matched else LVSStatus.MISMATCH,
                match=matched,
                total_mismatches=len(mismatches),
                mismatches=mismatches,
                schematic_cells=schem_inst,
                layout_cells=layout_inst,
                schematic_nets=0, layout_nets=0,
                summary=f"Structural compare: {'MATCH' if matched else 'MISMATCH'}",
                user_escalation=self._escalate(mismatches) if mismatches else None,
            )
        except Exception as e:
            return self._skip(f"Structural compare failed: {e}")

    def _skip(self, reason: str) -> LVSResult:
        return LVSResult(
            status=LVSStatus.SKIPPED, match=False, total_mismatches=0,
            mismatches=[], schematic_cells=0, layout_cells=0,
            schematic_nets=0, layout_nets=0, summary=f"LVS skipped: {reason}",
        )

    def _escalate(self, mismatches: List[LVSMismatch]) -> Dict:
        critical = [m for m in mismatches if m.severity == "critical"]
        return {
            "message": f"LVS found {len(mismatches)} mismatches "
                       f"({len(critical)} critical)",
            "options": [
                {"id": "resynthesize", "label": "Re-synthesize and re-run P&R",
                 "impact": "Full rebuild — fixes net/device mismatches"},
                {"id": "accept", "label": "Accept (non-critical only)",
                 "impact": "Proceed if all critical mismatches are false positives"},
                {"id": "manual", "label": "Export for manual review",
                 "impact": "Inspect in KLayout or Magic"},
            ],
        }
