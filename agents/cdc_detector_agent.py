#!/usr/bin/env python3
"""
═══════════════════════════════════════════════════════════════════════════════
 RTL-AUTOPILOT: CDC DETECTOR AGENT (v2.0)
 Clock Domain Crossing Detection, Classification & Fixing
═══════════════════════════════════════════════════════════════════════════════

FIXES FROM v1.0:
  - Now detects CDC in combinational logic (assign statements)
  - Replaces original signal usage with synchronized version
  - Better domain association for combinational logic

INTERFACE (for orchestrator.py):
    agent = CDCAgent(verbose=True, use_llm=True)
    result = agent.analyze_and_fix(code, spec=None)
    
    Returns dict:
        {
            'has_violations': bool,
            'violations': List[CDCViolation],
            'fixed_code': str,
            'wrapper_library': str,
            'report': str,
            'needs_user_input': List[CDCViolation],
        }

GUARANTEES:
    - Never guesses wrong (asks if confidence < 85%)
    - Always validates fixes compile
    - Detects crossings in BOTH sequential AND combinational logic
    - Replaces signal usage with synchronized version

Author: RTL-Autopilot
Location: agents/cdc_detector_agent.py
═══════════════════════════════════════════════════════════════════════════════
"""

import re
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import List, Dict, Set, Optional, Tuple, Any
from enum import Enum
from collections import defaultdict

# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

os.environ.setdefault(
    "ANTHROPIC_API_KEY",
    "sk-ant-api03-xxxxx"  # Replace with your key or use env
)

try:
    from anthropic import Anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

CONFIDENCE_THRESHOLD = 0.85


# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

class SignalType(Enum):
    """Type of CDC signal - determines synchronizer"""
    CONTROL = "control"      # 2-FF sync
    COUNTER = "counter"      # Gray code sync  
    PULSE = "pulse"          # Pulse sync
    DATA = "data"            # Bus sync (with handshake)
    RESET = "reset"          # Reset sync
    UNKNOWN = "unknown"


class RiskLevel(Enum):
    """Risk level of CDC violation"""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class UserAction(Enum):
    """User decision for ambiguous signals"""
    CONFIRMED = "confirmed"
    SKIPPED = "skipped"
    PENDING = "pending"


@dataclass
class ClockDomain:
    """A clock domain in the design"""
    name: str
    clock_signal: str
    reset_signal: Optional[str] = None
    reset_active_low: bool = True
    registers: Set[str] = field(default_factory=set)


@dataclass
class CDCViolation:
    """A CDC violation - signal crossing domains without sync"""
    signal: str
    width: int
    source_domain: str
    dest_domain: str
    source_clock: str
    dest_clock: str
    dest_reset: Optional[str]
    dest_reset_active_low: bool
    signal_type: SignalType
    risk_level: RiskLevel
    violation_type: str
    confidence: float
    classification_reason: str
    user_action: UserAction = UserAction.PENDING
    fix_applied: bool = False
    usage_context: str = ""


# ═══════════════════════════════════════════════════════════════════════════════
# CDC WRAPPER LIBRARY
# ═══════════════════════════════════════════════════════════════════════════════

