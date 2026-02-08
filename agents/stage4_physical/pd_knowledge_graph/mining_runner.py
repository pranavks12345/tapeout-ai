"""
Physical Design Log Miner - Mining Runner

Executes P&R flows on test designs, collects logs, and populates the Knowledge Graph.

Features:
- Runs designs at multiple frequencies to generate pass/fail patterns
- Parses all logs and extracts patterns
- Stores patterns in Neo4j KG
- Tracks successful fixes for learning

Author: Sriya
Date: February 3, 2026
"""

import os
import json
import subprocess
import tempfile
import shutil
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass, field
from datetime import datetime
import hashlib

from .openroad_log_parser import OpenROADLogMiner, ParsedRunResult, PDStage
from .pd_knowledge_graph import PhysicalDesignKnowledgeGraph, FixRecommendation


# ═══════════════════════════════════════════════════════════════════════════════
# TEST DESIGN DEFINITIONS
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class TestDesign:
    """A test design for mining"""
    name: str
    verilog_code: str
    description: str
    expected_characteristics: Dict[str, Any] = field(default_factory=dict)
    
    # Frequency ranges to test
    easy_freq_mhz: float = 50.0      # Should pass easily
    medium_freq_mhz: float = 200.0   # Might have mild timing issues
    hard_freq_mhz: float = 500.0     # Likely to fail timing
    extreme_freq_mhz: float = 1000.0 # Will definitely fail


