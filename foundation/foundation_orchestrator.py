"""
Foundation Orchestrator - Master Coordinator
ONE method to build complete foundation for all agents.

Usage:
    from foundation.foundation_orchestrator import build_foundation
    
    db = build_foundation("./my_design")
    violations = db.get_timing_violations()
    power = db.get_power_breakdown()
"""

from pathlib import Path
from typing import Optional, Dict, Any, List
import sys
import os

# Import foundation components
sys.path.insert(0, os.path.dirname(__file__))

from project_bundle import load_project
from design_database import DesignDatabase
from sdc_parser import parse_sdc_file
from vcd_parser import parse_vcd
from fsm_extractor import extract_fsms as _extract_fsms_from_file
from design_enricher import DesignEnricher
from tool_integration import ToolIntegration
from query_interface import UnifiedDatabase
from design_metrics import calculate_metrics


class FoundationOrchestrator:
    """
    Builds complete foundation in ONE call.
    
    10-stage pipeline:
      1. Load project
      2. Parse design (Pyverilog AST)
      3. Parse constraints (SDC)
      4. Parse activity (VCD)
      5. Run EDA tools (Yosys/Verilator/iverilog)
      6. Extract FSMs
      7. Calculate metrics
      8. Enrich (multi-modal fusion)
      9. Create unified interface
     10. Validate
    """
    
    def __init__(self, verbose: bool = True):
        self.verbose = verbose
        self.tool_integration = ToolIntegration(verbose=False)
    
    def build_foundation(self,
                        project_path,
                        target_frequency_mhz: Optional[float] = None,
                        run_tools: bool = True,
                        do_extract_fsms: bool = True) -> UnifiedDatabase:
        """
        Build complete foundation from project.
        
        Args:
            project_path: Path to project directory or single Verilog file
            target_frequency_mhz: Optional target frequency for timing analysis
            run_tools: Run EDA tools (synthesis, lint) if available
            do_extract_fsms: Extract state machines from design
        
        Returns:
            UnifiedDatabase ready for all agents
        """
        project_path = Path(project_path)
        
        if self.verbose:
            self._print_header(project_path)
        
        # STAGE 1: Load project
        bundle = self._load_project(project_path)
        
        # STAGE 2: Parse design (AST)
        design_db = self._parse_design(bundle)
        
        # STAGE 3: Parse constraints
        sdc = self._parse_constraints(bundle, target_frequency_mhz)
        
        # STAGE 4: Parse activity
        vcd = self._parse_activity(bundle)
        
        # STAGE 5: Run tools
        tool_results = self._run_tools(bundle, run_tools)
        
        # STAGE 6: Extract FSMs
        fsms = self._do_extract_fsms(bundle, do_extract_fsms)
        
        # Attach SDC to design_db BEFORE metrics so PPA can use constraint data
        if sdc and hasattr(design_db, 'sdc_constraints'):
            design_db.sdc_constraints = sdc
        
        # STAGE 7: Calculate metrics (pass tool_results for real Yosys data)
        metrics = self._calculate_metrics(design_db, bundle, fsms, vcd, tool_results)
        
        # STAGE 8: Enrich (multi-modal fusion)
        enriched = self._enrich_design(design_db, sdc, vcd, tool_results, fsms, metrics)
        
        # STAGE 9: Create unified interface
        unified = self._create_unified_interface(enriched, design_db, tool_results)
        
        # STAGE 10: Validate
        self._validate(unified)
        
        if self.verbose:
            self._print_footer(unified)
        
        return unified
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 1: Load Project
    # ───────────────────────────────────────────────────────────────────────
    
    def _load_project(self, project_path: Path):
        if self.verbose:
            print("📁 Stage 1: Loading project...")
        
        try:
            if project_path.is_file():
                if self.verbose:
                    print(f"   Single file: {project_path.name}")
                return _SimpleBundle(project_path)
            else:
                bundle = load_project(project_path, verbose=False)
                if self.verbose:
                    print(f"   RTL files: {len(bundle.rtl_files)}")
                    if hasattr(bundle, 'sdc_files'):
                        print(f"   SDC files: {len(bundle.sdc_files)}")
                    if hasattr(bundle, 'vcd_files'):
                        print(f"   VCD files: {len(bundle.vcd_files)}")
                return bundle
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Error loading project: {e}")
            raise
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 2: Parse Design (Real Pyverilog AST)
    # ───────────────────────────────────────────────────────────────────────
    
    def _parse_design(self, bundle) -> DesignDatabase:
        if self.verbose:
            print("🔍 Stage 2: Parsing design...")

        try:
            # Pre-parse: convert any SystemVerilog files to Verilog-2001 via sv2v.
            # The parser receives a transformed file list; the original bundle
            # is left untouched. If conversion fails, the original file is kept
            # and the parser will (correctly) fail on it.
            from foundation.sv_converter import convert_files_if_needed
            rewritten_files, conv_diagnostics = convert_files_if_needed(
                bundle.rtl_files)
            if self.verbose:
                for msg in conv_diagnostics:
                    print(f"   {msg}")

            db = DesignDatabase()
            db.load_from_files(rewritten_files, verbose=self.verbose)

            if self.verbose:
                print(f"   Modules: {len(db.modules)}")
                print(f"   Signals: {db.total_signals}")
                print(f"   Clock domains: {len(db.clock_domains)}")

            # Sanity check: count `module` keywords in source files vs parsed
            # modules. If source has modules but the AST is empty, parser
            # silently dropped the file. Fail loudly with diagnosis.
            # Note: we check the (possibly converted) files we actually parsed.
            self._verify_parse_completeness_paths(rewritten_files, db)

            return db
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Error parsing design: {e}")
            raise

    def _verify_parse_completeness_paths(self, rtl_paths, db: DesignDatabase) -> None:
        """
        Catch silent parse failures. If the source contains module declarations
        but the AST has zero modules, the parser produced an empty result.
        Raise with a useful diagnosis listing the SV features that triggered
        the problem (if any).
        """
        import re
        from foundation.dialect_detector import sv_features_used

        source_module_count = 0
        sv_features = set()
        for f in rtl_paths:
            try:
                text = Path(f).read_text(errors="ignore")
            except Exception:
                continue
            source_module_count += len(re.findall(
                r'^\s*module\s+\w+', text, flags=re.MULTILINE))
            sv_features.update(sv_features_used(text))

        parsed_module_count = len(db.modules)
        if source_module_count > 0 and parsed_module_count == 0:
            files = ", ".join(Path(f).name for f in rtl_paths)
            if sv_features:
                feat_list = ", ".join(sorted(sv_features)[:6])
                raise ValueError(
                    f"Parser produced empty AST ({source_module_count} module "
                    f"declarations in source, 0 parsed). Unhandled "
                    f"SystemVerilog features after sv2v: {feat_list}. "
                    f"Files: {files}."
                )
            raise ValueError(
                f"Parser produced empty AST ({source_module_count} module "
                f"declarations in source, 0 parsed). Files: {files}. "
                f"Re-run with verbose=True to see parser diagnostics."
            )
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 3: Parse Constraints
    # ───────────────────────────────────────────────────────────────────────
    
    def _parse_constraints(self, bundle, target_frequency: Optional[float]):
        if self.verbose:
            print("⏱️  Stage 3: Parsing constraints...")
        
        try:
            sdc_file = bundle.get_primary_sdc() if hasattr(bundle, 'get_primary_sdc') else None
            
            if sdc_file and Path(sdc_file).exists():
                sdc = parse_sdc_file(sdc_file, debug=False)
                if self.verbose:
                    print(f"   Clocks: {len(sdc.clocks)}")
                    print(f"   I/O delays: {len(sdc.input_delays) + len(sdc.output_delays)}")
                return sdc
            
            elif target_frequency:
                if self.verbose:
                    print(f"   Generated from target: {target_frequency} MHz")
                return _MinimalSDC(target_frequency)
            
            else:
                if self.verbose:
                    print("   No constraints found (will use defaults)")
                return None
        
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Error parsing constraints: {e}")
            return None
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 4: Parse Activity (VCD)
    # ───────────────────────────────────────────────────────────────────────
    
    def _parse_activity(self, bundle):
        if self.verbose:
            print("📊 Stage 4: Parsing activity...")
        
        try:
            vcd_file = bundle.get_primary_vcd() if hasattr(bundle, 'get_primary_vcd') else None
            
            if vcd_file and Path(vcd_file).exists():
                vcd = parse_vcd(vcd_file, verbose=False)
                if self.verbose:
                    print(f"   Signals: {len(vcd.signals)}")
                return vcd
            else:
                if self.verbose:
                    print("   No VCD found")
                return None
        
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Error parsing VCD: {e}")
            return None
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 5: Run EDA Tools
    # ───────────────────────────────────────────────────────────────────────
    
    def _run_tools(self, bundle, run_tools: bool):
        if not run_tools:
            if self.verbose:
                print("🔧 Stage 5: Tools (skipped)")
            return None
        
        if self.verbose:
            print("🔧 Stage 5: Running tools...")
        
        try:
            # FIX: method is run_all_tools, not run_all
            results = self.tool_integration.run_all_tools(bundle.rtl_files)
            
            if self.verbose:
                if results.synthesis:
                    # FIX: attribute is gate_count, not total_gates
                    print(f"   Synthesis: {results.synthesis.gate_count} gates")
                if results.lint:
                    print(f"   Lint: {results.lint.error_count} errors, {results.lint.warning_count} warnings")
            
            return results
        
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Tools failed: {e}")
            return None
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 6: Extract FSMs
    # ───────────────────────────────────────────────────────────────────────
    
    def _do_extract_fsms(self, bundle, should_extract: bool) -> list:
        """
        FIX: Parameter renamed to avoid shadowing the imported function.
        FIX: extract_fsms takes single Path, not list — loop over files.
        """
        if not should_extract:
            if self.verbose:
                print("🔄 Stage 6: FSM extraction (skipped)")
            return []
        
        if self.verbose:
            print("🔄 Stage 6: Extracting FSMs...")
        
        try:
            # Convert any SystemVerilog files to Verilog-2001 first, so the
            # FSM extractor sees plain Verilog (its regex patterns assume
            # `localparam` / `case` style, not SV `typedef enum` / `logic`).
            # Falls through to the original file if conversion is unavailable.
            try:
                from foundation.sv_converter import convert_files_if_needed
                rtl_files, _ = convert_files_if_needed(bundle.rtl_files)
            except Exception as e:
                if self.verbose:
                    print(f"   (sv2v conversion skipped: {e})")
                rtl_files = bundle.rtl_files

            all_fsms = []
            for rtl_file in rtl_files:
                try:
                    file_fsms = _extract_fsms_from_file(rtl_file, verbose=False)
                    all_fsms.extend(file_fsms)
                except Exception as e:
                    if self.verbose:
                        print(f"   ⚠️  FSM extraction failed for {rtl_file}: {e}")

            if self.verbose:
                print(f"   FSMs found: {len(all_fsms)}")

            return all_fsms

        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  FSM extraction failed: {e}")
            return []
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 7: Calculate Metrics
    # ───────────────────────────────────────────────────────────────────────
    
    def _calculate_metrics(self, design_db, bundle=None, fsms=None, vcd=None, 
                           tool_results=None):
        if self.verbose:
            print("📐 Stage 7: Calculating metrics...")
        
        try:
            metrics = calculate_metrics(
                design_db, 
                project_bundle=bundle,
                fsms=fsms,
                vcd_analysis=vcd,
                tool_results=tool_results,
                verbose=False
            )
            
            if self.verbose:
                if hasattr(metrics, 'complexity') and metrics.complexity:
                    score = getattr(metrics.complexity, 'quality_score', 0)
                    print(f"   Quality score: {score:.0f}/100")
                if hasattr(metrics, 'code') and metrics.code:
                    print(f"   Modules: {metrics.code.modules}, "
                          f"Signals: {metrics.code.signals}")
            
            return metrics
        
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Metrics calculation failed: {e}")
            return None
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 8: Enrich Design (Multi-Modal Fusion)
    # ───────────────────────────────────────────────────────────────────────
    
    def _enrich_design(self, design_db, sdc, vcd, tools, fsms, metrics):
        if self.verbose:
            print("🔗 Stage 8: Enriching design...")
        
        try:
            enricher = DesignEnricher(verbose=self.verbose)
            enriched = enricher.enrich(
                design_db,
                sdc_constraints=sdc,
                vcd_analysis=vcd,
                tool_results=tools,
                fsm_list=fsms if fsms else [],
                metrics=metrics  # May be None — enricher should handle gracefully
            )
            
            if self.verbose:
                print(f"   Enriched signals: {len(enriched.signals)}")
                print(f"   Enriched modules: {len(enriched.modules)}")
                print(f"   Critical paths: {len(enriched.paths)}")
            
            return enriched
        
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Enrichment failed: {e}")
            # Return a minimal enriched object so downstream stages don't crash
            return _MinimalEnriched(design_db)
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 9: Create Unified Interface
    # ───────────────────────────────────────────────────────────────────────
    
    def _create_unified_interface(self, enriched, design_db, tool_results):
        """
        Create UnifiedDatabase and attach critical references that
        downstream agents need (design_db, tool_results).
        """
        if self.verbose:
            print("🎯 Stage 9: Creating unified interface...")
        
        try:
            unified = UnifiedDatabase(enriched)
            
            # Attach references that agents need directly
            # Verifier needs tool_results; CDC agent needs design_db
            unified.design_db = design_db
            unified.tool_results = tool_results
            
            if self.verbose:
                sig_count = len(unified.get_all_signals())
                mod_count = len(unified.get_all_modules())
                print(f"   ✅ Unified database ready ({sig_count} signals, {mod_count} modules)")
            
            return unified
        
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Interface creation failed: {e}")
            raise
    
    # ───────────────────────────────────────────────────────────────────────
    # STAGE 10: Validate
    # ───────────────────────────────────────────────────────────────────────
    
    def _validate(self, unified):
        if self.verbose:
            print("✓  Stage 10: Validating...")
        
        try:
            signals = unified.get_all_signals()
            modules = unified.get_all_modules()
            health = unified.get_health_check()
            
            if signals is None or modules is None or health is None:
                if self.verbose:
                    print("   ⚠️  Validation: some queries returned None")
                return
            
            if self.verbose:
                print(f"   ✅ {len(signals)} signals, {len(modules)} modules validated")
        
        except Exception as e:
            if self.verbose:
                print(f"   ⚠️  Validation warning: {e}")
            # Don't raise — pipeline should continue with whatever we have
    
    # ───────────────────────────────────────────────────────────────────────
    # Display helpers
    # ───────────────────────────────────────────────────────────────────────
    
    def _print_header(self, project_path):
        print()
        print("=" * 70)
        print(" RTL-AUTOPILOT FOUNDATION")
        print(f" Project: {project_path}")
        print("=" * 70)
        print()
    
    def _print_footer(self, unified):
        try:
            health = unified.get_health_check()
            print()
            print("=" * 70)
            print(" FOUNDATION READY")
            print("=" * 70)
            print(f" Modules:  {health['structure']['modules']}")
            print(f" Signals:  {health['structure']['signals']}")
            print(f" Clocks:   {health['clocks']['count']}")
            
            if health['timing']['violations'] > 0:
                print(f" ⚠️  Timing Violations: {health['timing']['violations']}")
            else:
                print(" ✅ Timing: PASS")
            
            print("=" * 70)
            print()
        except Exception:
            print("\n FOUNDATION READY\n")


