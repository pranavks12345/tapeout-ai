"""
Designer Agent — Analyzes existing Verilog and generates new designs.

In the Stage 1 healing loop, the designer's role is to analyze the existing
code (using foundation) and provide structural understanding to downstream
agents. For new designs, it uses templates for common patterns and Claude
for custom logic.
"""

from typing import Dict, List, Optional
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
import os, json, re, logging

# ── Shared utilities ──
from shared.config import (
    get_ai_client, AI_MODEL,
    AI_TOKENS_CODE_GEN,
    extract_verilog_from_response,
)

logger = logging.getLogger("tapeout_ai.designer")

import sys
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from foundation.foundation_orchestrator import build_foundation


class DesignType(Enum):
    COUNTER = "counter"
    FSM = "fsm"
    FIFO = "fifo"
    ARBITER = "arbiter"
    PIPELINE = "pipeline"
    CLOCK_DIVIDER = "clock_divider"
    SYNCHRONIZER = "synchronizer"
    CUSTOM = "custom"


class GenerationStrategy(Enum):
    TEMPLATE = "template"
    AI_GENERATED = "ai"
    HYBRID = "hybrid"


@dataclass
class DesignSpec:
    design_type: DesignType
    module_name: str
    description: str
    parameters: Dict = field(default_factory=dict)
    inputs: List[Dict] = field(default_factory=list)
    outputs: List[Dict] = field(default_factory=list)
    target_frequency_mhz: Optional[float] = None
    low_power: bool = False


@dataclass
class DesignAnalysis:
    """Structural analysis of existing code (used by Stage 1 pipeline)."""
    module_name: str = ""
    modules: List[str] = field(default_factory=list)
    signals: List[Dict] = field(default_factory=list)
    ports: List[Dict] = field(default_factory=list)
    clock_domains: List[str] = field(default_factory=list)
    fsms: List[Dict] = field(default_factory=list)
    always_blocks: int = 0
    continuous_assigns: int = 0
    instances: List[str] = field(default_factory=list)
    estimated_complexity: str = "simple"  # simple/moderate/complex


@dataclass
class DesignResult:
    success: bool
    generated_code: str = ""
    design_strategy: GenerationStrategy = GenerationStrategy.TEMPLATE
    analysis: Optional[DesignAnalysis] = None
    confidence: float = 0.0
    warnings: List[str] = field(default_factory=list)
    next_steps: List[str] = field(default_factory=list)


# ═══════════════════════════════════════════════════════════════════════════
# TEMPLATE LIBRARY
# ═══════════════════════════════════════════════════════════════════════════

