"""
Deep AST Analyzer — Real expression-level analysis from Pyverilog.
Extracts arithmetic ops, duplicate expressions, case branches,
unused signals, and constant assignments directly from the AST.
"""

from typing import Dict, List, Set, Tuple, Optional
from pathlib import Path
from dataclasses import dataclass, field

from pyverilog.vparser.parser import parse as pv_parse
from pyverilog.vparser.ast import (
    Always, NonblockingSubstitution, BlockingSubstitution,
    Plus, Minus, Times, Divide, Mod, Power,
    And, Or, Xor, Xnor, Land, Lor,
    Sll, Srl, Sra, Sla,
    Identifier, IntConst, FloatConst, StringConst,
    CaseStatement, Case, IfStatement,
    Lvalue, Rvalue, Partselect, Pointer,
    Concat, Repeat, Cond,
    Ulnot, Unot, Uminus, Uplus,
    Eq, NotEq, GreaterThan, GreaterEq, LessThan, LessEq,
    Assign, ModuleDef, Input, Output, Reg, Wire,
)


OP_TYPES = (Plus, Minus, Times, Divide, Mod)
OP_NAMES = {Plus: 'adder', Minus: 'subtractor', Times: 'multiplier',
            Divide: 'divider', Mod: 'modulo'}


def _find(node, target_type):
    """Recursively find all nodes of a given type."""
    results = []
    if isinstance(node, target_type):
        results.append(node)
    if hasattr(node, 'children'):
        for c in node.children():
            results.extend(_find(c, target_type))
    return results


def expr_str(node) -> str:
    """Convert AST expression to canonical string for comparison."""
    if isinstance(node, Identifier):
        return node.name
    if isinstance(node, IntConst):
        return str(node.value)
    if isinstance(node, Plus):
        # Sort commutative operands for canonical form
        l, r = expr_str(node.left), expr_str(node.right)
        if l > r:
            l, r = r, l
        return f"({l}+{r})"
    if isinstance(node, Minus):
        return f"({expr_str(node.left)}-{expr_str(node.right)})"
    if isinstance(node, Times):
        l, r = expr_str(node.left), expr_str(node.right)
        if l > r:
            l, r = r, l
        return f"({l}*{r})"
    if isinstance(node, Divide):
        return f"({expr_str(node.left)}/{expr_str(node.right)})"
    if isinstance(node, Mod):
        return f"({expr_str(node.left)}%{expr_str(node.right)})"
    if isinstance(node, Cond):
        return f"({expr_str(node.cond)}?{expr_str(node.true_value)}:{expr_str(node.false_value)})"
    if isinstance(node, Concat):
        parts = [expr_str(c) for c in node.list]
        return "{" + ",".join(parts) + "}"
    if hasattr(node, 'var'):
        return expr_str(node.var) if hasattr(node.var, 'children') else str(node.var)
    if hasattr(node, 'value'):
        return str(node.value)
    return type(node).__name__


def _operands(node) -> Set[str]:
    """Get all leaf identifiers in an expression."""
    if isinstance(node, Identifier):
        return {node.name}
    result = set()
    if hasattr(node, 'children'):
        for c in node.children():
            result.update(_operands(c))
    return result


# ═══════════════════════════════════════════════════════════════
# ANALYSIS RESULTS
# ═══════════════════════════════════════════════════════════════

@dataclass
class ArithOp:
    """An arithmetic operation found in the design."""
    operator: str           # 'adder', 'multiplier', etc.
    expression: str         # canonical string
    target: str             # LHS signal
    operands: Set[str]      # leaf identifiers
    in_case_branch: int     # -1 if not in case, else branch index
    case_signal: str = ""   # case selector signal


@dataclass
class CSECandidate:
    """A common subexpression found in multiple places."""
    expression: str
    count: int
    targets: List[str]      # signals that use this expression
    operator: str           # 'adder', etc.
    operands: Set[str]


@dataclass
class ShareableGroup:
    """Arithmetic ops in mutually-exclusive case branches."""
    operator: str           # 'adder', 'multiplier'
    case_signal: str        # the case selector
    ops: List[ArithOp]
    num_branches: int
    operand_width: int = 0  # will be filled from signal data


@dataclass
class ASTAnalysis:
    """Complete AST analysis results."""
    arith_ops: List[ArithOp] = field(default_factory=list)
    cse_candidates: List[CSECandidate] = field(default_factory=list)
    shareable_groups: List[ShareableGroup] = field(default_factory=list)
    constant_assigns: List[Tuple[str, str]] = field(default_factory=list)
    all_assigned: Set[str] = field(default_factory=set)
    all_read: Set[str] = field(default_factory=set)
    all_declared: Set[str] = field(default_factory=set)