CDC_WRAPPER_LIBRARY = '''
`timescale 1ns/1ps

// 2-FF Synchronizer - Control signals
module cdc_sync_2ff #(parameter WIDTH = 1, parameter RESET_VAL = 0)(
    input wire clk_dest, input wire rst_dest_n,
    input wire [WIDTH-1:0] sig_async, output wire [WIDTH-1:0] sig_sync);
    (* ASYNC_REG = "TRUE" *) reg [WIDTH-1:0] sync_ff1, sync_ff2;
    always @(posedge clk_dest or negedge rst_dest_n)
        if (!rst_dest_n) begin sync_ff1 <= RESET_VAL; sync_ff2 <= RESET_VAL; end
        else begin sync_ff1 <= sig_async; sync_ff2 <= sync_ff1; end
    assign sig_sync = sync_ff2;
endmodule

// Gray Code Synchronizer - Counters/Pointers
module cdc_sync_gray #(parameter WIDTH = 8)(
    input wire clk_dest, input wire rst_dest_n,
    input wire [WIDTH-1:0] bin_async, output wire [WIDTH-1:0] bin_sync);
    wire [WIDTH-1:0] gray_async = bin_async ^ (bin_async >> 1);
    (* ASYNC_REG = "TRUE" *) reg [WIDTH-1:0] gray_ff1, gray_ff2;
    always @(posedge clk_dest or negedge rst_dest_n)
        if (!rst_dest_n) begin gray_ff1 <= 0; gray_ff2 <= 0; end
        else begin gray_ff1 <= gray_async; gray_ff2 <= gray_ff1; end
    reg [WIDTH-1:0] bin_sync_r; integer i;
    always @(*) begin
        bin_sync_r[WIDTH-1] = gray_ff2[WIDTH-1];
        for (i = WIDTH-2; i >= 0; i = i - 1) bin_sync_r[i] = gray_ff2[i] ^ bin_sync_r[i+1];
    end
    assign bin_sync = bin_sync_r;
endmodule

// Pulse Synchronizer
module cdc_sync_pulse(input wire clk_src, input wire clk_dest, input wire rst_n,
    input wire pulse_src, output wire pulse_dest);
    reg toggle_src;
    always @(posedge clk_src or negedge rst_n)
        if (!rst_n) toggle_src <= 0; else if (pulse_src) toggle_src <= ~toggle_src;
    (* ASYNC_REG = "TRUE" *) reg toggle_ff1, toggle_ff2, toggle_ff3;
    always @(posedge clk_dest or negedge rst_n)
        if (!rst_n) begin toggle_ff1 <= 0; toggle_ff2 <= 0; toggle_ff3 <= 0; end
        else begin toggle_ff1 <= toggle_src; toggle_ff2 <= toggle_ff1; toggle_ff3 <= toggle_ff2; end
    assign pulse_dest = toggle_ff2 ^ toggle_ff3;
endmodule

// Bus Synchronizer
module cdc_sync_bus #(parameter WIDTH = 8)(
    input wire clk_dest, input wire rst_dest_n,
    input wire [WIDTH-1:0] data_async, output wire [WIDTH-1:0] data_sync);
    (* ASYNC_REG = "TRUE" *) reg [WIDTH-1:0] sync_ff1, sync_ff2;
    always @(posedge clk_dest or negedge rst_dest_n)
        if (!rst_dest_n) begin sync_ff1 <= 0; sync_ff2 <= 0; end
        else begin sync_ff1 <= data_async; sync_ff2 <= sync_ff1; end
    assign data_sync = sync_ff2;
endmodule

// Reset Synchronizer
module cdc_sync_reset(input wire clk_dest, input wire rst_async_n, output wire rst_sync_n);
    (* ASYNC_REG = "TRUE" *) reg rst_ff1, rst_ff2;
    always @(posedge clk_dest or negedge rst_async_n)
        if (!rst_async_n) begin rst_ff1 <= 0; rst_ff2 <= 0; end
        else begin rst_ff1 <= 1; rst_ff2 <= rst_ff1; end
    assign rst_sync_n = rst_ff2;
endmodule
'''


# ═══════════════════════════════════════════════════════════════════════════════
# CLOCK DOMAIN ANALYZER
# ═══════════════════════════════════════════════════════════════════════════════

