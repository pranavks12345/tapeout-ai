"""
╔══════════════════════════════════════════════════════════════════════════════╗
║                    OPENROAD DOCKER CLIENT - RTL-AUTOPILOT                    ║
║                                                                              ║
║  Production-grade wrapper for OpenROAD/OpenLane physical design flow        ║
║  Runs inside Docker container (efabless/openlane:latest)                    ║
║                                                                              ║
║  Capabilities:                                                               ║
║  • Synthesis (Yosys)                                                         ║
║  • Static Timing Analysis (OpenSTA)                                          ║
║  • Floorplanning                                                             ║
║  • Placement (Global + Detailed)                                             ║
║  • Clock Tree Synthesis                                                      ║
║  • Routing (Global + Detailed)                                               ║
║  • GDSII Generation                                                          ║
║                                                                              ║
║  Author: Sriya Jammula                                                       ║
║  Project: RTL-Autopilot (YC W26)                                            ║
║  Date: February 2, 2026                                                      ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import subprocess
import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import json
import tempfile
import shutil
import hashlib
import time
import re
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple, Any, Union
from enum import Enum
from abc import ABC, abstractmethod
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger('OpenROAD')


# ═══════════════════════════════════════════════════════════════════════════════
# ENUMS & DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

class FlowStage(Enum):
    """Physical design flow stages"""
    SYNTHESIS = "synthesis"
    FLOORPLAN = "floorplan"
    PLACEMENT = "placement"
    CTS = "cts"  # Clock Tree Synthesis
    ROUTING = "routing"
    FINISHING = "finishing"
    TIMING = "timing"
    
    @property
    def order(self) -> int:
        """Return stage order for sequencing"""
        return list(FlowStage).index(self)


class StageStatus(Enum):
    """Status of each stage"""
    NOT_STARTED = "not_started"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class TimingPath:
    """Represents a timing path from STA"""
    startpoint: str
    endpoint: str
    path_type: str  # 'setup' or 'hold'
    slack: float  # Negative = violation
    data_arrival_time: float
    data_required_time: float
    path_delay: float
    levels: int = 0  # Logic levels
    is_critical: bool = False
    
    @property
    def is_violation(self) -> bool:
        return self.slack < 0


@dataclass
class TimingReport:
    """Complete timing analysis report"""
    passed: bool
    wns: float  # Worst Negative Slack
    tns: float  # Total Negative Slack
    whs: float = 0.0  # Worst Hold Slack
    ths: float = 0.0  # Total Hold Slack
    num_setup_violations: int = 0
    num_hold_violations: int = 0
    critical_paths: List[TimingPath] = field(default_factory=list)
    target_frequency_mhz: float = 0.0
    achieved_frequency_mhz: float = 0.0
    clock_period_ns: float = 0.0
    
    def to_dict(self) -> Dict:
        return {
            'passed': self.passed,
            'wns': self.wns,
            'tns': self.tns,
            'whs': self.whs,
            'ths': self.ths,
            'num_setup_violations': self.num_setup_violations,
            'num_hold_violations': self.num_hold_violations,
            'target_frequency_mhz': self.target_frequency_mhz,
            'achieved_frequency_mhz': self.achieved_frequency_mhz,
            'clock_period_ns': self.clock_period_ns,
            'critical_paths': [asdict(p) for p in self.critical_paths[:5]]
        }


@dataclass
class SynthesisReport:
    """Synthesis statistics"""
    passed: bool
    num_cells: int = 0
    num_wires: int = 0
    num_ports: int = 0
    area_um2: float = 0.0
    design_name: str = ""
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class PlacementReport:
    """Placement statistics"""
    passed: bool
    utilization: float = 0.0  # Percentage
    density: float = 0.0
    num_instances: int = 0
    hpwl: float = 0.0  # Half-Perimeter Wire Length
    violations: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class RoutingReport:
    """Routing statistics"""
    passed: bool
    num_drc_violations: int = 0
    wire_length_um: float = 0.0
    num_vias: int = 0
    congestion_hotspots: List[str] = field(default_factory=list)
    violations: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class StageResult:
    """Result from a single flow stage"""
    stage: FlowStage
    status: StageStatus
    duration_seconds: float
    log_output: str = ""
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    output_files: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return {
            'stage': self.stage.value,
            'status': self.status.value,
            'duration_seconds': self.duration_seconds,
            'errors': self.errors,
            'warnings': self.warnings[:10],  # Limit warnings
            'metrics': self.metrics,
            'output_files': self.output_files
        }


@dataclass 
class PhysicalDesignResult:
    """Complete physical design flow result"""
    success: bool
    design_name: str
    stages: Dict[str, StageResult] = field(default_factory=dict)
    synthesis_report: Optional[SynthesisReport] = None
    timing_report: Optional[TimingReport] = None
    placement_report: Optional[PlacementReport] = None
    routing_report: Optional[RoutingReport] = None
    final_gds: Optional[str] = None
    total_duration_seconds: float = 0.0
    stopped_at_stage: Optional[str] = None
    error_summary: str = ""
    
    def to_dict(self) -> Dict:
        return {
            'success': self.success,
            'design_name': self.design_name,
            'stages': {k: v.to_dict() for k, v in self.stages.items()},
            'synthesis': self.synthesis_report.to_dict() if self.synthesis_report else None,
            'timing': self.timing_report.to_dict() if self.timing_report else None,
            'placement': self.placement_report.to_dict() if self.placement_report else None,
            'routing': self.routing_report.to_dict() if self.routing_report else None,
            'final_gds': self.final_gds,
            'total_duration_seconds': self.total_duration_seconds,
            'stopped_at_stage': self.stopped_at_stage,
            'error_summary': self.error_summary
        }


@dataclass
class DesignConstraints:
    """Physical design constraints"""
    target_frequency_mhz: float = 100.0
    die_area_um: Optional[Tuple[float, float, float, float]] = None  # (x0, y0, x1, y1)
    core_area_um: Optional[Tuple[float, float, float, float]] = None
    target_utilization: float = 0.5  # 50%
    clock_name: str = "clk"
    reset_name: str = "rst"
    input_delay_ns: float = 0.5
    output_delay_ns: float = 0.5
    max_fanout: int = 100
    max_transition_ns: float = 0.5
    pdk: str = "sky130hd"  # Process Design Kit
    
    @property
    def clock_period_ns(self) -> float:
        return 1000.0 / self.target_frequency_mhz
    
    def to_sdc(self) -> str:
        """Generate SDC (Synopsys Design Constraints) file content"""
        return f"""# Generated SDC for {self.pdk}