class TemplateLibrary:
    """Production-quality Verilog templates."""
    
    @staticmethod
    def counter(spec: DesignSpec) -> str:
        w = spec.parameters.get('width', 8)
        has_load = spec.parameters.get('loadable', False)
        direction = spec.parameters.get('direction', 'up')
        name = spec.module_name
        
        ports = [
            f"    input  wire             clk,",
            f"    input  wire             rst_n,",
            f"    input  wire             enable,",
        ]
        if has_load:
            ports.append(f"    input  wire             load,")
            ports.append(f"    input  wire [{w-1}:0] load_value,")
        ports.append(f"    output reg  [{w-1}:0] count")
        
        body = f"""    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            count <= {w}'d0;"""
        if has_load:
            body += """
        else if (load)
            count <= load_value;"""
        op = "count + 1" if direction == 'up' else "count - 1"
        body += f"""
        else if (enable)
            count <= {op};
    end"""
        
        return f"module {name} (\n" + "\n".join(ports) + "\n);\n\n" + body + "\n\nendmodule\n"

    @staticmethod
    def fifo(spec: DesignSpec) -> str:
        w = spec.parameters.get('width', 8)
        d = spec.parameters.get('depth', 16)
        name = spec.module_name
        addr_w = f"$clog2({d})"
        
        return f"""module {name} (
    input  wire             clk,
    input  wire             rst_n,
    input  wire             wr_en,
    input  wire             rd_en,
    input  wire [{w-1}:0] wr_data,
    output reg  [{w-1}:0] rd_data,
    output wire             full,
    output wire             empty,
    output reg  [{addr_w}:0] count
);

    localparam DEPTH = {d};
    localparam AW    = {addr_w};

    reg [{w-1}:0] mem [0:DEPTH-1];
    reg [AW-1:0] wr_ptr, rd_ptr;

    wire do_write = wr_en && !full;
    wire do_read  = rd_en && !empty;

    assign full  = (count == DEPTH);
    assign empty = (count == 0);

    // Write
    always @(posedge clk) begin
        if (do_write)
            mem[wr_ptr] <= wr_data;
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            wr_ptr <= 0;
        else if (do_write)
            wr_ptr <= (wr_ptr == DEPTH-1) ? 0 : wr_ptr + 1;
    end

    // Read
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rd_ptr  <= 0;
            rd_data <= 0;
        end else if (do_read) begin
            rd_data <= mem[rd_ptr];
            rd_ptr  <= (rd_ptr == DEPTH-1) ? 0 : rd_ptr + 1;
        end
    end

    // Count
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            count <= 0;
        else case ({{do_write, do_read}})
            2'b10:   count <= count + 1;
            2'b01:   count <= count - 1;
            default: count <= count;
        endcase
    end

endmodule
"""

    @staticmethod
    def fsm(spec: DesignSpec) -> str:
        name = spec.module_name
        states = spec.parameters.get('states', ['IDLE', 'S1', 'S2', 'S3'])
        n_bits = max(1, (len(states) - 1).bit_length())
        
        state_params = "\n".join(
            f"    localparam {s:<10} = {n_bits}'d{i};"
            for i, s in enumerate(states)
        )
        
        cases = ""
        for i, s in enumerate(states):
            nxt = states[(i + 1) % len(states)]
            cases += f"""
            {s}: begin
                next_state = {nxt};
            end
"""
        
        return f"""module {name} (
    input  wire             clk,
    input  wire             rst_n,
    input  wire [3:0]       in_data,
    output reg  [3:0]       out_data,
    output reg  [{n_bits-1}:0] state_out
);

{state_params}

    reg [{n_bits-1}:0] state, next_state;

    assign state_out = state;

    // State register
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            state <= {states[0]};
        else
            state <= next_state;
    end

    // Next-state logic
    always @(*) begin
        next_state = state; // default: hold
        case (state){cases}
            default: next_state = {states[0]};
        endcase
    end

    // Output logic (Moore)
    always @(*) begin
        out_data = 4'd0;
        case (state)
            {states[0]}: out_data = 4'd0;
            default:     out_data = {{state, {{(4-{n_bits}){{1'b0}}}}}};
        endcase
    end

endmodule
"""

    @staticmethod
    def synchronizer(spec: DesignSpec) -> str:
        w = spec.parameters.get('width', 1)
        name = spec.module_name
        stages = spec.parameters.get('stages', 2)
        
        if w == 1:
            chain = "\n".join(
                f"    reg sync_{i};"
                for i in range(stages)
            )
            shift = " <= ".join([f"sync_{i}" for i in range(stages-1, -1, -1)]) + " <= async_in;"
            return f"""module {name} (
    input  wire clk,
    input  wire rst_n,
    input  wire async_in,
    output wire sync_out
);

{chain}
    assign sync_out = sync_{stages-1};

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            {"; ".join(f"sync_{i} <= 1'b0" for i in range(stages))};
        end else begin
            {shift};
        end
    end

endmodule
"""
        else:
            return f"""// Multi-bit synchronizer needs Gray code or handshake.
// Width={w} — use handshake protocol.
module {name} (
    input  wire             src_clk,
    input  wire             dst_clk,
    input  wire             rst_n,
    input  wire [{w-1}:0] src_data,
    input  wire             src_valid,
    output reg  [{w-1}:0] dst_data,
    output reg              dst_valid
);
    // Req/ack handshake
    reg req_src, ack_src;
    reg req_dst_0, req_dst_1;
    reg ack_dst;
    reg [{w-1}:0] data_hold;

    // Source domain: capture data and assert req
    always @(posedge src_clk or negedge rst_n) begin
        if (!rst_n) begin
            req_src   <= 0;
            data_hold <= 0;
        end else if (src_valid && !req_src) begin
            data_hold <= src_data;
            req_src   <= 1;
        end else if (ack_src) begin
            req_src   <= 0;
        end
    end

    // Sync ack back to src domain
    reg ack_src_0;
    always @(posedge src_clk or negedge rst_n) begin
        if (!rst_n) {{ack_src_0, ack_src}} <= 0;
        else        {{ack_src_0, ack_src}} <= {{ack_dst, ack_src_0}};
    end

    // Dest domain: sync req, capture data, ack
    always @(posedge dst_clk or negedge rst_n) begin
        if (!rst_n) {{req_dst_0, req_dst_1}} <= 0;
        else        {{req_dst_0, req_dst_1}} <= {{req_src, req_dst_0}};
    end

    always @(posedge dst_clk or negedge rst_n) begin
        if (!rst_n) begin
            dst_data  <= 0;
            dst_valid <= 0;
            ack_dst   <= 0;
        end else if (req_dst_1 && !ack_dst) begin
            dst_data  <= data_hold;
            dst_valid <= 1;
            ack_dst   <= 1;
        end else begin
            dst_valid <= 0;
            if (!req_dst_1) ack_dst <= 0;
        end
    end

endmodule
"""