# ═══════════════════════════════════════════════════════════════════════════
# Helper classes (moved out of methods for cleanliness)
# ═══════════════════════════════════════════════════════════════════════════

class _SimpleBundle:
    """Minimal bundle for single-file projects.
    
    Auto-detects companion files in the same directory:
      - *_tb.v, *_test.v, tb_*.v → testbench_files
      - *.sdc → sdc_files
      - *.vcd → vcd_files
    """
    
    def __init__(self, file_path: Path):
        file_path = Path(file_path)
        self.rtl_files = [file_path]
        self.sdc_files = []
        self.vcd_files = []
        self.testbench_files = []
        
        # Auto-detect companion files in same directory
        parent = file_path.parent
        stem = file_path.stem
        
        if parent.exists():
            for f in parent.iterdir():
                if f == file_path:
                    continue
                name_lower = f.name.lower()
                
                if f.suffix == '.sdc':
                    self.sdc_files.append(f)
                elif f.suffix == '.vcd':
                    self.vcd_files.append(f)
                elif f.suffix == '.v' and any(
                    p in name_lower for p in ['_tb', '_test', 'testbench', 'tb_']
                ):
                    self.testbench_files.append(f)
    
    def get_primary_sdc(self):
        return None
    
    def get_primary_vcd(self):
        return None