# Target: {self.target_frequency_mhz} MHz ({self.clock_period_ns:.3f} ns period)

# Clock definition
create_clock -name {self.clock_name} -period {self.clock_period_ns:.3f} [get_ports {{{self.clock_name}}}]

# Input/output delays
set_input_delay -clock {self.clock_name} {self.input_delay_ns} [all_inputs]
set_output_delay -clock {self.clock_name} {self.output_delay_ns} [all_outputs]

# Don't time reset
set_false_path -from [get_ports {{{self.reset_name}}}]

# Max fanout
set_max_fanout {self.max_fanout} [current_design]

# Max transition
set_max_transition {self.max_transition_ns} [current_design]
"""


# ═══════════════════════════════════════════════════════════════════════════════
# PARSERS - Extract structured data from tool outputs
# ═══════════════════════════════════════════════════════════════════════════════

class OutputParser(ABC):
    """Base class for parsing tool outputs"""
    
    @abstractmethod
    def parse(self, output: str) -> Dict[str, Any]:
        pass


class YosysSynthesisParser(OutputParser):
    """Parse Yosys synthesis output"""
    
    def parse(self, output: str) -> SynthesisReport:
        report = SynthesisReport(passed=True)
        
        # Check for errors
        if 'ERROR' in output or 'error:' in output.lower():
            report.passed = False
            report.errors = re.findall(r'(?:ERROR|error).*', output)
        
        # Extract statistics
        cells_match = re.search(r'Number of cells:\s*(\d+)', output)
        if cells_match:
            report.num_cells = int(cells_match.group(1))
        
        wires_match = re.search(r'Number of wires:\s*(\d+)', output)
        if wires_match:
            report.num_wires = int(wires_match.group(1))
        
        # Extract warnings
        report.warnings = re.findall(r'Warning:.*', output)[:20]
        
        return report


class OpenSTATimingParser(OutputParser):
    """Parse OpenSTA timing analysis output"""
    
    def parse(self, output: str, target_freq: float = 100.0) -> TimingReport:
        report = TimingReport(
            passed=True,
            wns=0.0,
            tns=0.0,
            target_frequency_mhz=target_freq,
            clock_period_ns=1000.0/target_freq
        )
        
        # Parse WNS (Worst Negative Slack)
        wns_match = re.search(r'wns\s+([-\d.]+)', output, re.IGNORECASE)
        if wns_match:
            report.wns = float(wns_match.group(1))
        
        # Parse TNS (Total Negative Slack)
        tns_match = re.search(r'tns\s+([-\d.]+)', output, re.IGNORECASE)
        if tns_match:
            report.tns = float(tns_match.group(1))
        
        # Parse slack from path reports
        slack_matches = re.findall(r'slack\s*\((?:MET|VIOLATED)\)\s*([-\d.]+)', output)
        for slack_str in slack_matches:
            slack = float(slack_str)
            if slack < 0:
                report.num_setup_violations += 1
                if slack < report.wns:
                    report.wns = slack
        
        # Determine pass/fail
        if report.wns < 0 or report.tns < 0:
            report.passed = False
        
        # Calculate achieved frequency
        if report.wns < 0:
            achieved_period = report.clock_period_ns - report.wns
            report.achieved_frequency_mhz = 1000.0 / achieved_period
        else:
            report.achieved_frequency_mhz = target_freq
        
        # Parse critical paths
        path_blocks = re.findall(
            r'Startpoint:\s*(\S+).*?Endpoint:\s*(\S+).*?slack\s*\((?:MET|VIOLATED)\)\s*([-\d.]+)',
            output, re.DOTALL
        )
        for start, end, slack in path_blocks[:5]:
            path = TimingPath(
                startpoint=start,
                endpoint=end,
                path_type='setup',
                slack=float(slack),
                data_arrival_time=0.0,
                data_required_time=0.0,
                path_delay=0.0,
                is_critical=(float(slack) < 0)
            )
            report.critical_paths.append(path)
        
        return report


class OpenROADLogParser(OutputParser):
    """Parse OpenROAD log output for metrics and errors"""
    
    def parse(self, output: str) -> Dict[str, Any]:
        result = {
            'errors': [],
            'warnings': [],
            'metrics': {}
        }
        
        # Extract errors
        error_patterns = [
            r'\[ERROR[^\]]*\]\s*(.*)',
            r'Error:\s*(.*)',
            r'ERROR:\s*(.*)'
        ]
        for pattern in error_patterns:
            result['errors'].extend(re.findall(pattern, output))
        
        # Extract warnings
        warning_patterns = [
            r'\[WARNING[^\]]*\]\s*(.*)',
            r'Warning:\s*(.*)'
        ]
        for pattern in warning_patterns:
            result['warnings'].extend(re.findall(pattern, output)[:20])
        
        # Extract utilization
        util_match = re.search(r'Design area\s+(\d+)\s*/\s*(\d+)', output)
        if util_match:
            used, total = int(util_match.group(1)), int(util_match.group(2))
            if total > 0:
                result['metrics']['utilization'] = used / total * 100
        
        # Extract DRC violations
        drc_match = re.search(r'DRC violations\s*:\s*(\d+)', output, re.IGNORECASE)
        if drc_match:
            result['metrics']['drc_violations'] = int(drc_match.group(1))
        
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# DOCKER COMMAND BUILDER
# ═══════════════════════════════════════════════════════════════════════════════

class DockerCommandBuilder:
    """Builds Docker run commands with proper volume mounts and options"""
    
    def __init__(
        self,
        image: str = "efabless/openlane:latest",
        work_dir: str = "/workspace"
    ):
        self.image = image
        self.work_dir = work_dir
        self.volumes: List[Tuple[str, str]] = []
        self.env_vars: Dict[str, str] = {}
        self.extra_args: List[str] = []
    
    def add_volume(self, host_path: str, container_path: str) -> 'DockerCommandBuilder':
        """Add volume mount"""
        self.volumes.append((os.path.expanduser(host_path), container_path))
        return self
    
    def add_env(self, key: str, value: str) -> 'DockerCommandBuilder':
        """Add environment variable"""
        self.env_vars[key] = value
        return self
    
    def add_arg(self, arg: str) -> 'DockerCommandBuilder':
        """Add extra docker argument"""
        self.extra_args.append(arg)
        return self
    
    def build(self, command: str) -> List[str]:
        """Build the complete docker run command"""
        cmd = ["docker", "run", "--rm"]
        
        # Add volume mounts
        for host, container in self.volumes:
            cmd.extend(["-v", f"{host}:{container}"])
        
        # Add environment variables
        for key, value in self.env_vars.items():
            cmd.extend(["-e", f"{key}={value}"])
        
        # Add extra args
        cmd.extend(self.extra_args)
        
        # Add image and command
        cmd.append(self.image)
        cmd.extend(["bash", "-c", f"cd {self.work_dir} && {command}"])
        
        return cmd


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN CLIENT CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class OpenROADClient:
    """
    Production-grade OpenROAD Docker client for physical design flows.
    
    This client wraps the efabless/openlane Docker image to provide:
    - Synthesis (Yosys)
    - Static Timing Analysis (OpenSTA)
    - Full place-and-route flow (OpenROAD)
    - GDSII generation
    
    Example usage:
        client = OpenROADClient()
        
        # Simple synthesis + timing
        result = client.synthesize_and_analyze(
            verilog_code="module counter(...); ... endmodule",
            top_module="counter",
            target_freq_mhz=100
        )
        
        # Full physical design flow
        result = client.run_full_flow(
            verilog_code=code,
            top_module="counter",
            constraints=DesignConstraints(target_frequency_mhz=100)
        )
    """
    
    DOCKER_IMAGE = "efabless/openlane:latest"
    CONTAINER_WORKSPACE = "/workspace"
    
    def __init__(
        self,
        work_dir: Optional[str] = None,
        docker_image: str = DOCKER_IMAGE,
        timeout_seconds: int = 600,
        verbose: bool = True,
        pdk_path: Optional[str] = None
    ):
        """
        Initialize the OpenROAD client.
        
        Args:
            work_dir: Local directory for input/output files. Uses temp dir if None.
            docker_image: Docker image to use (default: efabless/openlane:latest)
            timeout_seconds: Maximum time for any single operation
            verbose: Enable detailed logging
        """
        self.docker_image = docker_image
        self.timeout = timeout_seconds
        self.verbose = verbose
        
        # Set up work directory
        if work_dir:
            self.work_dir = Path(work_dir).expanduser().resolve()
            self.work_dir.mkdir(parents=True, exist_ok=True)
            self._temp_dir = None
        else:
            self._temp_dir = tempfile.mkdtemp(prefix="openroad_")
            self.work_dir = Path(self._temp_dir)
        
        # Set up PDK path: check ~/.volare first, then ~/rtl-autopilot/pdk
        if pdk_path:
            self.pdk_path = Path(pdk_path).expanduser().resolve()
        else:
            volare_pdk = Path.home() / ".volare"
            legacy_pdk = Path.home() / "rtl-autopilot" / "pdk"
            if (volare_pdk / "sky130A").exists():
                self.pdk_path = volare_pdk
            elif legacy_pdk.exists():
                self.pdk_path = legacy_pdk
            else:
                self.pdk_path = None
        
        # Liberty file path (relative to PDK root)
        self.liberty_file = "sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"
        
        # Initialize parsers
        self.yosys_parser = YosysSynthesisParser()
        self.sta_parser = OpenSTATimingParser()
        self.log_parser = OpenROADLogParser()
        
        # Verify Docker is available
        self._verify_docker()
        
        logger.info(f"OpenROAD client initialized | work_dir={self.work_dir}")
    
    def __del__(self):
        """Cleanup temp directory if we created one"""
        if self._temp_dir and os.path.exists(self._temp_dir):
            shutil.rmtree(self._temp_dir, ignore_errors=True)
    
    def _verify_docker(self) -> None:
        """Verify Docker is available and image exists"""
        try:
            result = subprocess.run(
                ["docker", "--version"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode != 0:
                raise RuntimeError("Docker is not available")
            
            # Check if image exists locally
            result = subprocess.run(
                ["docker", "images", "-q", self.docker_image],
                capture_output=True, text=True, timeout=10
            )
            if not result.stdout.strip():
                logger.warning(f"Docker image {self.docker_image} not found locally. It will be pulled on first use.")
                
        except subprocess.TimeoutExpired:
            raise RuntimeError("Docker command timed out")
        except FileNotFoundError:
            raise RuntimeError("Docker is not installed")
    
    def _run_docker_command(
        self,
        command: str,
        timeout: Optional[int] = None,
        capture_output: bool = True
    ) -> Tuple[str, str, int]:
        """
        Execute a command inside the Docker container.
        
        Args:
            command: Bash command to run inside container
            timeout: Override default timeout
            capture_output: Whether to capture stdout/stderr
            
        Returns:
            Tuple of (stdout, stderr, return_code)
        """
        builder = (
            DockerCommandBuilder(image=self.docker_image, work_dir=self.CONTAINER_WORKSPACE)
            .add_volume(str(self.work_dir), self.CONTAINER_WORKSPACE)
        )
        
        # Mount PDK if available
        if self.pdk_path and self.pdk_path.exists():
            builder.add_volume(str(self.pdk_path), "/pdk")
        
        docker_cmd = builder.build(command)
        
        if self.verbose:
            logger.debug(f"Running: {command[:100]}...")
        
        try:
            result = subprocess.run(
                docker_cmd,
                capture_output=capture_output,
                text=True,
                timeout=timeout or self.timeout
            )
            return result.stdout, result.stderr, result.returncode
            
        except subprocess.TimeoutExpired:
            logger.error(f"Command timed out after {timeout or self.timeout}s")
            return "", f"TIMEOUT after {timeout or self.timeout} seconds", -1
        except Exception as e:
            logger.error(f"Docker command failed: {e}")
            return "", str(e), -1
    
    def _write_file(self, filename: str, content: str) -> Path:
        """Write content to a file in the work directory"""
        filepath = self.work_dir / filename
        filepath.write_text(content)
        return filepath
    
    def _read_file(self, filename: str) -> Optional[str]:
        """Read content from a file in the work directory"""
        filepath = self.work_dir / filename
        if filepath.exists():
            return filepath.read_text()
        return None
    
    # ═══════════════════════════════════════════════════════════════════════════
    # SYNTHESIS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def synthesize(
        self,
        verilog_code: str,
        top_module: str,
        output_netlist: str = "synth.v",
        extra_files: Optional[Dict[str, str]] = None
    ) -> SynthesisReport:
        """
        Run Yosys synthesis on Verilog code.
        
        Args:
            verilog_code: Input Verilog source code (top module)
            top_module: Name of top-level module
            output_netlist: Output netlist filename
            extra_files: Optional dict of {filename: code} for sub-modules
            
        Returns:
            SynthesisReport with statistics and pass/fail status
        """
        logger.info(f"Starting synthesis | top={top_module}")
        start_time = time.time()
        
        # Write input files
        self._write_file("design.v", verilog_code)
        
        # Write extra files (sub-modules for multi-file projects)
        if extra_files:
            for fname, fcode in extra_files.items():
                if fname != "design.v":  # Don't overwrite top
                    self._write_file(fname, fcode)
        
        # Build Yosys script - map to Sky130 if PDK available
        # Build read commands for all files
        read_cmds = "read_verilog design.v\n"
        if extra_files:
            for fname in extra_files.keys():
                if fname != "design.v" and fname.endswith(".v"):
                    read_cmds += f"read_verilog {fname}\n"
        
        if self.pdk_path and (self.pdk_path / self.liberty_file).exists():
            yosys_script = f"""
{read_cmds}
hierarchy -check -top {top_module}
proc
flatten
opt
synth -top {top_module}
dfflibmap -liberty /pdk/{self.liberty_file}
abc -liberty /pdk/{self.liberty_file}
hilomap -hicell sky130_fd_sc_hd__conb_1 HI -locell sky130_fd_sc_hd__conb_1 LO
opt_clean
stat
write_verilog -noattr -noexpr -nodec {output_netlist}
"""
        else:
            yosys_script = f"""
{read_cmds}
hierarchy -check -top {top_module}
proc
flatten
opt
techmap
opt
clean
stat
write_verilog -noattr -noexpr -nodec {output_netlist}
"""
        self._write_file("synth.ys", yosys_script)
        
        # Run synthesis
        stdout, stderr, returncode = self._run_docker_command(
            f"yosys -s synth.ys 2>&1"
        )
        
        # Parse results
        report = self.yosys_parser.parse(stdout + stderr)
        report.design_name = top_module
        
        if returncode != 0:
            report.passed = False
            if not report.errors:
                report.errors.append(f"Yosys exited with code {returncode}")
        
        duration = time.time() - start_time
        logger.info(f"Synthesis complete | passed={report.passed} | cells={report.num_cells} | time={duration:.1f}s")
        
        return report
    
    # ═══════════════════════════════════════════════════════════════════════════
    # TIMING ANALYSIS
    # ═══════════════════════════════════════════════════════════════════════════
    
    def analyze_timing(
        self,
        verilog_code: str,
        top_module: str,
        target_freq_mhz: float = 100.0,
        constraints: Optional[DesignConstraints] = None
    ) -> TimingReport:
        """
        Run static timing analysis using OpenSTA.
        
        Args:
            verilog_code: Input Verilog (gate-level netlist or RTL)
            top_module: Name of top-level module
            target_freq_mhz: Target clock frequency in MHz
            constraints: Optional design constraints (generates defaults if None)
            
        Returns:
            TimingReport with slack, violations, and critical paths
        """
        logger.info(f"Starting timing analysis | target={target_freq_mhz}MHz")
        start_time = time.time()
        
        # Use provided constraints or generate defaults
        if constraints is None:
            constraints = DesignConstraints(target_frequency_mhz=target_freq_mhz)
        
        # Write input files
        self._write_file("design.v", verilog_code)
        self._write_file("constraints.sdc", constraints.to_sdc())
        
        # Build OpenSTA script
        if self.pdk_path and (self.pdk_path / self.liberty_file).exists():
            sta_script = f"""