# ═══════════════════════════════════════════════════════════════
# ANALYZER
# ═══════════════════════════════════════════════════════════════

def analyze_ast(design_path: Path) -> ASTAnalysis:
    """Deep AST analysis: expressions, CSE, resource sharing, constants."""

    result = ASTAnalysis()

    try:
        ast, _ = pv_parse([str(design_path)])
    except Exception:
        return result

    # Collect all declarations
    for decl_type in [Input, Output, Reg, Wire]:
        for d in _find(ast, decl_type):
            if hasattr(d, 'name'):
                result.all_declared.add(d.name)

    # Analyze all assignments
    for assign_type in [NonblockingSubstitution, BlockingSubstitution, Assign]:
        for a in _find(ast, assign_type):
            lhs = expr_str(a.left)
            result.all_assigned.add(lhs)

            # Collect read signals
            if hasattr(a, 'right'):
                result.all_read.update(_operands(a.right))

            # Check for constant RHS
            rhs = a.right if hasattr(a, 'right') else None
            if rhs:
                rhs_inner = rhs.var if isinstance(rhs, Rvalue) and hasattr(rhs, 'var') else rhs
                if isinstance(rhs_inner, IntConst):
                    result.constant_assigns.append((lhs, str(rhs_inner.value)))

    # Find arithmetic ops with context (case branch info)
    _extract_arith_ops(ast, result)

    # CSE: find duplicate expressions
    expr_map = {}  # canonical_str -> [(target, operator, operands)]
    for op in result.arith_ops:
        expr_map.setdefault(op.expression, []).append(op)

    for expr, ops in expr_map.items():
        if len(ops) > 1:
            result.cse_candidates.append(CSECandidate(
                expression=expr, count=len(ops),
                targets=[o.target for o in ops],
                operator=ops[0].operator,
                operands=ops[0].operands))

    # Resource sharing: find same-type ops in different case branches
    _extract_shareable(result)

    return result


def _extract_arith_ops(ast, result: ASTAnalysis):
    """Extract all arithmetic ops with case-branch context."""

    # First handle ops inside case statements
    for cs in _find(ast, CaseStatement):
        case_sig = expr_str(cs.comp)
        for branch_idx, item in enumerate(cs.caselist):
            for assign_type in [NonblockingSubstitution, BlockingSubstitution]:
                for a in _find(item, assign_type):
                    lhs = expr_str(a.left)
                    rhs = a.right if hasattr(a, 'right') else None
                    if not rhs:
                        continue
                    for op_type in OP_TYPES:
                        for op in _find(rhs, op_type):
                            result.arith_ops.append(ArithOp(
                                operator=OP_NAMES[op_type],
                                expression=expr_str(op),
                                target=lhs,
                                operands=_operands(op),
                                in_case_branch=branch_idx,
                                case_signal=case_sig))

    # Then find ops NOT in case statements (top-level assigns, if blocks)
    case_nodes = set(id(cs) for cs in _find(ast, CaseStatement))

    for always in _find(ast, Always):
        for assign_type in [NonblockingSubstitution, BlockingSubstitution]:
            for a in _find(always, assign_type):
                # Skip if this assign is inside a case statement (already handled)
                # Simple check: if the op is already in result.arith_ops, skip
                lhs = expr_str(a.left)
                rhs = a.right if hasattr(a, 'right') else None
                if not rhs:
                    continue
                for op_type in OP_TYPES:
                    for op in _find(rhs, op_type):
                        key = (lhs, expr_str(op))
                        already = any(
                            (o.target, o.expression) == key and o.in_case_branch >= 0
                            for o in result.arith_ops)
                        if not already:
                            result.arith_ops.append(ArithOp(
                                operator=OP_NAMES[op_type],
                                expression=expr_str(op),
                                target=lhs,
                                operands=_operands(op),
                                in_case_branch=-1))


def _extract_shareable(result: ASTAnalysis):
    """Find arithmetic ops that can share hardware (mutually exclusive branches)."""

    # Group by (case_signal, operator_type)
    groups = {}
    for op in result.arith_ops:
        if op.in_case_branch < 0:
            continue
        key = (op.case_signal, op.operator)
        groups.setdefault(key, []).append(op)

    for (case_sig, op_type), ops in groups.items():
        branches = set(o.in_case_branch for o in ops)
        if len(branches) >= 2:
            result.shareable_groups.append(ShareableGroup(
                operator=op_type, case_signal=case_sig,
                ops=ops, num_branches=len(branches)))
