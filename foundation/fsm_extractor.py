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
        """Regex fallback for FSM detection — handles case statements AND if-else chains."""
        content = verilog_file.read_text(errors='replace')
        content = re.sub(r'//.*$', '', content, flags=re.MULTILINE)
        content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)

        fsms = []

        # Find state parameters/localparams.
        # Handles three declaration shapes that real Verilog uses:
        #   1. localparam IDLE = 2'b00;
        #   2. localparam IDLE = 2'b00, RUN = 2'b01, DONE = 2'b10;   ← multi-name
        #   3. parameter [3:0] IDLE = 4'd0;                          ← width-prefixed
        # The previous regex only caught (1), causing case-style FSMs
        # whose states are declared comma-separated (very common) to be missed.
        state_params: dict = {}
        # First match the keyword + (optional) width, then walk every
        # name=value pair in the body until the trailing semicolon.
        param_decl = re.compile(
            r'(?:localparam|parameter)\s+'
            r'(?:\[[^\]]*\]\s*)?'                   # optional [W-1:0]
            r'((?:\w+\s*=\s*[^,;]+(?:\s*,\s*)?)+);' # one or more name=value pairs
        )
        pair = re.compile(r'(\w+)\s*=\s*([^,;]+?)\s*(?=,|$)')
        for m in param_decl.finditer(content):
            body = m.group(1)
            for pm in pair.finditer(body):
                name, val = pm.group(1), pm.group(2).strip()
                # Only retain literal-looking values — these are the ones
                # used as case labels. Skip expressions (e.g., MY_PARAM+1).
                if re.match(r"^(?:\d+\'[bhdoBHDO][\w_]+|\d+|'\s*[bhdo][\w_]+)$", val):
                    state_params[name] = val
        
        # Get current module name for each position
        def _find_module_at(pos):
            m = re.search(r'module\s+(\w+)', content[:pos])
            return m.group(1) if m else ""
        
        # METHOD 1: case statements on state-like variables.
        # Recognizes three real-world FSM styles:
        #   (1-process) state register updated directly in case body via <=
        #   (2-process named) case body assigns a `next_state` wire/reg
        #                     using blocking =, paired with sequential
        #                     `state <= next_state` elsewhere
        #   (anonymous)        case labels are numeric literals (no
        #                     parameter names) — common in designs that
        #                     don't bother naming their states
        #
        # FSM signature: case statement with 2+ state-like labels AND the
        # case body contains *some* assignment (the case isn't a pure
        # demux/decoder).
        for m in re.finditer(r'case\s*\((\w+)\)(.*?)endcase', content, re.DOTALL):
            case_var = m.group(1)
            case_body = m.group(2)

            # Strip nested case..endcase blocks so we only consider this case's labels
            stripped_body = re.sub(
                r'case\s*\([^)]*\).*?endcase', '', case_body, flags=re.DOTALL)

            # Named labels followed by `:` (skip 'default')
            named_labels = re.findall(r'(?:^|\n)\s*(\w+)\s*:', stripped_body)
            named_labels = [l for l in named_labels if l != 'default']

            # Numeric / bit-literal labels (e.g., `4'd2:`, `9:`, `2'b01:`)
            anon_labels = []
            for lab_match in re.finditer(
                r"(?:^|\n)\s*((?:\d+\'[bhdoBHDO][\w_]+|\d+))\s*:",
                stripped_body,
            ):
                anon_labels.append(lab_match.group(1))

            named_in_params = [l for l in named_labels if l in state_params]

            # The body must contain at least one assignment statement
            # (otherwise this is a pure decode with no state transitions).
            # Accept both blocking (=) and non-blocking (<=) — covers
            # 1-process and 2-process FSM styles.
            has_assign = bool(re.search(r'\w+\s*(?:<=|=)\s*[\w\']+', case_body))

            is_named_fsm = len(named_in_params) >= 2 and has_assign
            is_anon_fsm  = (len(anon_labels) >= 2 and has_assign and not is_named_fsm)

            if is_named_fsm or is_anon_fsm:
                mod_name = _find_module_at(m.start())
                method = 'regex_case' if is_named_fsm else 'regex_case_anon'

                fsm = FSM(
                    state_signal=case_var,
                    module=mod_name,
                    detection_method=method,
                )

                if is_named_fsm:
                    for label in named_in_params:
                        fsm.states.append(FSMState(
                            name=label, value=state_params.get(label, 0)))
                else:
                    for label in anon_labels:
                        fsm.states.append(FSMState(name=label, value=label))

                # Transitions: capture both 1-process (`case_var <= X`) and
                # 2-process (`next_state = X`) assignment patterns. We
                # don't know which signal is the next-state wire without
                # full data-flow, so we collect all assignment targets that
                # share a name with case-var-like state holders.
                for tm in re.finditer(
                    rf'{re.escape(case_var)}\s*(?:<=|=)\s*([\w\']+)',
                    case_body,
                ):
                    fsm.transitions.append(FSMTransition(
                        from_state='?', to_state=tm.group(1).strip()))
                # Also pick up 2-process style: `next_state = X` or
                # `next_<anything> = X`. These are heuristic transitions
                # — we record them so optimization passes can see the FSM
                # has multiple successor states, even when we can't pin
                # down the from-state.
                for tm in re.finditer(
                    r'\b(next_\w+|n_\w+)\s*=\s*([\w\']+)',
                    case_body,
                ):
                    fsm.transitions.append(FSMTransition(
                        from_state='?', to_state=tm.group(2).strip()))

                fsm.num_states = len(fsm.states)
                if fsm.num_states >= 2:
                    fsms.append(fsm)
        
        # METHOD 2: if-else chain FSMs
        # Pattern: if (state == IDLE) ... else if (state == RUN) ...
        # Look for variables compared against 3+ known state params
        for var_match in re.finditer(
            r'if\s*\(\s*(\w+)\s*==\s*(\w+)\s*\)(.*?)(?=\n\s*(?:end\b|always|assign|$))',
            content, re.DOTALL
        ):
            state_var = var_match.group(1)
            first_state = var_match.group(2)
            body = var_match.group(3)
            
            # Skip if first state isn't a known parameter
            if first_state not in state_params:
                continue
            
            # Count how many state params this variable is compared against
            compared_states = {first_state}
            for cmp in re.finditer(rf'{re.escape(state_var)}\s*==\s*(\w+)', body):
                if cmp.group(1) in state_params:
                    compared_states.add(cmp.group(1))
            
            if len(compared_states) >= 3:
                # This is an if-else chain FSM
                mod_name = _find_module_at(var_match.start())
                
                # Check we haven't already found this FSM from a case statement
                already_found = any(
                    f.state_signal == state_var and f.module == mod_name
                    for f in fsms
                )
                if already_found:
                    continue
                
                fsm = FSM(
                    state_signal=state_var,
                    module=mod_name,
                    detection_method='regex_ifelse',
                )
                
                for state_name in compared_states:
                    fsm.states.append(FSMState(
                        name=state_name, value=state_params.get(state_name, 0)))
                
                # Find transitions
                full_block = content[var_match.start():var_match.start() + len(body) + 500]
                for tm in re.finditer(rf'{state_var}\s*<=\s*(\w+)', full_block):
                    next_state = tm.group(1)
                    if next_state in state_params:
                        fsm.transitions.append(FSMTransition(
                            from_state='?', to_state=next_state))
                
                fsm.num_states = len(fsm.states)
                if fsm.num_states >= 2:
                    fsms.append(fsm)

        # Deduplicate: in 2-process FSM style, both `state` and `next_state`
        # often pass our case-statement signature. They describe the SAME
        # state machine — `next_state` is just the combinational
        # next-state logic feeding `state`. Keep the state register, drop
        # the next-state wire.
        fsms = _deduplicate_next_state_pairs(fsms)

        return fsms


