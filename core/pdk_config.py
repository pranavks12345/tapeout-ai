"""
===============================================================================
PDK CONFIGURATION — TapeOut AI

Centralized PDK (Process Design Kit) configuration for all pipeline stages.
Every PDK-specific parameter lives here — no hardcoded Sky130 paths anywhere.

Each PDK config provides:
  - File paths (liberty, LEF, tech LEF, GDS, tech files)
  - Metal stack (layer names, pitches, offsets)
  - Standard cell info (site name, tie cells, filler cells, buffer cells)
  - Flow parameters (utilization, density, routing layers)
  - VDD/VSS rail info
  - Synthesis mapping commands

Supported PDKs:
  - sky130hd:  SkyWater 130nm High-Density (production, fully tested)
  - gf180mcu:  GlobalFoundries 180nm MCU (open-source, real foundry)
  - asap7:     Arizona State Predictive 7nm (academic benchmark standard)
  - ihp_sg13g2: IHP 130nm SiGe BiCMOS (open-source, RF/mixed-signal)
  - freepdk45: FreePDK 45nm / NanGate (academic, widely used)

Usage:
    from core.pdk_config import get_pdk_config, list_available_pdks

    pdk = get_pdk_config("sky130hd")
    print(pdk.liberty_file)
    print(pdk.metal_tracks)

Author: TapeOut AI
===============================================================================
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from pathlib import Path
from enum import Enum
import os
import logging

logger = logging.getLogger("tapeout_ai.pdk")


# =============================================================================
# DATA MODEL
# =============================================================================

@dataclass
class MetalTrack:
    """Metal layer track definition for OpenROAD make_tracks."""
    layer_name: str
    x_offset: float    # um
    x_pitch: float     # um
    y_offset: float    # um
    y_pitch: float     # um

    def to_tcl(self) -> str:
        return (f"make_tracks {self.layer_name} "
                f"-x_offset {self.x_offset} -x_pitch {self.x_pitch} "
                f"-y_offset {self.y_offset} -y_pitch {self.y_pitch}")


@dataclass
class PDKConfig:
    """Complete PDK configuration for all pipeline stages."""

    # ── Identity ──
    name: str                        # Short name: "sky130hd", "asap7", etc.
    display_name: str                # Human-readable: "SkyWater Sky130 HD"
    node_nm: int                     # Technology node in nm: 130, 180, 7, 45
    description: str = ""

    # ── File Paths (relative to PDK root, mounted at /pdk in Docker) ──
    # These are paths INSIDE the Docker container
    liberty_file: str = ""           # .lib (timing/power)
    lef_file: str = ""               # .lef (cell abstract)
    tech_lef_file: str = ""          # .tlef (technology LEF)
    cell_gds_file: str = ""          # .gds (cell layouts for GDSII generation)
    magic_tech_file: str = ""        # .tech (Magic technology file)

    # ── Host-side PDK detection ──
    # Subdirectory under the PDK root on the host that indicates this PDK is installed
    host_pdk_subdir: str = ""        # e.g., "sky130A" — checked under ~/.volare or ~/pdk

    # ── Standard Cell Library ──
    site_name: str = ""              # Placement site: "unithd", "asap7sc7p5t", etc.
    tie_high_cell: str = ""          # Tie-high cell name
    tie_low_cell: str = ""           # Tie-low cell name
    tie_high_port: str = ""          # Tie-high output port
    tie_low_port: str = ""           # Tie-low output port
    endcap_cell: str = ""            # End cap cell
    tap_cell: str = ""               # Tap/well-tie cell
    fill_cells: List[str] = field(default_factory=list)  # Filler cells (largest to smallest)
    buf_cell: str = ""               # Buffer cell for CTS
    clk_buf_cell: str = ""           # Clock buffer cell
    delay_cell: str = ""             # Delay cell

    # ── Voltage ──
    vdd_net: str = "VDD"
    vss_net: str = "VSS"
    vdd_voltage: float = 1.8        # Nominal supply voltage

    # ── Metal Stack ──
    metal_tracks: List[MetalTrack] = field(default_factory=list)
    signal_routing_layers: str = ""  # e.g., "met1-met5"
    clock_routing_layers: str = ""   # e.g., "met3-met5"
    pin_layer_horizontal: str = ""   # e.g., "met3"
    pin_layer_vertical: str = ""     # e.g., "met2"

    # ── Flow Parameters ──
    default_utilization: float = 40.0        # Floorplan utilization %
    default_aspect_ratio: float = 1.0
    default_density: float = 0.6             # Global placement density
    global_routing_adjustments: Dict[str, float] = field(default_factory=dict)

    # ── Synthesis ──
    yosys_map_command: str = ""      # e.g., "dfflibmap -liberty {lib}\nabc -liberty {lib}"
    yosys_hilomap_command: str = ""  # e.g., "hilomap -hicell ... -locell ..."

    # ── Docker Image ──
    docker_image: str = "efabless/openlane:latest"

    # ── Validation ──
    def validate(self) -> List[str]:
        """Check that required fields are set. Returns list of errors."""
        errors = []
        if not self.liberty_file:
            errors.append(f"[{self.name}] liberty_file not set")
        if not self.lef_file:
            errors.append(f"[{self.name}] lef_file not set")
        if not self.site_name:
            errors.append(f"[{self.name}] site_name not set")
        if not self.metal_tracks:
            errors.append(f"[{self.name}] metal_tracks not defined")
        if not self.signal_routing_layers:
            errors.append(f"[{self.name}] signal_routing_layers not set")
        return errors

    def is_installed(self, pdk_root: Optional[Path] = None) -> bool:
        """Check if this PDK is installed on the host."""
        if not self.host_pdk_subdir:
            return False
        roots = []
        if pdk_root:
            roots.append(pdk_root)
        # Check common locations
        roots.extend([
            Path.home() / ".volare",
            Path.home() / "pdk",
            Path.home() / "rtl-autopilot" / "pdk",
            Path("/opt/pdk"),
        ])
        env_root = os.environ.get("PDK_ROOT")
        if env_root:
            roots.insert(0, Path(env_root))

        for root in roots:
            if (root / self.host_pdk_subdir).exists():
                return True
        return False

    def find_pdk_root(self) -> Optional[Path]:
        """Find the host-side PDK root directory."""
        if not self.host_pdk_subdir:
            return None
        roots = [
            Path.home() / ".volare",
            Path.home() / "pdk",
            Path.home() / "rtl-autopilot" / "pdk",
            Path("/opt/pdk"),
        ]
        env_root = os.environ.get("PDK_ROOT")
        if env_root:
            roots.insert(0, Path(env_root))

        for root in roots:
            if (root / self.host_pdk_subdir).exists():
                return root
        return None

    # ── TCL Generation Helpers ──

    def generate_tracks_tcl(self) -> str:
        """Generate make_tracks commands for OpenROAD."""
        return "\n".join(t.to_tcl() for t in self.metal_tracks)

    def generate_read_pdk_tcl(self) -> str:
        """Generate TCL to read PDK files in OpenROAD."""
        lines = []
        lines.append(f"read_liberty /pdk/{self.liberty_file}")
        if self.tech_lef_file:
            lines.append(f"read_lef /pdk/{self.tech_lef_file}")
        lines.append(f"read_lef /pdk/{self.lef_file}")
        return "\n".join(lines)

    def generate_synthesis_tcl(self, top_module: str, read_cmds: str,
                                output_netlist: str = "synth.v") -> str:
        """Generate Yosys synthesis script for this PDK."""
        lib_path = f"/pdk/{self.liberty_file}"
        map_cmd = self.yosys_map_command.format(lib=lib_path)
        hilo_cmd = self.yosys_hilomap_command if self.yosys_hilomap_command else ""

        script = f"""{read_cmds}