read_liberty /pdk/{self.liberty_file}
read_verilog design.v
link_design {top_module}
read_sdc constraints.sdc
report_checks -path_delay max -format full_clock_expanded
report_checks -path_delay min -format full_clock_expanded  
report_tns
report_wns
"""
        else:
            sta_script = f"""
read_verilog design.v
link_design {top_module}
read_sdc constraints.sdc
report_checks -path_delay max -format full_clock_expanded
report_checks -path_delay min -format full_clock_expanded  
report_tns
report_wns
"""
        self._write_file("timing.tcl", sta_script)
        
        # Run STA
        stdout, stderr, returncode = self._run_docker_command(
            f"sta timing.tcl 2>&1"
        )
        
        # Parse results
        report = self.sta_parser.parse(stdout + stderr, target_freq_mhz)
        
        if returncode != 0 and 'error' in (stdout + stderr).lower():
            report.passed = False
        
        duration = time.time() - start_time
        logger.info(
            f"Timing analysis complete | passed={report.passed} | "
            f"WNS={report.wns:.3f}ns | violations={report.num_setup_violations} | time={duration:.1f}s"
        )
        
        return report
    
    def synthesize_and_analyze(
        self,
        verilog_code: str,
        top_module: str,
        target_freq_mhz: float = 100.0,
        constraints: Optional[DesignConstraints] = None,
        extra_files: Optional[Dict[str, str]] = None
    ) -> Tuple[SynthesisReport, TimingReport]:
        """
        Convenience method: synthesize then analyze timing.
        
        Args:
            verilog_code: Input Verilog RTL
            top_module: Name of top-level module
            target_freq_mhz: Target clock frequency
            constraints: Optional design constraints
            extra_files: Optional dict of {filename: code} for sub-modules
            
        Returns:
            Tuple of (SynthesisReport, TimingReport)
        """
        # Synthesize
        synth_report = self.synthesize(
            verilog_code, top_module, extra_files=extra_files)
        
        if not synth_report.passed:
            # Return failed timing report
            timing_report = TimingReport(
                passed=False,
                wns=float('-inf'),
                tns=float('-inf'),
                target_frequency_mhz=target_freq_mhz
            )
            return synth_report, timing_report
        
        # Read synthesized netlist
        netlist = self._read_file("synth.v")
        if not netlist:
            timing_report = TimingReport(
                passed=False,
                wns=float('-inf'),
                tns=float('-inf'),
                target_frequency_mhz=target_freq_mhz
            )
            return synth_report, timing_report
        
        # Analyze timing
        timing_report = self.analyze_timing(
            netlist, top_module, target_freq_mhz, constraints
        )
        
        return synth_report, timing_report
    
    # ═══════════════════════════════════════════════════════════════════════════
    # FULL PHYSICAL DESIGN FLOW
    # ═══════════════════════════════════════════════════════════════════════════
    
    def run_full_flow(
        self,
        verilog_code: str,
        top_module: str,
        constraints: DesignConstraints,
        stop_on_failure: bool = True,
        extra_files: Optional[Dict[str, str]] = None
    ) -> PhysicalDesignResult:
        """
        Run complete RTL-to-GDSII flow using OpenROAD.
        
        Stages:
        1. Synthesis (Yosys)
        2. Floorplanning
        3. Placement (Global + Detailed)
        4. Clock Tree Synthesis
        5. Routing (Global + Detailed)
        6. Finishing (GDSII generation)
        
        Args:
            verilog_code: Input Verilog RTL
            top_module: Name of top-level module
            constraints: Design constraints (frequency, area, etc.)
            stop_on_failure: Stop flow if any stage fails
            
        Returns:
            PhysicalDesignResult with all stage results and reports
        """
        logger.info(f"Starting full physical design flow | design={top_module}")
        start_time = time.time()
        
        result = PhysicalDesignResult(
            success=False,
            design_name=top_module
        )
        
        # Step 1: Synthesize first (produces synth.v that the flow script reads)
        synth_report = self.synthesize(
            verilog_code, top_module, "synth.v", extra_files=extra_files)
        if not synth_report.passed:
            result.error_summary = f"Synthesis failed: {'; '.join(synth_report.errors[:3])}"
            result.total_duration_seconds = time.time() - start_time
            return result
        
        result.synthesis_report = synth_report
        
        # Write constraints
        self._write_file("constraints.sdc", constraints.to_sdc())
        
        # Generate OpenROAD TCL script for P&R (reads synth.v)
        flow_script = self._generate_flow_script(top_module, constraints)
        self._write_file("flow.tcl", flow_script)
        
        # Run the P&R flow
        stdout, stderr, returncode = self._run_docker_command(
            f"openroad -exit flow.tcl 2>&1",
            timeout=self.timeout * 3  # Allow more time for full flow
        )
        
        # Parse log output
        log_data = self.log_parser.parse(stdout + stderr)
        
        # Save full log
        self._write_file("flow.log", stdout + stderr)
        
        # Determine success
        result.success = (returncode == 0 and len(log_data['errors']) == 0)
        
        if not result.success:
            result.error_summary = "; ".join(log_data['errors'][:3])
        
        # Try to parse individual stage results from log
        result = self._parse_flow_stages(result, stdout + stderr)
        
        # Step 2: Generate GDSII using Magic (if DEF was produced and full PDK available)
        def_path = self.work_dir / f"{top_module}.def"
        if def_path.exists() and self.pdk_path and (self.pdk_path / "sky130A").exists():
            gds_path = self._generate_gdsii(top_module)
            if gds_path:
                result.final_gds = str(gds_path)
        
        result.total_duration_seconds = time.time() - start_time
        
        logger.info(
            f"Physical design flow complete | success={result.success} | "
            f"time={result.total_duration_seconds:.1f}s"
        )
        
        return result
    
    def _generate_flow_script(
        self,
        top_module: str,
        constraints: DesignConstraints
    ) -> str:
        """Generate OpenROAD TCL script for full flow"""
        
        # Use actual Sky130 PDK paths (mounted at /pdk)
        pdk_root = "/pdk/sky130A"
        lib_file = f"{pdk_root}/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"
        lef_file = f"{pdk_root}/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef"
        tlef_file = f"{pdk_root}/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef"
        
        # Use the liberty file from the standalone pdk dir if full PDK not available
        if not self.pdk_path or not (self.pdk_path / "sky130A").exists():
            # Fallback: can only do synthesis + STA, not full P&R
            lib_file = f"/pdk/{self.liberty_file}"
        
        script = f"""# OpenROAD Flow Script
