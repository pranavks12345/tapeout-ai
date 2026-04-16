"""
Design Database - Pyverilog Full-Stack Analysis

Uses three levels of pyverilog analysis:
  1. AST Parser    - Module/port/signal/always block structure
  2. Dataflow      - Signal dependency equations, constant resolution
  3. Controlflow   - FSM detection with states and transitions

Also provides regex fallback when pyverilog is not available.
"""

from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple, Any
from dataclasses import dataclass, field
from collections import defaultdict
from enum import Enum
import re
import sys
import os
import logging

# Suppress Pyverilog/PLY parser noise (LALR table generation, shift/reduce conflicts)
for _logger_name in ['pyverilog', 'pyverilog.vparser', 'pyverilog.vparser.parser',
                      'pyverilog.vparser.lexer', 'ply', 'ply.yacc', 'ply.lex']:
    logging.getLogger(_logger_name).setLevel(logging.ERROR)
# Also suppress the "Generating LALR tables" print from PLY
import io as _io
_ply_stderr = _io.StringIO()  # will be used below

# Pyverilog full stack
HAS_PYVERILOG = False
HAS_PYVERILOG_DATAFLOW = False
HAS_CONTROLFLOW = False

try:
    from pyverilog.vparser.parser import parse as pyverilog_parse
    from pyverilog.vparser.ast import (
        Source, Description, ModuleDef, Paramlist, Portlist, Port, Ioport,
        Input, Output, Inout, Wire, Reg, Integer, Real, Genvar,
        Decl, Parameter, Localparam, Always, Assign, Initial,
        InstanceList, Instance, ParamArg, PortArg,
        Sens, SensList,
        IfStatement, CaseStatement, Case, Block, ForStatement,
        WhileStatement, SingleStatement,
        NonblockingSubstitution, BlockingSubstitution,
        Lvalue, Rvalue, Identifier, IntConst, FloatConst, StringConst,
        Partselect, Pointer, Repeat, Concat, LConcat,
        UnaryOperator, Operator, Plus, Minus, Times,
        Eq, NotEq, And, Or, Xor, Land, Lor, Cond,
        Width, Length,
        SystemCall, FunctionCall, Task, Function,
    )
    HAS_PYVERILOG = True
except ImportError:
    pass

try:
    from pyverilog.dataflow.dataflow_analyzer import VerilogDataflowAnalyzer
    from pyverilog.dataflow.optimizer import VerilogDataflowOptimizer
    from pyverilog.dataflow.dataflow import (
        DFTerminal, DFBranch, DFOperator, DFIntConst, DFFloatConst,
        DFConcat, DFPartselect, DFPointer, DFUndefined,
    )
    HAS_PYVERILOG_DATAFLOW = True
except ImportError:
    pass

try:
    from pyverilog.controlflow.controlflow_analyzer import VerilogControlflowAnalyzer
    HAS_CONTROLFLOW = True
except ImportError:
    pass

try:
    import networkx as nx
    HAS_NETWORKX = True
except ImportError:
    HAS_NETWORKX = False


# ═══════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════

class SignalType(Enum):
    WIRE = "wire"
    REG = "reg"
    INPUT = "input"
    OUTPUT = "output"
    INOUT = "inout"
    PARAMETER = "parameter"
    LOCALPARAM = "localparam"
    INTEGER = "integer"
    GENVAR = "genvar"


@dataclass
class Signal:
    name: str
    signal_type: SignalType
    width: int = 1
    msb: int = 0
    lsb: int = 0
    is_port: bool = False
    port_direction: Optional[str] = None
    is_signed: bool = False
    module: str = ""
    line_number: int = 0


@dataclass
class AlwaysBlock:
    sensitivity_list: List[str] = field(default_factory=list)
    sensitivity_edges: Dict[str, str] = field(default_factory=dict)
    clock_signal: Optional[str] = None
    reset_signal: Optional[str] = None
    reset_is_async: bool = False
    reset_is_active_low: bool = False
    is_combinational: bool = False
    is_sequential: bool = False
    is_latched: bool = False
    signals_assigned: List[str] = field(default_factory=list)
    signals_read: List[str] = field(default_factory=list)
    line_number: int = 0
    raw_ast: Any = None


@dataclass
class ModuleInstance:
    name: str
    module_type: str
    port_connections: Dict[str, str] = field(default_factory=dict)
    parameter_values: Dict[str, Any] = field(default_factory=dict)
    line_number: int = 0


@dataclass
class ContinuousAssign:
    lhs: str
    rhs_signals: List[str] = field(default_factory=list)
    line_number: int = 0


@dataclass
class FSMState:
    name: str
    value: Any = None


@dataclass
class FSMTransition:
    from_state: Any
    to_state: Any
    condition: Optional[str] = None


@dataclass
class FSM:
    state_signal: str
    module: str
    states: List[FSMState] = field(default_factory=list)
    transitions: List[FSMTransition] = field(default_factory=list)
    encoding: str = "unknown"
    num_states: int = 0
    detection_method: str = "unknown"


@dataclass
class Module:
    name: str
    file_path: Optional[Path] = None
    line_number: int = 0
    ports: Dict[str, Signal] = field(default_factory=dict)
    signals: Dict[str, Signal] = field(default_factory=dict)
    parameters: Dict[str, Any] = field(default_factory=dict)
    localparams: Dict[str, Any] = field(default_factory=dict)
    always_blocks: List[AlwaysBlock] = field(default_factory=list)
    instances: List[ModuleInstance] = field(default_factory=list)
    continuous_assigns: List[ContinuousAssign] = field(default_factory=list)
    fsms: List[FSM] = field(default_factory=list)
    parent_module: Optional[str] = None
    child_modules: List[str] = field(default_factory=list)