hierarchy -check -top {top_module}
proc
flatten
opt
synth -top {top_module}
{map_cmd}
{hilo_cmd}
opt_clean
stat
write_verilog -noattr -noexpr -nodec {output_netlist}
"""
        return script

    def generate_flow_script(self, top_module: str,
                              target_freq_mhz: float = 100.0) -> str:
        """Generate complete OpenROAD P&R flow TCL script for this PDK."""
        period_ns = 1000.0 / target_freq_mhz

        # Routing layer adjustments
        routing_adj = ""
        for layer, adj in self.global_routing_adjustments.items():
            routing_adj += f"set_global_routing_layer_adjustment {layer} {adj}\n"

        script = f"""# OpenROAD Flow Script — {self.display_name}
# Design: {top_module}
# Target: {target_freq_mhz} MHz ({period_ns:.2f} ns period)
# PDK: {self.name} ({self.node_nm}nm)

# ── Read PDK ──
{self.generate_read_pdk_tcl()}

# ── Read Design ──
read_verilog synth.v
link_design {top_module}

# ── Read Constraints ──
read_sdc constraints.sdc

# ── Floorplan ──
initialize_floorplan \\
    -utilization {self.default_utilization} \\
    -aspect_ratio {self.default_aspect_ratio} \\
    -site {self.site_name}

