"""
FSM Extractor - Wrapper around pyverilog controlflow analysis.

Primary method: pyverilog's VerilogControlflowAnalyzer (real FSM detection).
Fallback: regex-based state pattern matching.

Used by FoundationOrchestrator for standalone FSM extraction on individual files.
The DesignDatabase also runs controlflow internally when doing full analysis.
"""

from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass, field
import re

try:
    from pyverilog.vparser.parser import parse as pyverilog_parse
    from pyverilog.dataflow.dataflow_analyzer import VerilogDataflowAnalyzer
    from pyverilog.dataflow.optimizer import VerilogDataflowOptimizer
    from pyverilog.controlflow.controlflow_analyzer import VerilogControlflowAnalyzer
    HAS_PYVERILOG = True
except ImportError:
    HAS_PYVERILOG = False


@dataclass
class FSMState:
    name: str
    value: int = 0
    encoding: str = ""

@dataclass
class FSMTransition:
    from_state: str
    to_state: str
    condition: Optional[str] = None

@dataclass
class FSM:
    state_signal: str
    module: str = ""
    states: List[FSMState] = field(default_factory=list)
    transitions: List[FSMTransition] = field(default_factory=list)
    encoding: str = "binary"
    num_states: int = 0
    detection_method: str = "unknown"


class FSMExtractor:
    """Extract FSMs using pyverilog controlflow or regex fallback."""
    
    def extract_from_file(self, verilog_file: Path, verbose: bool = False) -> List[FSM]:
        verilog_file = Path(verilog_file)
        if not verilog_file.exists():
            return []
        
        if HAS_PYVERILOG:
            try:
                return self._extract_controlflow(verilog_file, verbose)
            except Exception as e:
                if verbose:
                    print(f"   Controlflow failed ({e}), trying regex")
                return self._extract_regex(verilog_file, verbose)
        else:
            return self._extract_regex(verilog_file, verbose)
    
    def _extract_controlflow(self, verilog_file: Path, verbose: bool) -> List[FSM]:
        """Use pyverilog's controlflow analyzer for real FSM detection."""
        str_path = str(verilog_file)
        
        # Find top module
        ast, _ = pyverilog_parse([str_path])
        from pyverilog.vparser.ast import ModuleDef, Description
        modules = []
        for item in ast.children():
            if isinstance(item, Description):
                for defn in item.children():
                    if isinstance(defn, ModuleDef):
                        modules.append(defn.name)
        
        if not modules:
            return []
        
        # Use first module as top (for single-file extraction)
        top = modules[0]
        
        # Dataflow
        analyzer = VerilogDataflowAnalyzer([str_path], top)
        analyzer.generate()
        terms = analyzer.getTerms()
        binddict = analyzer.getBinddict()
        
        # Optimize
        optimizer = VerilogDataflowOptimizer(terms, binddict)
        optimizer.resolveConstant()
        constlist = optimizer.getConstlist()
        
        # Controlflow
        cfa = VerilogControlflowAnalyzer(
            top, terms, binddict,
            optimizer.getResolvedTerms(),
            optimizer.getResolvedBinddict(),
            constlist,
        )
        
        pv_fsms = cfa.getFiniteStateMachines()
        
        result = []
        for signame, pv_fsm in pv_fsms.items():
            sig_str = str(signame)
            
            # Parse module and signal name
            module_name = top
            local_name = sig_str
            for mod in modules:
                if sig_str.startswith(mod + '_'):
                    local_name = sig_str[len(mod) + 1:]
                    module_name = mod
                    break
            
            fsm = FSM(
                state_signal=local_name,
                module=module_name,
                detection_method='controlflow',
            )
            
            # States
            for state_val in pv_fsm.fsm:
                name = self._resolve_name(state_val, constlist, module_name)
                fsm.states.append(FSMState(name=name, value=state_val))
            
            # Transitions
            for from_state, trans in pv_fsm.fsm.items():
                for cond, to_state in trans.items():
                    fsm.transitions.append(FSMTransition(
                        from_state=str(from_state),
                        to_state=str(to_state),
                        condition=str(cond) if cond else None,
                    ))
            
            fsm.num_states = len(fsm.states)
            result.append(fsm)
        
        if verbose and result:
            for f in result:
                print(f"   FSM: {f.state_signal} ({f.num_states} states, {f.detection_method})")
        
        return result
    
    def _resolve_name(self, value, constlist, module):
        for cname, cval in constlist.items():
            if cval == value:
                s = str(cname)
                return s.split('.')[-1] if '.' in s else s
        return str(value)
    
    def _extract_regex(self, verilog_file: Path, verbose: bool) -> List[FSM]:
        """Regex fallback for FSM detection."""
        content = verilog_file.read_text(errors='replace')
        content = re.sub(r'//.*$', '', content, flags=re.MULTILINE)
        content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
        
        fsms = []
        
        # Find state parameters/localparams
        state_params = {}
        for m in re.finditer(
            r'(?:localparam|parameter)\s+(?:\[.*?\])?\s*(\w+)\s*=\s*(\d+\'[bhd]\w+|\d+)',
            content
        ):
            name, val = m.group(1), m.group(2)
            state_params[name] = val
        
        # Find case statements on state-like variables
        for m in re.finditer(r'case\s*\((\w+)\)(.*?)endcase', content, re.DOTALL):
            case_var = m.group(1)
            case_body = m.group(2)
            
            # Check if case labels match known parameters
            case_labels = re.findall(r'(\w+)\s*:', case_body)
            matched = [l for l in case_labels if l in state_params or l == 'default']
            
            if len(matched) >= 2:
                # Get module name
                mod_match = re.search(
                    r'module\s+(\w+)', content[:content.find(f'case({case_var})')])
                mod_name = mod_match.group(1) if mod_match else ""
                
                fsm = FSM(
                    state_signal=case_var,
                    module=mod_name,
                    detection_method='regex',
                )
                
                for label in case_labels:
                    if label != 'default' and label in state_params:
                        fsm.states.append(FSMState(
                            name=label, value=state_params.get(label, 0)))
                
                # Find transitions (state <= NEXT_STATE)
                for tm in re.finditer(
                    rf'{case_var}\s*<=\s*(\w+)', case_body):
                    next_state = tm.group(1)
                    fsm.transitions.append(FSMTransition(
                        from_state='?', to_state=next_state))
                
                fsm.num_states = len(fsm.states)
                if fsm.num_states >= 2:
                    fsms.append(fsm)
        
        return fsms


def extract_fsms(verilog_file: Path, verbose: bool = False) -> List[FSM]:
    """Convenience function called by FoundationOrchestrator."""
    return FSMExtractor().extract_from_file(verilog_file, verbose=verbose)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        fsms = extract_fsms(Path(sys.argv[1]), verbose=True)
        for f in fsms:
            print(f"  {f.state_signal}: {f.num_states} states, "
                  f"method={f.detection_method}")
            for s in f.states:
                print(f"    state: {s.name} = {s.value}")
    else:
        print("Usage: python fsm_extractor.py <file.v>")