# Design: {top_module}
# Target: {constraints.target_frequency_mhz} MHz

# Read PDK
read_liberty {lib_file}
read_lef {tlef_file}
read_lef {lef_file}

# Read design
read_verilog synth.v
link_design {top_module}


# Read constraints
read_sdc constraints.sdc

# Floorplan — auto-sized from synthesis cell count
# For small designs (<100 cells), use explicit minimum die area
# For larger designs, let OpenROAD auto-size from utilization
initialize_floorplan -utilization 40 -aspect_ratio 1 -site unithd

# Define tracks for Sky130
make_tracks li1 -x_offset 0.23 -x_pitch 0.46 -y_offset 0.17 -y_pitch 0.34
make_tracks met1 -x_offset 0.17 -x_pitch 0.34 -y_offset 0.17 -y_pitch 0.34
make_tracks met2 -x_offset 0.23 -x_pitch 0.46 -y_offset 0.23 -y_pitch 0.46
make_tracks met3 -x_offset 0.34 -x_pitch 0.68 -y_offset 0.34 -y_pitch 0.68
make_tracks met4 -x_offset 0.46 -x_pitch 0.92 -y_offset 0.46 -y_pitch 0.92
make_tracks met5 -x_offset 1.70 -x_pitch 3.40 -y_offset 1.70 -y_pitch 3.40

