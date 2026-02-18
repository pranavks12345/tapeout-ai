"""
Design Enricher - Multi-modal data fusion.

Combines data from:
  - DesignDatabase (AST, dataflow, controlflow)
  - SDC constraints (timing)
  - VCD waveforms (switching activity)
  - EDA tool results (synthesis, lint)

Produces EnrichedSignal/EnrichedModule/CriticalPath objects
that the query_interface wraps for agents.
"""

from typing import Dict, List, Optional, Set, Tuple, Any
from dataclasses import dataclass, field
from pathlib import Path
from collections import defaultdict


# ═══════════════════════════════════════════════════════════════════════════
# ENRICHED DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class EnrichedSignal:
    name: str
    full_path: str = ""
    
    # Structure
    width: int = 1
    signal_type: str = "wire"
    module: str = ""
    is_port: bool = False
    port_direction: Optional[str] = None
    
    # Connectivity
    drivers: List[str] = field(default_factory=list)
    readers: List[str] = field(default_factory=list)
    fanout: int = 0
    logic_depth: int = 0
    is_combinational: bool = True
    
    # Timing
    clock_domain: Optional[str] = None
    input_delay_ns: Optional[float] = None
    output_delay_ns: Optional[float] = None
    max_frequency_mhz: float = 0.0
    
    # Activity (VCD)
    switching_activity: float = 0.0
    toggle_count: int = 0
    glitch_count: int = 0
    average_value: float = 0.0
    
    # Synthesis
    estimated_area_ge: int = 0
    estimated_capacitance_pf: float = 0.0
    
    # Timing analysis
    worst_slack_ps: Optional[float] = None
    is_on_critical_path: bool = False
    
    # Computed
    estimated_power_mw: float = 0.0
    criticality_score: float = 0.0
    
    # Flags
    has_x_propagation: bool = False
    has_timing_violation: bool = False
    needs_cdc_sync: bool = False


@dataclass
class CriticalPath:
    startpoint: str
    endpoint: str
    delay_ps: float
    required_time_ps: float
    slack_ps: float
    signal_chain: List[str] = field(default_factory=list)
    logic_levels: int = 0
    is_reg_to_reg: bool = True
    clock: Optional[str] = None
    violates: bool = False
    severity: str = "PASS"
    bottleneck: Optional[str] = None
    fixes: List[str] = field(default_factory=list)


@dataclass
class EnrichedModule:
    name: str
    file_path: Optional[Path] = None
    line_number: int = 0
    parent: Optional[str] = None
    children: List[str] = field(default_factory=list)
    depth: int = 0
    signals: Dict[str, EnrichedSignal] = field(default_factory=dict)
    ports: Dict[str, EnrichedSignal] = field(default_factory=dict)
    instances: List[str] = field(default_factory=list)
    has_fsm: bool = False
    fsm_count: int = 0
    has_cdc: bool = False
    cdc_count: int = 0
    total_area_ge: int = 0
    total_power_mw: float = 0.0
    max_freq_mhz: float = 0.0
    clock_domains: Set[str] = field(default_factory=set)
    complexity: float = 0.0
    quality: float = 0.0


# ═══════════════════════════════════════════════════════════════════════════
# DESIGN ENRICHER
# ═══════════════════════════════════════════════════════════════════════════