class _MinimalEnriched:
    """
    Fallback enriched object when DesignEnricher fails.
    Provides enough structure for UnifiedDatabase to construct
    without crashing. Agents will get empty results but won't crash.
    
    CRITICAL: Agents access .db and .fsms through unified_db.enriched,
    so these MUST exist here.
    """
    
    def __init__(self, design_db=None):
        self.signals = {}
        self.modules = {}
        self.paths = []
        self.db = design_db   # Agents access unified_db.enriched.db
        self.fsms = []        # Agents access unified_db.enriched.fsms
        self.sdc = None
        self.vcd = None
        self.tools = None
        self.metrics = None
        
        # Populate from design_db if available
        if design_db:
            try:
                from design_enricher import EnrichedSignal, EnrichedModule
                
                # Copy FSMs from design_db
                if hasattr(design_db, 'fsms'):
                    self.fsms = design_db.fsms
                
                for mod_name, mod in design_db.modules.items():
                    self.modules[mod_name] = EnrichedModule(name=mod_name)
                    for sig_name, sig_info in getattr(mod, 'signals', {}).items():
                        full_path = f"{mod_name}.{sig_name}"
                        self.signals[full_path] = EnrichedSignal(
                            name=sig_name,
                            full_path=full_path,
                            module=mod_name,
                            width=getattr(sig_info, 'width', 1),
                            signal_type=getattr(sig_info, 'signal_type', 'wire'),
                            is_port=getattr(sig_info, 'is_port', False),
                            port_direction=getattr(sig_info, 'port_direction', None),
                        )
            except Exception:
                pass  # Truly minimal — empty dicts are fine