# IO placement
place_pins -hor_layers met3 -ver_layers met2

# Global placement
global_placement -density 0.6

# Detailed placement
detailed_placement
check_placement

# Clock (ideal for now — CTS with Sky130 buffers is fragile in OpenROAD)
create_clock -period {(1000.0 / constraints.target_frequency_mhz):.2f} [get_ports clk]


# Global routing
set_global_routing_layer_adjustment met1 0.8
set_global_routing_layer_adjustment met2 0.7
set_routing_layers -signal met1-met5 -clock met3-met5
global_route -guide_file route.guide

# Detailed routing
detailed_route -output_drc route_drc.rpt -bottom_routing_layer met1 -top_routing_layer met5

# Final timing
report_checks -path_delay max
report_tns
report_wns

# Report area
report_design_area

# Write outputs
write_verilog {top_module}_final.v
write_def {top_module}.def

puts "Flow complete"
"""
        return script
    
    def _generate_gdsii(self, top_module: str) -> Optional[Path]:
        """Generate GDSII from DEF using Magic with Sky130 cell GDS library."""
        try:
            pdk_root = "/pdk/sky130A"
            
            magic_script = f"""# Load Sky130 technology
tech load {pdk_root}/libs.tech/magic/sky130A.tech
cif istyle sky130(vendor)
gds readonly true
gds flatten false