# Standard test designs with increasing complexity
TEST_DESIGNS = [
    # 1. Simple counter (baseline)
    TestDesign(
        name="counter_4bit",
        description="Simple 4-bit counter",
        verilog_code="""
module counter_4bit(
    input wire clk,
    input wire rst,
    output reg [3:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 4'b0;
        else
            count <= count + 1'b1;
    end
endmodule
""",
        expected_characteristics={'has_adder': True, 'register_count': 4},
    ),
    
    # 2. 8-bit counter
    TestDesign(
        name="counter_8bit",
        description="8-bit counter",
        verilog_code="""
module counter_8bit(
    input wire clk,
    input wire rst,
    input wire enable,
    output reg [7:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 8'b0;
        else if (enable)
            count <= count + 1'b1;
    end
endmodule
""",
        expected_characteristics={'has_adder': True, 'register_count': 8},
    ),
    
    # 3. 16-bit counter
    TestDesign(
        name="counter_16bit",
        description="16-bit counter with load",
        verilog_code="""
module counter_16bit(
    input wire clk,
    input wire rst,
    input wire load,
    input wire [15:0] data_in,
    output reg [15:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 16'b0;
        else if (load)
            count <= data_in;
        else
            count <= count + 1'b1;
    end
endmodule
""",
        expected_characteristics={'has_adder': True, 'has_mux': True, 'register_count': 16},
    ),
    
    # 4. Simple adder (combinational)
    TestDesign(
        name="adder_8bit",
        description="8-bit ripple carry adder",
        verilog_code="""
module adder_8bit(
    input wire clk,
    input wire [7:0] a,
    input wire [7:0] b,
    output reg [8:0] sum
);
    always @(posedge clk) begin
        sum <= a + b;
    end
endmodule
""",
        expected_characteristics={'has_adder': True},
    ),
    
    # 5. Wider adder (deeper path)
    TestDesign(
        name="adder_32bit",
        description="32-bit adder",
        verilog_code="""
module adder_32bit(
    input wire clk,
    input wire [31:0] a,
    input wire [31:0] b,
    output reg [32:0] sum
);
    always @(posedge clk) begin
        sum <= a + b;
    end
endmodule
""",
        expected_characteristics={'has_adder': True},
        medium_freq_mhz=150.0,
        hard_freq_mhz=300.0,
    ),
    
    # 6. Simple multiplier (will have timing issues)
    TestDesign(
        name="multiplier_8x8",
        description="8x8 bit multiplier",
        verilog_code="""
module multiplier_8x8(
    input wire clk,
    input wire [7:0] a,
    input wire [7:0] b,
    output reg [15:0] product
);
    always @(posedge clk) begin
        product <= a * b;
    end
endmodule
""",
        expected_characteristics={'has_multiplier': True},
        easy_freq_mhz=30.0,
        medium_freq_mhz=100.0,
        hard_freq_mhz=200.0,
        extreme_freq_mhz=500.0,
    ),
    
    # 7. Larger multiplier (definitely will fail at high freq)
    TestDesign(
        name="multiplier_16x16",
        description="16x16 bit multiplier",
        verilog_code="""
module multiplier_16x16(
    input wire clk,
    input wire [15:0] a,
    input wire [15:0] b,
    output reg [31:0] product
);
    always @(posedge clk) begin
        product <= a * b;
    end
endmodule
""",
        expected_characteristics={'has_multiplier': True},
        easy_freq_mhz=20.0,
        medium_freq_mhz=50.0,
        hard_freq_mhz=100.0,
        extreme_freq_mhz=200.0,
    ),
    
    # 8. MAC unit (multiply-accumulate)
    TestDesign(
        name="mac_unit",
        description="Multiply-accumulate unit",
        verilog_code="""
module mac_unit(
    input wire clk,
    input wire rst,
    input wire [7:0] a,
    input wire [7:0] b,
    output reg [23:0] acc
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            acc <= 24'b0;
        else
            acc <= acc + (a * b);
    end
endmodule
""",
        expected_characteristics={'has_multiplier': True, 'has_adder': True},
        easy_freq_mhz=25.0,
        medium_freq_mhz=75.0,
        hard_freq_mhz=150.0,
    ),
    
    # 9. Simple FSM
    TestDesign(
        name="fsm_simple",
        description="Simple 4-state FSM",
        verilog_code="""
module fsm_simple(
    input wire clk,
    input wire rst,
    input wire start,
    input wire done,
    output reg [1:0] state,
    output reg busy
);
    localparam IDLE = 2'b00;
    localparam RUN  = 2'b01;
    localparam WAIT = 2'b10;
    localparam DONE = 2'b11;
    
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            state <= IDLE;
            busy <= 1'b0;
        end else begin
            case (state)
                IDLE: begin
                    busy <= 1'b0;
                    if (start) state <= RUN;
                end
                RUN: begin
                    busy <= 1'b1;
                    state <= WAIT;
                end
                WAIT: begin
                    if (done) state <= DONE;
                end
                DONE: begin
                    busy <= 1'b0;
                    state <= IDLE;
                end
            endcase
        end
    end
endmodule
""",
        expected_characteristics={'is_fsm': True},
    ),
    
    # 10. Comparator chain (deep combinational)
    TestDesign(
        name="comparator_chain",
        description="Chained comparators - deep combinational logic",
        verilog_code="""
module comparator_chain(
    input wire clk,
    input wire [7:0] a, b, c, d, e, f, g, h,
    output reg result
);
    always @(posedge clk) begin
        result <= (a > b) && (b > c) && (c > d) && (d > e) && (e > f) && (f > g) && (g > h);
    end
endmodule
""",
        expected_characteristics={'has_comparator': True, 'deep_logic': True},
        easy_freq_mhz=50.0,
        medium_freq_mhz=150.0,
        hard_freq_mhz=300.0,
    ),
    
    # 11. Shift register
    TestDesign(
        name="shift_reg_8bit",
        description="8-bit shift register",
        verilog_code="""
module shift_reg_8bit(
    input wire clk,
    input wire rst,
    input wire shift_in,
    input wire load,
    input wire [7:0] data_in,
    output wire shift_out,
    output reg [7:0] data
);
    assign shift_out = data[7];
    
    always @(posedge clk or posedge rst) begin
        if (rst)
            data <= 8'b0;
        else if (load)
            data <= data_in;
        else
            data <= {data[6:0], shift_in};
    end
endmodule
""",
        expected_characteristics={'register_count': 8},
    ),
    
    # 12. Priority encoder (combinational with many inputs)
    TestDesign(
        name="priority_enc_8",
        description="8-bit priority encoder",
        verilog_code="""
module priority_enc_8(
    input wire clk,
    input wire [7:0] in,
    output reg [2:0] out,
    output reg valid
);
    always @(posedge clk) begin
        casez (in)
            8'b1???????: begin out <= 3'd7; valid <= 1'b1; end
            8'b01??????: begin out <= 3'd6; valid <= 1'b1; end
            8'b001?????: begin out <= 3'd5; valid <= 1'b1; end
            8'b0001????: begin out <= 3'd4; valid <= 1'b1; end
            8'b00001???: begin out <= 3'd3; valid <= 1'b1; end
            8'b000001??: begin out <= 3'd2; valid <= 1'b1; end
            8'b0000001?: begin out <= 3'd1; valid <= 1'b1; end
            8'b00000001: begin out <= 3'd0; valid <= 1'b1; end
            default:     begin out <= 3'd0; valid <= 1'b0; end
        endcase
    end
endmodule
""",
        expected_characteristics={'has_mux': True},
    ),
    
    # 13. ALU (multiple operations)
    TestDesign(
        name="alu_8bit",
        description="8-bit ALU with 8 operations",
        verilog_code="""
module alu_8bit(
    input wire clk,
    input wire [7:0] a,
    input wire [7:0] b,
    input wire [2:0] op,
    output reg [8:0] result,
    output reg zero
);
    always @(posedge clk) begin
        case (op)
            3'b000: result <= a + b;
            3'b001: result <= a - b;
            3'b010: result <= a & b;
            3'b011: result <= a | b;
            3'b100: result <= a ^ b;
            3'b101: result <= a << 1;
            3'b110: result <= a >> 1;
            3'b111: result <= ~a;
        endcase
        zero <= (result == 0);
    end
endmodule
""",
        expected_characteristics={'has_adder': True, 'has_mux': True},
    ),
    
    # 14. Barrel shifter (complex combinational)
    TestDesign(
        name="barrel_shifter_8",
        description="8-bit barrel shifter",
        verilog_code="""
module barrel_shifter_8(
    input wire clk,
    input wire [7:0] data_in,
    input wire [2:0] shift_amt,
    input wire shift_right,
    output reg [7:0] data_out
);
    always @(posedge clk) begin
        if (shift_right)
            data_out <= data_in >> shift_amt;
        else
            data_out <= data_in << shift_amt;
    end
endmodule
""",
        expected_characteristics={'has_mux': True},
    ),
    
    # 15. Deep pipeline (should easily meet timing)
    TestDesign(
        name="pipelined_mult",
        description="2-stage pipelined multiplier",
        verilog_code="""
module pipelined_mult(
    input wire clk,
    input wire [7:0] a,
    input wire [7:0] b,
    output reg [15:0] product
);
    reg [15:0] stage1;
    
    always @(posedge clk) begin
        stage1 <= a * b;
        product <= stage1;
    end
endmodule
""",
        expected_characteristics={'has_multiplier': True, 'pipelined': True},
        easy_freq_mhz=100.0,
        medium_freq_mhz=200.0,
        hard_freq_mhz=400.0,
    ),
]