# ── Metal Tracks ──
{self.generate_tracks_tcl()}

# ── IO Placement ──
place_pins -hor_layers {self.pin_layer_horizontal} -ver_layers {self.pin_layer_vertical}

# ── Global Placement ──
global_placement -density {self.default_density}

# ── Detailed Placement ──
detailed_placement
check_placement

# ── Clock ──
create_clock -period {period_ns:.2f} [get_ports clk]

# ── Global Routing ──
{routing_adj}set_routing_layers -signal {self.signal_routing_layers} -clock {self.clock_routing_layers}
global_route -guide_file route.guide

# ── Detailed Routing ──
detailed_route -output_drc route_drc.rpt \\
    -bottom_routing_layer {self.signal_routing_layers.split('-')[0]} \\
    -top_routing_layer {self.signal_routing_layers.split('-')[1]}

# ── Reports ──
report_checks -path_delay max
report_tns
report_wns
report_design_area

# ── Write Outputs ──
write_verilog {top_module}_final.v
write_def {top_module}.def

puts "Flow complete — {self.display_name}"
"""
        return script

    def generate_gdsii_script(self, top_module: str) -> Optional[str]:
        """Generate Magic GDSII export script. Returns None if not supported."""
        if not self.magic_tech_file or not self.cell_gds_file:
            return None
        return f"""# GDSII Generation — {self.display_name}
tech load /pdk/{self.magic_tech_file}
cif istyle sky130(vendor)
gds readonly true
gds flatten false

# Read cell GDS
gds read /pdk/{self.cell_gds_file}

# Read LEF
lef read /pdk/{self.lef_file}

# Read placed & routed DEF
def read {top_module}.def
load {top_module}