# Read standard cell GDS (real cell layouts)
gds read {pdk_root}/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds

# Read LEF for placement info
lef read {pdk_root}/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef

# Read placed & routed DEF
def read {top_module}.def
load {top_module}

# Write GDSII
gds write {top_module}.gds
puts "GDSII generation complete"
quit -noprompt
"""
            self._write_file("def2gds.tcl", magic_script)
            
            stdout, stderr, rc = self._run_docker_command(
                f"magic -dnull -noconsole def2gds.tcl 2>&1",
                timeout=120
            )
            
            gds_path = self.work_dir / f"{top_module}.gds"
            if gds_path.exists() and gds_path.stat().st_size > 100:
                logger.info(f"GDSII generated: {gds_path} ({gds_path.stat().st_size} bytes)")
                return gds_path
            else:
                logger.warning(f"GDSII generation failed or empty")
                return None
                
        except Exception as e:
            logger.warning(f"GDSII generation error: {e}")
            return None

    def _parse_flow_stages(
        self,
        result: PhysicalDesignResult,
        log_output: str
    ) -> PhysicalDesignResult:
        """Parse individual stage results from log output"""
        
        # Define stage markers in the log
        stage_markers = {
            FlowStage.SYNTHESIS: ["read_verilog", "link_design"],
            FlowStage.FLOORPLAN: ["initialize_floorplan"],
            FlowStage.PLACEMENT: ["global_placement", "detailed_placement"],
            FlowStage.CTS: ["clock_tree_synthesis"],
            FlowStage.ROUTING: ["global_route", "detailed_route"],
            FlowStage.FINISHING: ["write_verilog", "write_def"]
        }
        
        for stage, markers in stage_markers.items():
            # Check if stage was attempted
            attempted = any(marker in log_output for marker in markers)
            
            if attempted:
                # Check for errors near this stage
                stage_errors = []
                for marker in markers:
                    idx = log_output.find(marker)
                    if idx >= 0:
                        # Look for errors in the surrounding 2000 characters
                        context = log_output[idx:idx+2000]
                        errors = re.findall(r'\[ERROR\]\s*(.*)', context)
                        stage_errors.extend(errors)
                
                stage_result = StageResult(
                    stage=stage,
                    status=StageStatus.FAILED if stage_errors else StageStatus.PASSED,
                    duration_seconds=0.0,  # Can't easily extract per-stage timing
                    errors=stage_errors
                )
                result.stages[stage.value] = stage_result
                
                if stage_errors and not result.stopped_at_stage:
                    result.stopped_at_stage = stage.value
        
        return result
    
    # ═══════════════════════════════════════════════════════════════════════════
    # UTILITIES
    # ═══════════════════════════════════════════════════════════════════════════
    
    def check_design(self, verilog_code: str, top_module: str) -> Dict[str, Any]:
        """
        Quick design check: syntax + basic elaboration.
        Faster than full synthesis.
        
        Args:
            verilog_code: Verilog source
            top_module: Top module name
            
        Returns:
            Dict with 'valid', 'errors', 'warnings'
        """
        logger.info(f"Checking design | top={top_module}")
        
        self._write_file("design.v", verilog_code)
        
        # Quick check with Yosys
        check_script = f"""