class _MinimalSDC:
    """Generated SDC when only target frequency is known."""
    
    def __init__(self, freq_mhz: float):
        period_ns = 1000.0 / freq_mhz
        self.clocks = {
            'clk': type('ClockDef', (), {
                'name': 'clk',
                'period': period_ns,
                'frequency_mhz': freq_mhz,
            })()
        }
        self.input_delays = []
        self.output_delays = []
        self.false_paths = []
        self.multicycle_paths = []
        self.clock_groups = []


# ═══════════════════════════════════════════════════════════════════════════
# CONVENIENCE FUNCTION - What agents call
# ═══════════════════════════════════════════════════════════════════════════

def build_foundation(project_path,
                    target_frequency_mhz: Optional[float] = None,
                    run_tools: bool = True,
                    verbose: bool = True) -> UnifiedDatabase:
    """
    Build complete foundation — THE method agents use.
    
    Args:
        project_path: Path to project directory or Verilog file
        target_frequency_mhz: Optional target frequency
        run_tools: Run EDA tools if available
        verbose: Print progress
    
    Returns:
        UnifiedDatabase ready for any agent
    
    Example:
        db = build_foundation("./my_design")
        signals = db.get_all_signals()
        crossings = db.get_cdc_crossings()
    """
    orchestrator = FoundationOrchestrator(verbose=verbose)
    return orchestrator.build_foundation(
        project_path,
        target_frequency_mhz=target_frequency_mhz,
        run_tools=run_tools
    )


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        db = build_foundation(sys.argv[1])
        print(db.get_summary())
    else:
        print("Usage: python foundation_orchestrator.py <design.v or project_dir>")