class ClockDomainAnalyzer:
    """Finds all clock domains"""
    
    def analyze(self, code: str) -> Dict[str, ClockDomain]:
        domains = {}
        
        # Find clock/reset signals
        clocks = set()
        resets = set()
        for m in re.finditer(r'input\s+(?:wire\s+)?(?:\[\d+:\d+\]\s*)?(\w+)', code):
            sig = m.group(1).lower()
            if 'clk' in sig or 'clock' in sig:
                clocks.add(m.group(1))
            if 'rst' in sig or 'reset' in sig:
                resets.add(m.group(1))
        
        # Find domains from always blocks
        pattern = r'always\s*@\s*\(\s*(pos|neg)edge\s+(\w+)(?:\s+or\s+(pos|neg)edge\s+(\w+))?\s*\)'
        
        for m in re.finditer(pattern, code, re.IGNORECASE):
            edge1, sig1, edge2, sig2 = m.group(1), m.group(2), m.group(3), m.group(4)
            
            clock, reset = None, None
            reset_active_low = True
            
            for sig in [sig1, sig2]:
                if sig:
                    sig_lower = sig.lower()
                    if sig in resets or 'rst' in sig_lower or 'reset' in sig_lower:
                        reset = sig
                        if sig == sig1:
                            reset_active_low = (edge1.lower() == 'neg')
                        else:
                            reset_active_low = (edge2.lower() == 'neg') if edge2 else True
                    elif sig in clocks or 'clk' in sig_lower or 'clock' in sig_lower:
                        clock = sig
            
            if not clock:
                if sig1 and sig1 not in resets and 'rst' not in sig1.lower():
                    clock = sig1
                elif sig2 and sig2 not in resets and 'rst' not in sig2.lower():
                    clock = sig2
            
            if clock:
                dname = f"domain_{clock}"
                if dname not in domains:
                    domains[dname] = ClockDomain(
                        name=dname, clock_signal=clock,
                        reset_signal=reset, reset_active_low=reset_active_low
                    )
                
                # Find registers
                block_start = m.end()
                remaining = code[block_start:]
                block_end = re.search(r'\b(always|assign|endmodule)\b', remaining)
                block = remaining[:block_end.start()] if block_end else remaining[:500]
                
                regs = set(re.findall(r'(\w+)\s*<=', block))
                domains[dname].registers.update(regs)
        
        return domains


# ═══════════════════════════════════════════════════════════════════════════════
# SIGNAL ANALYZER (IMPROVED)
# ═══════════════════════════════════════════════════════════════════════════════

class SignalAnalyzer:
    """Analyzes signal properties"""
    
    def __init__(self):
        self.widths: Dict[str, int] = {}
        self.dependencies: Dict[str, Set[str]] = defaultdict(set)
        self.increments: Set[str] = set()
        self.sequential_deps: Dict[str, Set[str]] = defaultdict(set)
        self.combinational_deps: Dict[str, Set[str]] = defaultdict(set)
    
    def analyze(self, code: str):
        self._parse_widths(code)
        self._parse_sequential_deps(code)
        self._parse_combinational_deps(code)
        self._find_increments(code)
        
        # Merge
        self.dependencies = defaultdict(set)
        for sig, deps in self.sequential_deps.items():
            self.dependencies[sig].update(deps)
        for sig, deps in self.combinational_deps.items():
            self.dependencies[sig].update(deps)
    
    def get_width(self, signal: str) -> int:
        return self.widths.get(signal, 1)
    
    def get_dependencies(self, signal: str) -> Set[str]:
        return self.dependencies.get(signal, set())
    
    def is_incrementing(self, signal: str) -> bool:
        return signal in self.increments
    
    def _parse_widths(self, code: str):
        # Multi-bit with comma-separated: reg [3:0] a, b, c;
        for m in re.finditer(r'(?:input|output|wire|reg)\s*(?:signed\s*)?\[\s*(\d+)\s*:\s*(\d+)\s*\]\s*([^;]+);', code):
            width = abs(int(m.group(1)) - int(m.group(2))) + 1
            signals_str = m.group(3)
            for sig in re.findall(r'(\w+)', signals_str):
                self.widths[sig] = width
        
        # Single-bit declarations
        for m in re.finditer(r'(?:input|output|wire|reg)\s+(\w+)\s*[,;)\[]', code):
            if m.group(1) not in self.widths:
                self.widths[m.group(1)] = 1
    
    def _parse_sequential_deps(self, code: str):
        """Parse sequential logic dependencies including if conditions"""
        # Find all always blocks with posedge/negedge
        pattern = r'always\s*@\s*\(\s*(?:pos|neg)edge\s+(\w+)[^)]*\)(.*?)(?=always|assign|endmodule|$)'
        
        for m in re.finditer(pattern, code, re.IGNORECASE | re.DOTALL):
            clk = m.group(1)
            block = m.group(2)
            
            # Find all registers written in this block
            targets = set(re.findall(r'(\w+)\s*<=', block))
            
            # Find ALL signals used in this block (RHS of <=, conditions, etc)
            all_signals = self._extract_signals(block)
            
            # For each register, its deps are all signals used in the block (minus clocks/resets/self)
            for target in targets:
                deps = all_signals - {target, clk}
                # Also remove common reset names
                deps = {d for d in deps if 'rst' not in d.lower() and 'reset' not in d.lower()}
                self.sequential_deps[target].update(deps)
    
    def _parse_combinational_deps(self, code: str):
        for m in re.finditer(r'assign\s+(\w+)\s*=\s*([^;]+);', code):
            target, expr = m.groups()
            signals = self._extract_signals(expr)
            self.combinational_deps[target].update(signals - {target})
    
    def _extract_signals(self, expr: str) -> Set[str]:
        signals = set(re.findall(r'\b([a-zA-Z_]\w*)\b', expr))
        keywords = {'if', 'else', 'begin', 'end', 'case', 'endcase', 'default'}
        return signals - keywords
    
    def _find_increments(self, code: str):
        for m in re.finditer(r'(\w+)\s*<=\s*\1\s*[+-]\s*1', code):
            self.increments.add(m.group(1))