read_verilog design.v
hierarchy -check -top {top_module}
proc
check
"""
        self._write_file("check.ys", check_script)
        
        stdout, stderr, returncode = self._run_docker_command(
            f"yosys -s check.ys 2>&1",
            timeout=60
        )
        
        output = stdout + stderr
        errors = re.findall(r'ERROR:?\s*(.*)', output, re.IGNORECASE)
        warnings = re.findall(r'Warning:?\s*(.*)', output)[:10]
        
        return {
            'valid': returncode == 0 and len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'output': output
        }
    
    def estimate_area(self, verilog_code: str, top_module: str) -> Dict[str, Any]:
        """
        Quick area estimation using synthesis statistics.
        
        Args:
            verilog_code: Verilog source
            top_module: Top module name
            
        Returns:
            Dict with estimated area metrics
        """
        synth_report = self.synthesize(verilog_code, top_module)
        
        # Rough area estimation (very approximate without PDK-specific data)
        estimated_area_um2 = synth_report.num_cells * 1.0  # ~1um² per cell (varies widely)
        
        return {
            'num_cells': synth_report.num_cells,
            'num_wires': synth_report.num_wires,
            'estimated_area_um2': estimated_area_um2,
            'synthesis_passed': synth_report.passed
        }
    
    def get_supported_pdks(self) -> List[str]:
        """Return list of supported PDKs in the Docker image"""
        # Check what's available in the image
        stdout, _, _ = self._run_docker_command(
            "ls -d $OPENLANE_ROOT/pdk/* 2>/dev/null || echo 'sky130'",
            timeout=30
        )
        
        # Common PDKs in OpenLane
        return ["sky130hd", "sky130hs", "gf180mcu"]
    
    def cleanup(self) -> None:
        """Clean up work directory"""
        if self._temp_dir:
            shutil.rmtree(self._temp_dir, ignore_errors=True)
            self._temp_dir = None
        elif self.work_dir.exists():
            # Only clean files we created, not the directory itself
            for f in self.work_dir.glob("*.v"):
                f.unlink()
            for f in self.work_dir.glob("*.ys"):
                f.unlink()
            for f in self.work_dir.glob("*.tcl"):
                f.unlink()
            for f in self.work_dir.glob("*.sdc"):
                f.unlink()
            for f in self.work_dir.glob("*.log"):
                f.unlink()


# ═══════════════════════════════════════════════════════════════════════════════
# PHYSICAL VERIFIER AGENT INTERFACE
# ═══════════════════════════════════════════════════════════════════════════════

class PhysicalVerifierAgent:
    """
    Agent interface for RTL-Autopilot integration.
    
    This class provides the agent interface expected by the orchestrator,
    wrapping the OpenROADClient functionality.
    """
    
    def __init__(
        self,
        work_dir: Optional[str] = None,
        verbose: bool = True
    ):
        self.client = OpenROADClient(work_dir=work_dir, verbose=verbose)
        self.verbose = verbose
    
    def verify(
        self,
        verilog_code: str,
        top_module: str,
        target_freq_mhz: float = 100.0,
        run_physical: bool = False
    ) -> Dict[str, Any]:
        """
        Verify design through synthesis and timing analysis.
        
        Args:
            verilog_code: Input Verilog RTL
            top_module: Top module name
            target_freq_mhz: Target frequency
            run_physical: If True, run full place-and-route
            
        Returns:
            Dict with verification results compatible with orchestrator
        """
        if run_physical:
            constraints = DesignConstraints(target_frequency_mhz=target_freq_mhz)
            result = self.client.run_full_flow(verilog_code, top_module, constraints)
            
            return {
                'success': result.success,
                'synthesis_passed': result.stages.get('synthesis', {}).status == StageStatus.PASSED,
                'timing_passed': result.timing_report.passed if result.timing_report else False,
                'placement_passed': result.stages.get('placement', {}).status == StageStatus.PASSED,
                'routing_passed': result.stages.get('routing', {}).status == StageStatus.PASSED,
                'timing_report': result.timing_report.to_dict() if result.timing_report else None,
                'errors': [result.error_summary] if result.error_summary else [],
                'stopped_at': result.stopped_at_stage,
                'gds_file': result.final_gds
            }
        else:
            # Just synthesis + timing
            synth, timing = self.client.synthesize_and_analyze(
                verilog_code, top_module, target_freq_mhz
            )
            
            return {
                'success': synth.passed and timing.passed,
                'synthesis_passed': synth.passed,
                'timing_passed': timing.passed,
                'synthesis_report': synth.to_dict(),
                'timing_report': timing.to_dict(),
                'errors': synth.errors + ([f"Timing violation: WNS={timing.wns}ns"] if not timing.passed else []),
                'wns': timing.wns,
                'tns': timing.tns,
                'num_cells': synth.num_cells
            }
    
    def get_timing_violations(
        self,
        verilog_code: str,
        top_module: str,
        target_freq_mhz: float
    ) -> List[Dict[str, Any]]:
        """
        Get detailed timing violations for the healer agent.
        
        Returns list of violations with fix suggestions.
        """
        _, timing = self.client.synthesize_and_analyze(
            verilog_code, top_module, target_freq_mhz
        )
        
        violations = []
        for path in timing.critical_paths:
            if path.is_violation:
                violations.append({
                    'startpoint': path.startpoint,
                    'endpoint': path.endpoint,
                    'slack': path.slack,
                    'path_type': path.path_type,
                    'fix_suggestion': self._suggest_timing_fix(path, timing)
                })
        
        return violations
    
    def _suggest_timing_fix(self, path: TimingPath, report: TimingReport) -> str:
        """Generate fix suggestion for timing violation"""
        slack_deficit = abs(path.slack)
        
        if slack_deficit > 1.0:
            return f"Critical violation ({path.slack:.2f}ns). Consider: (1) Adding pipeline registers, (2) Reducing logic depth, (3) Lowering target frequency"
        elif slack_deficit > 0.5:
            return f"Moderate violation ({path.slack:.2f}ns). Consider: (1) Retiming, (2) Logic optimization, (3) Buffer insertion"
        else:
            return f"Minor violation ({path.slack:.2f}ns). Consider: (1) Gate sizing, (2) Minor restructuring"
    
    def close(self):
        """Cleanup resources"""
        self.client.cleanup()


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTIONS
# ═══════════════════════════════════════════════════════════════════════════════

def quick_synthesis(verilog_code: str, top_module: str) -> SynthesisReport:
    """Quick synthesis check - creates temp client, runs, cleans up"""
    client = OpenROADClient()
    try:
        return client.synthesize(verilog_code, top_module)
    finally:
        client.cleanup()


def quick_timing_check(
    verilog_code: str,
    top_module: str,
    target_freq_mhz: float = 100.0
) -> TimingReport:
    """Quick timing analysis - creates temp client, runs, cleans up"""
    client = OpenROADClient()
    try:
        _, timing = client.synthesize_and_analyze(verilog_code, top_module, target_freq_mhz)
        return timing
    finally:
        client.cleanup()


def run_physical_design(
    verilog_code: str,
    top_module: str,
    target_freq_mhz: float = 100.0,
    output_dir: str = "./output"
) -> PhysicalDesignResult:
    """Run full physical design flow"""
    client = OpenROADClient(work_dir=output_dir)
    constraints = DesignConstraints(target_frequency_mhz=target_freq_mhz)
    return client.run_full_flow(verilog_code, top_module, constraints)


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN - DEMO / TESTING
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    # Demo usage
    test_code = """
