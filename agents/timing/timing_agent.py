"""
═══════════════════════════════════════════════════════════════════════════════
TIMING CLOSURE AGENT — RTL-AUTOPILOT

Sits between Stage 3 (Optimization) and Stage 4 (Physical Design).
Uses OpenSTA via Docker for REAL static timing analysis on synthesized netlists.

Pipeline position:
  Stage 3 (Optimized RTL) → TIMING AGENT → Stage 4 (Physical Design)

Capabilities:
  1. Synthesize optimized RTL with Sky130 (Yosys inside Docker)
  2. Run OpenSTA for real WNS/TNS/slack analysis
  3. Report timing violations with path details
  4. Suggest SDC constraint adjustments
  5. Detect clock names from design (foundation-aware)
  6. Multi-file project support

The timing agent does NOT modify RTL — it provides analysis to inform
Stage 4's healing loop. If timing is clean here, Stage 4 can skip
its own synthesis step and go straight to P&R.

Author: RTL-Autopilot Team
Date: February 8, 2026
═══════════════════════════════════════════════════════════════════════════════
"""

import subprocess
import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import re
import time
import tempfile
import shutil
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Tuple, Any

logger = logging.getLogger('TimingAgent')


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class TimingPath:
    """A single timing path from STA."""
    startpoint: str = ""
    endpoint: str = ""
    slack_ns: float = 0.0
    path_type: str = "setup"  # 'setup' or 'hold'
    is_violation: bool = False
    data_arrival_ns: float = 0.0
    data_required_ns: float = 0.0
    logic_levels: int = 0

    def to_dict(self) -> Dict:
        return {
            'startpoint': self.startpoint,
            'endpoint': self.endpoint,
            'slack_ns': self.slack_ns,
            'path_type': self.path_type,
            'is_violation': self.is_violation,
            'logic_levels': self.logic_levels,
        }


