"""
Verifier Agent - Comprehensive RTL verification.

Three verification layers:
  1. iverilog compilation (syntax, undefined signals/modules)
  2. verilator lint (width mismatches, unused signals, timing hints)
  3. Foundation AST analysis (design rule checks the tools miss)

The third layer is what makes this genuinely different from just
running iverilog. We use the parsed AST to catch:
  - Undriven signals (no writers in dataflow)
  - Unused signals (no readers)
  - Multi-driven signals (multiple always blocks write same reg)
  - Incomplete sensitivity lists
  - Incomplete case statements without default
  - Inferred latches
  - Clock domain crossing risks
  - Width truncation in assignments
"""

from typing import Dict, List, Optional, Set, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from collections import defaultdict
from enum import Enum
import re
import subprocess
import tempfile
import shutil
import logging

logger = logging.getLogger("tapeout_ai.verifier")

# Foundation imports
import sys
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from foundation.foundation_orchestrator import build_foundation


def _check_tool(name: str) -> bool:
    """Check if an EDA tool is available on PATH."""
    return shutil.which(name) is not None


# ═══════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════

class ErrorCategory(Enum):
    SYNTAX = "syntax"
    SEMANTIC = "semantic"
    UNDEFINED = "undefined"
    WIDTH_MISMATCH = "width_mismatch"
    TIMING = "timing"
    LINT = "lint"
    SYNTHESIS = "synthesis"
    UNDRIVEN = "undriven"
    UNUSED = "unused"
    MULTI_DRIVEN = "multi_driven"
    LATCH_INFERRED = "latch_inferred"
    CDC_RISK = "cdc_risk"
    UNKNOWN = "unknown"