# Write GDSII
gds write {top_module}.gds
puts "GDSII generation complete — {self.display_name}"
"""


# =============================================================================
# PDK DEFINITIONS
# =============================================================================
# All PDK-specific values live here. Nothing is hardcoded elsewhere.
# Data sourced from official PDK documentation and OpenROAD flow configs.
# =============================================================================

def _sky130hd() -> PDKConfig:
    """SkyWater Sky130 High-Density standard cells."""
    pdk_root = "sky130A"
    lib_root = f"{pdk_root}/libs.ref/sky130_fd_sc_hd"
    return PDKConfig(
        name="sky130hd",
        display_name="SkyWater Sky130 HD",
        node_nm=130,
        description="SkyWater 130nm open-source PDK, high-density standard cell library",

        liberty_file=f"{lib_root}/lib/sky130_fd_sc_hd__tt_025C_1v80.lib",
        lef_file=f"{lib_root}/lef/sky130_fd_sc_hd.lef",
        tech_lef_file=f"{lib_root}/techlef/sky130_fd_sc_hd__nom.tlef",
        cell_gds_file=f"{lib_root}/gds/sky130_fd_sc_hd.gds",
        magic_tech_file=f"{pdk_root}/libs.tech/magic/sky130A.tech",

        host_pdk_subdir="sky130A",

        site_name="unithd",
        tie_high_cell="sky130_fd_sc_hd__conb_1",
        tie_low_cell="sky130_fd_sc_hd__conb_1",
        tie_high_port="HI",
        tie_low_port="LO",
        endcap_cell="sky130_fd_sc_hd__decap_4",
        tap_cell="sky130_fd_sc_hd__tapvpwrvgnd_1",
        fill_cells=["sky130_fd_sc_hd__fill_8", "sky130_fd_sc_hd__fill_4",
                     "sky130_fd_sc_hd__fill_2", "sky130_fd_sc_hd__fill_1"],
        buf_cell="sky130_fd_sc_hd__buf_4",
        clk_buf_cell="sky130_fd_sc_hd__clkbuf_8",
        delay_cell="sky130_fd_sc_hd__dlygate4sd3_1",

        vdd_net="VPWR",
        vss_net="VGND",
        vdd_voltage=1.8,

        metal_tracks=[
            MetalTrack("li1",  0.23, 0.46, 0.17, 0.34),
            MetalTrack("met1", 0.17, 0.34, 0.17, 0.34),
            MetalTrack("met2", 0.23, 0.46, 0.23, 0.46),
            MetalTrack("met3", 0.34, 0.68, 0.34, 0.68),
            MetalTrack("met4", 0.46, 0.92, 0.46, 0.92),
            MetalTrack("met5", 1.70, 3.40, 1.70, 3.40),
        ],
        signal_routing_layers="met1-met5",
        clock_routing_layers="met3-met5",
        pin_layer_horizontal="met3",
        pin_layer_vertical="met2",

        default_utilization=40.0,
        default_aspect_ratio=1.0,
        default_density=0.6,
        global_routing_adjustments={"met1": 0.8, "met2": 0.7},

        yosys_map_command="dfflibmap -liberty {lib}\nabc -liberty {lib}",
        yosys_hilomap_command="hilomap -hicell sky130_fd_sc_hd__conb_1 HI -locell sky130_fd_sc_hd__conb_1 LO",

        docker_image="efabless/openlane:latest",
    )


def _gf180mcu() -> PDKConfig:
    """GlobalFoundries 180nm MCU open-source PDK."""
    pdk_root = "gf180mcuD"
    lib_root = f"{pdk_root}/libs.ref/gf180mcu_fd_sc_mcu7t5v0"
    return PDKConfig(
        name="gf180mcu",
        display_name="GlobalFoundries GF180MCU",
        node_nm=180,
        description="GlobalFoundries 180nm MCU open-source PDK, 7-track standard cells",

        liberty_file=f"{lib_root}/lib/gf180mcu_fd_sc_mcu7t5v0__tt_025C_3v30.lib",
        lef_file=f"{lib_root}/lef/gf180mcu_fd_sc_mcu7t5v0.lef",
        tech_lef_file=f"{lib_root}/techlef/gf180mcu_fd_sc_mcu7t5v0__nom.tlef",
        cell_gds_file=f"{lib_root}/gds/gf180mcu_fd_sc_mcu7t5v0.gds",
        magic_tech_file=f"{pdk_root}/libs.tech/magic/gf180mcuD.tech",

        host_pdk_subdir="gf180mcuD",

        site_name="GF018hv5v_green_sc7",
        tie_high_cell="gf180mcu_fd_sc_mcu7t5v0__tiel",
        tie_low_cell="gf180mcu_fd_sc_mcu7t5v0__tieh",
        tie_high_port="Q",
        tie_low_port="Q",
        endcap_cell="gf180mcu_fd_sc_mcu7t5v0__endcap",
        tap_cell="gf180mcu_fd_sc_mcu7t5v0__filltie",
        fill_cells=["gf180mcu_fd_sc_mcu7t5v0__fill_4",
                     "gf180mcu_fd_sc_mcu7t5v0__fill_2",
                     "gf180mcu_fd_sc_mcu7t5v0__fill_1"],
        buf_cell="gf180mcu_fd_sc_mcu7t5v0__buf_4",
        clk_buf_cell="gf180mcu_fd_sc_mcu7t5v0__clkbuf_8",
        delay_cell="gf180mcu_fd_sc_mcu7t5v0__dlygate_1",

        vdd_net="VDD",
        vss_net="VSS",
        vdd_voltage=3.3,

        metal_tracks=[
            MetalTrack("Metal1", 0.23, 0.46, 0.23, 0.46),
            MetalTrack("Metal2", 0.28, 0.56, 0.28, 0.56),
            MetalTrack("Metal3", 0.28, 0.56, 0.28, 0.56),
            MetalTrack("Metal4", 0.28, 0.56, 0.28, 0.56),
            MetalTrack("Metal5", 0.28, 0.56, 0.28, 0.56),
        ],
        signal_routing_layers="Metal1-Metal5",
        clock_routing_layers="Metal3-Metal5",
        pin_layer_horizontal="Metal3",
        pin_layer_vertical="Metal2",

        default_utilization=40.0,
        default_aspect_ratio=1.0,
        default_density=0.5,
        global_routing_adjustments={"Metal1": 0.7, "Metal2": 0.7},

        yosys_map_command="dfflibmap -liberty {lib}\nabc -liberty {lib}",
        yosys_hilomap_command="",

        docker_image="efabless/openlane:latest",
    )


def _asap7() -> PDKConfig:
    """Arizona State Predictive 7nm PDK (academic benchmark standard)."""
    pdk_root = "asap7"
    lib_root = f"{pdk_root}/asap7sc7p5t_28"
    return PDKConfig(
        name="asap7",
        display_name="ASAP7 (7nm Predictive)",
        node_nm=7,
        description="Arizona State 7nm predictive PDK — academic benchmark standard for EDA research",

        liberty_file=f"{lib_root}/LIB/NLDM/asap7sc7p5t_SEQ_RVT_TT_nldm_220923.lib",
        lef_file=f"{lib_root}/LEF/scaled/asap7sc7p5t_28_R_1x_220121a.lef",
        tech_lef_file=f"{lib_root}/techlef/asap7_tech_1x_201209.lef",
        cell_gds_file="",  # ASAP7 doesn't include GDS in standard distribution
        magic_tech_file="",  # Magic not typically used with ASAP7

        host_pdk_subdir="asap7",

        site_name="asap7sc7p5t",
        tie_high_cell="TIEHIx1_ASAP7_75t_R",
        tie_low_cell="TIELOx1_ASAP7_75t_R",
        tie_high_port="H",
        tie_low_port="L",
        endcap_cell="TAPCELL_ASAP7_75t_R",
        tap_cell="TAPCELL_ASAP7_75t_R",
        fill_cells=["FILLERxp5_ASAP7_75t_R"],
        buf_cell="BUFx4_ASAP7_75t_R",
        clk_buf_cell="BUFx8_ASAP7_75t_R",
        delay_cell="DLYx1_ASAP7_75t_R",

        vdd_net="VDD",
        vss_net="VSS",
        vdd_voltage=0.7,

        metal_tracks=[
            MetalTrack("M1", 0.018, 0.036, 0.018, 0.036),
            MetalTrack("M2", 0.018, 0.036, 0.018, 0.036),
            MetalTrack("M3", 0.018, 0.036, 0.018, 0.036),
            MetalTrack("M4", 0.024, 0.048, 0.024, 0.048),
            MetalTrack("M5", 0.024, 0.048, 0.024, 0.048),
            MetalTrack("M6", 0.024, 0.048, 0.024, 0.048),
            MetalTrack("M7", 0.040, 0.080, 0.040, 0.080),
        ],
        signal_routing_layers="M2-M7",
        clock_routing_layers="M4-M7",
        pin_layer_horizontal="M4",
        pin_layer_vertical="M3",

        default_utilization=50.0,
        default_aspect_ratio=1.0,
        default_density=0.6,
        global_routing_adjustments={"M1": 0.9, "M2": 0.8, "M3": 0.7},

        yosys_map_command="dfflibmap -liberty {lib}\nabc -liberty {lib}",
        yosys_hilomap_command="",

        docker_image="openroad/asap7:latest",
    )


def _ihp_sg13g2() -> PDKConfig:
    """IHP 130nm SiGe BiCMOS open-source PDK."""
    pdk_root = "ihp-sg13g2"
    lib_root = f"{pdk_root}/libs.ref/sg13g2_stdcell"
    return PDKConfig(
        name="ihp_sg13g2",
        display_name="IHP SG13G2 (130nm SiGe)",
        node_nm=130,
        description="IHP 130nm SiGe BiCMOS open-source PDK — RF and mixed-signal capable",

        liberty_file=f"{lib_root}/lib/sg13g2_stdcell_typ_1p20V_25C.lib",
        lef_file=f"{lib_root}/lef/sg13g2_stdcell.lef",
        tech_lef_file=f"{lib_root}/techlef/sg13g2_tech.lef",
        cell_gds_file=f"{lib_root}/gds/sg13g2_stdcell.gds",
        magic_tech_file="",  # Not standard for IHP yet

        host_pdk_subdir="ihp-sg13g2",

        site_name="sg13g2_sc",
        tie_high_cell="sg13g2_tiehi",
        tie_low_cell="sg13g2_tielo",
        tie_high_port="Z",
        tie_low_port="Z",
        endcap_cell="sg13g2_endcap",
        tap_cell="sg13g2_fill_1",
        fill_cells=["sg13g2_fill_4", "sg13g2_fill_2", "sg13g2_fill_1"],
        buf_cell="sg13g2_buf_4",
        clk_buf_cell="sg13g2_clkbuf_8",
        delay_cell="sg13g2_dly_1",

        vdd_net="VDD",
        vss_net="VSS",
        vdd_voltage=1.2,

        metal_tracks=[
            MetalTrack("Metal1", 0.14, 0.28, 0.14, 0.28),
            MetalTrack("Metal2", 0.14, 0.28, 0.14, 0.28),
            MetalTrack("Metal3", 0.14, 0.28, 0.14, 0.28),
            MetalTrack("Metal4", 0.28, 0.56, 0.28, 0.56),
            MetalTrack("Metal5", 0.28, 0.56, 0.28, 0.56),
        ],
        signal_routing_layers="Metal1-Metal5",
        clock_routing_layers="Metal3-Metal5",
        pin_layer_horizontal="Metal3",
        pin_layer_vertical="Metal2",

        default_utilization=45.0,
        default_aspect_ratio=1.0,
        default_density=0.55,
        global_routing_adjustments={"Metal1": 0.8, "Metal2": 0.7},

        yosys_map_command="dfflibmap -liberty {lib}\nabc -liberty {lib}",
        yosys_hilomap_command="",

        docker_image="efabless/openlane:latest",
    )


def _freepdk45() -> PDKConfig:
    """FreePDK 45nm / NanGate open-source PDK."""
    pdk_root = "freepdk45"
    lib_root = f"{pdk_root}/NangateOpenCellLibrary"
    return PDKConfig(
        name="freepdk45",
        display_name="FreePDK45 / NanGate",
        node_nm=45,
        description="FreePDK 45nm with NanGate Open Cell Library — widely used in academic research",

        liberty_file=f"{lib_root}/lib/NangateOpenCellLibrary_typical.lib",
        lef_file=f"{lib_root}/lef/NangateOpenCellLibrary.lef",
        tech_lef_file=f"{lib_root}/techlef/NangateOpenCellLibrary.tech.lef",
        cell_gds_file=f"{lib_root}/gds/NangateOpenCellLibrary.gds",
        magic_tech_file="",

        host_pdk_subdir="freepdk45",

        site_name="FreePDK45_38x28_10R_NP_162NW_34O",
        tie_high_cell="LOGIC1_X1",
        tie_low_cell="LOGIC0_X1",
        tie_high_port="Z",
        tie_low_port="Z",
        endcap_cell="FILLCELL_X32",
        tap_cell="FILLCELL_X1",
        fill_cells=["FILLCELL_X32", "FILLCELL_X16", "FILLCELL_X8",
                     "FILLCELL_X4", "FILLCELL_X2", "FILLCELL_X1"],
        buf_cell="BUF_X4",
        clk_buf_cell="CLKBUF_X8",
        delay_cell="DLY1_X1",

        vdd_net="VDD",
        vss_net="VSS",
        vdd_voltage=1.1,

        metal_tracks=[
            MetalTrack("metal1", 0.035, 0.070, 0.035, 0.070),
            MetalTrack("metal2", 0.035, 0.070, 0.035, 0.070),
            MetalTrack("metal3", 0.035, 0.070, 0.035, 0.070),
            MetalTrack("metal4", 0.070, 0.140, 0.070, 0.140),
            MetalTrack("metal5", 0.070, 0.140, 0.070, 0.140),
            MetalTrack("metal6", 0.140, 0.280, 0.140, 0.280),
        ],
        signal_routing_layers="metal1-metal6",
        clock_routing_layers="metal3-metal6",
        pin_layer_horizontal="metal3",
        pin_layer_vertical="metal2",

        default_utilization=50.0,
        default_aspect_ratio=1.0,
        default_density=0.65,
        global_routing_adjustments={"metal1": 0.8, "metal2": 0.7},

        yosys_map_command="dfflibmap -liberty {lib}\nabc -liberty {lib}",
        yosys_hilomap_command="",

        docker_image="openroad/flow-scripts:latest",
    )


# =============================================================================
# REGISTRY
# =============================================================================

_PDK_REGISTRY: Dict[str, PDKConfig] = {}


def _init_registry():
    """Initialize the PDK registry with all supported PDKs."""
    global _PDK_REGISTRY
    if _PDK_REGISTRY:
        return
    for factory in [_sky130hd, _gf180mcu, _asap7, _ihp_sg13g2, _freepdk45]:
        pdk = factory()
        _PDK_REGISTRY[pdk.name] = pdk


def get_pdk_config(name: str) -> PDKConfig:
    """
    Get PDK configuration by name.

    Args:
        name: PDK identifier — one of: sky130hd, gf180mcu, asap7, ihp_sg13g2, freepdk45
              Also accepts aliases: sky130, gf180, ihp, nangate, freepdk

    Returns:
        PDKConfig instance

    Raises:
        ValueError if PDK name is not recognized
    """
    _init_registry()

    # Normalize aliases
    aliases = {
        "sky130": "sky130hd",
        "sky130_hd": "sky130hd",
        "skywater": "sky130hd",
        "gf180": "gf180mcu",
        "globalfoundries": "gf180mcu",
        "ihp": "ihp_sg13g2",
        "sg13g2": "ihp_sg13g2",
        "sg13": "ihp_sg13g2",
        "nangate": "freepdk45",
        "nangate45": "freepdk45",
        "freepdk": "freepdk45",
    }
    resolved = aliases.get(name.lower(), name.lower())

    if resolved not in _PDK_REGISTRY:
        available = ", ".join(sorted(_PDK_REGISTRY.keys()))
        raise ValueError(
            f"Unknown PDK: '{name}'. Available PDKs: {available}"
        )
    return _PDK_REGISTRY[resolved]


def list_available_pdks() -> List[PDKConfig]:
    """Return all registered PDK configs."""
    _init_registry()
    return list(_PDK_REGISTRY.values())


def list_installed_pdks(pdk_root: Optional[Path] = None) -> List[PDKConfig]:
    """Return PDK configs for PDKs that are installed on this host."""
    _init_registry()
    return [p for p in _PDK_REGISTRY.values() if p.is_installed(pdk_root)]


def get_default_pdk() -> PDKConfig:
    """Return the default PDK (Sky130 HD)."""
    return get_pdk_config("sky130hd")