class DesignEnricher:
    """Multi-modal data fusion across AST, SDC, VCD, and synthesis."""
    
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.signals: Dict[str, EnrichedSignal] = {}
        self.modules: Dict[str, EnrichedModule] = {}
        self.paths: List[CriticalPath] = []
        
        self.db = None
        self.sdc = None
        self.vcd = None
        self.tools = None
        self.fsms = []
        self.metrics = None
    
    def enrich(self, design_db, sdc_constraints=None, vcd_analysis=None,
               tool_results=None, fsm_list=None, metrics=None, verbose=None):
        if verbose is not None:
            self.verbose = verbose
        
        self.db = design_db
        self.sdc = sdc_constraints
        self.vcd = vcd_analysis
        self.tools = tool_results
        self.fsms = fsm_list or []
        self.metrics = metrics
        
        # Also pick up FSMs from design_db if controlflow found them
        if hasattr(self.db, 'fsms') and self.db.fsms:
            self.fsms = self.db.fsms
        
        self._build_signals()
        self._build_connectivity()
        self._build_clock_domains()
        self._build_timing()
        self._build_activity()
        self._build_synthesis()
        self._build_modules()
        self._build_paths()
        self._compute_metrics()
        self._mark_cdc_signals()
        
        if self.verbose:
            print(f"   ✅ Enriched: {len(self.signals)} signals, "
                  f"{len(self.modules)} modules, {len(self.paths)} paths")
        
        return self
    
    # ───────────────────────────────────────────────────────────────────
    # BUILD SIGNALS
    # ───────────────────────────────────────────────────────────────────
    
    def _build_signals(self):
        if not self.db:
            return
        for mod in self.db.modules.values():
            for sig_name, sig in mod.signals.items():
                full_path = f"{mod.name}.{sig_name}"
                
                # Get type string
                sig_type_str = "wire"
                if hasattr(sig.signal_type, 'value'):
                    sig_type_str = sig.signal_type.value
                
                # Get port direction
                direction = getattr(sig, 'port_direction', None)
                
                enriched = EnrichedSignal(
                    name=sig_name,
                    full_path=full_path,
                    width=getattr(sig, 'width', 1),
                    signal_type=sig_type_str,
                    module=mod.name,
                    is_port=getattr(sig, 'is_port', False),
                    port_direction=direction,
                )
                self.signals[full_path] = enriched
    
    # ───────────────────────────────────────────────────────────────────
    # BUILD CONNECTIVITY (from design_database)
    # ───────────────────────────────────────────────────────────────────
    
    def _build_connectivity(self):
        if not self.db:
            return
        
        # signal_readers: signal -> set of signals that read it
        # signal_writers: signal -> set of signals that drive it
        for sig in self.signals.values():
            short = sig.name
            
            readers = self.db.signal_readers.get(short, set())
            writers = self.db.signal_writers.get(short, set())
            
            sig.readers = list(readers)
            sig.drivers = list(writers)
            sig.fanout = len(readers)
        
        # Logic depth from dependency graph
        if self.db.dependency_graph is not None:
            for sig in self.signals.values():
                sig.logic_depth = self.db.get_logic_depth(sig.name)
        
        # Combinational flag: signals NOT in any clock domain are combinational
        for mod in self.db.modules.values():
            for ab in mod.always_blocks:
                if ab.is_sequential:
                    for assigned in ab.signals_assigned:
                        full_path = f"{mod.name}.{assigned}"
                        if full_path in self.signals:
                            self.signals[full_path].is_combinational = False
    
    # ───────────────────────────────────────────────────────────────────
    # CLOCK DOMAINS (from design_database AST analysis)
    # ───────────────────────────────────────────────────────────────────
    
    def _build_clock_domains(self):
        if not self.db:
            return
        
        for sig in self.signals.values():
            # Check both full_path and short name
            clock = self.db.signal_to_clock.get(sig.full_path)
            if not clock:
                clock = self.db.signal_to_clock.get(sig.name)
            if clock:
                sig.clock_domain = clock
                sig.is_combinational = False
                
                # Get frequency from clock domain if SDC provided it
                domain = self.db.clock_domains.get(clock)
                if domain and domain.frequency_mhz:
                    sig.max_frequency_mhz = domain.frequency_mhz
    
    # ───────────────────────────────────────────────────────────────────
    # TIMING (from SDC)
    # ───────────────────────────────────────────────────────────────────
    
    def _build_timing(self):
        if not self.sdc:
            return
        
        # Clock frequencies
        clocks = getattr(self.sdc, 'clocks', {})
        for clk_name, clk_def in clocks.items():
            period = getattr(clk_def, 'period', 10.0)
            freq = 1000.0 / period if period > 0 else 100.0
            
            for sig in self.signals.values():
                if sig.clock_domain == clk_name:
                    sig.max_frequency_mhz = freq
        
        # Input delays
        for io_delay in getattr(self.sdc, 'input_delays', []):
            port = getattr(io_delay, 'port', None)
            if not port:
                continue
            for sig in self.signals.values():
                if sig.name == port or sig.full_path.endswith(f".{port}"):
                    sig.input_delay_ns = getattr(io_delay, 'delay_max',
                        getattr(io_delay, 'delay_value',
                        getattr(io_delay, 'delay', 0.0)))
                    clock = getattr(io_delay, 'clock', None)
                    if clock and not sig.clock_domain:
                        sig.clock_domain = clock
        
        # Output delays
        for io_delay in getattr(self.sdc, 'output_delays', []):
            port = getattr(io_delay, 'port', None)
            if not port:
                continue
            for sig in self.signals.values():
                if sig.name == port or sig.full_path.endswith(f".{port}"):
                    sig.output_delay_ns = getattr(io_delay, 'delay_max',
                        getattr(io_delay, 'delay_value',
                        getattr(io_delay, 'delay', 0.0)))
    
    # ───────────────────────────────────────────────────────────────────
    # ACTIVITY (from VCD)
    # ───────────────────────────────────────────────────────────────────
    
    def _build_activity(self):
        if not self.vcd:
            return
        vcd_sigs = getattr(self.vcd, 'signals', {})
        
        for sig in self.signals.values():
            vcd_sig = vcd_sigs.get(sig.name) or vcd_sigs.get(sig.full_path)
            if vcd_sig:
                sig.switching_activity = getattr(vcd_sig, 'switching_activity',
                    getattr(vcd_sig, 'average_value', 0.0))
                sig.toggle_count = getattr(vcd_sig, 'toggle_count', 0)
                sig.glitch_count = getattr(vcd_sig, 'glitch_count', 0)
                sig.average_value = getattr(vcd_sig, 'average_value', 0.0)
    
    # ───────────────────────────────────────────────────────────────────
    # SYNTHESIS (from tool results)
    # ───────────────────────────────────────────────────────────────────
    
    def _build_synthesis(self):
        if not self.tools:
            return
        
        # Use per-signal fanout/area if populated
        fanouts = getattr(self.tools, 'signal_fanouts', {})
        areas = getattr(self.tools, 'signal_areas', {})
        
        for sig in self.signals.values():
            if sig.fanout == 0 and sig.name in fanouts:
                sig.fanout = fanouts[sig.name]
            if sig.name in areas:
                sig.estimated_area_ge = areas[sig.name]
                sig.estimated_capacitance_pf = sig.estimated_area_ge * 0.1
        
        # Distribute total gate count across signals proportionally
        # (when per-signal data isn't available, which is the common case)
        synth = getattr(self.tools, 'synthesis', None)
        if synth and synth.gate_count > 0 and self.signals:
            total_gates = synth.gate_count
            ff_count = getattr(synth, 'cell_counts', {}).get('_ff_total', 0)
            comb_gates = max(0, total_gates - ff_count)
            
            # Count signal categories for proportional distribution
            seq_sigs = [s for s in self.signals.values() if not s.is_combinational]
            comb_sigs = [s for s in self.signals.values() if s.is_combinational]
            
            # Distribute FF area to sequential signals
            if seq_sigs:
                ff_area_each = (ff_count * 6) / len(seq_sigs)  # 6 GE per FF
                for sig in seq_sigs:
                    if sig.estimated_area_ge == 0:
                        sig.estimated_area_ge = int(ff_area_each * sig.width)
                        sig.estimated_capacitance_pf = sig.estimated_area_ge * 0.1
            
            # Distribute comb area to combinational signals by fanout
            if comb_sigs:
                total_fanout = sum(max(s.fanout, 1) for s in comb_sigs)
                if total_fanout > 0:
                    for sig in comb_sigs:
                        if sig.estimated_area_ge == 0:
                            proportion = max(sig.fanout, 1) / total_fanout
                            sig.estimated_area_ge = int(comb_gates * proportion)
                            sig.estimated_capacitance_pf = sig.estimated_area_ge * 0.1
    
    # ───────────────────────────────────────────────────────────────────
    # MODULES
    # ───────────────────────────────────────────────────────────────────
    
    def _build_modules(self):
        if not self.db:
            return
        for mod in self.db.modules.values():
            em = EnrichedModule(
                name=mod.name,
                file_path=getattr(mod, 'file_path', None),
                line_number=getattr(mod, 'line_number', 0),
                parent=getattr(mod, 'parent_module', None),
                children=list(getattr(mod, 'child_modules', [])),
            )
            
            # Attach enriched signals
            for sig_name in mod.signals:
                fp = f"{mod.name}.{sig_name}"
                if fp in self.signals:
                    em.signals[sig_name] = self.signals[fp]
                    if sig_name in mod.ports:
                        em.ports[sig_name] = self.signals[fp]
            
            # Instances
            em.instances = [inst.name for inst in mod.instances]
            
            # FSM
            mod_fsms = [f for f in self.fsms if getattr(f, 'module', '') == mod.name]
            em.has_fsm = len(mod_fsms) > 0
            em.fsm_count = len(mod_fsms)
            
            # Clock domains
            em.clock_domains = set(
                s.clock_domain for s in em.signals.values() if s.clock_domain
            )
            em.has_cdc = len(em.clock_domains) > 1
            
            # Aggregates
            em.total_area_ge = sum(s.estimated_area_ge for s in em.signals.values())
            em.total_power_mw = sum(s.estimated_power_mw for s in em.signals.values())
            
            self.modules[mod.name] = em
    
    # ───────────────────────────────────────────────────────────────────
    # CRITICAL PATHS
    # ───────────────────────────────────────────────────────────────────
    
    def _build_paths(self):
        """
        Build estimated critical paths from connectivity data.
        
        NOTE: These are ESTIMATES based on logic depth, not real STA results.
        Real timing comes from Stage 4 (OpenSTA). These estimates help
        identify likely bottlenecks before synthesis.
        """
        # Determine clock periods: from SDC if available, else default 100MHz
        clock_periods = {}  # clock_name -> period_ps
        
        if self.sdc:
            clocks = getattr(self.sdc, 'clocks', {})
            for clk_name, clk_def in clocks.items():
                clock_periods[clk_name] = getattr(clk_def, 'period', 10.0) * 1000
        
        # Add defaults for any clock domains found in design but not in SDC
        if self.db:
            for clk_name in self.db.clock_domains:
                if clk_name not in clock_periods:
                    clock_periods[clk_name] = 10000.0  # 10ns = 100MHz default
        
        if not self.db or not clock_periods:
            return
        
        # Build name->signal lookup for O(1) access
        sig_by_name = {}
        for s in self.signals.values():
            sig_by_name[s.name] = s
            sig_by_name[s.full_path] = s
        
        for clk_name, period_ps in clock_periods.items():
            
            # Find sequential signals in this domain
            domain_regs = [s for s in self.signals.values()
                          if s.clock_domain == clk_name and not s.is_combinational]
            
            # Only generate paths for regs that actually have readers
            for start_reg in domain_regs:
                if not start_reg.readers:
                    continue
                    
                for reader_name in start_reg.readers[:5]:  # Limit per-reg
                    end_sig = sig_by_name.get(reader_name)
                    if not end_sig:
                        continue
                    
                    # Only generate reg-to-reg paths (the kind STA reports)
                    if end_sig.is_combinational:
                        continue
                    
                    levels = max(start_reg.logic_depth, end_sig.logic_depth, 1)
                    delay_ps = levels * 200  # ~200ps per logic level estimate
                    slack_ps = period_ps - delay_ps
                    
                    severity = "PASS"
                    if slack_ps < 0:
                        severity = "MINOR" if slack_ps > -100 else (
                            "MODERATE" if slack_ps > -500 else "CRITICAL")
                    
                    path = CriticalPath(
                        startpoint=start_reg.name,
                        endpoint=end_sig.name,
                        delay_ps=delay_ps,
                        required_time_ps=period_ps,
                        slack_ps=slack_ps,
                        signal_chain=[start_reg.name, end_sig.name],
                        logic_levels=levels,
                        clock=clk_name,
                        violates=(slack_ps < 0),
                        severity=severity,
                    )
                    
                    if path.violates:
                        if levels > 5:
                            path.fixes.append("Add pipeline stage to break combinational path")
                        if slack_ps < -500:
                            path.fixes.append("Reduce target frequency or restructure logic")
                        path.bottleneck = start_reg.name if start_reg.logic_depth > end_sig.logic_depth else end_sig.name
                    
                    self.paths.append(path)
        
        # Keep only worst paths, sorted by slack
        self.paths = sorted(self.paths, key=lambda p: p.slack_ps)[:50]
        
        # Mark signals on critical paths
        if self.paths:
            worst_paths = self.paths[:10]
            critical_sigs = set()
            for p in worst_paths:
                critical_sigs.update(p.signal_chain)
            for sig in self.signals.values():
                if sig.name in critical_sigs:
                    sig.is_on_critical_path = True
                    if self.paths[0].slack_ps < 0:
                        sig.worst_slack_ps = self.paths[0].slack_ps
    
    # ───────────────────────────────────────────────────────────────────
    # COMPUTED METRICS
    # ───────────────────────────────────────────────────────────────────
    
    def _compute_metrics(self):
        # Technology-appropriate VDD (not hardcoded 1.0V)
        # Sky130: 1.8V, FreePDK45: 1.1V, default: 1.0V
        VDD = self._get_vdd()
        DEFAULT_FREQ = 100.0
        
        for sig in self.signals.values():
            # Estimate switching activity if no VCD data
            # Industry default: alpha = 0.1 for data, 0.5 for clocks, 0.05 for control
            if sig.switching_activity == 0.0:
                if sig.clock_domain and sig.name == sig.clock_domain:
                    sig.switching_activity = 0.5  # Clock signal
                elif sig.signal_type == 'reg':
                    sig.switching_activity = 0.1  # Sequential data
                elif sig.is_port:
                    sig.switching_activity = 0.15  # Port activity
                else:
                    sig.switching_activity = 0.08  # Combinational
            
            # Power: P = alpha * C * V^2 * f
            # Units: alpha(unitless) * C(pF) * V^2(V^2) * f(MHz) = microwatts
            # Divide by 1000 for milliwatts
            freq = sig.max_frequency_mhz or DEFAULT_FREQ
            cap = sig.estimated_capacitance_pf or (sig.width * 0.05)  # ~50fF per bit
            sig.estimated_power_mw = (
                sig.switching_activity * cap * (VDD ** 2) * freq / 1000.0
            )
            
            # Criticality score
            crit = 0.0
            if sig.fanout > 20:
                crit += 0.4
            elif sig.fanout > 10:
                crit += 0.2
            if sig.is_on_critical_path:
                crit += 0.5
            if sig.switching_activity > 0.5:
                crit += 0.3
            sig.criticality_score = min(crit, 1.0)
            
            # Timing violation flag
            sig.has_timing_violation = (
                sig.worst_slack_ps is not None and sig.worst_slack_ps < 0
            )
    
    def _mark_cdc_signals(self):
        if not self.db:
            return
        crossings = self.db.get_cdc_crossings()
        crossing_signals = {c['signal'] for c in crossings}
        
        for sig in self.signals.values():
            if sig.name in crossing_signals:
                sig.needs_cdc_sync = True
    
    def _get_vdd(self) -> float:
        """
        Get supply voltage for power estimation.
        Detects from tool results or uses technology-appropriate default.
        """
        # Check if tool results indicate which PDK was used
        if self.tools and hasattr(self.tools, 'synthesis'):
            synth = self.tools.synthesis
            if synth:
                # Check cell names for technology hints
                cells = getattr(synth, 'cell_counts', {})
                cell_names = ' '.join(cells.keys()).lower()
                if 'sky130' in cell_names:
                    return 1.8  # SkyWater 130nm
                elif 'gf180' in cell_names:
                    return 3.3  # GlobalFoundries 180nm
        
        # Check SDC for voltage constraints
        if self.sdc and hasattr(self.sdc, 'operating_conditions'):
            oc = self.sdc.operating_conditions
            if hasattr(oc, 'voltage') and oc.voltage > 0:
                return oc.voltage
        
        # Default: assume FreePDK45-class technology
        return 1.1


def enrich_design(design_db, **kwargs):
    enricher = DesignEnricher(verbose=kwargs.get('verbose', False))
    return enricher.enrich(design_db, **kwargs)