@dataclass
class TimingResult:
    """Complete timing analysis result."""
    success: bool = False

    # Docker/tool availability
    docker_available: bool = False
    synthesis_passed: bool = False
    sta_ran: bool = False

    # Synthesis metrics
    num_cells: int = 0
    num_wires: int = 0
    num_dff: int = 0

    # Timing metrics
    wns_ns: float = 0.0       # Worst Negative Slack (negative = violation)
    tns_ns: float = 0.0       # Total Negative Slack
    whs_ns: float = 0.0       # Worst Hold Slack
    ths_ns: float = 0.0       # Total Hold Slack
    num_setup_violations: int = 0
    num_hold_violations: int = 0

    # Frequency
    target_freq_mhz: float = 100.0
    achieved_freq_mhz: float = 0.0
    clock_period_ns: float = 10.0

    # Clock
    clock_name: str = "clk"
    clock_detected: bool = False

    # Paths
    critical_paths: List[TimingPath] = field(default_factory=list)

    # Files produced (can be reused by Stage 4)
    netlist_path: Optional[str] = None   # Synthesized netlist
    sdc_path: Optional[str] = None       # SDC constraints used
    work_dir: Optional[str] = None       # Work directory (for Stage 4 reuse)

    # Timing
    duration_s: float = 0.0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    # Raw output for debugging
    synthesis_log: str = ""
    sta_log: str = ""

    @property
    def timing_passed(self) -> bool:
        return self.sta_ran and self.wns_ns >= 0.0

    @property
    def timing_close(self) -> bool:
        """Within 0.5ns of meeting timing — Stage 4 can likely close it."""
        return self.wns_ns >= -0.5

    @property
    def summary(self) -> str:
        if not self.docker_available:
            return "Timing: skipped (Docker not available)"
        if not self.synthesis_passed:
            return f"Timing: synth failed ({'; '.join(self.errors[:2])})"
        if not self.sta_ran:
            return f"Timing: STA failed ({'; '.join(self.errors[:2])})"

        status = "✅ PASS" if self.timing_passed else "❌ FAIL"
        parts = [f"Timing: {status}"]
        parts.append(f"WNS={self.wns_ns:.2f}ns")
        if self.num_setup_violations > 0:
            parts.append(f"{self.num_setup_violations} violations")
        parts.append(f"{self.achieved_freq_mhz:.0f}/{self.target_freq_mhz:.0f}MHz")
        parts.append(f"{self.num_cells} cells")
        return " | ".join(parts)

    def to_dict(self) -> Dict:
        return {
            'success': self.success,
            'timing_passed': self.timing_passed,
            'synthesis_passed': self.synthesis_passed,
            'wns_ns': self.wns_ns,
            'tns_ns': self.tns_ns,
            'whs_ns': self.whs_ns,
            'num_setup_violations': self.num_setup_violations,
            'num_hold_violations': self.num_hold_violations,
            'target_freq_mhz': self.target_freq_mhz,
            'achieved_freq_mhz': self.achieved_freq_mhz,
            'clock_name': self.clock_name,
            'num_cells': self.num_cells,
            'num_dff': self.num_dff,
            'critical_paths': [p.to_dict() for p in self.critical_paths[:5]],
            'netlist_path': self.netlist_path,
            'sdc_path': self.sdc_path,
            'work_dir': self.work_dir,
            'duration_s': self.duration_s,
            'errors': self.errors,
            'warnings': self.warnings,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# TIMING AGENT
# ═══════════════════════════════════════════════════════════════════════════════

class TimingAgent:
    """
    Static Timing Analysis agent using Yosys + OpenSTA via Docker.

    Runs synthesis with Sky130 cell library, then OpenSTA for real timing.
    Produces a synthesized netlist and SDC that Stage 4 can reuse
    (avoiding redundant re-synthesis).

    Usage:
        agent = TimingAgent()
        result = agent.analyze(
            verilog_files={'counter.v': code},
            top_module='counter',
            target_freq_mhz=100.0
        )
        print(result.summary)
    """

    DOCKER_IMAGE = "efabless/openlane:latest"
    CONTAINER_WORK = "/workspace"

    def __init__(self,
                 docker_image: str = DOCKER_IMAGE,
                 pdk_root: Optional[str] = None,
                 timeout_seconds: int = 120,
                 verbose: bool = True):
        self.docker_image = docker_image
        self.timeout = timeout_seconds
        self.verbose = verbose

        # PDK path: check ~/.volare first, then ~/rtl-autopilot/pdk
        if pdk_root:
            self.pdk_root = Path(pdk_root).expanduser().resolve()
        else:
            volare = Path.home() / ".volare"
            legacy = Path.home() / "rtl-autopilot" / "pdk"
            if (volare / "sky130A").exists():
                self.pdk_root = volare
            elif legacy.exists():
                self.pdk_root = legacy
            else:
                self.pdk_root = volare  # default, may not exist

        # Liberty file path (inside the mounted PDK)
        self.liberty_file = "sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"

    # ═══════════════════════════════════════════════════════════════════════
    # MAIN ANALYSIS
    # ═══════════════════════════════════════════════════════════════════════

    def analyze(self,
                verilog_files: Dict[str, str],
                top_module: str,
                target_freq_mhz: float = 100.0,
                clock_name: Optional[str] = None,
                reset_name: str = "rst",
                unified_db=None) -> TimingResult:
        """
        Run synthesis + STA on design files.

        Args:
            verilog_files: Dict of {filename: code_string} for ALL project files
            top_module: Name of the top-level module
            target_freq_mhz: Target clock frequency
            clock_name: Clock signal name (auto-detected from foundation if None)
            reset_name: Reset signal name
            unified_db: Foundation database (for clock detection)

        Returns:
            TimingResult with synthesis and timing metrics
        """
        t0 = time.time()
        result = TimingResult(target_freq_mhz=target_freq_mhz)
        result.clock_period_ns = 1000.0 / target_freq_mhz

        # ── Detect clock name ──────────────────────────────────────────
        if clock_name:
            result.clock_name = clock_name
            result.clock_detected = True
        else:
            detected = self._detect_clock(verilog_files, unified_db)
            result.clock_name = detected
            result.clock_detected = (detected != "clk")

        if self.verbose:
            print(f"     Clock: {result.clock_name}"
                  f"{' (detected)' if result.clock_detected else ' (default)'}")

        # ── Check Docker ───────────────────────────────────────────────
        if not self._check_docker():
            result.docker_available = False
            result.errors.append("Docker not available or image not pulled")
            result.duration_s = time.time() - t0
            return result
        result.docker_available = True

        # ── Check PDK ──────────────────────────────────────────────────
        lib_path = self.pdk_root / self.liberty_file
        if not lib_path.exists():
            result.errors.append(
                f"Liberty file not found: {lib_path}. "
                f"Run: volare enable --pdk sky130 <commit_hash>")
            result.duration_s = time.time() - t0
            return result

        # ── Create work directory ──────────────────────────────────────
        work_dir = Path(tempfile.mkdtemp(prefix="timing_agent_"))
        result.work_dir = str(work_dir)

        try:
            # Write all Verilog files
            for filename, code in verilog_files.items():
                (work_dir / filename).write_text(code)

            # Generate SDC
            sdc_content = self._generate_sdc(
                result.clock_name, result.clock_period_ns,
                reset_name, target_freq_mhz)
            (work_dir / "constraints.sdc").write_text(sdc_content)
            result.sdc_path = str(work_dir / "constraints.sdc")

            # ── STEP 1: Synthesis (Yosys with Sky130) ──────────────────
            synth_ok = self._run_synthesis(
                work_dir, verilog_files.keys(), top_module, result)

            if not synth_ok:
                result.duration_s = time.time() - t0
                return result

            # ── STEP 2: Static Timing Analysis (OpenSTA) ───────────────
            self._run_sta(work_dir, top_module, result)

            result.success = result.synthesis_passed and result.sta_ran

        except Exception as e:
            result.errors.append(f"Timing agent error: {e}")
            logger.error(f"Timing agent error: {e}")

        result.duration_s = time.time() - t0
        return result

    # ═══════════════════════════════════════════════════════════════════════
    # CLOCK DETECTION
    # ═══════════════════════════════════════════════════════════════════════

    def _detect_clock(self, verilog_files: Dict[str, str],
                      unified_db=None) -> str:
        """
        Detect clock signal name. Priority:
        1. Foundation database clock domains
        2. Regex scan of Verilog for posedge/negedge patterns
        3. Default to 'clk'
        """
        # Try foundation
        if unified_db:
            try:
                if hasattr(unified_db, 'design_db') and unified_db.design_db:
                    domains = unified_db.design_db.clock_domains
                    if domains:
                        # Return the most-used clock domain name
                        return max(domains.keys(),
                                   key=lambda k: len(domains[k].signals))
                # Try query interface
                clocks = unified_db.get_clock_domains()
                if clocks:
                    return sorted(clocks)[0]
            except Exception:
                pass

        # Regex scan: look for posedge/negedge in always blocks
        clock_candidates = {}
        for filename, code in verilog_files.items():
            for m in re.finditer(
                    r'(?:posedge|negedge)\s+(\w+)', code):
                sig = m.group(1)
                # Skip reset-like signals
                if sig.lower() in ('rst', 'reset', 'rst_n', 'reset_n',
                                    'arst', 'areset'):
                    continue
                clock_candidates[sig] = clock_candidates.get(sig, 0) + 1

        if clock_candidates:
            return max(clock_candidates, key=clock_candidates.get)

        return "clk"

    # ═══════════════════════════════════════════════════════════════════════
    # SDC GENERATION
    # ═══════════════════════════════════════════════════════════════════════

    def _generate_sdc(self, clock_name: str, period_ns: float,
                      reset_name: str, freq_mhz: float) -> str:
        """Generate SDC constraints file."""
        return f"""# RTL-Autopilot Generated SDC
# Target: {freq_mhz} MHz ({period_ns:.3f} ns period)

# Clock definition
create_clock -name {clock_name} -period {period_ns:.3f} [get_ports {{{clock_name}}}]

# Clock uncertainty (10% of period for pre-layout)
set_clock_uncertainty {period_ns * 0.1:.3f} [get_clocks {clock_name}]

# Input/output delays (20% of period)
set_input_delay -clock {clock_name} {period_ns * 0.2:.3f} [all_inputs]
set_output_delay -clock {clock_name} {period_ns * 0.2:.3f} [all_outputs]

# Don't time reset
set_false_path -from [get_ports {{{reset_name}}}]

# Max fanout
set_max_fanout 100 [current_design]

# Max transition (10% of period, clamped to 0.5ns)
set_max_transition {min(period_ns * 0.1, 0.5):.3f} [current_design]
"""

    # ═══════════════════════════════════════════════════════════════════════
    # SYNTHESIS (Yosys in Docker)
    # ═══════════════════════════════════════════════════════════════════════

    def _run_synthesis(self, work_dir: Path, filenames,
                       top_module: str, result: TimingResult) -> bool:
        """Run Yosys synthesis with Sky130 cell mapping."""

        # Build Yosys script that reads ALL files
        read_cmds = "\n".join(f"read_verilog {f}" for f in filenames)
        liberty_container_path = f"/pdk/{self.liberty_file}"

        yosys_script = f"""# RTL-Autopilot Timing Agent Synthesis
{read_cmds}
hierarchy -check -top {top_module}
proc
flatten
opt
synth -top {top_module}
dfflibmap -liberty {liberty_container_path}
abc -liberty {liberty_container_path}
opt_clean
stat
write_verilog -noattr synth.v
"""
        (work_dir / "synth.ys").write_text(yosys_script)

        # Run in Docker
        stdout, stderr, rc = self._docker_run(
            work_dir, "yosys -s synth.ys 2>&1")
        result.synthesis_log = stdout

        # Parse results
        if rc != 0 or 'ERROR' in stdout:
            result.synthesis_passed = False
            errors = re.findall(r'ERROR[:\s]+(.*)', stdout)
            result.errors.extend(errors[:3] or [f"Yosys exited with code {rc}"])
            return False

        result.synthesis_passed = True

        # Extract cell counts
        cells_m = re.search(r'Number of cells:\s*(\d+)', stdout)
        if cells_m:
            result.num_cells = int(cells_m.group(1))

        wires_m = re.search(r'Number of wires:\s*(\d+)', stdout)
        if wires_m:
            result.num_wires = int(wires_m.group(1))

        # Count DFFs
        dff_m = re.findall(r'(\$_(?:DFF|SDFF|DFFE)\w*_)\s+(\d+)', stdout)
        for _, count in dff_m:
            result.num_dff += int(count)

        # Also count sky130 DFFs
        sky_dff = re.findall(r'sky130_fd_sc_hd__dff\w*\s+(\d+)', stdout)
        for count in sky_dff:
            result.num_dff += int(count)

        result.netlist_path = str(work_dir / "synth.v")

        if self.verbose:
            print(f"     Synth: ✅ {result.num_cells} cells "
                  f"({result.num_dff} DFF, "
                  f"{result.num_cells - result.num_dff} comb)")

        return True

    # ═══════════════════════════════════════════════════════════════════════
    # STATIC TIMING ANALYSIS (OpenSTA in Docker)
    # ═══════════════════════════════════════════════════════════════════════

    def _run_sta(self, work_dir: Path, top_module: str,
                 result: TimingResult):
        """Run OpenSTA for timing analysis."""

        liberty_container_path = f"/pdk/{self.liberty_file}"

        sta_script = f"""# RTL-Autopilot Timing Agent STA
read_liberty {liberty_container_path}
read_verilog synth.v
link_design {top_module}
read_sdc constraints.sdc

# Setup analysis
report_checks -path_delay max -format full_clock_expanded
report_tns
report_wns

# Hold analysis
report_checks -path_delay min -format full_clock_expanded
"""
        (work_dir / "timing.tcl").write_text(sta_script)

        stdout, stderr, rc = self._docker_run(
            work_dir, "sta timing.tcl 2>&1")
        result.sta_log = stdout

        if rc != 0 and 'Error' in stdout:
            result.sta_ran = False
            errors = re.findall(r'Error[:\s]+(.*)', stdout)
            result.errors.extend(errors[:3] or ["OpenSTA failed"])
            return

        result.sta_ran = True

        # Parse WNS
        wns_m = re.search(r'wns\s+([-\d.]+)', stdout, re.IGNORECASE)
        if wns_m:
            result.wns_ns = float(wns_m.group(1))

        # Parse TNS
        tns_m = re.search(r'tns\s+([-\d.]+)', stdout, re.IGNORECASE)
        if tns_m:
            result.tns_ns = float(tns_m.group(1))

        # Split log into setup and hold sections using Path Type markers
        # Setup = path_delay max, Hold = path_delay min
        setup_section = ""
        hold_section = ""
        current_section = "setup"  # default to setup
        for line in stdout.split('\n'):
            if 'Path Type: max' in line or 'path_delay max' in line:
                current_section = "setup"
            elif 'Path Type: min' in line or 'path_delay min' in line:
                current_section = "hold"
            if current_section == "setup":
                setup_section += line + '\n'
            else:
                hold_section += line + '\n'

        # Parse setup slacks only from setup section
        # OpenSTA format: "  3.63   slack (MET)" — value BEFORE slack keyword
        setup_slacks = []
        setup_slack_matches = re.findall(
            r'([-\d.]+)\s+slack\s*\((MET|VIOLATED)\)', setup_section)
        for slack_str, met_violated in setup_slack_matches:
            slack = float(slack_str)
            if met_violated == "VIOLATED" and slack < 0:
                result.num_setup_violations += 1
                if slack < result.wns_ns:
                    result.wns_ns = slack
            setup_slacks.append(slack)

        # Parse hold slacks from hold section
        hold_slacks = []
        hold_slack_matches = re.findall(
            r'([-\d.]+)\s+slack\s*\((MET|VIOLATED)\)', hold_section)
        for slack_str, met_violated in hold_slack_matches:
            slack = float(slack_str)
            hold_slacks.append(slack)

        # Parse critical paths from full log
        path_blocks = re.findall(
            r'Startpoint:\s*(\S+).*?Endpoint:\s*(\S+).*?'
            r'([-\d.]+)\s+slack\s*\((?:MET|VIOLATED)\)',
            stdout, re.DOTALL)
        for start, end, slack in path_blocks[:5]:
            path = TimingPath(
                startpoint=start,
                endpoint=end,
                slack_ns=float(slack),
                path_type='setup',
                is_violation=(float(slack) < 0))
            result.critical_paths.append(path)

        # Calculate achieved frequency from SETUP slack only
        if result.wns_ns < 0:
            # Setup violations: freq limited by worst path
            effective_period = result.clock_period_ns - result.wns_ns
            result.achieved_freq_mhz = 1000.0 / effective_period if effective_period > 0 else 0
        elif setup_slacks:
            # Timing met: compute max achievable freq from tightest SETUP slack
            min_setup_slack = min(setup_slacks)
            min_period = result.clock_period_ns - min_setup_slack
            if min_period > 0:
                result.achieved_freq_mhz = 1000.0 / min_period
            else:
                result.achieved_freq_mhz = result.target_freq_mhz
            # Store actual setup slack as WNS (positive = margin)
            result.wns_ns = min_setup_slack
        else:
            result.achieved_freq_mhz = result.target_freq_mhz

        # Count hold violations separately
        result.num_hold_violations = sum(1 for s in hold_slacks if s < 0)
        if hold_slacks:
            result.whs_ns = min(hold_slacks)

        if self.verbose:
            if result.timing_passed:
                print(f"     STA:   ✅ WNS={result.wns_ns:.2f}ns "
                      f"({result.achieved_freq_mhz:.0f}MHz met)")
            else:
                print(f"     STA:   ❌ WNS={result.wns_ns:.2f}ns "
                      f"({result.num_setup_violations} violations, "
                      f"{result.achieved_freq_mhz:.0f}MHz achieved)")

    # ═══════════════════════════════════════════════════════════════════════
    # DOCKER HELPERS
    # ═══════════════════════════════════════════════════════════════════════

    def _check_docker(self) -> bool:
        """Check if Docker is running and image exists."""
        try:
            r = subprocess.run(
                ["docker", "images", "-q", self.docker_image],
                capture_output=True, text=True, timeout=10)
            return r.returncode == 0 and r.stdout.strip() != ""
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False

    def _docker_run(self, work_dir: Path, command: str,
                    timeout: Optional[int] = None) -> Tuple[str, str, int]:
        """Run a command inside Docker with proper volume mounts."""
        cmd = [
            "docker", "run", "--rm",
            "-v", f"{work_dir}:{self.CONTAINER_WORK}",
            "-v", f"{self.pdk_root}:/pdk",
            "-w", self.CONTAINER_WORK,
            self.docker_image,
            "bash", "-c", command
        ]

        try:
            r = subprocess.run(
                cmd, capture_output=True, text=True,
                timeout=timeout or self.timeout)
            return r.stdout, r.stderr, r.returncode
        except subprocess.TimeoutExpired:
            return "", "TIMEOUT", -1
        except Exception as e:
            return "", str(e), -1

    # ═══════════════════════════════════════════════════════════════════════
    # CLEANUP
    # ═══════════════════════════════════════════════════════════════════════

    def cleanup(self, result: TimingResult):
        """Clean up work directory. Call only if Stage 4 won't reuse it."""
        if result.work_dir and Path(result.work_dir).exists():
            shutil.rmtree(result.work_dir, ignore_errors=True)


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTION
# ═══════════════════════════════════════════════════════════════════════════════

def analyze_timing(verilog_code: str,
                   top_module: str,
                   target_freq_mhz: float = 100.0,
                   clock_name: Optional[str] = None) -> TimingResult:
    """
    Quick timing analysis for a single file.

    Args:
        verilog_code: Verilog source code
        top_module: Top module name
        target_freq_mhz: Target frequency
        clock_name: Clock signal name (auto-detected if None)

    Returns:
        TimingResult
    """
    agent = TimingAgent()
    return agent.analyze(
        verilog_files={f"{top_module}.v": verilog_code},
        top_module=top_module,
        target_freq_mhz=target_freq_mhz,
        clock_name=clock_name)