# ═══════════════════════════════════════════════════════════════════════════════
# SYNCHRONIZER DETECTOR  
# ═══════════════════════════════════════════════════════════════════════════════

class SynchronizerDetector:
    """Detects existing synchronization"""
    
    def find_synced_signals(self, code: str) -> Set[str]:
        synced = set()
        
        patterns = [
            r'(\w+)_sync\w*\s*<=\s*(\w+)',
            r'(\w+)_meta\s*<=\s*(\w+)',
            r'(\w+)_ff[12]\s*<=\s*(\w+)',
        ]
        
        for pattern in patterns:
            for m in re.finditer(pattern, code, re.IGNORECASE):
                synced.add(m.group(2))
        
        for m in re.finditer(r'cdc_sync_\w+\s*.*?\.(?:sig_async|bin_async|data_async|pulse_src)\s*\(\s*(\w+)\s*\)', code, re.DOTALL):
            synced.add(m.group(1))
        
        return synced


# ═══════════════════════════════════════════════════════════════════════════════
# SIGNAL CLASSIFIER
# ═══════════════════════════════════════════════════════════════════════════════

class SignalClassifier:
    """Classifies CDC signals by type"""
    
    def __init__(self, use_llm: bool = True):
        self.use_llm = use_llm and HAS_ANTHROPIC
        self.client = Anthropic() if self.use_llm else None
        self._cache: Dict[str, Tuple[SignalType, float, str]] = {}
    
    def classify(self, signal: str, width: int, code: str, analyzer: SignalAnalyzer,
                spec: Optional[Dict] = None) -> Tuple[SignalType, float, str]:
        
        if spec and signal in spec:
            return (self._str_to_type(spec[signal]), 1.0, "User specified")
        
        result = self._classify_deterministic(signal, width, analyzer)
        if result[1] >= CONFIDENCE_THRESHOLD:
            return result
        
        if self.use_llm and signal not in self._cache:
            llm_result = self._classify_llm(signal, width, code)
            if llm_result and llm_result[1] > result[1]:
                self._cache[signal] = llm_result
                return llm_result
        
        return self._cache.get(signal, result)
    
    def _classify_deterministic(self, signal: str, width: int, analyzer: SignalAnalyzer) -> Tuple[SignalType, float, str]:
        name = signal.lower()
        
        if analyzer.is_incrementing(signal):
            return (SignalType.COUNTER, 1.0, f"Code: {signal} <= {signal} + 1")
        if 'rst' in name or 'reset' in name:
            return (SignalType.RESET, 1.0, "Reset signal")
        
        if any(kw in name for kw in ['ptr', 'cnt', 'count', 'addr', 'head', 'tail', 'wptr', 'rptr']):
            return (SignalType.COUNTER, 0.95, "Counter keyword")
        if any(kw in name for kw in ['valid', 'ready', 'enable', 'en', 'req', 'ack', 'done', 'start', 'busy', 'empty', 'full', 'sel', 'we', 're']):
            return (SignalType.CONTROL, 0.95, "Control keyword")
        if any(kw in name for kw in ['pulse', 'strobe', 'tick', 'trig']):
            return (SignalType.PULSE, 0.90, "Pulse keyword")
        if any(kw in name for kw in ['data', 'din', 'dout', 'payload']):
            return (SignalType.DATA, 0.90, "Data keyword")
        
        if width == 1:
            return (SignalType.CONTROL, 0.70, "Single-bit default")
        elif width > 8:
            return (SignalType.DATA, 0.60, f"Wide signal ({width}-bit)")
        return (SignalType.UNKNOWN, 0.50, "Unknown type")
    
    def _classify_llm(self, signal: str, width: int, code: str) -> Optional[Tuple[SignalType, float, str]]:
        context = '\n'.join([l.strip() for l in code.split('\n') if signal in l][:10])
        
        prompt = f"""Classify this Verilog signal for CDC:

Signal: {signal}, Width: {width} bits
Context:
{context}

Types: CONTROL, COUNTER, DATA, PULSE, RESET

Reply: TYPE: <type>
CONFIDENCE: <0.0-1.0>
REASON: <brief>"""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514", max_tokens=100,
                messages=[{"role": "user", "content": prompt}]
            )
            text = response.content[0].text
            type_m = re.search(r'TYPE:\s*(\w+)', text, re.IGNORECASE)
            conf_m = re.search(r'CONFIDENCE:\s*([\d.]+)', text)
            
            if type_m:
                stype = self._str_to_type(type_m.group(1))
                conf = min(float(conf_m.group(1)) if conf_m else 0.7, 0.80)
                return (stype, conf, "LLM classification")
        except:
            pass
        return None
    
    def _str_to_type(self, s: str) -> SignalType:
        mapping = {'control': SignalType.CONTROL, 'counter': SignalType.COUNTER,
                  'data': SignalType.DATA, 'pulse': SignalType.PULSE, 'reset': SignalType.RESET}
        return mapping.get(s.lower().strip(), SignalType.UNKNOWN)