# ═══════════════════════════════════════════════════════════════════════════
# DESIGNER AGENT
# ═══════════════════════════════════════════════════════════════════════════

class UltimateDesignerAgent:
    """
    Two modes:
      1. Analyze existing code (for Stage 1 healing pipeline)
      2. Generate new designs (from specs)
    """
    
    def __init__(self):
        self.client = get_ai_client()  # From shared.config — None-safe
        self.model = AI_MODEL          # From shared.config
        self.templates = TemplateLibrary()

    # ─────────────────────────────────────────────────────────────────
    # MODE 1: Analyze existing Verilog (used by Stage 1 orchestrator)
    # ─────────────────────────────────────────────────────────────────

    def analyze(self, verilog_code: str, unified_db=None,
                project_path: Optional[Path] = None) -> DesignAnalysis:
        """Structural analysis of existing code using foundation."""
        
        if unified_db is None and project_path:
            try:
                unified_db = build_foundation(project_path, run_tools=False, verbose=False)
            except Exception:
                pass
        
        analysis = DesignAnalysis()
        
        if unified_db and hasattr(unified_db, 'design_db') and unified_db.design_db:
            db = unified_db.design_db
            analysis.modules = list(db.modules.keys())
            analysis.module_name = db.top_module or (analysis.modules[0] if analysis.modules else "")
            
            # Signals with full info from enriched data
            for sig in unified_db.get_all_signals():
                analysis.signals.append({
                    'name': sig.name,
                    'type': str(sig.signal_type.value) if hasattr(sig.signal_type, 'value') else str(sig.signal_type),
                    'width': sig.width,
                    'module': sig.module,
                    'clock_domain': sig.clock_domain,
                })
            
            # Ports from input/output signal queries
            for p in unified_db.get_input_ports():
                analysis.ports.append({
                    'name': p.name,
                    'direction': 'input',
                    'width': p.width,
                })
            for p in unified_db.get_output_ports():
                analysis.ports.append({
                    'name': p.name,
                    'direction': 'output',
                    'width': p.width,
                })
            
            # Clock domains
            domains = unified_db.get_clock_domains()
            if domains:
                analysis.clock_domains = [d.clock_signal if hasattr(d, 'clock_signal') else str(d) for d in domains]
            
            # FSM info
            if hasattr(unified_db, 'get_fsm_info'):
                try:
                    fsm_info = unified_db.get_fsm_info()
                    analysis.fsms = fsm_info if isinstance(fsm_info, list) else []
                except Exception:
                    pass
            
            # Always blocks and assigns from design_db
            for mod in db.modules.values():
                analysis.always_blocks += len(getattr(mod, 'always_blocks', []))
                analysis.continuous_assigns += len(getattr(mod, 'continuous_assigns', []))
                analysis.instances.extend([
                    inst.module_type for inst in getattr(mod, 'instances', [])
                ])
            
            # Complexity from real metrics
            n_sig = len(analysis.signals)
            n_mod = len(analysis.modules)
            n_fsm = len(analysis.fsms)
            if n_sig > 50 or n_mod > 5 or n_fsm > 2:
                analysis.estimated_complexity = "complex"
            elif n_sig > 15 or n_mod > 2 or n_fsm > 0:
                analysis.estimated_complexity = "moderate"
            else:
                analysis.estimated_complexity = "simple"
        else:
            # Regex fallback (unified_db unavailable)
            analysis.modules = re.findall(r'module\s+(\w+)', verilog_code)
            analysis.module_name = analysis.modules[0] if analysis.modules else ""
            
            for m in re.finditer(r'(input|output|inout)\s+(?:wire|reg)?\s*(?:\[(\d+):0\])?\s*(\w+)', verilog_code):
                analysis.ports.append({
                    'name': m.group(3),
                    'direction': m.group(1),
                    'width': int(m.group(2) or 0) + 1,
                })
            
            for m in re.finditer(r'\b(wire|reg|logic)\s+(?:\[(\d+):(\d+)\]\s*)?(\w+)', verilog_code):
                analysis.signals.append({
                    'name': m.group(4),
                    'type': m.group(1),
                    'width': int(m.group(2) or 0) - int(m.group(3) or 0) + 1 if m.group(2) else 1,
                })
            for p in analysis.ports:
                analysis.signals.append({'name': p['name'], 'type': p['direction'], 'width': p['width']})
            
            analysis.always_blocks = len(re.findall(r'always\s*@', verilog_code))
            analysis.continuous_assigns = len(re.findall(r'\bassign\b', verilog_code))
        
        return analysis

    # ─────────────────────────────────────────────────────────────────
    # MODE 2: Generate new Verilog from spec
    # ─────────────────────────────────────────────────────────────────

    def generate(self, spec: str, project_path: Optional[Path] = None,
                 verbose: bool = False) -> DesignResult:
        
        design_spec = self._parse_spec(spec)
        
        unified_db = None
        if project_path:
            try:
                unified_db = build_foundation(project_path, run_tools=False, verbose=False)
            except Exception:
                pass
        
        strategy = self._select_strategy(design_spec)
        
        if strategy == GenerationStrategy.TEMPLATE:
            code = self._from_template(design_spec)
        elif strategy == GenerationStrategy.AI_GENERATED:
            code = self._from_ai(design_spec, unified_db)
        else:
            code = self._hybrid(design_spec, unified_db)
        
        valid = self._validate(code)
        
        return DesignResult(
            success=valid['passed'],
            generated_code=code,
            design_strategy=strategy,
            confidence=0.95 if strategy == GenerationStrategy.TEMPLATE else 0.75,
            warnings=valid.get('errors', []),
        )
    
    def _parse_spec(self, spec: str) -> DesignSpec:
        s = spec.lower()
        if 'counter' in s:
            dt = DesignType.COUNTER
        elif 'fifo' in s or 'queue' in s:
            dt = DesignType.FIFO
        elif 'fsm' in s or 'state machine' in s:
            dt = DesignType.FSM
        elif 'sync' in s:
            dt = DesignType.SYNCHRONIZER
        else:
            dt = DesignType.CUSTOM
        
        # Extract width
        w = 8
        m = re.search(r'(\d+)\s*-?\s*bit', s)
        if m:
            w = int(m.group(1))
        
        name_m = re.search(r'(?:called|named)\s+(\w+)', s)
        name = name_m.group(1) if name_m else dt.value + "_module"
        
        return DesignSpec(
            design_type=dt,
            module_name=name,
            description=spec,
            parameters={'width': w}
        )
    
    def _select_strategy(self, spec: DesignSpec) -> GenerationStrategy:
        if spec.design_type in (DesignType.COUNTER, DesignType.FIFO, 
                                DesignType.FSM, DesignType.SYNCHRONIZER):
            return GenerationStrategy.TEMPLATE
        return GenerationStrategy.AI_GENERATED
    
    def _from_template(self, spec: DesignSpec) -> str:
        gen = {
            DesignType.COUNTER: self.templates.counter,
            DesignType.FIFO: self.templates.fifo,
            DesignType.FSM: self.templates.fsm,
            DesignType.SYNCHRONIZER: self.templates.synchronizer,
        }
        fn = gen.get(spec.design_type)
        return fn(spec) if fn else self._from_ai(spec, None)
    
    def _from_ai(self, spec: DesignSpec, unified_db) -> str:
        if not self.client:
            return f"// AI generation unavailable (no API key)\n// Spec: {spec.description}\n"
        
        ctx = ""
        if unified_db:
            try:
                domains = unified_db.get_clock_domains()
                ctx = f"\nExisting clock domains: {[d.clock_signal if hasattr(d, 'clock_signal') else str(d) for d in domains]}\n" if domains else ""
            except Exception:
                pass
        
        prompt = f"""Generate production-quality synthesizable Verilog-2001 for:

{spec.description}

Module name: {spec.module_name}
Parameters: {json.dumps(spec.parameters)}
{ctx}
Requirements:
- Active-low asynchronous reset (rst_n)
- Full sensitivity lists
- No latches (use default assignments in combinational blocks)
- Industry-standard naming: clk, rst_n, _n suffix for active-low
- Comments on non-obvious logic

Return ONLY the Verilog code inside ```verilog blocks, nothing else."""
        
        try:
            resp = self.client.messages.create(
                model=self.model, max_tokens=AI_TOKENS_CODE_GEN,
                messages=[{"role": "user", "content": prompt}]
            )
            return extract_verilog_from_response(resp.content[0].text)
        except Exception as e:
            logger.warning(f"AI design generation failed: {e}")
            return f"// AI generation failed: {e}\n// Spec: {spec.description}\n"
    
    def _hybrid(self, spec: DesignSpec, unified_db) -> str:
        base = self._from_template(spec)
        
        if not self.client:
            return base
        
        prompt = f"""Customize this Verilog template to match the specification.

TEMPLATE:
```verilog
{base}
```

SPECIFICATION: {spec.description}
PARAMETERS: {json.dumps(spec.parameters)}

Return ONLY the complete customized Verilog code in ```verilog blocks."""
        
        try:
            resp = self.client.messages.create(
                model=self.model, max_tokens=AI_TOKENS_CODE_GEN,
                messages=[{"role": "user", "content": prompt}]
            )
            return extract_verilog_from_response(resp.content[0].text)
        except Exception:
            return base
    
    def _extract_code(self, text: str) -> str:
        return extract_verilog_from_response(text)
    
    def _validate(self, code: str) -> Dict:
        errs = []
        if not code or len(code) < 20:
            errs.append("Code too short")
        if 'module' not in code:
            errs.append("Missing module")
        if 'endmodule' not in code:
            errs.append("Missing endmodule")
        if code.count('(') != code.count(')'):
            errs.append("Unbalanced parentheses")
        b = len(re.findall(r'\bbegin\b', code))
        e = len(re.findall(r'\bend\b', code))
        if b != e:
            errs.append(f"Unbalanced begin/end ({b}/{e})")
        return {'passed': len(errs) == 0, 'errors': errs}