@dataclass
class DataflowBinding:
    signal: str
    tree: Any = None
    source_signals: Set[str] = field(default_factory=set)
    condition_signals: Set[str] = field(default_factory=set)


@dataclass
class ClockDomain:
    clock_name: str
    signals: Set[str] = field(default_factory=set)
    frequency_mhz: Optional[float] = None
    edge: str = "posedge"


# ═══════════════════════════════════════════════════════════════════════════
# DESIGN DATABASE
# ═══════════════════════════════════════════════════════════════════════════

class DesignDatabase:
    """
    Complete design analysis using pyverilog's full stack.
    
    Level 1 (AST):        Modules, ports, signals, always blocks, instances
    Level 2 (Dataflow):   Signal equations, dependencies, constants
    Level 3 (Controlflow): FSMs with states and transitions
    
    Derived: Clock domains (from sensitivity lists), dependency graph,
             CDC crossings (from dataflow), module hierarchy.
    """
    
    def __init__(self):
        self.modules: Dict[str, Module] = {}
        self.top_module: Optional[str] = None
        self.file_paths: List[Path] = []
        
        # Level 2: Dataflow
        self.dataflow_terms: Dict = {}
        self.dataflow_bindings: Dict = {}
        self.dataflow_graph: Dict[str, DataflowBinding] = {}
        self.constants: Dict[str, Any] = {}
        
        # Level 3: Controlflow
        self.fsms: List[FSM] = []
        
        # Derived
        self.clock_domains: Dict[str, ClockDomain] = {}
        self.signal_to_clock: Dict[str, str] = {}
        self.signal_readers: Dict[str, Set[str]] = defaultdict(set)
        self.signal_writers: Dict[str, Set[str]] = defaultdict(set)
        self.dependency_graph = None
        self.module_hierarchy: Dict[str, List[str]] = {}
        self.instance_map: Dict[str, str] = {}
        
        self.total_signals = 0
        self.total_ports = 0
        self.total_always_blocks = 0
        
        # Constraints (set externally by foundation orchestrator or SDC parser)
        self.sdc_constraints = None
    
    # ───────────────────────────────────────────────────────────────────
    # MAIN ENTRY POINT
    # ───────────────────────────────────────────────────────────────────
    
    def load_from_files(self, verilog_files: List[Path],
                        sdc_file: Optional[Path] = None,
                        verbose: bool = True):
        self.file_paths = [Path(f) for f in verilog_files]
        
        # LEVEL 1: AST
        if verbose:
            print("   [L1] Parsing AST...")
        if HAS_PYVERILOG:
            self._parse_ast_pyverilog(self.file_paths)
        else:
            if verbose:
                print("        Pyverilog not available, using regex fallback")
            self._parse_ast_fallback(self.file_paths)
        
        self._detect_top_module()
        
        if verbose:
            print(f"        {len(self.modules)} modules, {self.total_signals} signals, "
                  f"{self.total_always_blocks} always blocks")
        
        # LEVEL 2: Dataflow
        if HAS_PYVERILOG_DATAFLOW and self.top_module:
            if verbose:
                print("   [L2] Dataflow analysis...")
            try:
                self._run_dataflow_analysis(self.file_paths)
                if verbose:
                    print(f"        {len(self.dataflow_terms)} terms, "
                          f"{len(self.dataflow_bindings)} bindings, "
                          f"{len(self.constants)} constants")
            except Exception as e:
                if verbose:
                    print(f"        Dataflow failed: {e}")
        
        # LEVEL 3: Controlflow (FSM)
        if HAS_CONTROLFLOW and self.top_module and self.dataflow_terms:
            if verbose:
                print("   [L3] Controlflow (FSM detection)...")
            try:
                self._run_controlflow_analysis()
                if verbose:
                    print(f"        {len(self.fsms)} FSMs detected")
            except Exception as e:
                if verbose:
                    print(f"        Controlflow failed: {e}")
        
        # DERIVED
        if verbose:
            print("   [D1] Clock domains (from AST sensitivity)...")
        self._build_clock_domains_from_ast()
        if verbose:
            print(f"        {len(self.clock_domains)} domains: "
                  f"{', '.join(self.clock_domains.keys()) or 'none'}")
        
        if verbose:
            print("   [D2] Signal connectivity...")
        self._build_signal_connectivity()
        
        if verbose:
            print("   [D3] Dependency graph...")
        self._build_dependency_graph()
        
        if verbose:
            print("   [D4] Module hierarchy...")
        self._build_module_hierarchy()
    
    # ───────────────────────────────────────────────────────────────────
    # LEVEL 1: AST PARSING
    # ───────────────────────────────────────────────────────────────────
    
    def _parse_ast_pyverilog(self, file_paths):
        str_paths = [str(p) for p in file_paths]
        try:
            # Suppress pyverilog's noisy LALR table generation warnings
            import io, contextlib
            with contextlib.redirect_stderr(io.StringIO()), \
                 contextlib.redirect_stdout(io.StringIO()):
                ast, directives = pyverilog_parse(str_paths)
        except Exception as e:
            # Pyverilog can't parse (syntax errors, unsupported constructs)
            # Fall back to regex parser which is more tolerant
            self._pyverilog_error = str(e)
            self._parse_ast_fallback(file_paths)
            return
        
        for item in ast.children():
            if isinstance(item, Description):
                for defn in item.children():
                    if isinstance(defn, ModuleDef):
                        self._extract_module(defn, file_paths)
    
    def _extract_module(self, module_ast, file_paths):
        mod = Module(
            name=module_ast.name,
            file_path=file_paths[0] if file_paths else None,
            line_number=getattr(module_ast, 'lineno', 0),
        )
        
        for child in module_ast.children():
            if child is None:
                continue
            if isinstance(child, Paramlist):
                self._extract_params(child, mod)
            elif isinstance(child, Portlist):
                self._extract_portlist(child, mod)
            elif isinstance(child, Decl):
                self._extract_decl(child, mod)
            elif isinstance(child, Always):
                self._extract_always(child, mod)
            elif isinstance(child, Assign):
                self._extract_continuous_assign(child, mod)
            elif isinstance(child, InstanceList):
                self._extract_instances(child, mod)
        
        self.total_signals += len(mod.signals)
        self.total_ports += len(mod.ports)
        self.total_always_blocks += len(mod.always_blocks)
        self.modules[mod.name] = mod
    
    def _extract_params(self, paramlist, mod):
        for child in paramlist.children():
            if child is None:
                continue
            items = child.children() if hasattr(child, 'children') else [child]
            for item in items:
                if isinstance(item, Parameter):
                    mod.parameters[item.name] = self._eval_expr(item.value)
                elif isinstance(item, Localparam):
                    mod.localparams[item.name] = self._eval_expr(item.value)
    
    def _extract_portlist(self, portlist, mod):
        for child in portlist.children():
            if child is None:
                continue
            if isinstance(child, Ioport):
                for io in child.children():
                    if isinstance(io, (Input, Output, Inout)):
                        sig = self._ast_to_signal(io, mod.name)
                        if sig:
                            sig.is_port = True
                            mod.ports[sig.name] = sig
                            mod.signals[sig.name] = sig
            elif isinstance(child, Port):
                if child.name and child.name not in mod.ports:
                    sig = Signal(name=child.name, signal_type=SignalType.WIRE,
                                is_port=True, module=mod.name)
                    mod.ports[child.name] = sig
                    mod.signals[child.name] = sig
    
    def _extract_decl(self, decl, mod):
        for item in decl.children():
            if item is None:
                continue
            if isinstance(item, Parameter):
                mod.parameters[item.name] = self._eval_expr(item.value)
            elif isinstance(item, Localparam):
                mod.localparams[item.name] = self._eval_expr(item.value)
            elif isinstance(item, (Input, Output, Inout, Wire, Reg, Integer, Genvar)):
                sig = self._ast_to_signal(item, mod.name)
                if sig:
                    mod.signals[sig.name] = sig
                    if sig.is_port:
                        mod.ports[sig.name] = sig
    
    def _ast_to_signal(self, node, module_name):
        name = getattr(node, 'name', None)
        if not name:
            return None
        
        type_map = {
            Input: (SignalType.INPUT, 'input'),
            Output: (SignalType.OUTPUT, 'output'),
            Inout: (SignalType.INOUT, 'inout'),
            Reg: (SignalType.REG, None),
            Wire: (SignalType.WIRE, None),
            Integer: (SignalType.INTEGER, None),
            Genvar: (SignalType.GENVAR, None),
        }
        sig_type, direction = type_map.get(type(node), (SignalType.WIRE, None))
        
        msb, lsb, width = 0, 0, 1
        w = getattr(node, 'width', None)
        if w and isinstance(w, Width):
            msb_v = self._eval_expr(w.msb)
            lsb_v = self._eval_expr(w.lsb)
            if isinstance(msb_v, int) and isinstance(lsb_v, int):
                msb, lsb = msb_v, lsb_v
                width = abs(msb - lsb) + 1
        
        return Signal(
            name=name, signal_type=sig_type, width=width,
            msb=msb, lsb=lsb, is_port=(direction is not None),
            port_direction=direction, module=module_name,
            line_number=getattr(node, 'lineno', 0),
            is_signed=bool(getattr(node, 'signed', False)),
        )
    
    def _extract_always(self, always_ast, mod):
        ab = AlwaysBlock(line_number=getattr(always_ast, 'lineno', 0),
                         raw_ast=always_ast)
        
        senslist = always_ast.sens_list
        if senslist:
            for sens in senslist.children():
                if isinstance(sens, Sens):
                    sig_name = None
                    if isinstance(sens.sig, Identifier):
                        sig_name = sens.sig.name
                    elif sens.sig is not None:
                        sig_name = str(sens.sig)
                    
                    edge = sens.type or 'level'
                    
                    if sig_name:
                        ab.sensitivity_list.append(sig_name)
                        ab.sensitivity_edges[sig_name] = edge
                        
                        if edge == 'posedge':
                            if not ab.clock_signal:
                                ab.clock_signal = sig_name
                            else:
                                ab.reset_signal = sig_name
                                ab.reset_is_async = True
                                ab.reset_is_active_low = False
                        elif edge == 'negedge':
                            if not ab.clock_signal:
                                ab.clock_signal = sig_name
                            else:
                                ab.reset_signal = sig_name
                                ab.reset_is_async = True
                                ab.reset_is_active_low = True
                    
                    if edge == 'all' or (sig_name and sig_name == '*'):
                        ab.sensitivity_list.append('*')
        
        # Classify
        if not ab.sensitivity_list or '*' in ab.sensitivity_list:
            ab.is_combinational = True
        elif any(ab.sensitivity_edges.get(s) in ('posedge', 'negedge')
                 for s in ab.sensitivity_list):
            ab.is_sequential = True
        else:
            ab.is_combinational = True
        
        # Extract assigned/read signals
        assigned, read = set(), set()
        self._walk_stmt(always_ast.statement, assigned, read)
        ab.signals_assigned = list(assigned)
        ab.signals_read = list(read)
        
        mod.always_blocks.append(ab)
    
    def _walk_stmt(self, node, assigned, read):
        if node is None:
            return
        if isinstance(node, (NonblockingSubstitution, BlockingSubstitution)):
            lval = node.left
            if isinstance(lval, Lvalue):
                var = lval.var
                if isinstance(var, Identifier):
                    assigned.add(var.name)
                elif isinstance(var, (Partselect, Pointer)) and hasattr(var, 'var'):
                    if isinstance(var.var, Identifier):
                        assigned.add(var.var.name)
            self._collect_reads(node.right, read)
        elif isinstance(node, IfStatement):
            self._collect_reads(node.cond, read)
            self._walk_stmt(node.true_statement, assigned, read)
            self._walk_stmt(node.false_statement, assigned, read)
        elif isinstance(node, CaseStatement):
            self._collect_reads(node.comp, read)
            for case in node.caselist:
                if isinstance(case, Case):
                    self._walk_stmt(case.statement, assigned, read)
                    if case.cond:
                        for c in case.cond:
                            self._collect_reads(c, read)
        elif isinstance(node, ForStatement):
            self._walk_stmt(node.statement, assigned, read)
        elif isinstance(node, Block):
            for stmt in node.statements:
                self._walk_stmt(stmt, assigned, read)
        elif isinstance(node, WhileStatement):
            self._collect_reads(node.cond, read)
            self._walk_stmt(node.statement, assigned, read)
    
    def _collect_reads(self, node, read):
        if node is None:
            return
        if isinstance(node, Identifier):
            read.add(node.name)
        elif isinstance(node, Rvalue):
            self._collect_reads(node.var, read)
        elif hasattr(node, 'children'):
            for child in node.children():
                self._collect_reads(child, read)
    
    def _extract_continuous_assign(self, assign_ast, mod):
        left = assign_ast.left
        right = assign_ast.right
        lhs_name = None
        if isinstance(left, Lvalue):
            var = left.var
            if isinstance(var, Identifier):
                lhs_name = var.name
        if lhs_name:
            rhs = set()
            self._collect_reads(right, rhs)
            mod.continuous_assigns.append(
                ContinuousAssign(lhs=lhs_name, rhs_signals=list(rhs),
                                 line_number=getattr(assign_ast, 'lineno', 0)))
    
    def _extract_instances(self, inst_list, mod):
        module_type = inst_list.module
        for inst in inst_list.instances:
            if not isinstance(inst, Instance):
                continue
            mi = ModuleInstance(name=inst.name, module_type=module_type,
                               line_number=getattr(inst, 'lineno', 0))
            if inst.portlist:
                for pa in inst.portlist:
                    if isinstance(pa, PortArg) and pa.portname:
                        mi.port_connections[pa.portname] = self._expr_str(pa.argname)
            if inst.parameterlist:
                for pa in inst.parameterlist:
                    if isinstance(pa, ParamArg):
                        mi.parameter_values[pa.paramname] = self._eval_expr(pa.argname)
            mod.instances.append(mi)
            mod.child_modules.append(module_type)
    
    def _eval_expr(self, node):
        if node is None:
            return None
        if isinstance(node, IntConst):
            v = node.value
            try:
                if "'h" in v.lower():
                    return int(v.lower().split("'h")[-1], 16)
                if "'b" in v.lower():
                    return int(v.lower().split("'b")[-1], 2)
                if "'d" in v.lower():
                    return int(v.lower().split("'d")[-1])
                if "'o" in v.lower():
                    return int(v.lower().split("'o")[-1], 8)
                return int(v)
            except (ValueError, IndexError):
                return v
        if isinstance(node, Identifier):
            return node.name
        
        # Binary operators — all common Verilog math
        if isinstance(node, Minus):
            l, r = self._eval_expr(node.left), self._eval_expr(node.right)
            if isinstance(l, int) and isinstance(r, int):
                return l - r
        if isinstance(node, Plus):
            l, r = self._eval_expr(node.left), self._eval_expr(node.right)
            if isinstance(l, int) and isinstance(r, int):
                return l + r
        
        # Handle operators by class name (pyverilog AST types)
        if hasattr(node, 'left') and hasattr(node, 'right'):
            l, r = self._eval_expr(node.left), self._eval_expr(node.right)
            if isinstance(l, int) and isinstance(r, int):
                name = type(node).__name__
                if name == 'Times':
                    return l * r
                elif name == 'Divide' and r != 0:
                    return l // r
                elif name == 'Mod' and r != 0:
                    return l % r
                elif name == 'Sll':
                    return l << r
                elif name == 'Srl':
                    return l >> r
                elif name == 'Sra':
                    return l >> r  # arithmetic shift (simplified)
                elif name == 'Power':
                    return l ** r
                elif name == 'And':
                    return l & r
                elif name == 'Or':
                    return l | r
                elif name == 'Xor':
                    return l ^ r
                elif name == 'LessThan':
                    return int(l < r)
                elif name == 'GreaterThan':
                    return int(l > r)
                elif name == 'Eq' or name == 'Eql':
                    return int(l == r)
        
        # Unary operators
        if hasattr(node, 'var'):
            v = self._eval_expr(node.var)
            if isinstance(v, int):
                name = type(node).__name__
                if name == 'Uminus':
                    return -v
                elif name == 'Ulnot':
                    return int(not v)
                elif name == 'Unot':
                    return ~v & 0xFFFFFFFF
        
        return None
    
    def _expr_str(self, node):
        if node is None:
            return ""
        if isinstance(node, Identifier):
            return node.name
        if isinstance(node, IntConst):
            return node.value
        return str(node)
    
    # ───────────────────────────────────────────────────────────────────
    # LEVEL 2: DATAFLOW ANALYSIS
    # ───────────────────────────────────────────────────────────────────
    
    def _run_dataflow_analysis(self, file_paths):
        str_paths = [str(p) for p in file_paths]
        import io, contextlib
        with contextlib.redirect_stderr(io.StringIO()), \
             contextlib.redirect_stdout(io.StringIO()):
            analyzer = VerilogDataflowAnalyzer(str_paths, self.top_module)
            analyzer.generate()
        
        self.dataflow_terms = analyzer.getTerms()
        self.dataflow_bindings = analyzer.getBinddict()
        
        # Resolve constants
        optimizer = VerilogDataflowOptimizer(self.dataflow_terms, self.dataflow_bindings)
        optimizer.resolveConstant()
        self.constants = {str(k): v for k, v in optimizer.getConstlist().items()}
        
        # Build structured dataflow graph
        for name, binds in self.dataflow_bindings.items():
            name_str = str(name)
            for bind in binds:
                sources, conditions = set(), set()
                self._walk_df_tree(bind.tree, sources, conditions)
                self.dataflow_graph[name_str] = DataflowBinding(
                    signal=name_str, tree=bind.tree,
                    source_signals=sources, condition_signals=conditions)
    
    def _walk_df_tree(self, node, sources, conditions, in_cond=False):
        if node is None:
            return
        if isinstance(node, DFTerminal):
            (conditions if in_cond else sources).add(str(node.name))
        elif isinstance(node, DFBranch):
            self._walk_df_tree(node.condnode, sources, conditions, True)
            self._walk_df_tree(node.truenode, sources, conditions, False)
            self._walk_df_tree(node.falsenode, sources, conditions, False)
        elif isinstance(node, (DFOperator, DFConcat, DFPartselect, DFPointer)):
            for child in node.children():
                self._walk_df_tree(child, sources, conditions, in_cond)
        elif hasattr(node, 'children'):
            for child in node.children():
                self._walk_df_tree(child, sources, conditions, in_cond)
    
    # ───────────────────────────────────────────────────────────────────
    # LEVEL 3: CONTROLFLOW (FSM DETECTION)
    # ───────────────────────────────────────────────────────────────────
    
    def _run_controlflow_analysis(self):
        import io, contextlib
        optimizer = VerilogDataflowOptimizer(self.dataflow_terms, self.dataflow_bindings)
        optimizer.resolveConstant()
        
        with contextlib.redirect_stderr(io.StringIO()), \
             contextlib.redirect_stdout(io.StringIO()):
            cfa = VerilogControlflowAnalyzer(
                self.top_module, self.dataflow_terms, self.dataflow_bindings,
                optimizer.getResolvedTerms(), optimizer.getResolvedBinddict(),
                optimizer.getConstlist())
            
            pv_fsms = cfa.getFiniteStateMachines()
        
        for signame, pv_fsm in pv_fsms.items():
            sig_str = str(signame)
            module_name = self.top_module
            local_name = sig_str
            
            # Map back to module
            for mod_name in self.modules:
                prefix = mod_name + '_'
                if sig_str.startswith(prefix):
                    local_name = sig_str[len(prefix):]
                    module_name = mod_name
                    break
            
            fsm = FSM(state_signal=local_name, module=module_name,
                      detection_method='controlflow')
            
            fsm_dict = pv_fsm.fsm
            for state_val in fsm_dict:
                fsm.states.append(FSMState(
                    name=self._resolve_state_name(state_val, module_name),
                    value=state_val))
            
            for from_state, transitions in fsm_dict.items():
                for condition, to_state in transitions.items():
                    fsm.transitions.append(FSMTransition(
                        from_state=from_state, to_state=to_state,
                        condition=str(condition) if condition else None))
            
            fsm.num_states = len(fsm.states)
            fsm.encoding = self._detect_encoding(fsm)
            self.fsms.append(fsm)
            
            if module_name in self.modules:
                self.modules[module_name].fsms.append(fsm)
    
    def _resolve_state_name(self, value, module_name):
        if module_name in self.modules:
            mod = self.modules[module_name]
            for name, val in {**mod.parameters, **mod.localparams}.items():
                if val == value:
                    return name
        for cname, cval in self.constants.items():
            if cval == value and module_name in cname:
                return cname.split('.')[-1]
        return str(value)
    
    def _detect_encoding(self, fsm):
        values = [s.value for s in fsm.states if isinstance(s.value, int)]
        if not values:
            return "unknown"
        n = len(values)
        if all(v > 0 and (v & (v - 1)) == 0 for v in values if v > 0) and n >= 3:
            return "onehot"
        if sorted(values) == list(range(n)):
            return "binary"
        return "binary"
    
    # ───────────────────────────────────────────────────────────────────
    # DERIVED: CLOCK DOMAINS (from AST sensitivity, NOT name heuristics)
    # ───────────────────────────────────────────────────────────────────
    
    def _build_clock_domains_from_ast(self):
        # Phase 1: Assign clock domains from always block sensitivity lists
        for mod_name, mod in self.modules.items():
            for ab in mod.always_blocks:
                if not ab.clock_signal:
                    continue
                clock = ab.clock_signal
                if clock not in self.clock_domains:
                    self.clock_domains[clock] = ClockDomain(
                        clock_name=clock,
                        edge=ab.sensitivity_edges.get(clock, 'posedge'))
                domain = self.clock_domains[clock]
                for sig_name in ab.signals_assigned:
                    domain.signals.add(f"{mod_name}.{sig_name}")
                    self.signal_to_clock[f"{mod_name}.{sig_name}"] = clock
                    self.signal_to_clock[sig_name] = clock
        
        # Phase 2: Propagate clock domains through port connections.
        # When module A drives signal X (in domain clk_a) into module B's
        # input port Y, then B.Y inherits clk_a. This is how we detect
        # CDC crossings across module boundaries.
        changed = True
        iterations = 0
        while changed and iterations < 10:
            changed = False
            iterations += 1
            for mod_name, mod in self.modules.items():
                for inst in mod.instances:
                    child_mod = self.modules.get(inst.module_type)
                    if not child_mod:
                        continue
                    for port_name, connected_sig in inst.port_connections.items():
                        # Find the port in the child module
                        child_port = child_mod.ports.get(port_name)
                        if not child_port:
                            continue
                        
                        if child_port.port_direction == 'input':
                            # Input port: signal flows parent -> child
                            # If the connected signal has a clock domain, propagate to child port
                            src_clock = self.signal_to_clock.get(connected_sig)
                            if not src_clock:
                                src_clock = self.signal_to_clock.get(f"{mod_name}.{connected_sig}")
                            if src_clock:
                                child_key = f"{child_mod.name}.{port_name}"
                                if child_key not in self.signal_to_clock:
                                    self.signal_to_clock[child_key] = src_clock
                                    self.signal_to_clock[port_name] = src_clock
                                    self.clock_domains[src_clock].signals.add(child_key)
                                    changed = True
                        
                        elif child_port.port_direction == 'output':
                            # Output port: signal flows child -> parent
                            # If the child's output has a clock domain, propagate to connected signal
                            src_clock = self.signal_to_clock.get(port_name)
                            if not src_clock:
                                src_clock = self.signal_to_clock.get(f"{child_mod.name}.{port_name}")
                            if src_clock:
                                parent_key = f"{mod_name}.{connected_sig}"
                                if connected_sig not in self.signal_to_clock:
                                    self.signal_to_clock[connected_sig] = src_clock
                                    self.signal_to_clock[parent_key] = src_clock
                                    self.clock_domains[src_clock].signals.add(parent_key)
                                    changed = True
        
        # Phase 3: Propagate through continuous assigns and dataflow.
        # If assign wire_b = reg_a, and reg_a is in clk_a domain,
        # then wire_b inherits clk_a. This catches CDC through combo logic.
        changed = True
        iterations = 0
        while changed and iterations < 10:
            changed = False
            iterations += 1
            
            # Through continuous assigns
            for mod_name, mod in self.modules.items():
                for ca in mod.continuous_assigns:
                    # If any RHS source has a clock, LHS inherits it
                    if ca.lhs in self.signal_to_clock:
                        continue  # Already assigned
                    for src in ca.rhs_signals:
                        src_clock = self.signal_to_clock.get(src)
                        if not src_clock:
                            src_clock = self.signal_to_clock.get(f"{mod_name}.{src}")
                        if src_clock:
                            self.signal_to_clock[ca.lhs] = src_clock
                            self.signal_to_clock[f"{mod_name}.{ca.lhs}"] = src_clock
                            self.clock_domains[src_clock].signals.add(f"{mod_name}.{ca.lhs}")
                            changed = True
                            break  # Take first source's domain
            
            # Through dataflow bindings (most accurate)
            for name, binding in self.dataflow_graph.items():
                short = name.split('.')[-1]
                if short in self.signal_to_clock:
                    continue
                for src in binding.source_signals:
                    src_short = src.split('.')[-1]
                    src_clock = self.signal_to_clock.get(src_short)
                    if not src_clock:
                        src_clock = self.signal_to_clock.get(src)
                    if src_clock:
                        self.signal_to_clock[short] = src_clock
                        self.signal_to_clock[name] = src_clock
                        self.clock_domains[src_clock].signals.add(name)
                        changed = True
                        break
    
    # ───────────────────────────────────────────────────────────────────
    # DERIVED: SIGNAL CONNECTIVITY
    # ───────────────────────────────────────────────────────────────────
    
    def _build_signal_connectivity(self):
        # From dataflow (most accurate)
        for name, binding in self.dataflow_graph.items():
            short = name.split('.')[-1]
            for src in binding.source_signals:
                src_short = src.split('.')[-1]
                self.signal_readers[src_short].add(short)
                self.signal_writers[short].add(src_short)
        
        # From AST always blocks
        for mod_name, mod in self.modules.items():
            for ab in mod.always_blocks:
                for a in ab.signals_assigned:
                    for r in ab.signals_read:
                        if r != a:
                            self.signal_readers[r].add(a)
                            self.signal_writers[a].add(r)
            for ca in mod.continuous_assigns:
                for src in ca.rhs_signals:
                    self.signal_readers[src].add(ca.lhs)
                    self.signal_writers[ca.lhs].add(src)
    
    # ───────────────────────────────────────────────────────────────────
    # DERIVED: DEPENDENCY GRAPH (networkx)
    # ───────────────────────────────────────────────────────────────────
    
    def _build_dependency_graph(self):
        if not HAS_NETWORKX:
            return
        self.dependency_graph = nx.DiGraph()
        for sig, readers in self.signal_readers.items():
            for reader in readers:
                self.dependency_graph.add_edge(sig, reader)
    
    def get_logic_depth(self, signal_name, max_depth=50):
        if not self.dependency_graph or signal_name not in self.dependency_graph:
            return 0
        reg_sigs = set()
        for mod in self.modules.values():
            for n, s in mod.signals.items():
                if s.signal_type == SignalType.REG:
                    reg_sigs.add(n)
            for n, s in mod.ports.items():
                if s.port_direction == 'input':
                    reg_sigs.add(n)
        best = 0
        try:
            for pred in nx.ancestors(self.dependency_graph, signal_name):
                if pred in reg_sigs:
                    try:
                        path = nx.shortest_path(self.dependency_graph, pred, signal_name)
                        best = max(best, len(path) - 1)
                    except nx.NetworkXNoPath:
                        pass
        except nx.NetworkXError:
            pass
        return min(best, max_depth)
    
    # ───────────────────────────────────────────────────────────────────
    # DERIVED: MODULE HIERARCHY
    # ───────────────────────────────────────────────────────────────────
    
    def _build_module_hierarchy(self):
        for mod_name, mod in self.modules.items():
            children = []
            for inst in mod.instances:
                children.append(inst.module_type)
                self.instance_map[inst.name] = inst.module_type
                if inst.module_type in self.modules:
                    self.modules[inst.module_type].parent_module = mod_name
            self.module_hierarchy[mod_name] = children
    
    def _detect_top_module(self):
        instantiated = set()
        for mod in self.modules.values():
            for inst in mod.instances:
                instantiated.add(inst.module_type)
        candidates = [n for n in self.modules if n not in instantiated]
        if len(candidates) == 1:
            self.top_module = candidates[0]
        elif candidates:
            self.top_module = max(candidates,
                                  key=lambda m: len(self.modules[m].instances))
        elif self.modules:
            self.top_module = list(self.modules.keys())[0]
    
    # ───────────────────────────────────────────────────────────────────
    # QUERY API
    # ───────────────────────────────────────────────────────────────────
    
    def get_signal_clock_domain(self, signal_name):
        return self.signal_to_clock.get(signal_name)
    
    def get_cdc_crossings(self):
        crossings = []
        seen = set()
        for mod in self.modules.values():
            for ab in mod.always_blocks:
                if not ab.clock_signal:
                    continue
                dest_clock = ab.clock_signal
                for read_sig in ab.signals_read:
                    src_clock = self.signal_to_clock.get(read_sig)
                    if src_clock and src_clock != dest_clock:
                        key = (read_sig, src_clock, dest_clock)
                        if key not in seen:
                            seen.add(key)
                            sig = None
                            for m in self.modules.values():
                                if read_sig in m.signals:
                                    sig = m.signals[read_sig]
                                    break
                            crossings.append({
                                'signal': read_sig,
                                'from_domain': src_clock,
                                'to_domain': dest_clock,
                                'width': sig.width if sig else 1,
                                'module': mod.name})
        return crossings
    
    def get_fanout(self, signal_name):
        return len(self.signal_readers.get(signal_name, set()))
    
    def get_drivers(self, signal_name):
        return list(self.signal_writers.get(signal_name, set()))
    
    def get_readers(self, signal_name):
        return list(self.signal_readers.get(signal_name, set()))
    
    def get_hierarchy_depth(self):
        if not self.module_hierarchy:
            return 1
        def depth(m, visited=None):
            if visited is None:
                visited = set()
            if m in visited:
                return 0
            visited.add(m)
            ch = self.module_hierarchy.get(m, [])
            if not ch:
                return 1
            return 1 + max((depth(c, visited) for c in ch if c in self.modules), default=0)
        return depth(self.top_module) if self.top_module else 1
    
    # ───────────────────────────────────────────────────────────────────
    # REGEX FALLBACK
    # ───────────────────────────────────────────────────────────────────
    
    def _parse_ast_fallback(self, file_paths):
        for fp in file_paths:
            try:
                content = Path(fp).read_text(errors='replace')
            except Exception:
                continue
            content_clean = re.sub(r'//.*$', '', content, flags=re.MULTILINE)
            content_clean = re.sub(r'/\*.*?\*/', '', content_clean, flags=re.DOTALL)
            
            mod_pat = r'module\s+(\w+)\s*(?:#\s*\([^)]*\))?\s*\(([^)]*)\)\s*;(.*?)endmodule'
            for match in re.finditer(mod_pat, content_clean, re.DOTALL):
                mod_name, ports_str, body = match.group(1), match.group(2), match.group(3)
                mod = Module(name=mod_name, file_path=fp)
                
                for io in re.finditer(
                    r'(input|output|inout)\s+(wire|reg)?\s*(?:\[(\d+):(\d+)\])?\s*(\w+)', body):
                    d, rw, msb, lsb, sn = io.groups()
                    msb, lsb = int(msb or 0), int(lsb or 0)
                    st = SignalType.REG if rw == 'reg' else (
                        SignalType.INPUT if d == 'input' else
                        SignalType.OUTPUT if d == 'output' else SignalType.INOUT)
                    sig = Signal(name=sn, signal_type=st, width=abs(msb-lsb)+1,
                                msb=msb, lsb=lsb, is_port=True,
                                port_direction=d, module=mod_name)
                    mod.ports[sn] = sig
                    mod.signals[sn] = sig
                
                for sm in re.finditer(r'(wire|reg)\s*(?:signed\s*)?(?:\[(\d+):(\d+)\])?\s*(\w+)', body):
                    t, msb, lsb, sn = sm.groups()
                    if sn not in mod.signals:
                        msb, lsb = int(msb or 0), int(lsb or 0)
                        mod.signals[sn] = Signal(
                            name=sn, signal_type=SignalType.REG if t=='reg' else SignalType.WIRE,
                            width=abs(msb-lsb)+1, msb=msb, lsb=lsb, module=mod_name)
                
                # Always blocks with signal extraction
                # Match: always @(...) begin...end or always @(...) single_statement;
                for am in re.finditer(
                    r'always\s*@\s*\(([^)]*)\)\s*(begin\b.*?end\b|[^;]*;)',
                    body, re.DOTALL):
                    sens = am.group(1)
                    block_body = am.group(2)
                    ab = AlwaysBlock()
                    if '*' in sens:
                        ab.is_combinational = True
                        ab.sensitivity_list = ['*']
                    else:
                        for em in re.finditer(r'(posedge|negedge)\s+(\w+)', sens):
                            edge, sig = em.groups()
                            ab.sensitivity_list.append(sig)
                            ab.sensitivity_edges[sig] = edge
                            if edge == 'posedge' and not ab.clock_signal:
                                ab.clock_signal = sig
                            elif ab.clock_signal:
                                ab.reset_signal = sig
                                ab.reset_is_async = True
                                ab.reset_is_active_low = (edge == 'negedge')
                        ab.is_sequential = bool(ab.clock_signal)
                    
                    # Extract signals_assigned (LHS of <= or =)
                    known_sigs = set(mod.signals.keys())
                    for lhs_m in re.finditer(r'(\w+)\s*(?:\[.*?\])?\s*<=', block_body):
                        name = lhs_m.group(1)
                        if name in known_sigs:
                            ab.signals_assigned.append(name)
                    for lhs_m in re.finditer(r'(\w+)\s*(?:\[.*?\])?\s*=(?!=)', block_body):
                        name = lhs_m.group(1)
                        if name in known_sigs and name not in ab.signals_assigned:
                            ab.signals_assigned.append(name)
                    
                    # Extract signals_read (RHS identifiers that are known signals)
                    # Simple approach: any known signal name in the body that isn't on LHS
                    assigned_set = set(ab.signals_assigned)
                    for word in re.findall(r'\b(\w+)\b', block_body):
                        if word in known_sigs and word not in assigned_set:
                            if word not in ab.signals_read:
                                ab.signals_read.append(word)
                    
                    mod.always_blocks.append(ab)
                
                for lp in re.finditer(r'localparam\s+(?:\[.*?\])?\s*(\w+)\s*=\s*([^;]+)', body):
                    n, v = lp.group(1), lp.group(2).strip()
                    try:
                        if "'h" in v: val = int(v.split("'h")[-1], 16)
                        elif "'b" in v: val = int(v.split("'b")[-1], 2)
                        elif "'d" in v: val = int(v.split("'d")[-1])
                        else: val = int(v)
                        mod.localparams[n] = val
                    except ValueError:
                        mod.localparams[n] = v
                
                # Continuous assigns: assign lhs = rhs;
                for ca_m in re.finditer(r'assign\s+(\w+(?:\[.*?\])?)\s*=\s*([^;]+);', body):
                    rhs_text = ca_m.group(2).strip()
                    rhs_sigs = [s.strip() for s in re.findall(r'\b([a-zA-Z_]\w*)\b', rhs_text)
                                if s not in ('b0', 'b1', 'h0', 'h1')]
                    mod.continuous_assigns.append(
                        ContinuousAssign(lhs=ca_m.group(1).strip(),
                                        rhs_signals=rhs_sigs))
                
                # Module instances: module_type [#(...)] instance_name (...);
                for inst_m in re.finditer(
                    r'(\w+)\s+(?:#\s*\([^)]*\)\s*)?(\w+)\s*\((?:[^;]*)\)\s*;', body):
                    inst_type = inst_m.group(1)
                    inst_name = inst_m.group(2)
                    # Skip Verilog keywords that look like instances
                    if inst_type in ('wire', 'reg', 'input', 'output', 'inout',
                                     'assign', 'always', 'initial', 'parameter',
                                     'localparam', 'integer', 'real', 'genvar',
                                     'begin', 'end', 'if', 'else', 'case',
                                     'function', 'task', 'generate', 'for'):
                        continue
                    mi = ModuleInstance(
                        name=inst_name, module_type=inst_type)
                    mod.instances.append(mi)
                    # Build hierarchy
                    if mod_name not in self.module_hierarchy:
                        self.module_hierarchy[mod_name] = []
                    if inst_type not in self.module_hierarchy[mod_name]:
                        self.module_hierarchy[mod_name].append(inst_type)
                
                self.total_signals += len(mod.signals)
                self.total_ports += len(mod.ports)
                self.total_always_blocks += len(mod.always_blocks)
                self.modules[mod_name] = mod


# ═══════════════════════════════════════════════════════════════════════════
# TEST
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        db = DesignDatabase()
        db.load_from_files([Path(sys.argv[1])])
        print(f"\nTop module: {db.top_module}")
        print(f"Modules: {list(db.modules.keys())}")
        print(f"Clock domains: {list(db.clock_domains.keys())}")
        print(f"CDC crossings: {db.get_cdc_crossings()}")
        print(f"FSMs: {len(db.fsms)}")
        for fsm in db.fsms:
            print(f"  {fsm.state_signal}: {fsm.num_states} states, "
                  f"encoding={fsm.encoding}, method={fsm.detection_method}")
    else:
        print("Usage: python design_database.py <file.v>")