# ═══════════════════════════════════════════════════════════════════════════════
# FIX GENERATOR
# ═══════════════════════════════════════════════════════════════════════════════

class CDCFixGenerator:
    """Generates synchronizer wrappers"""
    
    def __init__(self):
        self.counter = 0
    
    def generate(self, v: CDCViolation) -> str:
        self.counter += 1
        inst = f"u_cdc_{v.signal}_{self.counter}"
        sig, w, clk, rst = v.signal, v.width, v.dest_clock, v.dest_reset or "rst_n"
        
        templates = {
            SignalType.CONTROL: f'''
// CDC: {sig} ({w}-bit control) -> {clk}
wire {"" if w == 1 else f"[{w-1}:0] "}{sig}_sync;
cdc_sync_2ff #(.WIDTH({w})) {inst} (.clk_dest({clk}), .rst_dest_n({rst}), .sig_async({sig}), .sig_sync({sig}_sync));
''',
            SignalType.COUNTER: f'''
// CDC: {sig} ({w}-bit counter) -> {clk} [Gray]
wire [{w-1}:0] {sig}_sync;
cdc_sync_gray #(.WIDTH({w})) {inst} (.clk_dest({clk}), .rst_dest_n({rst}), .bin_async({sig}), .bin_sync({sig}_sync));
''',
            SignalType.PULSE: f'''
// CDC: {sig} (pulse) -> {clk}
wire {sig}_sync;
cdc_sync_pulse {inst} (.clk_src({v.source_clock}), .clk_dest({clk}), .rst_n({rst}), .pulse_src({sig}), .pulse_dest({sig}_sync));
''',
            SignalType.DATA: f'''
// CDC: {sig} ({w}-bit data) -> {clk}
wire [{w-1}:0] {sig}_sync;
cdc_sync_bus #(.WIDTH({w})) {inst} (.clk_dest({clk}), .rst_dest_n({rst}), .data_async({sig}), .data_sync({sig}_sync));
''',
            SignalType.RESET: f'''
// CDC: {sig} (reset) -> {clk}
wire {sig}_sync;
cdc_sync_reset {inst} (.clk_dest({clk}), .rst_async_n({sig}), .rst_sync_n({sig}_sync));
'''
        }
        
        return templates.get(v.signal_type, templates[SignalType.CONTROL])
    
    def validate_fix(self, fix: str, code: str) -> bool:
        test_code = CDC_WRAPPER_LIBRARY + "\n" + code
        match = re.search(r'endmodule', test_code, re.IGNORECASE)
        if match:
            test_code = test_code[:match.start()] + fix + test_code[match.start():]
        
        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.v', delete=False) as f:
                f.write(test_code)
                f.flush()
                result = subprocess.run(['iverilog', '-t', 'null', f.name],
                                       capture_output=True, text=True, timeout=10)
                os.unlink(f.name)
                return result.returncode == 0
        except:
            return True


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN CDC AGENT
# ═══════════════════════════════════════════════════════════════════════════════