def _deduplicate_next_state_pairs(fsms: List["FSM"]) -> List["FSM"]:
    """
    Drop `next_X` / `n_X` / `X_next` FSMs when the corresponding state
    register `X` is already detected in the same module. They are not
    independent FSMs — they're the next-state combinational logic of one.

    Detection signal names compared:
      next_state ↔ state
      n_state    ↔ state
      state_next ↔ state
      next_xyz   ↔ xyz
    """
    if len(fsms) <= 1:
        return fsms

    by_module = {}
    for f in fsms:
        by_module.setdefault(f.module, []).append(f)

    result = []
    for mod, group in by_module.items():
        sigs = {f.state_signal: f for f in group}

        def base_name(sig: str) -> str:
            for prefix in ("next_", "n_"):
                if sig.startswith(prefix):
                    return sig[len(prefix):]
            for suffix in ("_next", "_n"):
                if sig.endswith(suffix):
                    return sig[:-len(suffix)]
            return sig

        kept = {}
        for sig, fsm in sigs.items():
            base = base_name(sig)
            if base != sig and base in sigs:
                # `sig` is a next-state derivative of `base`; skip it.
                continue
            kept[sig] = fsm
        result.extend(kept.values())

    # Stable order: keep original order of detection
    seen = set()
    ordered = []
    for f in fsms:
        key = (f.module, f.state_signal)
        if key in seen:
            continue
        if any(r.module == f.module and r.state_signal == f.state_signal for r in result):
            ordered.append(f)
            seen.add(key)
    return ordered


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