# ═══════════════════════════════════════════════════════════════════════════════
# MINING RUNNER
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class MiningConfig:
    """Configuration for mining runs"""
    pdk_path: str                      # Path to Sky130 PDK
    work_dir: str = "/tmp/pd_mining"   # Working directory
    docker_image: str = "efabless/openlane:latest"
    die_size_um: float = 100.0         # Default die size
    verbose: bool = True
    timeout_seconds: int = 300         # Max time per run


@dataclass
class MiningRunResult:
    """Result of a single mining run"""
    design_name: str
    target_freq_mhz: float
    success: bool
    parsed_result: Optional[ParsedRunResult]
    logs: Dict[str, str]
    duration_seconds: float
    error_message: Optional[str] = None


class PhysicalDesignMiner:
    """
    Mines P&R runs to populate the Knowledge Graph.
    
    Workflow:
    1. Run design at multiple frequencies
    2. Collect logs from each stage
    3. Parse logs to extract patterns
    4. Store patterns in KG
    """
    
    def __init__(self, config: MiningConfig, kg: PhysicalDesignKnowledgeGraph):
        self.config = config
        self.kg = kg
        self.log_parser = OpenROADLogMiner(verbose=config.verbose)
        
        # Ensure work directory exists
        os.makedirs(config.work_dir, exist_ok=True)
    
    def log(self, msg: str):
        if self.config.verbose:
            print(f"[Miner] {msg}")
    
    def run_single_design(
        self,
        design: TestDesign,
        target_freq_mhz: float,
        die_size_um: float = None
    ) -> MiningRunResult:
        """
        Run a single design at a specific frequency.
        
        Returns MiningRunResult with parsed logs.
        """
        if die_size_um is None:
            die_size_um = self.config.die_size_um
        
        start_time = datetime.now()
        self.log(f"Running {design.name} @ {target_freq_mhz} MHz...")
        
        # Create temp directory for this run
        run_dir = tempfile.mkdtemp(prefix=f"mine_{design.name}_", dir=self.config.work_dir)
        
        try:
            # Write Verilog
            verilog_path = os.path.join(run_dir, f"{design.name}.v")
            with open(verilog_path, 'w') as f:
                f.write(design.verilog_code)
            
            # Generate TCL scripts
            synth_script = self._generate_synth_script(design.name)
            pnr_script = self._generate_pnr_script(design.name, target_freq_mhz, die_size_um)
            magic_script = self._generate_magic_script(design.name)
            
            with open(os.path.join(run_dir, "synth.ys"), 'w') as f:
                f.write(synth_script)
            with open(os.path.join(run_dir, "pnr.tcl"), 'w') as f:
                f.write(pnr_script)
            with open(os.path.join(run_dir, "def2gds.tcl"), 'w') as f:
                f.write(magic_script)
            
            # Run synthesis
            synth_result = self._run_docker_command(
                run_dir, ["yosys", "-s", "synth.ys"]
            )
            synth_log = synth_result.stdout + synth_result.stderr
            
            if synth_result.returncode != 0:
                duration = (datetime.now() - start_time).total_seconds()
                return MiningRunResult(
                    design_name=design.name,
                    target_freq_mhz=target_freq_mhz,
                    success=False,
                    parsed_result=self.log_parser.parse_run(
                        design.name, target_freq_mhz,
                        synthesis_log=synth_log
                    ),
                    logs={'synthesis': synth_log},
                    duration_seconds=duration,
                    error_message="Synthesis failed"
                )
            
            # Run P&R (includes timing)
            pnr_result = self._run_docker_command(
                run_dir, ["openroad", "pnr.tcl"],
                timeout=self.config.timeout_seconds
            )
            pnr_log = pnr_result.stdout + pnr_result.stderr
            
            # Check if DEF was generated
            def_exists = os.path.exists(os.path.join(run_dir, f"{design.name}.def"))
            
            # Run Magic for GDSII (optional - only if DEF exists)
            magic_log = ""
            if def_exists:
                magic_result = self._run_docker_command(
                    run_dir, ["magic", "-dnull", "-noconsole", "def2gds.tcl"],
                    timeout=60
                )
                magic_log = magic_result.stdout + magic_result.stderr
            
            # Parse all logs
            parsed = self.log_parser.parse_run(
                design_name=design.name,
                target_freq_mhz=target_freq_mhz,
                synthesis_log=synth_log,
                timing_log=pnr_log,  # Timing is in pnr log
                pnr_log=pnr_log,
                magic_log=magic_log,
            )
            
            duration = (datetime.now() - start_time).total_seconds()
            
            # Determine success
            success = parsed.flow_completed and parsed.timing.timing_passed
            
            return MiningRunResult(
                design_name=design.name,
                target_freq_mhz=target_freq_mhz,
                success=success,
                parsed_result=parsed,
                logs={
                    'synthesis': synth_log,
                    'pnr': pnr_log,
                    'magic': magic_log,
                },
                duration_seconds=duration,
            )
            
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds()
            return MiningRunResult(
                design_name=design.name,
                target_freq_mhz=target_freq_mhz,
                success=False,
                parsed_result=None,
                logs={},
                duration_seconds=duration,
                error_message=str(e)
            )
        
        finally:
            # Optionally clean up
            # shutil.rmtree(run_dir)
            pass
    
    def _generate_synth_script(self, design_name: str) -> str:
        """Generate Yosys synthesis script"""
        return f"""
read_verilog {design_name}.v
synth -top {design_name}
dfflibmap -liberty /pdk/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
abc -liberty /pdk/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
write_verilog -noattr synth.v
stat
"""
    
    def _generate_pnr_script(self, design_name: str, freq_mhz: float, die_size: float) -> str:
        """Generate OpenROAD P&R script"""
        period_ns = 1000.0 / freq_mhz
        core_size = die_size - 20  # 10um margin on each side
        
        return f"""
# Read libraries
read_liberty /pdk/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
read_lef /pdk/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef
read_lef /pdk/sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef

# Read design
read_verilog synth.v
link_design {design_name}

# Create SDC
create_clock -name clk -period {period_ns} [get_ports clk]

# Floorplan
initialize_floorplan -die_area "0 0 {die_size} {die_size}" -core_area "10 10 {core_size} {core_size}" -site unithd

# Tracks
make_tracks li1 -x_offset 0.23 -x_pitch 0.46 -y_offset 0.17 -y_pitch 0.34
make_tracks met1 -x_offset 0.17 -x_pitch 0.34 -y_offset 0.17 -y_pitch 0.34
make_tracks met2 -x_offset 0.23 -x_pitch 0.46 -y_offset 0.23 -y_pitch 0.46
make_tracks met3 -x_offset 0.34 -x_pitch 0.68 -y_offset 0.34 -y_pitch 0.68
make_tracks met4 -x_offset 0.46 -x_pitch 0.92 -y_offset 0.46 -y_pitch 0.92
make_tracks met5 -x_offset 1.70 -x_pitch 3.40 -y_offset 1.70 -y_pitch 3.40

# Pin placement
place_pins -hor_layers met3 -ver_layers met2

# Placement
global_placement -density 0.4
detailed_placement

# Pre-route timing
report_checks -path_delay max
report_wns
report_tns

# Routing
set_global_routing_layer_adjustment met1 0.8
set_global_routing_layer_adjustment met2 0.7
set_routing_layers -signal met1-met5 -clock met3-met5
global_route
detailed_route -bottom_routing_layer met1 -top_routing_layer met5

# Post-route timing
report_checks -path_delay max
report_wns
report_tns

# Write outputs
write_def {design_name}.def

exit
"""
    
    def _generate_magic_script(self, design_name: str) -> str:
        """Generate Magic GDSII script"""
        return f"""
tech load /pdk/sky130A/libs.tech/magic/sky130A.tech
cif istyle sky130(vendor)
gds readonly true
gds flatten false
gds read /pdk/sky130A/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds
lef read /pdk/sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef
def read {design_name}.def
load {design_name}
gds write {design_name}.gds
puts "GDSII written"
quit -noprompt
"""
    
    def _run_docker_command(
        self, 
        work_dir: str, 
        command: List[str],
        timeout: int = None
    ) -> subprocess.CompletedProcess:
        """Run a command in Docker"""
        docker_cmd = [
            "docker", "run", "--rm",
            "-v", f"{work_dir}:/work",
            "-v", f"{self.config.pdk_path}:/pdk",
            "-w", "/work",
            self.config.docker_image
        ] + command
        
        return subprocess.run(
            docker_cmd,
            capture_output=True,
            text=True,
            timeout=timeout or self.config.timeout_seconds
        )
    
    def mine_design_frequencies(
        self,
        design: TestDesign,
        frequencies: List[float] = None
    ) -> List[MiningRunResult]:
        """
        Mine a design at multiple frequencies.
        
        Default frequencies: easy, medium, hard, extreme
        """
        if frequencies is None:
            frequencies = [
                design.easy_freq_mhz,
                design.medium_freq_mhz,
                design.hard_freq_mhz,
                design.extreme_freq_mhz,
            ]
        
        results = []
        for freq in frequencies:
            result = self.run_single_design(design, freq)
            results.append(result)
            
            # Store in KG
            if result.parsed_result:
                self._store_patterns_in_kg(result)
        
        return results
    
    def _store_patterns_in_kg(self, result: MiningRunResult):
        """Store extracted patterns in the Knowledge Graph"""
        if not result.parsed_result:
            return
        
        parsed = result.parsed_result
        
        # Store each error pattern
        for error in parsed.errors:
            # Determine subtype
            subtype = self._classify_error_subtype(error, parsed)
            
            # Add or update error pattern
            pattern_id = self.kg.add_new_error_pattern(
                error_type=error.category.value,
                subtype=subtype,
                description=error.description,
                stage=error.stage.value,
                severity=error.severity.value,
                wns=parsed.timing.wns if parsed.timing else None,
                path_depth=parsed.timing.critical_paths[0].path_depth if parsed.timing.critical_paths else None,
                keywords=error.keywords,
            )
            
            self.log(f"  Stored error pattern: {pattern_id}")
        
        # If run was successful, we can potentially learn from it
        if result.success:
            self.log(f"  ✅ Run succeeded - no errors to learn from")
        else:
            self.log(f"  ❌ Run failed at stage: {parsed.failure_stage}")
    
    def _classify_error_subtype(self, error, parsed: ParsedRunResult) -> str:
        """Classify error into a specific subtype"""
        if error.category.value == 'timing':
            if parsed.timing.critical_paths:
                path = parsed.timing.critical_paths[0]
                if path.has_multiplier:
                    return "TIMING_MULTIPLIER"
                elif path.has_adder:
                    return "TIMING_ADDER_CHAIN"
                elif path.path_depth > 15:
                    return "TIMING_VERY_DEEP"
                elif path.path_depth > 8:
                    return "TIMING_DEEP_COMB"
                elif abs(parsed.timing.wns) < 1.0:
                    return "TIMING_MILD"
            return "TIMING_GENERIC"
        
        elif error.category.value == 'placement':
            if parsed.placement.utilization > 0.85:
                return "PLACEMENT_HIGH_UTIL"
            elif parsed.placement.final_overflow > 0.5:
                return "PLACEMENT_OVERFLOW"
            return "PLACEMENT_GENERIC"
        
        elif error.category.value == 'routing':
            if 'congestion' in error.description.lower():
                return "ROUTING_CONGESTION"
            elif 'drc' in error.description.lower():
                return "ROUTING_DRC"
            return "ROUTING_GENERIC"
        
        return f"{error.category.value.upper()}_GENERIC"
    
    def mine_all_designs(self) -> Dict[str, List[MiningRunResult]]:
        """
        Mine all test designs at all frequency points.
        
        Returns dict mapping design name to list of results.
        """
        all_results = {}
        
        for i, design in enumerate(TEST_DESIGNS):
            self.log(f"\n{'='*60}")
            self.log(f"Mining design {i+1}/{len(TEST_DESIGNS)}: {design.name}")
            self.log(f"Description: {design.description}")
            self.log(f"{'='*60}")
            
            results = self.mine_design_frequencies(design)
            all_results[design.name] = results
            
            # Print summary
            passes = sum(1 for r in results if r.success)
            fails = len(results) - passes
            self.log(f"\nSummary for {design.name}: {passes} passed, {fails} failed")
            
            for r in results:
                status = "✅ PASS" if r.success else "❌ FAIL"
                wns = r.parsed_result.timing.wns if r.parsed_result and r.parsed_result.timing else "N/A"
                self.log(f"  {r.target_freq_mhz:6.0f} MHz: {status} (WNS: {wns})")
        
        return all_results


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    """Main entry point for mining"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Mine P&R logs to build Knowledge Graph")
    parser.add_argument("--pdk-path", required=True, help="Path to Sky130 PDK")
    parser.add_argument("--neo4j-uri", required=True, help="Neo4j connection URI")
    parser.add_argument("--neo4j-user", default="neo4j", help="Neo4j username")
    parser.add_argument("--neo4j-password", required=True, help="Neo4j password")
    parser.add_argument("--designs", nargs="*", help="Specific designs to mine (default: all)")
    parser.add_argument("--init-kg", action="store_true", help="Initialize KG schema and base patterns")
    parser.add_argument("--work-dir", default="/tmp/pd_mining", help="Working directory")
    parser.add_argument("--quiet", action="store_true", help="Reduce output")
    
    args = parser.parse_args()
    
    # Connect to KG
    print("Connecting to Knowledge Graph...")
    kg = PhysicalDesignKnowledgeGraph(
        uri=args.neo4j_uri,
        user=args.neo4j_user,
        password=args.neo4j_password,
    )
    
    # Initialize KG if requested
    if args.init_kg:
        print("Initializing Knowledge Graph...")
        kg.create_schema()
        kg.initialize_knowledge_base()
    
    # Create miner
    config = MiningConfig(
        pdk_path=args.pdk_path,
        work_dir=args.work_dir,
        verbose=not args.quiet,
    )
    
    miner = PhysicalDesignMiner(config, kg)
    
    # Run mining
    if args.designs:
        # Mine specific designs
        designs_to_mine = [d for d in TEST_DESIGNS if d.name in args.designs]
    else:
        # Mine all designs
        designs_to_mine = TEST_DESIGNS
    
    print(f"\nMining {len(designs_to_mine)} designs...")
    
    for design in designs_to_mine:
        miner.mine_design_frequencies(design)
    
    # Print KG statistics
    print("\n" + "="*60)
    print("Knowledge Graph Statistics:")
    print("="*60)
    stats = kg.get_statistics()
    print(f"  Error patterns: {stats['error_patterns']}")
    print(f"  Fix patterns: {stats['fix_patterns']}")
    print(f"  Relationships: {stats['relationships']}")
    
    if stats['most_common_errors']:
        print("\nMost common errors:")
        for e in stats['most_common_errors']:
            print(f"  - {e['error']}: {e['count']} occurrences")
    
    kg.close()
    print("\nDone!")


if __name__ == "__main__":
    main()