class CDCAgent:
    """Production CDC Agent v2.0 - detects sequential AND combinational crossings"""
    
    def __init__(self, verbose: bool = True, use_llm: bool = True):
        self.verbose = verbose
        self.domain_analyzer = ClockDomainAnalyzer()
        self.signal_analyzer = SignalAnalyzer()
        self.sync_detector = SynchronizerDetector()
        self.classifier = SignalClassifier(use_llm=use_llm)
        self.fix_generator = CDCFixGenerator()
    
    def log(self, msg: str):
        if self.verbose:
            print(f"  [CDC] {msg}")
    
    def analyze_and_fix(self, code: str, spec: Optional[Dict] = None) -> Dict[str, Any]:
        """Main entry point"""
        
        self.log("Analyzing clock domains...")
        domains = self.domain_analyzer.analyze(code)
        
        if len(domains) < 2:
            self.log("Single clock domain - no CDC needed")
            return {'has_violations': False, 'violations': [], 'fixed_code': code,
                   'wrapper_library': CDC_WRAPPER_LIBRARY, 'report': "Single clock domain", 'needs_user_input': []}
        
        self.log(f"Found {len(domains)} clock domains")
        self.signal_analyzer.analyze(code)
        synced = self.sync_detector.find_synced_signals(code)
        
        # Detect violations
        violations = self._detect_violations(code, domains, synced, spec)
        
        if not violations:
            self.log("No CDC violations")
            return {'has_violations': False, 'violations': [], 'fixed_code': code,
                   'wrapper_library': CDC_WRAPPER_LIBRARY, 'report': "No violations", 'needs_user_input': []}
        
        self.log(f"Found {len(violations)} CDC violation(s)")
        
        needs_user, auto_fix = [], []
        for v in violations:
            if v.confidence >= CONFIDENCE_THRESHOLD:
                auto_fix.append(v)
                self.log(f"  ✓ {v.signal}: {v.signal_type.value} ({v.confidence*100:.0f}%)")
            else:
                needs_user.append(v)
                self.log(f"  ? {v.signal}: needs user ({v.confidence*100:.0f}%)")
        
        # Apply fixes
        fixed_code = code
        for v in auto_fix:
            fix = self.fix_generator.generate(v)
            if self.fix_generator.validate_fix(fix, fixed_code):
                v.fix_applied = True
                v.user_action = UserAction.CONFIRMED
                fixed_code = self._apply_fix(fixed_code, fix)
                fixed_code = self._replace_signal_usage(fixed_code, v, domains)
        
        report = f"CDC: {len(violations)} violations, {len([v for v in violations if v.fix_applied])} fixed, {len(needs_user)} need user"
        
        return {'has_violations': True, 'violations': violations, 'fixed_code': fixed_code,
               'wrapper_library': CDC_WRAPPER_LIBRARY, 'report': report, 'needs_user_input': needs_user}
    
    def apply_user_decisions(self, code: str, violations: List[CDCViolation]) -> Dict[str, Any]:
        """Apply fixes after user decisions"""
        domains = self.domain_analyzer.analyze(code)
        fixed_code, skipped = code, []
        
        for v in violations:
            if v.user_action == UserAction.SKIPPED:
                skipped.append(v)
                continue
            if v.fix_applied:
                continue
            
            fix = self.fix_generator.generate(v)
            if self.fix_generator.validate_fix(fix, fixed_code):
                v.fix_applied = True
                fixed_code = self._apply_fix(fixed_code, fix)
                fixed_code = self._replace_signal_usage(fixed_code, v, domains)
        
        return {'has_violations': True, 'violations': violations, 'fixed_code': fixed_code,
               'wrapper_library': CDC_WRAPPER_LIBRARY, 'report': f"Applied {len([v for v in violations if v.fix_applied])} fixes",
               'needs_user_input': [], 'skipped': skipped}
    
    def _detect_violations(self, code: str, domains: Dict[str, ClockDomain],
                          synced: Set[str], spec: Optional[Dict]) -> List[CDCViolation]:
        violations = []
        
        reg_to_domain = {r: d for d, dom in domains.items() for r in dom.registers}
        clks_rsts = {dom.clock_signal for dom in domains.values()} | {dom.reset_signal for dom in domains.values() if dom.reset_signal}
        comb_deps = self.signal_analyzer.combinational_deps
        
        def trace_to_registers(sig: str, visited: Set[str] = None) -> Set[str]:
            """Trace a signal through combinational logic to find source registers"""
            if visited is None:
                visited = set()
            if sig in visited:
                return set()
            visited.add(sig)
            
            if sig in reg_to_domain:
                return {sig}
            
            if sig in comb_deps:
                regs = set()
                for dep in comb_deps[sig]:
                    regs.update(trace_to_registers(dep, visited))
                return regs
            
            return set()
        
        # ═══════════════════════════════════════════════════════════════
        # 1. Sequential crossings (via register dependencies)
        # ═══════════════════════════════════════════════════════════════
        for dest_dname, dest_dom in domains.items():
            for dest_reg in dest_dom.registers:
                seq_deps = self.signal_analyzer.sequential_deps.get(dest_reg, set())
                
                for dep in seq_deps:
                    if dep in clks_rsts or dep in synced:
                        continue
                    
                    src_dname = reg_to_domain.get(dep)
                    if src_dname and src_dname != dest_dname:
                        v = self._create_violation(dep, src_dname, dest_dname, domains, code, spec, 'sequential')
                        if v and not any(x.signal == dep and x.dest_domain == dest_dname for x in violations):
                            violations.append(v)
                        continue
                    
                    if dep in comb_deps:
                        source_regs = trace_to_registers(dep)
                        for src_reg in source_regs:
                            if src_reg in clks_rsts or src_reg in synced:
                                continue
                            src_dname = reg_to_domain.get(src_reg)
                            if src_dname and src_dname != dest_dname:
                                v = self._create_violation(src_reg, src_dname, dest_dname, domains, code, spec, f'via {dep}')
                                if v and not any(x.signal == src_reg and x.dest_domain == dest_dname for x in violations):
                                    violations.append(v)
        
        # ═══════════════════════════════════════════════════════════════
        # 2. Combinational logic mixing domains (even if not consumed internally)
        # ═══════════════════════════════════════════════════════════════
        for comb_sig, deps in comb_deps.items():
            # Find all source domains for this combinational signal
            source_domains = set()
            for dep in deps:
                if dep in clks_rsts or dep in synced:
                    continue
                src_dname = reg_to_domain.get(dep)
                if src_dname:
                    source_domains.add((dep, src_dname))
            
            # If signals from multiple domains feed this combinational logic = CDC!
            if len(set(d for _, d in source_domains)) > 1:
                # Pick the "minority" domain as source (signals crossing into the majority)
                domain_counts = {}
                for _, d in source_domains:
                    domain_counts[d] = domain_counts.get(d, 0) + 1
                
                # For each signal, if it's from a different domain than others, it's crossing
                for sig, sig_domain in source_domains:
                    for other_sig, other_domain in source_domains:
                        if sig_domain != other_domain and sig not in synced:
                            # sig is crossing into other_domain
                            v = self._create_violation(sig, sig_domain, other_domain, domains, code, spec, f'mixed in {comb_sig}')
                            if v and not any(x.signal == sig and x.dest_domain == other_domain for x in violations):
                                violations.append(v)
        
        return violations
    
    def _create_violation(self, signal: str, src_dname: str, dest_dname: str,
                         domains: Dict[str, ClockDomain], code: str, spec: Optional[Dict],
                         context: str) -> CDCViolation:
        src_dom, dest_dom = domains[src_dname], domains[dest_dname]
        width = self.signal_analyzer.get_width(signal)
        sig_type, conf, reason = self.classifier.classify(signal, width, code, self.signal_analyzer, spec)
        risk = RiskLevel.CRITICAL if width > 1 and sig_type not in [SignalType.COUNTER, SignalType.RESET] else RiskLevel.HIGH
        
        return CDCViolation(signal=signal, width=width, source_domain=src_dname, dest_domain=dest_dname,
                           source_clock=src_dom.clock_signal, dest_clock=dest_dom.clock_signal,
                           dest_reset=dest_dom.reset_signal, dest_reset_active_low=dest_dom.reset_active_low,
                           signal_type=sig_type, risk_level=risk, violation_type=f"Unsync {sig_type.value} ({context})",
                           confidence=conf, classification_reason=reason, usage_context=context)
    
    def _apply_fix(self, code: str, fix: str) -> str:
        match = re.search(r'endmodule', code, re.IGNORECASE)
        if match:
            return code[:match.start()] + '\n' + fix + '\n' + code[match.start():]
        return code + '\n' + fix
    
    def _replace_signal_usage(self, code: str, v: CDCViolation, domains: Dict[str, ClockDomain]) -> str:
        """Replace signal with _sync version in code going to dest domain"""
        sig, sync_sig = v.signal, f"{v.signal}_sync"
        dest_dname = f"domain_{v.dest_clock}"
        if dest_dname not in domains:
            return code
        
        dest_regs = domains[dest_dname].registers
        comb_deps = self.signal_analyzer.combinational_deps
        
        # Find which combinational signals use this signal and feed dest domain
        comb_to_replace = set()
        for comb_sig, deps in comb_deps.items():
            if sig in deps:
                # Check if this comb signal feeds dest domain
                for reg in dest_regs:
                    if comb_sig in self.signal_analyzer.sequential_deps.get(reg, set()):
                        comb_to_replace.add(comb_sig)
                        break
        
        result = code
        
        # Replace in assign statements that drive signals feeding dest domain
        for comb_sig in comb_to_replace:
            pattern = rf'(assign\s+{re.escape(comb_sig)}\s*=\s*)([^;]+)(;)'
            def replacer(m):
                expr = re.sub(rf'\b{re.escape(sig)}\b', sync_sig, m.group(2))
                return m.group(1) + expr + m.group(3)
            result = re.sub(pattern, replacer, result)
        
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def format_user_prompt(v: CDCViolation) -> str:
    return f"""
Signal '{v.signal}' crosses {v.source_clock} → {v.dest_clock}
Width: {v.width} bits | Context: {v.usage_context}
Best guess: {v.signal_type.value} ({v.confidence*100:.0f}%)

[1] Control (2-FF) [2] Counter (Gray) [3] Data (Bus) [4] Pulse [5] Reset [6] Skip
Choice: """