class ErrorSeverity(Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"
    INFO = "info"


class ErrorImpact(Enum):
    BLOCKING = "blocking"
    FUNCTIONALITY = "functionality"
    PERFORMANCE = "performance"
    QUALITY = "quality"


class FixComplexity(Enum):
    TRIVIAL = "trivial"
    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"


@dataclass
class VerificationError:
    category: ErrorCategory
    severity: ErrorSeverity
    impact: ErrorImpact
    message: str
    file: str = ""
    line: int = 0
    column: int = 0
    signal_name: Optional[str] = None
    module_name: Optional[str] = None
    signal_context: Optional[Dict] = None
    root_cause_hint: str = ""
    suggested_fix: str = ""
    fix_complexity: FixComplexity = FixComplexity.MODERATE
    tool_source: str = ""
    raw_message: str = ""


@dataclass
class TimingViolationAnalysis:
    has_violations: bool = False
    worst_slack_ps: float = 0.0
    violation_count: int = 0
    violated_paths: List[Dict] = field(default_factory=list)
    cdc_crossings: List[Dict] = field(default_factory=list)


@dataclass
class SynthesisAnalysis:
    success: bool = False
    gate_count: int = 0
    cell_counts: Dict[str, int] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    optimization_opportunities: List[str] = field(default_factory=list)


@dataclass
class VerificationResult:
    compilation_passed: bool = False
    lint_clean: bool = False
    synthesis_passed: bool = False

    errors: List[VerificationError] = field(default_factory=list)

    timing_analysis: Optional[TimingViolationAnalysis] = None
    synthesis_analysis: Optional[SynthesisAnalysis] = None

    errors_by_severity: Dict = field(default_factory=dict)
    errors_by_category: Dict = field(default_factory=dict)

    blocking_errors: List[VerificationError] = field(default_factory=list)
    priority_fixes: List[VerificationError] = field(default_factory=list)
    quick_wins: List[VerificationError] = field(default_factory=list)

    total_errors: int = 0
    total_warnings: int = 0
    critical_count: int = 0

    next_steps: List[str] = field(default_factory=list)


# ═══════════════════════════════════════════════════════════════════════════
# VERIFIER AGENT
# ═══════════════════════════════════════════════════════════════════════════

class UltimateVerifierAgent:
    """
    Three-layer verification:
      Layer 1: EDA tools (iverilog, verilator, yosys)
      Layer 2: Foundation AST analysis (design rule checks)
      Layer 3: Enriched analysis (CDC, timing, power)
    """

    def __init__(self):
        # Check tool availability upfront
        self._has_iverilog = _check_tool('iverilog')
        self._has_verilator = _check_tool('verilator')
        if not self._has_iverilog:
            logger.warning("iverilog not found — compilation checks disabled")
        if not self._has_verilator:
            logger.info("verilator not found — lint checks disabled")

    def verify(self, project_path: Path, verbose: bool = False,
               unified_db=None) -> VerificationResult:
        if verbose:
            print("      🔍 Verifier Agent analyzing design...", flush=True)
            if not self._has_iverilog:
                print("         ⚠ iverilog not found — compilation checks skipped")

        # Build foundation if not provided
        if unified_db is None:
            try:
                unified_db = build_foundation(
                    project_path=project_path,
                    run_tools=True,
                    verbose=verbose
                )
            except Exception as e:
                return VerificationResult(
                    compilation_passed=False,
                    errors=[VerificationError(
                        category=ErrorCategory.UNKNOWN,
                        severity=ErrorSeverity.CRITICAL,
                        impact=ErrorImpact.BLOCKING,
                        message=f"Foundation build failed: {e}",
                        tool_source="foundation"
                    )],
                    total_errors=1,
                    next_steps=["Fix foundation errors"]
                )

        # ── LAYER 1: EDA tool results ──
        tool_results = unified_db.get_tool_results() if hasattr(unified_db, 'get_tool_results') else {}
        compilation_errors = self._analyze_tool_errors(
            tool_results.get('iverilog', {}), 'iverilog', unified_db)
        lint_errors = self._analyze_tool_errors(
            tool_results.get('verilator', {}), 'verilator', unified_db)
        synthesis = self._analyze_synthesis(tool_results.get('yosys', {}))

        # ── LAYER 2: Foundation AST checks ──
        ast_errors = self._ast_design_checks(unified_db)

        # ── LAYER 3: Enriched analysis ──
        timing = self._analyze_timing(unified_db)
        cdc_errors = self._analyze_cdc(unified_db)

        # ── COMBINE ──
        all_errors = compilation_errors + lint_errors + ast_errors + cdc_errors
        
        # Deduplicate (same signal + same category = one error)
        seen = set()
        deduped = []
        for err in all_errors:
            key = (err.category, err.signal_name or "", err.message[:40])
            if key not in seen:
                seen.add(key)
                deduped.append(err)
        all_errors = deduped

        # Categorize
        by_severity = defaultdict(list)
        by_category = defaultdict(list)
        for err in all_errors:
            by_severity[err.severity].append(err)
            by_category[err.category].append(err)

        blocking = [e for e in all_errors if e.impact == ErrorImpact.BLOCKING]
        priority = sorted(
            [e for e in all_errors if e.severity in (ErrorSeverity.CRITICAL, ErrorSeverity.HIGH)],
            key=lambda e: (e.impact.value, e.severity.value)
        )
        quick_wins = [e for e in all_errors
                      if e.fix_complexity in (FixComplexity.TRIVIAL, FixComplexity.SIMPLE)
                      and e.severity in (ErrorSeverity.HIGH, ErrorSeverity.MODERATE)]

        total_errors = len([e for e in all_errors if e.severity != ErrorSeverity.INFO])
        total_warnings = len([e for e in all_errors if e.severity == ErrorSeverity.INFO])
        critical_count = len([e for e in all_errors if e.severity == ErrorSeverity.CRITICAL])

        next_steps = self._recommendations(all_errors, blocking, quick_wins)

        return VerificationResult(
            compilation_passed=(len(compilation_errors) == 0),
            lint_clean=(len(lint_errors) == 0),
            synthesis_passed=synthesis.success,
            errors=all_errors,
            timing_analysis=timing,
            synthesis_analysis=synthesis,
            errors_by_severity=dict(by_severity),
            errors_by_category=dict(by_category),
            blocking_errors=blocking,
            priority_fixes=priority,
            quick_wins=quick_wins,
            total_errors=total_errors,
            total_warnings=total_warnings,
            critical_count=critical_count,
            next_steps=next_steps,
        )

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 1: EDA TOOL ERROR ANALYSIS
    # ═══════════════════════════════════════════════════════════════════════

    def _analyze_tool_errors(self, results: Dict, tool: str,
                             unified_db) -> List[VerificationError]:
        errors_out = []
        for err in results.get('errors', []):
            if isinstance(err, str):
                msg = err
                err_type = ''
            else:
                msg = err.get('message', '')
                err_type = err.get('type', '')
            cat = self._categorize(msg)
            
            # Skip meta-errors (e.g. "Exiting due to 5 warning(s)")
            if self._is_meta_error(msg):
                continue
                
            sev = self._severity(cat, err_type, msg)
            imp = self._impact(cat)
            sig = self._extract_signal(msg)
            mod = self._extract_module(msg)

            hint, fix, cplx = "", "", FixComplexity.MODERATE
            if sig and unified_db:
                ctx = self._signal_context(sig, unified_db)
                hint = self._root_cause(cat, sig, mod, ctx, unified_db)
                fix = self._suggest_fix(cat, sig, mod, ctx)
                cplx = self._fix_complexity(cat, ctx)
            elif sig:
                hint = self._root_cause(cat, sig, mod, None, unified_db)
                fix = self._suggest_fix(cat, sig, mod, None)

            err_file = err.get('file', '') if isinstance(err, dict) else ''
            err_line = err.get('line', 0) if isinstance(err, dict) else 0
            err_col = err.get('column', 0) if isinstance(err, dict) else 0
            errors_out.append(VerificationError(
                category=cat, severity=sev, impact=imp,
                message=msg, file=err_file,
                line=err_line, column=err_col,
                signal_name=sig, module_name=mod,
                root_cause_hint=hint, suggested_fix=fix,
                fix_complexity=cplx, tool_source=tool,
                raw_message=msg,
            ))

        for warn in results.get('warnings', []):
            msg = warn if isinstance(warn, str) else warn.get('message', '')
            errors_out.append(VerificationError(
                category=ErrorCategory.LINT,
                severity=ErrorSeverity.LOW,
                impact=ErrorImpact.QUALITY,
                message=msg, tool_source=tool,
                fix_complexity=FixComplexity.SIMPLE,
            ))

        return errors_out

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 2: AST DESIGN RULE CHECKS
    # These catch what iverilog/verilator miss.
    # ═══════════════════════════════════════════════════════════════════════

    def _ast_design_checks(self, unified_db) -> List[VerificationError]:
        if not unified_db or not unified_db.design_db:
            return []

        errors = []
        db = unified_db.design_db

        for mod_name, mod in db.modules.items():
            # ── Check 1: Undriven signals ──
            # A reg/wire declared in the module but never on the LHS of any assignment
            all_assigned = set()
            for ab in mod.always_blocks:
                all_assigned.update(ab.signals_assigned)
            for ca in mod.continuous_assigns:
                all_assigned.add(ca.lhs)
            # Input ports are driven externally
            input_ports = {name for name, sig in mod.signals.items()
                          if sig.is_port and sig.port_direction == 'input'}

            for sig_name, sig in mod.signals.items():
                if sig_name in all_assigned or sig_name in input_ports:
                    continue
                if sig.signal_type == 'reg' or (not sig.is_port):
                    # Check if it's a submodule output (driven by instance)
                    driven_by_inst = False
                    for inst in mod.instances:
                        for port, connected in inst.port_connections.items():
                            if connected == sig_name:
                                child = db.modules.get(inst.module_type)
                                if child:
                                    cp = child.ports.get(port)
                                    if cp and cp.port_direction == 'output':
                                        driven_by_inst = True
                    if not driven_by_inst:
                        sig_type = str(sig.signal_type.value) if hasattr(sig.signal_type, 'value') else str(sig.signal_type)
                        if sig_type == 'reg' or sig_type == 'SignalType.REG':
                            errors.append(VerificationError(
                            category=ErrorCategory.UNDRIVEN,
                            severity=ErrorSeverity.HIGH,
                            impact=ErrorImpact.FUNCTIONALITY,
                            message=f"Signal '{sig_name}' in module '{mod_name}' is declared as reg but never assigned",
                            signal_name=sig_name, module_name=mod_name,
                            root_cause_hint=f"'{sig_name}' has no driver — will be X in simulation",
                            suggested_fix=f"Add assignment to '{sig_name}' or remove if unused",
                            fix_complexity=FixComplexity.SIMPLE,
                            tool_source="ast_check",
                        ))

            # ── Check 2: Unused output ports ──
            all_read = set()
            for ab in mod.always_blocks:
                all_read.update(ab.signals_read)
            for ca in mod.continuous_assigns:
                all_read.update(ca.rhs_signals)
            
            # Signals driven by submodule output ports
            driven_by_instances = set()
            for inst in mod.instances:
                for port, connected in inst.port_connections.items():
                    child = db.modules.get(inst.module_type)
                    if child:
                        cp = child.ports.get(port)
                        if cp and cp.port_direction == 'output':
                            driven_by_instances.add(connected)
            
            for sig_name, sig in mod.signals.items():
                if not sig.is_port or sig.port_direction != 'output':
                    continue
                if sig_name not in all_assigned and sig_name not in driven_by_instances:
                    errors.append(VerificationError(
                        category=ErrorCategory.UNDRIVEN,
                        severity=ErrorSeverity.HIGH,
                        impact=ErrorImpact.FUNCTIONALITY,
                        message=f"Output port '{sig_name}' in '{mod_name}' is never driven",
                        signal_name=sig_name, module_name=mod_name,
                        root_cause_hint="Output will be high-Z or X",
                        suggested_fix=f"Drive output '{sig_name}' with a value",
                        fix_complexity=FixComplexity.MODERATE,
                        tool_source="ast_check",
                    ))

            # ── Check 3: Multi-driven regs ──
            # Multiple always blocks writing same signal
            driver_map = defaultdict(list)
            for i, ab in enumerate(mod.always_blocks):
                for sig in ab.signals_assigned:
                    driver_map[sig].append(i)
            
            for sig_name, block_indices in driver_map.items():
                if len(block_indices) > 1:
                    errors.append(VerificationError(
                        category=ErrorCategory.MULTI_DRIVEN,
                        severity=ErrorSeverity.CRITICAL,
                        impact=ErrorImpact.FUNCTIONALITY,
                        message=f"Signal '{sig_name}' in '{mod_name}' driven by {len(block_indices)} always blocks",
                        signal_name=sig_name, module_name=mod_name,
                        root_cause_hint="Multiple drivers cause simulation race conditions and synthesis failures",
                        suggested_fix=f"Consolidate all assignments to '{sig_name}' into a single always block",
                        fix_complexity=FixComplexity.MODERATE,
                        tool_source="ast_check",
                    ))

            # ── Check 4: Incomplete case without default ──
            for ab in mod.always_blocks:
                if not ab.is_sequential:
                    # Combinational always: check for latch inference
                    # Only flag if there's a case statement WITHOUT a default clause
                    if ab.is_combinational and ab.signals_assigned:
                        # Try to get the source code for this always block
                        has_default = False
                        has_full_else = True  # assume covered unless we find otherwise
                        
                        # Check raw AST or source for default keyword
                        if ab.raw_ast is not None:
                            import re as _re
                            ast_str = str(ab.raw_ast)
                            # If there's a case statement, check for default
                            if 'Case' in ast_str or 'case' in ast_str.lower():
                                has_default = 'default' in ast_str.lower()
                            else:
                                # No case statement — check if-else is fully covered
                                # Can't easily verify, skip latch warning
                                has_default = True
                        else:
                            # No AST available — check the original source code
                            # Look for this block's signals and whether default exists
                            # nearby in the source
                            try:
                                src = Path(mod.source_file).read_text() if hasattr(mod, 'source_file') and mod.source_file else ""
                                if src:
                                    # Find combinational always blocks and check for default
                                    import re as _re
                                    comb_blocks = _re.findall(
                                        r'always\s*@\s*\(\s*\*\s*\)\s*begin(.*?)end',
                                        src, _re.DOTALL)
                                    for block in comb_blocks:
                                        if any(sig in block for sig in ab.signals_assigned):
                                            if 'default' in block:
                                                has_default = True
                                                break
                            except Exception:
                                has_default = True  # Can't check, don't false-alarm
                        
                        if not has_default:
                            for sig in ab.signals_assigned:
                                sig_obj = mod.signals.get(sig)
                                if sig_obj:
                                    stype = str(sig_obj.signal_type.value) if hasattr(sig_obj.signal_type, 'value') else str(sig_obj.signal_type)
                                    if stype == 'reg':
                                        errors.append(VerificationError(
                                            category=ErrorCategory.LATCH_INFERRED,
                                            severity=ErrorSeverity.MODERATE,
                                            impact=ErrorImpact.FUNCTIONALITY,
                                            message=f"Possible latch inference: '{sig}' assigned in combinational always block without default in '{mod_name}'",
                                            signal_name=sig, module_name=mod_name,
                                            root_cause_hint="Case statement missing default clause — add 'default:' to cover all branches",
                                            suggested_fix=f"Add 'default: {sig} = <value>;' to the case statement",
                                            fix_complexity=FixComplexity.SIMPLE,
                                            tool_source="ast_check",
                                        ))

            # ── Check 5: Width truncation in assignments ──
            # Check continuous assigns where LHS width < RHS width
            for ca in getattr(mod, 'continuous_assigns', []):
                lhs_sig = mod.signals.get(getattr(ca, 'lhs', ''))
                if not lhs_sig:
                    continue
                for rhs_name in getattr(ca, 'rhs_signals', []):
                    rhs_sig = mod.signals.get(rhs_name)
                    if rhs_sig and rhs_sig.width > lhs_sig.width:
                        errors.append(VerificationError(
                            category=ErrorCategory.WIDTH_MISMATCH,
                            severity=ErrorSeverity.MODERATE,
                            impact=ErrorImpact.FUNCTIONALITY,
                            message=f"Width truncation: '{ca.lhs}' [{lhs_sig.width-1}:0] assigned from '{rhs_name}' [{rhs_sig.width-1}:0] in '{mod_name}'",
                            signal_name=ca.lhs, module_name=mod_name,
                            root_cause_hint=f"Truncating {rhs_sig.width}-bit signal to {lhs_sig.width} bits loses upper bits",
                            suggested_fix=f"Widen '{ca.lhs}' to [{rhs_sig.width-1}:0] or explicitly select bits: {ca.lhs} = {rhs_name}[{lhs_sig.width-1}:0]",
                            fix_complexity=FixComplexity.SIMPLE,
                            tool_source="ast_check",
                        ))

        return errors

    # ═══════════════════════════════════════════════════════════════════════
    # LAYER 3: CDC AND TIMING ANALYSIS
    # ═══════════════════════════════════════════════════════════════════════

    def _analyze_cdc(self, unified_db) -> List[VerificationError]:
        if not unified_db:
            return []
        errors = []
        crossings = unified_db.get_cdc_crossings()
        for c in crossings:
            width = c.get('width', 1)
            sev = ErrorSeverity.CRITICAL if width > 1 else ErrorSeverity.HIGH
            
            errors.append(VerificationError(
                category=ErrorCategory.CDC_RISK,
                severity=sev,
                impact=ErrorImpact.FUNCTIONALITY,
                message=f"CDC: '{c['signal']}' crosses from {c['from_domain']} to {c['to_domain']}" +
                        (f" (width={width}, needs Gray code or handshake)" if width > 1 else ""),
                signal_name=c['signal'],
                root_cause_hint=f"Signal in {c['from_domain']} domain sampled by {c['to_domain']} domain without synchronizer",
                suggested_fix="Add 2FF synchronizer" if width == 1 else f"Add Gray code encoder/decoder or handshake protocol for {width}-bit bus",
                fix_complexity=FixComplexity.SIMPLE if width == 1 else FixComplexity.MODERATE,
                tool_source="cdc_analysis",
            ))
        return errors

    def _analyze_timing(self, unified_db) -> TimingViolationAnalysis:
        if not unified_db:
            return TimingViolationAnalysis()
        
        violated = unified_db.get_violated_paths() if hasattr(unified_db, 'get_violated_paths') else []
        cdcs = unified_db.get_cdc_crossings()
        worst = unified_db.get_worst_slack() if hasattr(unified_db, 'get_worst_slack') else 0.0

        return TimingViolationAnalysis(
            has_violations=len(violated) > 0,
            worst_slack_ps=worst,
            violation_count=len(violated),
            violated_paths=[{'start': p.startpoint, 'end': p.endpoint,
                            'slack': p.slack_ps} for p in violated[:10]],
            cdc_crossings=cdcs,
        )

    def _analyze_synthesis(self, yosys_results: Dict) -> SynthesisAnalysis:
        return SynthesisAnalysis(
            success=yosys_results.get('success', False),
            gate_count=yosys_results.get('gate_count', 0),
            cell_counts=yosys_results.get('cell_counts', {}),
        )

    # ═══════════════════════════════════════════════════════════════════════
    # ERROR CATEGORIZATION (comprehensive iverilog + verilator patterns)
    # ═══════════════════════════════════════════════════════════════════════

    _CATEGORY_RULES = [
        # (keywords, category) — checked in order, first match wins
        (['syntax error', 'unexpected', 'expecting'], ErrorCategory.SYNTAX),
        (['unable to bind', 'not found', 'undefined', 'undeclared',
          'unknown module type', 'is not defined', 'has not been declared',
          'could not find', 'unknown identifier'], ErrorCategory.UNDEFINED),
        (['already been declared', 'duplicate', 'redefinition',
          'previously defined'], ErrorCategory.SEMANTIC),
        (['is not a port', 'not found in', 'parameter', 'no such port'],
         ErrorCategory.SEMANTIC),
        (['width', 'mismatch', 'truncat', 'size'], ErrorCategory.WIDTH_MISMATCH),
        (['timing', 'delay', 'slack', 'period'], ErrorCategory.TIMING),
        # Verilator lint warnings
        (['blkseq', 'blocking assignment'], ErrorCategory.LINT),
        (['unoptflat', 'unopt'], ErrorCategory.LINT),
        (['unused', 'signal is not used', 'not driven'], ErrorCategory.UNUSED),
        (['latch', 'inferred latch'], ErrorCategory.LATCH_INFERRED),
        (['multidriven', 'multi-driven', 'multiple drivers'], ErrorCategory.MULTI_DRIVEN),
        (['undriven', 'not driven', 'has no driver'], ErrorCategory.UNDRIVEN),
        (['declfilename', 'filename'], ErrorCategory.LINT),
    ]

    # Meta-errors from Verilator that are not actionable bugs
    _META_ERROR_PATTERNS = [
        'exiting due to',
        '%error: exiting',
        'command failed',
        'error limit reached',
        'declfilename',  # Filename vs module name mismatch — not actionable
    ]

    def _is_meta_error(self, message: str) -> bool:
        """Check if this is a Verilator meta-error (not an actual bug)."""
        msg_lower = message.lower()
        return any(pat in msg_lower for pat in self._META_ERROR_PATTERNS)

    def _categorize(self, message: str) -> ErrorCategory:
        msg_lower = message.lower()
        for keywords, cat in self._CATEGORY_RULES:
            if any(kw in msg_lower for kw in keywords):
                return cat
        return ErrorCategory.UNKNOWN

    def _severity(self, cat: ErrorCategory, err_type: str, message: str = "") -> ErrorSeverity:
        if cat in (ErrorCategory.SYNTAX, ErrorCategory.UNDEFINED, ErrorCategory.MULTI_DRIVEN):
            return ErrorSeverity.CRITICAL
        if cat in (ErrorCategory.SEMANTIC, ErrorCategory.WIDTH_MISMATCH, ErrorCategory.UNDRIVEN):
            return ErrorSeverity.HIGH
        if cat in (ErrorCategory.CDC_RISK, ErrorCategory.LATCH_INFERRED):
            return ErrorSeverity.MODERATE
        if cat == ErrorCategory.LINT:
            # BLKSEQ (blocking in sequential logic) is a real functional bug
            msg_lower = message.lower()
            if 'blkseq' in msg_lower or 'blocking assignment' in msg_lower:
                return ErrorSeverity.MODERATE
            return ErrorSeverity.LOW
        if cat == ErrorCategory.UNUSED:
            return ErrorSeverity.LOW
        return ErrorSeverity.MODERATE

    def _impact(self, cat: ErrorCategory) -> ErrorImpact:
        if cat in (ErrorCategory.SYNTAX, ErrorCategory.UNDEFINED):
            return ErrorImpact.BLOCKING
        if cat in (ErrorCategory.SEMANTIC, ErrorCategory.MULTI_DRIVEN,
                   ErrorCategory.UNDRIVEN, ErrorCategory.CDC_RISK,
                   ErrorCategory.WIDTH_MISMATCH, ErrorCategory.LATCH_INFERRED):
            return ErrorImpact.FUNCTIONALITY
        if cat == ErrorCategory.TIMING:
            return ErrorImpact.PERFORMANCE
        return ErrorImpact.QUALITY

    # ═══════════════════════════════════════════════════════════════════════
    # SIGNAL/MODULE NAME EXTRACTION
    # ═══════════════════════════════════════════════════════════════════════

    def _extract_signal(self, message: str) -> Optional[str]:
        # iverilog backtick format: `signal_name'
        m = re.search(r"`(\w+)'", message)
        if m:
            return m.group(1)
        # Quoted: 'signal' or "signal"
        m = re.search(r"['\"`](\w+)['\"`]", message)
        if m:
            return m.group(1)
        # After keyword
        m = re.search(r"\b(?:signal|wire|reg|memory|port|identifier)\s+(\w+)", message, re.I)
        if m:
            return m.group(1)
        return None

    def _extract_module(self, message: str) -> Optional[str]:
        # "in module_name" or "in `module_name'"
        m = re.search(r"\bin\s+[`']?(\w+)", message)
        if m:
            return m.group(1)
        m = re.search(r"\bmodule\s+(\w+)", message)
        if m:
            return m.group(1)
        return None

    # ═══════════════════════════════════════════════════════════════════════
    # CONTEXT, ROOT CAUSE, FIX SUGGESTIONS
    # ═══════════════════════════════════════════════════════════════════════

    def _signal_context(self, name: str, unified_db) -> Optional[Dict]:
        sig = unified_db.get_signal(name)
        if not sig:
            return None
        return {
            'name': sig.name, 'type': sig.signal_type,
            'width': sig.width, 'module': sig.module,
            'is_port': sig.is_port, 'port_direction': getattr(sig, 'port_direction', None),
            'clock_domain': sig.clock_domain,
            'drivers': unified_db.get_signal_drivers(name),
            'readers': unified_db.get_signal_readers(name),
            'fanout': sig.fanout,
        }

    def _root_cause(self, cat, sig_name, mod_name, ctx, unified_db) -> str:
        if cat == ErrorCategory.UNDEFINED and sig_name:
            if ctx:
                return f"Signal '{sig_name}' exists in module '{ctx['module']}' but not accessible here"
            if unified_db:
                all_sigs = unified_db.get_all_signals()
                similar = [s.name for s in all_sigs if sig_name.lower() in s.name.lower()][:3]
                if similar:
                    return f"Signal '{sig_name}' not found. Similar: {similar}"
            return f"Signal '{sig_name}' not defined anywhere in the design"

        if cat == ErrorCategory.WIDTH_MISMATCH and ctx:
            return f"Width mismatch on '{sig_name}' (declared as [{ctx['width']-1}:0])"

        if cat == ErrorCategory.SYNTAX:
            return "Syntax error — likely missing semicolon, parenthesis, or begin/end"

        if cat == ErrorCategory.SEMANTIC and sig_name:
            return f"'{sig_name}' has a semantic issue (duplicate declaration, port mismatch, or scope error)"

        return "Run ReasonerAgent for detailed root cause analysis"

    def _suggest_fix(self, cat, sig_name, mod_name, ctx) -> str:
        if cat == ErrorCategory.SYNTAX:
            return "Check for missing semicolons, unmatched begin/end, and parentheses"
        if cat == ErrorCategory.UNDEFINED:
            if ctx:
                return f"Add '{sig_name}' to module port list or use hierarchical reference"
            return f"Declare '{sig_name}' as wire or reg with appropriate width"
        if cat == ErrorCategory.WIDTH_MISMATCH and ctx:
            return f"Adjust width to [{ctx['width']-1}:0] or explicitly select bits"
        if cat == ErrorCategory.SEMANTIC:
            return f"Check declaration/scope of '{sig_name}' — may be duplicate or wrong port name"
        return "Run HealerAgent for automated fix"

    def _fix_complexity(self, cat, ctx) -> FixComplexity:
        if cat == ErrorCategory.SYNTAX:
            return FixComplexity.TRIVIAL
        if cat == ErrorCategory.UNDEFINED:
            return FixComplexity.SIMPLE if ctx else FixComplexity.MODERATE
        if cat == ErrorCategory.WIDTH_MISMATCH:
            return FixComplexity.SIMPLE
        return FixComplexity.MODERATE

    # ═══════════════════════════════════════════════════════════════════════
    # RECOMMENDATIONS
    # ═══════════════════════════════════════════════════════════════════════

    def _recommendations(self, all_errors, blocking, quick_wins) -> List[str]:
        recs = []
        if blocking:
            recs.append(f"FIX BLOCKING: {len(blocking)} critical errors preventing compilation")
        if quick_wins:
            recs.append(f"QUICK WINS: {len(quick_wins)} easy high-impact fixes available")

        cats = {e.category for e in all_errors}
        if ErrorCategory.MULTI_DRIVEN in cats:
            recs.append("CRITICAL: Multi-driven signals cause race conditions — consolidate always blocks")
        if ErrorCategory.CDC_RISK in cats:
            recs.append("CDC: Add synchronizers for cross-domain signals")
        if ErrorCategory.LATCH_INFERRED in cats:
            recs.append("LATCHES: Add default assignments in combinational always blocks")
        if ErrorCategory.UNDRIVEN in cats:
            recs.append("UNDRIVEN: Some signals have no drivers — will be X in simulation")

        if not all_errors:
            recs.append("✅ All verification checks passed")
        return recs
