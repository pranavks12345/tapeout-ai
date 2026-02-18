"""
Query Interface - Unified API for agents over enriched design data.

Usage:
    unified = UnifiedDatabase(enriched_db)
    signal = unified.get_signal("data_out")
    paths = unified.get_critical_paths(n=10)
    health = unified.get_health_check()
"""

from typing import Dict, List, Optional, Set, Any


class UnifiedDatabase:
    """
    Clean API wrapping DesignEnricher for all agents.
    All queries handle missing data gracefully.
    """
    
    def __init__(self, enriched_db):
        self.enriched = enriched_db
        
        # Set by FoundationOrchestrator after construction
        self.design_db = None
        self.tool_results = None
        
        # Cached
        self._signal_list = None
        self._module_list = None
    
    # ───────────────────────────────────────────────────────────────────
    # SIGNAL QUERIES
    # ───────────────────────────────────────────────────────────────────
    
    def get_signal(self, name: str):
        if name in self.enriched.signals:
            return self.enriched.signals[name]
        for sig_name, sig in self.enriched.signals.items():
            if name == sig.name or sig_name.endswith(f".{name}"):
                return sig
        return None
    
    def get_all_signals(self) -> List:
        if self._signal_list is None:
            self._signal_list = list(self.enriched.signals.values())
        return self._signal_list
    
    def find_signals(self, **criteria) -> List:
        signals = self.get_all_signals()
        for key, value in criteria.items():
            if '__gt' in key:
                attr = key.replace('__gt', '')
                signals = [s for s in signals if getattr(s, attr, 0) > value]
            elif '__lt' in key:
                attr = key.replace('__lt', '')
                signals = [s for s in signals if getattr(s, attr, 0) < value]
            elif '__gte' in key:
                attr = key.replace('__gte', '')
                signals = [s for s in signals if getattr(s, attr, 0) >= value]
            elif '__lte' in key:
                attr = key.replace('__lte', '')
                signals = [s for s in signals if getattr(s, attr, 0) <= value]
            elif '__contains' in key:
                attr = key.replace('__contains', '')
                signals = [s for s in signals if value in str(getattr(s, attr, ''))]
            else:
                signals = [s for s in signals if getattr(s, key, None) == value]
        return signals
    
    def get_ports(self) -> List:
        return [s for s in self.get_all_signals() if s.is_port]
    
    def get_input_ports(self) -> List:
        return [s for s in self.get_all_signals()
                if s.is_port and s.port_direction == 'input']
    
    def get_output_ports(self) -> List:
        return [s for s in self.get_all_signals()
                if s.is_port and s.port_direction == 'output']
    
    # ───────────────────────────────────────────────────────────────────
    # TIMING QUERIES
    # ───────────────────────────────────────────────────────────────────
    
    def get_critical_paths(self, n: int = 10) -> List:
        paths = sorted(self.enriched.paths, key=lambda p: p.slack_ps)
        return paths[:n]
    
    def get_violated_paths(self) -> List:
        return [p for p in self.enriched.paths if p.violates]
    
    def has_timing_violations(self) -> bool:
        return any(p.violates for p in self.enriched.paths)
    
    def get_worst_slack(self) -> float:
        if not self.enriched.paths:
            return 0.0
        return min(p.slack_ps for p in self.enriched.paths)
    
    # ───────────────────────────────────────────────────────────────────
    # POWER QUERIES
    # ───────────────────────────────────────────────────────────────────
    
    def get_power_hungry_signals(self, n: int = 10) -> List:
        return sorted(self.get_all_signals(),
                      key=lambda s: s.estimated_power_mw, reverse=True)[:n]
    
    def get_total_power_estimate(self) -> float:
        return sum(s.estimated_power_mw for s in self.get_all_signals())
    
    def get_power_breakdown(self) -> Dict:
        signals = self.get_all_signals()
        return {
            'total_mw': self.get_total_power_estimate(),
            'sequential_mw': sum(s.estimated_power_mw for s in signals
                                if s.signal_type == 'reg'),
            'combinational_mw': sum(s.estimated_power_mw for s in signals
                                   if s.signal_type != 'reg'),
        }
    
    # ───────────────────────────────────────────────────────────────────
    # CLOCK DOMAIN QUERIES
    # ───────────────────────────────────────────────────────────────────
    
    def get_clock_domains(self) -> Set[str]:
        return {s.clock_domain for s in self.get_all_signals() if s.clock_domain}
    
    def get_signals_in_domain(self, domain: str) -> List:
        return [s for s in self.get_all_signals() if s.clock_domain == domain]
    
    def has_multiple_clock_domains(self) -> bool:
        return len(self.get_clock_domains()) > 1
    
    def get_cdc_crossings(self) -> List[Dict]:
        if self.design_db and hasattr(self.design_db, 'get_cdc_crossings'):
            return self.design_db.get_cdc_crossings()
        
        # Fallback: find from enriched signals
        crossings = []
        for sig in self.get_all_signals():
            if sig.clock_domain and sig.readers:
                for reader_name in sig.readers:
                    reader = self.get_signal(reader_name)
                    if reader and reader.clock_domain and reader.clock_domain != sig.clock_domain:
                        crossings.append({
                            'signal': sig.name,
                            'from_domain': sig.clock_domain,
                            'to_domain': reader.clock_domain,
                        })
        return crossings
    
    # ───────────────────────────────────────────────────────────────────
    # CONNECTIVITY QUERIES
    # ───────────────────────────────────────────────────────────────────
    
    def get_high_fanout_signals(self, threshold: int = 10) -> List:
        return [s for s in self.get_all_signals() if s.fanout >= threshold]
    
    def get_critical_signals(self, threshold: float = 0.5) -> List:
        return [s for s in self.get_all_signals() if s.criticality_score >= threshold]
    
    def get_signal_drivers(self, signal_name: str) -> List[str]:
        sig = self.get_signal(signal_name)
        return sig.drivers if sig else []
    
    def get_signal_readers(self, signal_name: str) -> List[str]:
        sig = self.get_signal(signal_name)
        return sig.readers if sig else []
    
    def trace_signal_path(self, start: str, max_depth: int = 5) -> List[str]:
        path = [start]
        current = start
        for _ in range(max_depth):
            readers = self.get_signal_readers(current)
            if not readers:
                break
            current = readers[0]
            path.append(current)
        return path
    
    # ───────────────────────────────────────────────────────────────────
    # MODULE QUERIES
    # ───────────────────────────────────────────────────────────────────
    
    def get_module(self, name: str):
        return self.enriched.modules.get(name)
    
    def get_all_modules(self) -> List:
        if self._module_list is None:
            self._module_list = list(self.enriched.modules.values())
        return self._module_list
    
    def get_modules_with_fsm(self) -> List:
        return [m for m in self.get_all_modules() if m.has_fsm]
    
    def get_modules_with_cdc(self) -> List:
        return [m for m in self.get_all_modules() if m.has_cdc]
    
    # ───────────────────────────────────────────────────────────────────
    # TOOL RESULTS (for verifier agent)
    # ───────────────────────────────────────────────────────────────────
    
    def get_tool_results(self) -> Dict:
        if self.tool_results is None:
            return {}
        result = {}
        if hasattr(self.tool_results, 'synthesis') and self.tool_results.synthesis:
            s = self.tool_results.synthesis
            result['yosys'] = {
                'success': s.success,
                'gate_count': s.gate_count,
                'cell_counts': s.cell_counts,
            }
        if hasattr(self.tool_results, 'lint') and self.tool_results.lint:
            l = self.tool_results.lint
            result['verilator'] = {
                'success': l.success,
                'error_count': l.error_count,
                'warning_count': l.warning_count,
                'errors': l.errors,
                'warnings': l.warnings,
            }
        if hasattr(self.tool_results, 'compilation') and self.tool_results.compilation:
            c = self.tool_results.compilation
            result['iverilog'] = {
                'success': c.success,
                'error_count': c.error_count,
                'warning_count': c.warning_count,
                'errors': c.errors,
                'warnings': c.warnings,
            }
        return result
    
    # ───────────────────────────────────────────────────────────────────
    # OPTIMIZATION QUERIES
    # ───────────────────────────────────────────────────────────────────
    
    def get_optimization_candidates(self) -> Dict:
        return {
            'power_reduction': self.find_signals(switching_activity__gt=0.5),
            'timing_improvement': [s for s in self.get_all_signals()
                                  if s.is_on_critical_path],
            'area_reduction': self.get_high_fanout_signals(15),
            'cdc_fixes': self.get_cdc_crossings(),
        }
    
    # ───────────────────────────────────────────────────────────────────
    # AGENT-FACING QUERIES (what healer/testbench/optimizer actually need)
    # ───────────────────────────────────────────────────────────────────
    
    def get_verilog_code(self, file_index: int = 0) -> str:
        """Get original Verilog source code. Used by healer for context."""
        if not self.design_db or not self.design_db.file_paths:
            return ""
        try:
            paths = self.design_db.file_paths
            if file_index < len(paths) and paths[file_index].exists():
                return paths[file_index].read_text(errors='replace')
        except Exception:
            pass
        return ""
    
    def get_all_verilog_files(self) -> Dict[str, str]:
        """Get all Verilog source files. Returns {filename: code}."""
        result = {}
        if not self.design_db or not self.design_db.file_paths:
            return result
        for path in self.design_db.file_paths:
            try:
                if path.exists():
                    result[path.name] = path.read_text(errors='replace')
            except Exception:
                pass
        return result
    
    def get_fsm_info(self) -> List[Dict]:
        """Get FSM info for testbench generation — states, transitions, signals."""
        fsms = []
        if self.design_db and hasattr(self.design_db, 'fsms'):
            for fsm in self.design_db.fsms:
                fsms.append({
                    'state_signal': getattr(fsm, 'state_signal', ''),
                    'module': getattr(fsm, 'module', ''),
                    'num_states': getattr(fsm, 'num_states', 0),
                    'states': [s.name for s in getattr(fsm, 'states', [])],
                    'transitions': [
                        {'from': t.from_state, 'to': t.to_state, 
                         'condition': t.condition}
                        for t in getattr(fsm, 'transitions', [])
                    ],
                    'encoding': getattr(fsm, 'encoding', 'binary'),
                })
        return fsms
    
    def get_always_blocks(self, module_name: str = None) -> List[Dict]:
        """Get always block info for optimizer. Returns structured data."""
        blocks = []
        if not self.design_db:
            return blocks
        for mod_name, mod in self.design_db.modules.items():
            if module_name and mod_name != module_name:
                continue
            for i, ab in enumerate(getattr(mod, 'always_blocks', [])):
                blocks.append({
                    'module': mod_name,
                    'index': i,
                    'is_sequential': getattr(ab, 'is_sequential', False),
                    'clock_signal': getattr(ab, 'clock_signal', None),
                    'clock_edge': getattr(ab, 'clock_edge', None),
                    'reset_signal': getattr(ab, 'reset_signal', None),
                    'signals_read': list(getattr(ab, 'signals_read', [])),
                    'signals_assigned': list(getattr(ab, 'signals_assigned', [])),
                })
        return blocks
    
    def get_register_count(self) -> int:
        """Get register count from synthesis or clock domain analysis."""
        # Prefer real synthesis data
        if self.tool_results and hasattr(self.tool_results, 'synthesis'):
            synth = self.tool_results.synthesis
            if synth and hasattr(synth, 'cell_counts'):
                ff = synth.cell_counts.get('_ff_total', 0)
                if ff > 0:
                    return ff
        # Fallback: count signals in clock domains
        count = 0
        if self.design_db:
            for domain in getattr(self.design_db, 'clock_domains', {}).values():
                count += len(getattr(domain, 'signals', set()))
        return count
    
    def get_continuous_assigns(self, module_name: str = None) -> List[Dict]:
        """Get continuous assign info for optimizer."""
        assigns = []
        if not self.design_db:
            return assigns
        for mod_name, mod in self.design_db.modules.items():
            if module_name and mod_name != module_name:
                continue
            for ca in getattr(mod, 'continuous_assigns', []):
                assigns.append({
                    'module': mod_name,
                    'lhs': getattr(ca, 'lhs', ''),
                    'rhs': getattr(ca, 'rhs', ''),
                })
        return assigns
    
    def get_instances(self, module_name: str = None) -> List[Dict]:
        """Get module instance info for hierarchy analysis."""
        instances = []
        if not self.design_db:
            return instances
        for mod_name, mod in self.design_db.modules.items():
            if module_name and mod_name != module_name:
                continue
            for inst in getattr(mod, 'instances', []):
                instances.append({
                    'parent_module': mod_name,
                    'instance_name': getattr(inst, 'name', ''),
                    'module_type': getattr(inst, 'module_name', ''),
                    'parameters': getattr(inst, 'parameter_values', {}),
                })
        return instances
    
    def get_synthesis_summary(self) -> Dict:
        """Get synthesis results summary for reports."""
        if not self.tool_results or not hasattr(self.tool_results, 'synthesis'):
            return {'available': False}
        synth = self.tool_results.synthesis
        if not synth:
            return {'available': False}
        cells = getattr(synth, 'cell_counts', {})
        return {
            'available': True,
            'gate_count': synth.gate_count,
            'estimated_area': synth.estimated_area,
            'ff_count': cells.get('_ff_total', 0),
            'wire_count': cells.get('_wires', 0),
            'wire_bits': cells.get('_wire_bits', 0),
            'cell_breakdown': {k: v for k, v in cells.items() if not k.startswith('_')},
            'module_gates': getattr(synth, 'module_gates', {}),
        }
    
    def get_design_summary_for_ai(self) -> str:
        """
        Get a concise text summary of the design for AI prompts.
        Used by healer, reasoner, testbench agent, optimizer to give
        Claude context about the design without sending full source.
        """
        lines = []
        
        # Module info
        modules = self.get_all_modules()
        if modules:
            top = self.design_db.top_module if self.design_db else "unknown"
            lines.append(f"Design: {top} ({len(modules)} modules)")
        
        # Ports
        inputs = self.get_input_ports()
        outputs = self.get_output_ports()
        if inputs or outputs:
            in_list = ", ".join(f"{s.name}[{s.width-1}:0]" if s.width > 1 else s.name 
                               for s in inputs[:10])
            out_list = ", ".join(f"{s.name}[{s.width-1}:0]" if s.width > 1 else s.name 
                                for s in outputs[:10])
            lines.append(f"Inputs ({len(inputs)}): {in_list}")
            lines.append(f"Outputs ({len(outputs)}): {out_list}")
        
        # Clock domains
        domains = self.get_clock_domains()
        if domains:
            lines.append(f"Clock domains: {', '.join(sorted(domains))}")
        
        # FSMs
        fsms = self.get_fsm_info()
        if fsms:
            for f in fsms[:3]:
                states = ", ".join(f['states'][:8])
                lines.append(f"FSM {f['state_signal']}: {f['num_states']} states ({states})")
        
        # Synthesis
        synth = self.get_synthesis_summary()
        if synth.get('available'):
            lines.append(f"Synthesis: {synth['gate_count']} cells, "
                        f"{synth['ff_count']} FFs")
        
        # CDC
        crossings = self.get_cdc_crossings()
        if crossings:
            lines.append(f"CDC crossings: {len(crossings)}")
        
        return "\n".join(lines)
    
    # ───────────────────────────────────────────────────────────────────
    # HEALTH CHECK
    # ───────────────────────────────────────────────────────────────────
    
    def get_health_check(self) -> Dict:
        return {
            'timing': {
                'status': 'FAIL' if self.has_timing_violations() else 'PASS',
                'violations': len(self.get_violated_paths()),
                'worst_slack_ps': self.get_worst_slack(),
            },
            'power': {
                'total_mw': self.get_total_power_estimate(),
            },
            'clocks': {
                'count': len(self.get_clock_domains()),
                'cdc_risk': self.has_multiple_clock_domains(),
                'cdc_crossings': len(self.get_cdc_crossings()),
            },
            'structure': {
                'modules': len(self.get_all_modules()),
                'signals': len(self.get_all_signals()),
                'ports': len(self.get_ports()),
                'high_fanout': len(self.get_high_fanout_signals()),
            },
            'quality': {
                'has_fsm': len(self.get_modules_with_fsm()) > 0,
                'critical_signals': len(self.get_critical_signals()),
            },
        }
    
    def get_summary(self) -> str:
        lines = ["=" * 60, "DESIGN SUMMARY", "=" * 60, ""]
        
        lines.append(f"Modules: {len(self.get_all_modules())}")
        lines.append(f"Signals: {len(self.get_all_signals())}")
        lines.append(f"Ports: {len(self.get_ports())}")
        
        domains = self.get_clock_domains()
        lines.append(f"Clock Domains: {len(domains)}")
        if domains:
            lines.append(f"  {', '.join(sorted(domains))}")
        
        violations = self.get_violated_paths()
        if violations:
            lines.append(f"⚠️  Timing Violations: {len(violations)}")
            lines.append(f"   Worst Slack: {self.get_worst_slack():.0f} ps")
        else:
            lines.append("✅ No Timing Violations")
        
        cdcs = self.get_cdc_crossings()
        if cdcs:
            lines.append(f"⚠️  CDC Crossings: {len(cdcs)}")
            for c in cdcs[:5]:
                lines.append(f"   {c['signal']}: {c['from_domain']} -> {c['to_domain']}")
        
        fsm_mods = self.get_modules_with_fsm()
        if fsm_mods:
            lines.append(f"FSMs: {sum(m.fsm_count for m in fsm_mods)}")
        
        lines.extend(["", "=" * 60])
        return '\n'.join(lines)
    
    def export_to_json(self) -> Dict:
        return {
            'signals': {n: {'name': s.name, 'width': s.width, 'fanout': s.fanout,
                           'power_mw': s.estimated_power_mw, 'clock': s.clock_domain}
                       for n, s in self.enriched.signals.items()},
            'modules': {n: {'name': m.name, 'signals': len(m.signals),
                           'has_fsm': m.has_fsm, 'has_cdc': m.has_cdc}
                       for n, m in self.enriched.modules.items()},
            'health': self.get_health_check(),
        }