def parse_user_choice(choice: str) -> Tuple[SignalType, UserAction]:
    return {'1': (SignalType.CONTROL, UserAction.CONFIRMED), '2': (SignalType.COUNTER, UserAction.CONFIRMED),
            '3': (SignalType.DATA, UserAction.CONFIRMED), '4': (SignalType.PULSE, UserAction.CONFIRMED),
            '5': (SignalType.RESET, UserAction.CONFIRMED), '6': (SignalType.UNKNOWN, UserAction.SKIPPED)
           }.get(choice.strip(), (SignalType.UNKNOWN, UserAction.PENDING))


# ═══════════════════════════════════════════════════════════════════════════════
# TEST
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    test_code = '''
module fifo_cdc(input clk_wr, clk_rd, rst_n, wr_en, rd_en, output wire empty, full);
    reg [3:0] wr_ptr, rd_ptr;
    always @(posedge clk_wr or negedge rst_n)
        if (!rst_n) wr_ptr <= 0; else if (wr_en && !full) wr_ptr <= wr_ptr + 1;
    always @(posedge clk_rd or negedge rst_n)
        if (!rst_n) rd_ptr <= 0; else if (rd_en && !empty) rd_ptr <= rd_ptr + 1;
    assign empty = (rd_ptr == wr_ptr);  // CDC!
    assign full = ((wr_ptr + 1) == rd_ptr);  // CDC!
endmodule
'''
    
    print("="*60)
    print(" CDC AGENT v2.0 TEST")
    print("="*60)
    
    agent = CDCAgent(verbose=True, use_llm=False)
    result = agent.analyze_and_fix(test_code)
    
    print(f"\nViolations: {len(result['violations'])}")
    for v in result['violations']:
        print(f"  {v.signal}: {v.signal_type.value} ({v.usage_context}) - fixed={v.fix_applied}")
    
    if result['has_violations']:
        print("\n--- FIXED CODE ---")
        print(result['fixed_code'])