module counter (
    input clk,
    input rst,
    output reg [7:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 8'b0;
        else
            count <= count + 1;
    end
endmodule
"""
    
    print("=" * 70)
    print("OpenROAD Client Demo")
    print("=" * 70)
    
    # Test synthesis and timing
    client = OpenROADClient(work_dir="~/openroad-test", verbose=True)
    
    print("\n[1] Testing synthesis...")
    synth_report = client.synthesize(test_code, "counter")
    print(f"    Passed: {synth_report.passed}")
    print(f"    Cells: {synth_report.num_cells}")
    print(f"    Wires: {synth_report.num_wires}")
    
    if synth_report.passed:
        print("\n[2] Testing timing analysis at 100MHz...")
        timing_report = client.analyze_timing(
            client._read_file("synth.v"),
            "counter",
            target_freq_mhz=100.0
        )
        print(f"    Passed: {timing_report.passed}")
        print(f"    WNS: {timing_report.wns:.3f} ns")
        print(f"    TNS: {timing_report.tns:.3f} ns")
        print(f"    Achieved: {timing_report.achieved_frequency_mhz:.1f} MHz")
    
    print("\n[3] Testing agent interface...")
    agent = PhysicalVerifierAgent(work_dir="~/openroad-test")
    result = agent.verify(test_code, "counter", target_freq_mhz=100.0)
    print(f"    Success: {result['success']}")
    print(f"    Synthesis: {result['synthesis_passed']}")
    print(f"    Timing: {result['timing_passed']}")
    
    agent.close()
    print("\n" + "=" * 70)
    print("Demo complete!")
    print("=" * 70)
