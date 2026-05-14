"""
═══════════════════════════════════════════════════════════════════════════════
FORMAL EQUIVALENCE CHECKER (FEC) — RTL-AUTOPILOT

Industry-standard formal equivalence checking using Yosys.
Proves that two Verilog designs are functionally identical (same I/O behavior
for all possible input sequences) or provides a counterexample.

Two verification methods, used in cascade:
  1. EQUIV FLOW  — Yosys equiv_make / equiv_struct / equiv_simple / equiv_induct
                   Best for designs that share structural similarity (optimization).
  2. MITER + SAT — Builds a miter circuit and runs SAT solver to prove equivalence.
                   More robust for structurally different designs.

Usage:
    from shared.formal_equivalence import (
        formal_equivalence_check, FECResult, FECStatus,
    )

    result = formal_equivalence_check(original_code, modified_code)
    if result.status == FECStatus.EQUIVALENT:
        print("Designs are formally equivalent!")
    elif result.status == FECStatus.NOT_EQUIVALENT:
        print(f"Designs differ: {result.counterexample}")
    elif result.status == FECStatus.UNDETERMINED:
        print(f"Could not prove: {result.message}")

Integration:
    - Hard gate in Stage 3 optimization (behavior must be preserved)
    - Hard gate in validate_modified_verilog() when mode="optimization"
    - Called from pipeline_orchestrator post-optimization re-verify

Author: RTL-Autopilot Team
═══════════════════════════════════════════════════════════════════════════════
"""

import os
import re
import shutil
import subprocess
import tempfile
import logging
from enum import Enum
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

logger = logging.getLogger("rtl_autopilot.fec")


# ═══════════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

class FECStatus(Enum):
    """Formal equivalence check result status."""
    EQUIVALENT = "equivalent"               # Proven equivalent (SAT UNSAT on miter)
    NOT_EQUIVALENT = "not_equivalent"       # Counterexample found
    UNDETERMINED = "undetermined"           # Solver could not decide (timeout, resource)
    ERROR = "error"                         # Tool error (parse fail, missing tool, etc.)
    SKIPPED = "skipped"                     # FEC skipped (e.g., no Yosys installed)


class FECMethod(Enum):
    """Which verification method produced the result."""
    EQUIV_FLOW = "equiv_flow"               # Yosys equiv_* commands
    MITER_SAT = "miter_sat"                 # Miter circuit + SAT solver
    COMBINED = "combined"                   # Both methods agreed
    NONE = "none"                           # No method ran


@dataclass
class CounterExample:
    """A concrete input assignment that distinguishes the two designs."""
    cycle: int = 0                          # Clock cycle where divergence occurs
    inputs: Dict[str, str] = field(default_factory=dict)   # {signal: value}
    gold_outputs: Dict[str, str] = field(default_factory=dict)  # {signal: value}
    gate_outputs: Dict[str, str] = field(default_factory=dict)  # {signal: value}
    differing_outputs: List[str] = field(default_factory=list)
    # Raw counterexample text block from Yosys SAT output. Always preserved so
    # downstream consumers (PR comments, audit log, AI repair prompt) have
    # human-readable evidence even when structured parsing is partial.
    raw_text: str = ""

    @property
    def has_evidence(self) -> bool:
        """True if this counterexample carries any actionable information."""
        return bool(
            self.inputs or self.gold_outputs or self.gate_outputs or self.raw_text
        )

    def __str__(self) -> str:
        parts = [f"Cycle {self.cycle}:"]
        if self.inputs:
            parts.append(f"  Inputs: {self.inputs}")
        for sig in self.differing_outputs:
            gold_val = self.gold_outputs.get(sig, "?")
            gate_val = self.gate_outputs.get(sig, "?")
            parts.append(f"  {sig}: gold={gold_val} vs gate={gate_val}")
        if not self.inputs and not self.differing_outputs and self.raw_text:
            parts.append("  Raw SAT trace:")
            parts.append("    " + "\n    ".join(self.raw_text.splitlines()[:30]))
        return "\n".join(parts)


@dataclass
class FECResult:
    """Complete result from formal equivalence checking."""
    status: FECStatus
    method: FECMethod = FECMethod.NONE
    message: str = ""

    # Equivalence details
    equivalent_points: int = 0              # Number of proven-equivalent output bits
    total_points: int = 0                   # Total output bits checked
    unresolved_points: int = 0              # Output bits that couldn't be resolved

    # Counterexample (if NOT_EQUIVALENT)
    counterexample: Optional[CounterExample] = None

    # Diagnostics
    gold_module: str = ""
    gate_module: str = ""
    gold_ports: List[str] = field(default_factory=list)
    gate_ports: List[str] = field(default_factory=list)
    port_mismatches: List[str] = field(default_factory=list)
    # B6: every module declaration seen in the source — surfaced on ERROR so
    # users (and future CLI / GitHub Action output) can show which modules
    # were discovered when an explicit/auto selection failed.
    discovered_modules: Dict[str, List[str]] = field(default_factory=dict)

    # Timing
    runtime_seconds: float = 0.0

    # Raw tool output (for debugging)
    yosys_log: str = ""
    yosys_script: str = ""

    @property
    def passed(self) -> bool:
        return self.status == FECStatus.EQUIVALENT

    @property
    def summary(self) -> str:
        if self.status == FECStatus.EQUIVALENT:
            return (f"FEC PASS: {self.equivalent_points}/{self.total_points} "
                    f"output bits proven equivalent ({self.method.value}, "
                    f"{self.runtime_seconds:.1f}s)")
        elif self.status == FECStatus.NOT_EQUIVALENT:
            diff = (self.counterexample.differing_outputs
                    if self.counterexample else [])
            return (f"FEC FAIL: designs differ on {diff} "
                    f"({self.method.value}, {self.runtime_seconds:.1f}s)")
        elif self.status == FECStatus.UNDETERMINED:
            return (f"FEC UNDETERMINED: {self.unresolved_points} unresolved "
                    f"of {self.total_points} points ({self.message})")
        elif self.status == FECStatus.ERROR:
            return f"FEC ERROR: {self.message}"
        else:
            return f"FEC SKIPPED: {self.message}"


# ═══════════════════════════════════════════════════════════════════════════════
# YOSYS AVAILABILITY CHECK
# ═══════════════════════════════════════════════════════════════════════════════

_yosys_path: Optional[str] = None
_yosys_checked: bool = False


def _find_yosys() -> Optional[str]:
    """Find Yosys binary. Caches result."""
    global _yosys_path, _yosys_checked
    if _yosys_checked:
        return _yosys_path

    _yosys_checked = True

    # Check PATH
    path = shutil.which("yosys")
    if path:
        _yosys_path = path
        return _yosys_path

    # Check common install locations
    for candidate in [
        "/usr/local/bin/yosys",
        "/opt/homebrew/bin/yosys",
        "/usr/bin/yosys",
        os.path.expanduser("~/.local/bin/yosys"),
        # OSS CAD Suite
        os.path.expanduser("~/oss-cad-suite/bin/yosys"),
        "/opt/oss-cad-suite/bin/yosys",
    ]:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            _yosys_path = candidate
            return _yosys_path

    _yosys_path = None
    return None


def yosys_available() -> bool:
    """Check if Yosys is installed and accessible."""
    return _find_yosys() is not None


def get_yosys_version() -> Optional[str]:
    """Get Yosys version string, or None if not installed."""
    yosys = _find_yosys()
    if not yosys:
        return None
    try:
        proc = subprocess.run(
            [yosys, "--version"],
            capture_output=True, text=True, timeout=5,
        )
        return proc.stdout.strip() or proc.stderr.strip()
    except Exception:
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# PORT COMPATIBILITY PRE-CHECK
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_ports_from_code(code: str) -> Dict[str, Dict]:
    """
    Extract port declarations from Verilog code.
    Returns {port_name: {direction, width_str, is_signed}}.
    """
    ports = {}
    # Match: input/output/inout [wire|reg] [signed] [[N:M]] name
    pattern = re.compile(
        r'(input|output|inout)\s+'
        r'(?:(wire|reg)\s+)?'
        r'(signed\s+)?'
        r'(?:\[([^\]]+)\]\s*)?'
        r'(\w+)',
        re.MULTILINE,
    )
    for m in pattern.finditer(code):
        direction = m.group(1)
        width_str = m.group(4) or ""
        is_signed = bool(m.group(3))
        name = m.group(5)
        ports[name] = {
            "direction": direction,
            "width": width_str,
            "signed": is_signed,
        }
    return ports


def _check_port_compatibility(
    gold_code: str, gate_code: str,
) -> Tuple[bool, List[str]]:
    """
    Pre-flight check: do gold and gate have compatible port interfaces?
    FEC requires identical port names, directions, and widths.

    Returns (compatible, list_of_issues).
    """
    gold_ports = _extract_ports_from_code(gold_code)
    gate_ports = _extract_ports_from_code(gate_code)
    issues = []

    # Check gold ports exist in gate
    for name, ginfo in gold_ports.items():
        if name not in gate_ports:
            issues.append(f"Port '{name}' missing in modified design")
            continue
        minfo = gate_ports[name]
        if ginfo["direction"] != minfo["direction"]:
            issues.append(
                f"Port '{name}' direction changed: "
                f"{ginfo['direction']} -> {minfo['direction']}"
            )
        if ginfo["width"] != minfo["width"]:
            issues.append(
                f"Port '{name}' width changed: "
                f"[{ginfo['width']}] -> [{minfo['width']}]"
            )

    # Check gate doesn't have extra ports
    for name in gate_ports:
        if name not in gold_ports:
            issues.append(f"Port '{name}' added in modified design (not in original)")

    return len(issues) == 0, issues


# ═══════════════════════════════════════════════════════════════════════════════
# MODULE DISCOVERY AND SELECTION (B6)
#
# Two failure modes that B6 is built to prevent:
#
#   1. Silent fallback to the wrong module. The pre-B6 heuristic returned the
#      *last* module declaration when several non-instantiated modules were
#      present (e.g. picorv32.v has 4 non-instantiated modules — the pre-B6
#      logic silently picked `picorv32_wb`). Two identical inputs would then
#      return EQUIVALENT for a module the user never intended to verify —
#      a quiet trust regression sibling to B9 even though no FEC primitive
#      misbehaved.
#
#   2. Incorrect explicit module name. Passing `gold_module="foobar"` where
#      the file has no such module previously dropped through to Yosys with
#      a cryptic `ERROR: Module \\foobar not found` deep in the log. B6
#      validates the name up front and returns a clear ERROR with the list
#      of modules actually present.
#
# Soundness preserved: nothing here weakens the B9 contract. We only fail
# *earlier* and more loudly; we never bias toward EQUIVALENT.
# ═══════════════════════════════════════════════════════════════════════════════


@dataclass
class ModuleDiscovery:
    """Result of analysing a Verilog source's module hierarchy."""
    all_modules: List[str] = field(default_factory=list)        # declaration order
    instantiated: Set[str] = field(default_factory=set)         # used by some other module
    top_candidates: List[str] = field(default_factory=list)     # declared but never instantiated
    helper_modules: List[str] = field(default_factory=list)     # declared AND instantiated


def _discover_modules(code: str) -> ModuleDiscovery:
    """Pure-Python static analysis of Verilog module declarations and
    instantiations. Used by both `_extract_module_name` (legacy auto-detect)
    and `_resolve_module` (B6 strict resolver).

    The instantiation detector looks for ``MOD inst (`` or ``MOD #(...) inst (``
    patterns that are NOT preceded by the keyword ``module`` (which would
    be the declaration site). It is regex-based and therefore *best-effort*:
    macro-generated instantiations or unusual whitespace may be missed.
    On a missed instantiation a helper would be classified as a top candidate,
    which leads to an ambiguity error rather than a silent wrong-module
    selection — the conservative direction.
    """
    all_modules = re.findall(r'\bmodule\s+(\w+)', code)
    if not all_modules:
        return ModuleDiscovery()

    instantiated: Set[str] = set()
    for mod_name in all_modules:
        pattern = re.compile(
            r'\b' + re.escape(mod_name) + r'\s+(?:#\s*\([^)]*\)\s+)?\w+\s*\(',
        )
        for m in pattern.finditer(code):
            before = code[max(0, m.start() - 20):m.start()]
            if 'module' not in before:
                instantiated.add(mod_name)
                break  # one instantiation is enough to classify

    top_candidates = [m for m in all_modules if m not in instantiated]
    helpers = [m for m in all_modules if m in instantiated]
    return ModuleDiscovery(
        all_modules=all_modules,
        instantiated=instantiated,
        top_candidates=top_candidates,
        helper_modules=helpers,
    )


def list_modules(code: str) -> Dict[str, List[str]]:
    """Public helper: enumerate modules declared in a Verilog source.

    Returns a dict suitable for diagnostics / CLI / GitHub Action output:

        {
          "all": [...],          # declaration order
          "top_candidates": [...],
          "helpers": [...],
        }

    A "top candidate" is a module that does not appear to be instantiated
    elsewhere in the same file. A "helper" is one that does. Detection is
    best-effort static analysis on a single source string — it does not
    cross file boundaries.
    """
    d = _discover_modules(code)
    return {
        "all": list(d.all_modules),
        "top_candidates": list(d.top_candidates),
        "helpers": list(d.helper_modules),
    }


def _extract_module_name(code: str) -> Optional[str]:
    """Legacy auto-detect entry point. Returns a best-guess top module name.

    Kept for backwards compatibility with callers and tests that only need a
    single answer. The B6-strict path used by `formal_equivalence_check` is
    `_resolve_module`, which surfaces ambiguity as an ERROR rather than
    silently picking the last candidate.
    """
    d = _discover_modules(code)
    if not d.all_modules:
        return None
    if len(d.all_modules) == 1:
        return d.all_modules[0]
    if d.top_candidates:
        # Last non-instantiated module — historical behaviour.
        return d.top_candidates[-1]
    return d.all_modules[-1]


def _resolve_module(
    code: str,
    explicit: Optional[str],
    role: str,
) -> Tuple[Optional[str], Optional[str], ModuleDiscovery]:
    """B6: strict resolver for gold/gate module selection.

    Returns ``(resolved_name, error_message, discovery)``. When
    ``error_message`` is not None it is the diagnostic to surface in the
    FECResult — the contract is:

      * explicit name + present in file               → (name, None, ...)
      * explicit name + NOT present                   → (None, ERROR, ...)
      * no explicit, single module                    → (name, None, ...)
      * no explicit, single top candidate             → (name, None, ...)
      * no explicit, MULTIPLE top candidates          → (None, ERROR, ...)
      * no explicit, NO top candidates (all helpers)  → (None, ERROR, ...)

    Ambiguity is never silently resolved by picking a "last" candidate —
    that was the pre-B6 silent-fallback behaviour the user explicitly
    forbade in the B6 brief. `role` ("gold" / "gate") is interpolated into
    the diagnostic so the message reads naturally on either side.
    """
    discovery = _discover_modules(code)

    if not discovery.all_modules:
        return None, (
            f"Could not extract module name from {role} (no `module` "
            "declaration found in the source)."
        ), discovery

    if explicit is not None:
        if explicit not in discovery.all_modules:
            return None, (
                f"Module '{explicit}' not found in {role} source. "
                f"Discovered modules: {discovery.all_modules}. "
                f"Top candidates (not instantiated within this file): "
                f"{discovery.top_candidates}. "
                f"Pass {role}_module='<name>' with one of the discovered names."
            ), discovery
        return explicit, None, discovery

    # Auto-detect — single declaration is always unambiguous.
    if len(discovery.all_modules) == 1:
        return discovery.all_modules[0], None, discovery

    # Exactly one top candidate — typical "top + helpers" file.
    if len(discovery.top_candidates) == 1:
        return discovery.top_candidates[0], None, discovery

    if len(discovery.top_candidates) > 1:
        return None, (
            f"Ambiguous top module in {role} source: "
            f"{len(discovery.top_candidates)} candidates are not "
            f"instantiated by any other module in this file "
            f"({discovery.top_candidates}). Refusing to pick one "
            f"silently — pass {role}_module='<name>' to "
            f"formal_equivalence_check. All discovered modules: "
            f"{discovery.all_modules}."
        ), discovery

    # No top candidates: every module is instantiated by another (cyclic, or
    # the file is a library of leaf cells all referenced internally).
    return None, (
        f"No top-level module identified in {role} source: every "
        f"discovered module is instantiated by another in this file "
        f"({discovery.all_modules}). Pass {role}_module='<name>' "
        f"explicitly to specify the target."
    ), discovery


# ═══════════════════════════════════════════════════════════════════════════════
# YOSYS SCRIPT GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

# B4: SystemVerilog assertion-family macros that real RTL almost always uses in
# function-like form: `\`assert(expr)`, `\`assume(expr)`, … When the caller
# passes a bare name (e.g. `define_macros={"assert": ""}`) we expand to a
# function-like no-op definition so the common usage parses.
#
# This is purely a *parsing* shim. The macro body is empty — it does NOT
# enforce any property, prove anything, or surface a counterexample. It exists
# so that designs which embed these directives can be read by Yosys when the
# caller has no expansion to supply.
_SVA_FUNCTION_LIKE_MACROS = frozenset({
    "assert", "assume", "cover", "expect", "restrict",
})


def _build_defines_header(define_macros: Dict[str, str]) -> str:
    """
    Render a Verilog header-file body that defines the given macros.

    Key forms accepted:
      - bare name ("FOO") for a simple text macro      -> `define FOO <body>
      - bare name in {assert, assume, cover, expect, restrict}
                                                       -> `define name(_fec_arg) <body>
        because picorv32-style RTL invokes them as `assert(...)`
      - function-like form ("foo(x)", "foo(x,y)")      -> `define foo(x) <body>
        emitted verbatim, so the caller can encode multi-arg macros explicitly

    The body of every macro is whatever the caller passes; the empty string is
    the conventional "no-op shim" body for assertion-family macros.
    """
    lines = [
        "// Auto-generated by formal_equivalence_check(define_macros=...).",
        "// This is a parsing shim only — bodies are not enforced.",
    ]
    for name, body in define_macros.items():
        body_str = "" if body is None else str(body)
        if "(" in name:
            # Caller specified the parameter list themselves.
            spec = name
        elif name in _SVA_FUNCTION_LIKE_MACROS:
            # Real RTL invokes these as `name(expr)` — emit function-like form
            # so both `\\`name(x)` and bare `\\`name` resolve.
            spec = f"{name}(_fec_arg)"
        else:
            spec = name
        # `\\`define NAME` (with empty body) is valid Verilog. Strip the
        # trailing space when body is empty to keep the file tidy.
        if body_str:
            lines.append(f"`define {spec} {body_str}")
        else:
            lines.append(f"`define {spec}")
    return "\n".join(lines) + "\n"


def _build_equiv_script(
    gold_file: str,
    gate_file: str,
    gold_module: str,
    gate_module: str,
    timeout_seconds: int = 120,
    defines_file: Optional[str] = None,
    equiv_simple_seq: int = 5,
    equiv_induct_depth: int = 10,
) -> str:
    """
    Build Yosys script for equiv_* flow.

    Flow:
      1. Read gold design, rename module to __gold
      2. Read gate design, rename module to __gate
      3. equiv_make: create equivalence checking module
      4. equiv_struct: prove equivalence via structural matching
      5. equiv_simple -seq <equiv_simple_seq>: prove remaining points via
         SAT on cones (per-cone, sound — not a BMC bound)
      6. equiv_induct -seq <equiv_induct_depth>: prove sequential
         equivalence via k-induction (sound: a successful k-induction
         proves forever-equivalence)
      7. equiv_status -assert: fail if any unproven points remain

    The `-seq` knobs only affect what the equiv flow can *converge on*.
    They never relax the soundness contract: a successful equiv flow is
    still a sound EQUIVALENT verdict at any value of these knobs, and a
    failure of the equiv flow at any value still drops back to
    UNDETERMINED rather than EQUIVALENT (B9 contract).
    """
    defines_prelude = ""
    if defines_file:
        defines_prelude = (
            "# ── B4: pre-load user-supplied `define macros ──\n"
            f"read_verilog {defines_file}\n\n"
        )

    script = f"""\
# ═══ FORMAL EQUIVALENCE CHECK — EQUIV FLOW ═══
# Gold: {gold_file}
# Gate: {gate_file}

{defines_prelude}# ── Read gold design, flatten and rename ──
read_verilog {gold_file}
hierarchy -top {gold_module}
proc
flatten
memory
# B9 follow-up: convert async-reset FFs to sync-reset so equiv_simple's
# per-cone SAT can run. Without this, designs with `always @(posedge clk
# or negedge rst_n)` trip "No SAT model available for async FF" and the
# whole equiv flow errors out, forcing the auto-mode fall back to miter
# BMC — which is unsound for sequential designs (see B9). Doing the
# conversion symmetrically on gold and gate preserves equivalence.
async2sync
opt_clean
rename {gold_module} __gold

# ── Read gate design, flatten and rename ──
# (no hierarchy call — it would remove __gold as "unused")
read_verilog {gate_file}
proc
flatten {gate_module}
memory
async2sync
opt_clean
rename {gate_module} __gate

# ── Create equivalence checking module ──
equiv_make __gold __gate equiv_mod
hierarchy -top equiv_mod

# ── Phase 1: Structural equivalence ──
# Matches structurally identical logic cones — fast, handles most points
equiv_struct

# ── Phase 2: SAT-based equivalence on remaining cones ──
# Proves individual output cones using bounded SAT
equiv_simple -seq {equiv_simple_seq} -undef

# ── Phase 3: Sequential induction ──
# Proves remaining points using k-induction (handles state elements).
# This is the only path that produces a SOUND forever-equivalence verdict
# for sequential designs in this engine — the miter+SAT flow used as a
# fallback can only do bounded model checking (see B9). Larger
# equiv_induct depths only widen the set of points the engine can close;
# they never relax soundness.
equiv_induct -seq {equiv_induct_depth}

# ── Report status ──
equiv_status -assert
"""
    return script


def _build_miter_script(
    gold_file: str,
    gate_file: str,
    gold_module: str,
    gate_module: str,
    timeout_seconds: int = 120,
    defines_file: Optional[str] = None,
    bmc_depth: int = 50,
) -> str:
    """
    Build Yosys script for miter + SAT flow.

    Constructs a miter circuit: same inputs drive both designs,
    outputs are XOR'd. If trigger (any XOR output) can be driven high,
    the designs are NOT equivalent. SAT proves trigger is always 0.

    This method is more robust for designs with significant structural
    differences but may be slower for large sequential designs.

    `bmc_depth` controls the `-seq N` argument to Yosys' `sat -prove`.
    Larger N widens the bounded-model-checking horizon, which both
      (a) catches more counterexamples that live deeper in the unrolled
          design, and
      (b) increases SAT runtime roughly linearly (sometimes worse).
    Soundness contract is *independent* of `bmc_depth`: a bare miter SAT
    pass at any depth is still bounded model checking, and the auto
    branch of `formal_equivalence_check` continues to demote miter-only
    "no model found" to UNDETERMINED rather than EQUIVALENT (B9).
    """
    defines_prelude = ""
    if defines_file:
        defines_prelude = (
            "# ── B4: pre-load user-supplied `define macros ──\n"
            f"read_verilog {defines_file}\n\n"
        )

    script = f"""\
# ═══ FORMAL EQUIVALENCE CHECK — MITER + SAT ═══
# Gold: {gold_file}
# Gate: {gate_file}

{defines_prelude}# ── Read gold design, flatten and rename ──
read_verilog {gold_file}
hierarchy -top {gold_module}
proc
flatten
memory
async2sync
clk2fflogic
opt_clean
rename {gold_module} __gold

# ── Read gate design, flatten and rename ──
# (no hierarchy call — it would remove __gold as "unused")
read_verilog {gate_file}
proc
flatten {gate_module}
memory
async2sync
clk2fflogic
opt_clean
rename {gate_module} __gate

# ── Build miter circuit ──
# Connects identical inputs, XORs outputs, trigger = any difference
miter -equiv -flatten -make_outputs -make_assert __gold __gate __miter

# ── Flatten and optimize miter ──
hierarchy -top __miter
flatten
opt -full

# ── Run SAT solver ──
# -prove trigger 0: prove that trigger (output difference) is always 0
# -seq N: check up to N clock cycles for sequential designs
# -set-init-zero: assume all FFs start at 0 (industry standard reset assumption)
# -show-all -show-inputs -show-outputs: capture full counterexample
sat -prove trigger 0 -seq {bmc_depth} -set-init-zero -show-all -show-inputs -show-outputs __miter
"""
    return script


# ═══════════════════════════════════════════════════════════════════════════════
# YOSYS OUTPUT PARSING
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_equiv_status(log: str) -> Tuple[FECStatus, int, int, int]:
    """
    Parse equiv_status output from Yosys log.

    Returns (status, equivalent_points, total_points, unresolved_points).

    Yosys equiv_status output format:
      Equivalence successfully proven!
    or:
      Found N unproven $equiv cells:
    """
    equivalent = 0
    total = 0
    unresolved = 0

    # Parse equiv_status summary lines
    # "Equivalence successfully proven!"
    if re.search(r'Equivalence successfully proven', log):
        # Count proven points from earlier log lines
        m = re.search(r'Of\s+(\d+)\s+cells,\s+(\d+)\s+are\s+proven', log)
        if m:
            total = int(m.group(1))
            equivalent = int(m.group(2))
        else:
            # Fallback: look for equiv_struct/equiv_simple proven counts
            proven = len(re.findall(r'Proved \d+ equivalence', log))
            total = equivalent = max(proven, 1)
        return FECStatus.EQUIVALENT, equivalent, total, 0

    # "Found N unproven $equiv cells"
    m = re.search(r'Found\s+(\d+)\s+unproven', log)
    if m:
        unresolved = int(m.group(1))

    # Parse proven counts
    proven_matches = re.findall(r'Proved\s+(\d+)\s+equivalence', log)
    for pm in proven_matches:
        equivalent += int(pm)

    # Total = proven + unresolved
    total = equivalent + unresolved

    # B1 fix: `equiv_status -assert` exits with error whenever any $equiv cell is
    # unproven. That does NOT mean the designs differ — it means the equiv flow
    # (equiv_struct + equiv_simple + equiv_induct -seq 10) gave up. Treat as
    # UNDETERMINED so the caller can fall back to miter+SAT. A genuine functional
    # mismatch is reported by the miter flow as an assertion violation; the
    # `ASSERT FAILED` branch below catches that.
    if re.search(r"unproven.*equiv.*equiv_status", log):
        return FECStatus.UNDETERMINED, equivalent, total, unresolved

    # Generic assertion failure: a hard `ASSERT FAILED` line is emitted by the
    # SAT engine when a miter trigger fires (i.e. a real counterexample). This
    # path is exercised by the miter flow, not by `equiv_status -assert`.
    if re.search(r'ASSERT FAILED|assert failed', log):
        return FECStatus.NOT_EQUIVALENT, equivalent, total, unresolved

    if unresolved > 0:
        return FECStatus.UNDETERMINED, equivalent, total, unresolved

    # If equiv_status ran but no clear result
    if equivalent > 0:
        return FECStatus.EQUIVALENT, equivalent, total, 0

    return FECStatus.UNDETERMINED, 0, 0, 0


def _parse_miter_sat(log: str) -> Tuple[FECStatus, Optional[CounterExample]]:
    """
    Parse miter + SAT output from Yosys log.

    SAT outcomes:
      "SAT proof finished - noass*ertions are violated!"
          → EQUIVALENT
      "SAT proof finished - modelass*erts VIOLATED"
          → NOT_EQUIVALENT (+ counterexample)
      "SAT temporal induction failed!"
          → UNDETERMINED
    """
    cex = None

    # ── Yosys 0.63 SAT output patterns ──
    # EQUIVALENT:      "SAT proof finished - no model found: SUCCESS!"
    # NOT EQUIVALENT:  "SAT proof finished - model found: FAIL!"

    # Check for successful proof (no counterexample found)
    if re.search(r'SAT proof finished.*no model found.*SUCCESS', log):
        return FECStatus.EQUIVALENT, None

    # Check for no assertions violated (alternative wording)
    if re.search(r'no\s+assertions?\s+are\s+violated', log, re.IGNORECASE):
        return FECStatus.EQUIVALENT, None

    # Check for UNSATISFIABLE (miter trigger cannot be 1 → equivalent)
    if re.search(r'UNSATISFIABLE|UNSAT', log):
        return FECStatus.EQUIVALENT, None

    # Check for counterexample found (model found → designs differ)
    if re.search(r'SAT proof finished.*model found.*FAIL', log):
        cex = _extract_counterexample(log)
        return FECStatus.NOT_EQUIVALENT, cex

    # Check for assertion violation (alternative wording)
    if re.search(r'assertions?\s+(?:are\s+)?violated|VIOLATED', log, re.IGNORECASE):
        cex = _extract_counterexample(log)
        return FECStatus.NOT_EQUIVALENT, cex

    # Check for SAT solving "the problem is SATISFIABLE" (miter trigger can be 1)
    if re.search(r'SAT\s+solving.*SATISFIABLE', log):
        cex = _extract_counterexample(log)
        return FECStatus.NOT_EQUIVALENT, cex

    # Timeout or inconclusive
    if re.search(r'timeout|TIMEOUT|timed\s+out', log, re.IGNORECASE):
        return FECStatus.UNDETERMINED, None

    # Induction failure
    if re.search(r'temporal\s+induction\s+failed', log, re.IGNORECASE):
        return FECStatus.UNDETERMINED, None

    return FECStatus.UNDETERMINED, None


def _extract_counterexample(log: str) -> Optional[CounterExample]:
    """
    Extract counterexample signal values from Yosys SAT output.

    Yosys output formats observed in the wild (cascade — try each in order):

    (1) Legacy `-show-all` line format (Yosys ≤ 0.20):
          \\input_a      1'0
          \\input_b      8'10110011

    (2) Yosys 0.62 tabular `-show-inputs -show-outputs` block, which the FEC
        miter flow uses:
          Signal Name        Dec       Hex     Bin
          ---------------    -------   ------  ------------
          \\a                 5         5       00000101
          \\__gold.q          1         1       1
          \\__gate.q          0         0       0
          ...
        We grab the block between the `Signal Name` header and the next blank
        line / "End of script" marker.

    In all cases we preserve the raw counterexample block in
    ``CounterExample.raw_text`` so downstream consumers (PR comment, AI
    repair prompt, audit log) have human-readable evidence even when
    structured parsing only catches a subset of signals.
    """
    cex = CounterExample()

    # ── (a) capture a raw evidence block, if Yosys printed a SAT trace ──
    # Yosys emits one or more `Signal Name` blocks after a SAT failure. Grab
    # the first one that follows a `model found` / `FAIL` / `VIOLATED` marker.
    raw_block = ""
    marker = re.search(
        r'(SAT proof finished[^\n]*(?:model found|FAIL|VIOLATED)[^\n]*'
        r'|assertions?\s+(?:are\s+)?violated[^\n]*'
        r'|SAT\s+solving[^\n]*SATISFIABLE[^\n]*)',
        log, re.IGNORECASE,
    )
    if marker:
        tail = log[marker.start():]
        block_m = re.search(
            r'(Signal\s+Name.*?)(?:\n\s*\n|\nEnd of script|\Z)',
            tail, re.DOTALL,
        )
        if block_m:
            raw_block = block_m.group(1).strip()
        else:
            # Fallback: keep the next ~40 lines after the SAT marker.
            raw_block = "\n".join(tail.splitlines()[:40]).strip()
    cex.raw_text = raw_block

    # ── (b) legacy format: `\name N'<bits>` per line ──
    legacy_pattern = re.compile(
        r'^\s+\\(\S+)\s+(\d+\'[01xz]+)',
        re.MULTILINE | re.IGNORECASE,
    )
    for m in legacy_pattern.finditer(log):
        _store_cex_signal(cex, m.group(1), m.group(2))

    # ── (c) Yosys 0.62 tabular format inside the raw block ──
    if raw_block:
        # Each row: `\name <dec> <hex> <bin>`  (whitespace separated).
        # The first column is the backslash-prefixed signal name; the last
        # whitespace-separated token is the binary value — the most useful
        # representation for downstream counterexample replay.
        for line in raw_block.splitlines():
            row = re.match(
                r'^\s*\\(\S+)\s+(-?\d+)\s+([0-9a-fA-Fxz]+)\s+([01xzXZ]+)\s*$',
                line,
            )
            if row:
                name, _dec, _hex, bin_val = row.groups()
                _store_cex_signal(cex, name, bin_val)
                continue
            # Looser fallback: `\name <bin>` (only one value column).
            row2 = re.match(r'^\s*\\(\S+)\s+([01xzXZ]+)\s*$', line)
            if row2:
                _store_cex_signal(cex, row2.group(1), row2.group(2))

    # ── (d) Identify differing outputs across __gold / __gate ──
    all_outputs = set(cex.gold_outputs.keys()) | set(cex.gate_outputs.keys())
    for sig in all_outputs:
        gold_val = cex.gold_outputs.get(sig)
        gate_val = cex.gate_outputs.get(sig)
        if gold_val != gate_val:
            cex.differing_outputs.append(sig)

    # ── (e) Cycle number, if reported ──
    cycle_match = re.search(
        r'time\s+step\s+(\d+)|cycle\s+(\d+)', log, re.IGNORECASE,
    )
    if cycle_match:
        cex.cycle = int(cycle_match.group(1) or cycle_match.group(2))

    # Return whenever we have *any* evidence — structured or raw — so the
    # caller can always show the user something concrete about the failure.
    return cex if cex.has_evidence else None


def _store_cex_signal(cex: CounterExample, name: str, value: str) -> None:
    """Route a parsed (name, value) pair into the right CounterExample bucket."""
    if name.startswith("__gold."):
        cex.gold_outputs[name[len("__gold."):]] = value
    elif name.startswith("__gate."):
        cex.gate_outputs[name[len("__gate."):]] = value
    else:
        cex.inputs[name] = value


# ═══════════════════════════════════════════════════════════════════════════════
# YOSYS EXECUTION
# ═══════════════════════════════════════════════════════════════════════════════

def _run_yosys_script(
    script: str,
    timeout_seconds: int = 120,
) -> Tuple[int, str, str]:
    """
    Execute a Yosys script and return (returncode, stdout, stderr).

    Writes script to temp file, runs yosys -s <script>.
    """
    yosys = _find_yosys()
    if not yosys:
        raise FileNotFoundError(
            "Yosys not found. Install with: brew install yosys\n"
            "Or: pip install yowasp-yosys (slower, pure-Python)\n"
            "Or: https://github.com/YosysHQ/oss-cad-suite-build/releases"
        )

    script_file = None
    try:
        # Write script to temp file
        fd, script_path = tempfile.mkstemp(suffix=".ys", prefix="fec_")
        script_file = script_path
        with os.fdopen(fd, 'w') as f:
            f.write(script)

        # Run Yosys (no -q: we need full output for parsing equiv_status/SAT results)
        proc = subprocess.run(
            [yosys, "-s", script_path],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )

        # Yosys puts most output on stdout even in -q mode for equiv/sat
        # Combine for parsing
        full_log = proc.stdout + "\n" + proc.stderr

        return proc.returncode, full_log, proc.stderr

    except subprocess.TimeoutExpired:
        return -1, "", f"Yosys timed out after {timeout_seconds}s"
    finally:
        if script_file and os.path.exists(script_file):
            os.unlink(script_file)


# ═══════════════════════════════════════════════════════════════════════════════
# B3B — SAFE-SUBSET SYSTEMVERILOG PRE-ELABORATION
# ═══════════════════════════════════════════════════════════════════════════════

# Supported frontend names. "auto" picks the safest available path.
_VALID_FRONTENDS: Tuple[str, ...] = ("auto", "verilog", "sv2v", "yosys_sv")


@dataclass
class _SVPreElab:
    """Result of the SV pre-elaboration step.

    On success, `.converted_gold` / `.converted_gate` carry the V2001 code
    that downstream stages consume; `.error_result` is None.
    On safe-failure, `.error_result` is a populated FECResult(status=ERROR)
    that the caller must return *immediately*. The caller must never silently
    proceed on safe-failure (false-EQUIVALENT risk).
    """
    converted_gold: str = ""
    converted_gate: str = ""
    frontend_used: str = "verilog"
    sv_features_detected: List[str] = field(default_factory=list)
    unsafe_features_detected: List[str] = field(default_factory=list)
    conversion_log: str = ""
    error_result: Optional["FECResult"] = None


def _preelaborate_sv(
    gold_code: str,
    gate_code: str,
    frontend: str,
    include_dirs: Optional[List[str]],
    sv_defines: Optional[Dict[str, str]],
) -> _SVPreElab:
    """
    Resolve SV inputs to plain Verilog-2001 before the FEC flow runs.

    Behavior follows the B3B safety contract:
      * "verilog" frontend — pass-through, never touches sv_converter
        (legacy path; preserves the existing behavior).
      * "auto" — if neither gold nor gate uses SV features → "verilog"
        pass-through; else apply the unsafe-construct deny-list (refuse
        with ERROR if any match), then prefer sv2v if installed, else
        yosys_sv as the safe-subset fallback.
      * "sv2v" — explicit; ERROR if sv2v is not installed.
      * "yosys_sv" — explicit; uses Yosys-native `-sv` with -formal.

    The deny-list (interfaces, packages, classes, modports, foreach,
    streaming) is enforced *before* any conversion attempt. An unresolved
    ``include` is also a hard refuse. These constructs are exactly the
    R02/R03/R10/R13 cases from the B3A audit (docs/B3_SYSTEMVERILOG_AUDIT.md).

    On every refusal path the error_result.message clearly states WHY the
    case is unsafe and WHAT the user can do (typically: install sv2v or
    refactor the design).
    """
    from foundation.dialect_detector import (
        sv_features_used, strong_sv_features,
        hard_unsafe_sv_features, sv2v_required_features,
        unresolved_includes,
    )
    from foundation.sv_converter import (
        sv2v_available,
        convert_sv_string_sv2v,
        convert_sv_string_yosys_native,
    )

    if frontend not in _VALID_FRONTENDS:
        return _SVPreElab(
            error_result=FECResult(
                status=FECStatus.ERROR,
                message=(
                    f"Unknown frontend '{frontend}'. "
                    f"Must be one of: {', '.join(_VALID_FRONTENDS)}."
                ),
            ),
        )

    # Reporting uses the wider feature list; routing uses the STRONG subset.
    # Weak indicators alone (inc_dec_op, apostrophe_lit) do not trigger the SV
    # path — picorv32.v carries `--` in its copyright header which would
    # otherwise misroute a plain Verilog file through Yosys-native -sv and
    # silently mangle assert(...) into an escaped identifier (B3B regression
    # found during integration).
    sv_features = sorted(sv_features_used(gold_code) | sv_features_used(gate_code))
    routing_features = strong_sv_features(gold_code) | strong_sv_features(gate_code)
    needs_sv_path = bool(routing_features)

    # If the caller forces "verilog", pass through. Existing B1–B9 paths
    # continue to behave exactly as before — no behavior change.
    if frontend == "verilog":
        return _SVPreElab(
            converted_gold=gold_code,
            converted_gate=gate_code,
            frontend_used="verilog",
            sv_features_detected=sv_features,
        )

    # No strong SV indicator → treat as V2001 even under "auto" / "sv2v" /
    # "yosys_sv" (the latter two would only apply when SV is actually present).
    if not needs_sv_path:
        return _SVPreElab(
            converted_gold=gold_code,
            converted_gate=gate_code,
            frontend_used="verilog",
            sv_features_detected=sv_features,
        )

    # Hard-unsafe enforcement — runs BEFORE any conversion attempt.
    # Classes, foreach, streaming are refused on every frontend (sv2v itself
    # cannot produce synthesizable RTL for these, and silent elaboration is
    # the shape of false-EQUIVALENT — B3 audit R11/R13).
    hard_unsafe = sorted(
        hard_unsafe_sv_features(gold_code) | hard_unsafe_sv_features(gate_code)
    )
    if hard_unsafe:
        return _SVPreElab(
            sv_features_detected=sv_features,
            unsafe_features_detected=hard_unsafe,
            error_result=FECResult(
                status=FECStatus.ERROR,
                message=(
                    "SystemVerilog construct(s) outside the B3C safe subset "
                    f"were detected: {hard_unsafe}. These constructs are "
                    "refused by every frontend (yosys-native -sv AND sv2v) "
                    "because elaborating them risks silent semantic loss — "
                    "that is the shape of a false-EQUIVALENT failure (see "
                    "docs/B3_SYSTEMVERILOG_AUDIT.md §8). "
                    "Workaround: refactor the design to remove the "
                    "construct (classes/foreach/streaming are not "
                    "synthesizable RTL)."
                ),
            ),
        )

    # `include resolution — if any include cannot be resolved against
    # `include_dirs`, refuse rather than silently letting Yosys/sv2v drop the
    # contents (R10 in the audit — missing include can erase assertions /
    # parameter overrides on both sides, producing identical broken designs).
    unresolved_gold = unresolved_includes(gold_code, include_dirs)
    unresolved_gate = unresolved_includes(gate_code, include_dirs)
    unresolved = sorted(set(unresolved_gold + unresolved_gate))
    if unresolved:
        return _SVPreElab(
            sv_features_detected=sv_features,
            error_result=FECResult(
                status=FECStatus.ERROR,
                message=(
                    f"Unresolved `include directive(s): {unresolved}. "
                    "Pass include_dirs=[...] to formal_equivalence_check so "
                    "missing parameters/assertions cannot silently strip "
                    "(see B3 audit R10)."
                ),
            ),
        )

    # Frontend resolution.
    if frontend == "sv2v":
        if not sv2v_available():
            return _SVPreElab(
                sv_features_detected=sv_features,
                error_result=FECResult(
                    status=FECStatus.ERROR,
                    message=(
                        "frontend='sv2v' requested but the sv2v binary is "
                        "not on PATH. Install with `brew install sv2v` or "
                        "set frontend='auto' to fall back to yosys-native -sv "
                        "for the safe subset."
                    ),
                ),
            )
        chosen = "sv2v"
    elif frontend == "yosys_sv":
        chosen = "yosys_sv"
    else:  # frontend == "auto"
        chosen = "sv2v" if sv2v_available() else "yosys_sv"

    # B3C — packages / interfaces / modports / package imports are unsafe on
    # yosys-native -sv (silent flatten / parse failure — B3 audit R02/R03),
    # but are safely lowered by sv2v. Refuse them on any non-sv2v path.
    sv2v_required = sorted(
        sv2v_required_features(gold_code) | sv2v_required_features(gate_code)
    )
    if sv2v_required and chosen != "sv2v":
        msg = (
            "SystemVerilog construct(s) require the sv2v frontend for sound "
            f"elaboration: {sv2v_required}. The current frontend "
            f"('{chosen}') would silently flatten or fail to parse these "
            "constructs — that is the shape of a false-EQUIVALENT failure "
            "(see docs/B3_SYSTEMVERILOG_AUDIT.md §8 R02/R03). "
        )
        if not sv2v_available():
            msg += (
                "Install sv2v (`brew install sv2v` or from "
                "https://github.com/zachjs/sv2v) and re-run, "
                "or refactor the design to the safe subset."
            )
        else:
            msg += (
                "Set frontend='auto' or frontend='sv2v' to route through the "
                "sv2v lowering path."
            )
        return _SVPreElab(
            sv_features_detected=sv_features,
            unsafe_features_detected=sv2v_required,
            error_result=FECResult(
                status=FECStatus.ERROR,
                message=msg,
            ),
        )

    if chosen == "sv2v":
        cg = convert_sv_string_sv2v(gold_code, include_dirs, sv_defines)
        cb = convert_sv_string_sv2v(gate_code, include_dirs, sv_defines)
    else:
        cg = convert_sv_string_yosys_native(gold_code, include_dirs, sv_defines)
        cb = convert_sv_string_yosys_native(gate_code, include_dirs, sv_defines)

    if not cg.success or not cb.success:
        # On any conversion error, surface the diagnostic; the FEC engine
        # never silently proceeds with the unconverted SV. This keeps the
        # B9 contract — degraded conversion is observable.
        msgs = []
        if not cg.success:
            msgs.append(f"gold: {cg.diagnostic}")
        if not cb.success:
            msgs.append(f"gate: {cb.diagnostic}")
        return _SVPreElab(
            sv_features_detected=sv_features,
            frontend_used=chosen,
            conversion_log=" | ".join(msgs)[:600],
            error_result=FECResult(
                status=FECStatus.ERROR,
                message=(
                    f"SV→Verilog-2001 conversion failed via '{chosen}': "
                    + "; ".join(msgs)[:500]
                ),
            ),
        )

    return _SVPreElab(
        converted_gold=cg.verilog,
        converted_gate=cb.verilog,
        frontend_used=chosen,
        sv_features_detected=sv_features,
        conversion_log=f"{chosen}: ok",
    )


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN API
# ═══════════════════════════════════════════════════════════════════════════════

def formal_equivalence_check(
    gold_code: str,
    gate_code: str,
    gold_module: Optional[str] = None,
    gate_module: Optional[str] = None,
    timeout_seconds: int = 120,
    method: str = "auto",
    extra_gold_files: Optional[Dict[str, str]] = None,
    extra_gate_files: Optional[Dict[str, str]] = None,
    define_macros: Optional[Dict[str, str]] = None,
    bmc_depth: int = 50,
    equiv_induct_depth: int = 10,
    equiv_simple_seq: int = 5,
    frontend: str = "auto",
    include_dirs: Optional[List[str]] = None,
    sv_defines: Optional[Dict[str, str]] = None,
) -> FECResult:
    """
    Run formal equivalence checking between two Verilog designs.

    Proves that gold (reference) and gate (modified) designs produce
    identical outputs for all possible input sequences, or provides
    a counterexample showing where they differ.

    This is the PRIMARY API. All other code should call this function.

    Args:
        gold_code:   Reference (original) Verilog source code.
        gate_code:   Modified Verilog source code to verify against gold.
        gold_module: Module name in gold. Auto-detected if None.
            B6 contract: an explicit name MUST exist in `gold_code` —
            otherwise an `ERROR` is returned with the list of discovered
            modules. Auto-detect succeeds when there is exactly one module
            or exactly one non-instantiated "top candidate"; otherwise an
            `ERROR` is returned and the caller must specify which module to
            target. Auto-detect never silently picks among multiple
            candidates.
        gate_module: Module name in gate. Same contract as `gold_module`.
        timeout_seconds: Max time for SAT solver (default 120s).
        method:      "auto" (try equiv then miter), "equiv", or "miter".
        extra_gold_files: Additional files needed by gold {name: code}.
        extra_gate_files: Additional files needed by gate {name: code}.
        define_macros: Optional Verilog `define macros to pre-declare before
            reading the gold/gate sources. Each (name, body) pair is rendered
            into a small Verilog header file that is read first; defines
            persist for the rest of the Yosys session.

            Key forms accepted:
              - bare name ("FOO")                  -> `define FOO <body>
              - function-like form ("foo(x)")      -> `define foo(x) <body>
              - assertion-family names {"assert",
                "assume", "cover", "expect",
                "restrict"}                        -> `define name(_fec_arg) <body>
                (auto-expanded because RTL
                 invariably invokes them as
                 `assert(expr)`)

            This is a PARSING SHIM. An empty-body assertion macro lets Yosys
            read RTL that embeds `assert(...)` without an active formal
            mode -- it does NOT enforce any property. See B4 follow-up in
            docs/B9_FEC_SOUNDNESS_AUDIT.md.

            Soundness contract is preserved: nothing about this argument
            changes the B9 rule that bounded BMC success alone never implies
            forever-equivalence.
        bmc_depth: `-seq N` passed to the miter+SAT flow's
            `sat -prove trigger 0 ...` command. Default 50 preserves all
            existing test expectations. Larger N catches deeper-divergence
            counterexamples at the cost of longer SAT runtime, but does
            NOT relax the B9 contract: a bare miter SAT pass at any N is
            still bounded model checking, and the auto branch demotes it
            to UNDETERMINED rather than EQUIVALENT.
        equiv_induct_depth: `-seq N` passed to the equiv flow's
            `equiv_induct -seq N`. Default 10. Larger N gives k-induction
            more steps to close sequential equivalence (it is the only
            sound path to EQUIVALENT on sequential designs). Soundness is
            preserved at any depth — induction success is a forever proof.
        equiv_simple_seq: `-seq N` passed to the equiv flow's
            `equiv_simple -seq N -undef`. Default 5. Controls per-cone
            SAT depth. Sound at any depth.
        frontend: B3B — which frontend handles SystemVerilog inputs.
            "auto" (default): if neither side is SV, this is a pass-through
            and behavior is identical to the pre-B3B engine. If either is
            SV, the unsafe-construct deny-list is enforced first
            (interfaces, packages, modports, classes, foreach, streaming,
            unresolved `include — all ERROR), then sv2v is used if
            available, else yosys-native `-sv`.
            "verilog": pass-through; no SV awareness. For callers that
            already know they are passing V2001.
            "sv2v": explicit; ERROR if sv2v binary is absent.
            "yosys_sv": explicit yosys-native -sv conversion (safe-subset
            only).
            On any conversion failure the engine returns ERROR — it never
            silently downgrades. The B9 contract is preserved: a degraded
            frontend yields ERROR or UNDETERMINED, never EQUIVALENT.
        include_dirs: B3B — list of directories to search for
            ``include "..."` files (passed to sv2v as `--incdir=` and
            to yosys as `-I`). If any ``include` cannot be resolved, FEC
            returns ERROR — silent missing-include is a false-EQUIVALENT
            vector (R10 in the B3 audit).
        sv_defines: B3B — `{NAME: BODY}` map of SV preprocessor defines
            (passed to sv2v as `--define=` and to yosys as `-D`). Empty
            body means a bare ``define NAME` is set. This is parallel
            to `define_macros` (which targets the plain Verilog B4 macro
            shim, applied AFTER conversion).

    Returns:
        FECResult with status, counterexample (if any), and diagnostics.

    Raises:
        Nothing — all errors are captured in FECResult with ERROR status.
    """
    import time
    t0 = time.time()

    # ── Validate inputs ──────────────────────────────────────────────
    if not gold_code or not gold_code.strip():
        return FECResult(
            status=FECStatus.ERROR,
            message="Gold (original) code is empty",
        )
    if not gate_code or not gate_code.strip():
        return FECResult(
            status=FECStatus.ERROR,
            message="Gate (modified) code is empty",
        )

    # ── B3B: safe-subset SystemVerilog pre-elaboration ───────────────
    # If either side is SV, route through sv2v (preferred) or yosys-native
    # `-sv` (fallback). Unsafe constructs (interfaces, packages, classes,
    # foreach, modports, streaming, unresolved `include) are refused here
    # with status=ERROR rather than silently elaborated — that silent
    # elaboration is exactly the shape of a false-EQUIVALENT failure
    # (B3 audit R02/R03/R10/R13). When neither side is SV, this is a
    # zero-cost pass-through and existing B1–B9 behavior is preserved.
    sv = _preelaborate_sv(gold_code, gate_code, frontend,
                          include_dirs, sv_defines)
    if sv.error_result is not None:
        sv.error_result.runtime_seconds = time.time() - t0
        return sv.error_result
    gold_code = sv.converted_gold
    gate_code = sv.converted_gate

    # ── Resolve module names (B6: strict, no silent fallback) ────────
    # Explicit names are validated against the source's actual module list;
    # auto-detect refuses to pick between multiple top candidates and surfaces
    # an ERROR with the discovery info instead. See `_resolve_module`.
    gold_resolved, gold_err, gold_discovery = _resolve_module(
        gold_code, gold_module, role="gold",
    )
    gate_resolved, gate_err, gate_discovery = _resolve_module(
        gate_code, gate_module, role="gate",
    )
    discovered_modules = {
        "gold": list(gold_discovery.all_modules),
        "gate": list(gate_discovery.all_modules),
    }
    if gold_err is not None:
        return FECResult(
            status=FECStatus.ERROR,
            message=gold_err,
            discovered_modules=discovered_modules,
        )
    if gate_err is not None:
        return FECResult(
            status=FECStatus.ERROR,
            message=gate_err,
            discovered_modules=discovered_modules,
        )
    gold_module = gold_resolved
    gate_module = gate_resolved
    logger.info(
        "FEC module selection: gold=%s (discovered=%s, top_candidates=%s); "
        "gate=%s (discovered=%s, top_candidates=%s)",
        gold_module, gold_discovery.all_modules, gold_discovery.top_candidates,
        gate_module, gate_discovery.all_modules, gate_discovery.top_candidates,
    )

    # ── Port compatibility pre-check (no Yosys needed) ───────────────
    compatible, port_issues = _check_port_compatibility(gold_code, gate_code)
    if not compatible:
        return FECResult(
            status=FECStatus.NOT_EQUIVALENT,
            message=f"Port interface mismatch: {'; '.join(port_issues)}",
            gold_module=gold_module,
            gate_module=gate_module,
            port_mismatches=port_issues,
            runtime_seconds=time.time() - t0,
        )

    # ── Check Yosys availability ─────────────────────────────────────
    if not yosys_available():
        return FECResult(
            status=FECStatus.ERROR,
            message=(
                "Yosys is required for formal equivalence checking but is not installed. "
                "Install with: brew install yosys | "
                "Or download OSS CAD Suite: https://github.com/YosysHQ/oss-cad-suite-build/releases"
            ),
        )

    # ── Create temp directory with design files ──────────────────────
    tmpdir = tempfile.mkdtemp(prefix="fec_")
    try:
        gold_file = os.path.join(tmpdir, "gold.v")
        gate_file = os.path.join(tmpdir, "gate.v")

        with open(gold_file, 'w') as f:
            f.write(gold_code)
        with open(gate_file, 'w') as f:
            f.write(gate_code)

        # Write extra files (sub-modules needed for elaboration)
        if extra_gold_files:
            for fname, fcode in extra_gold_files.items():
                with open(os.path.join(tmpdir, f"gold_{fname}"), 'w') as f:
                    f.write(fcode)
        if extra_gate_files:
            for fname, fcode in extra_gate_files.items():
                with open(os.path.join(tmpdir, f"gate_{fname}"), 'w') as f:
                    f.write(fcode)

        # ── B4: render `define macros to a header file that the Yosys
        #        script will read before the gold/gate sources ─────────
        defines_file: Optional[str] = None
        if define_macros:
            defines_file = os.path.join(tmpdir, "_fec_defines.vh")
            with open(defines_file, 'w') as f:
                f.write(_build_defines_header(define_macros))

        # ── Method selection ─────────────────────────────────────────
        if method == "equiv":
            return _run_equiv_flow(
                gold_file, gate_file, gold_module, gate_module,
                timeout_seconds, t0, defines_file=defines_file,
                equiv_simple_seq=equiv_simple_seq,
                equiv_induct_depth=equiv_induct_depth,
            )
        elif method == "miter":
            return _run_miter_flow(
                gold_file, gate_file, gold_module, gate_module,
                timeout_seconds, t0, defines_file=defines_file,
                bmc_depth=bmc_depth,
            )
        else:
            # ── AUTO mode (B5 + B9 sound contract) ────────────────────────────
            # The equiv flow uses `equiv_struct` + `equiv_simple` + `equiv_induct`.
            # `equiv_induct` is k-induction on the *equivalence circuit* and IS a
            # sound proof of forever-equivalence on sequential designs when it
            # succeeds.
            #
            # The miter+SAT path is `sat -prove trigger 0 -seq N -set-init-zero`,
            # which is bounded model checking (BMC). BMC is sound at finding
            # counterexamples reachable in N cycles from the all-zero init state.
            # It is NOT a sound proof of forever-equivalence on sequential
            # designs — a divergence that first appears at cycle > N is missed
            # (see docs/B9_FEC_SOUNDNESS_AUDIT.md, picorv32_pcpi_mul Case C).
            #
            # Sound contract (B9 fix):
            #   - EQUIVALENT may only be claimed when `equiv_flow` proves it.
            #   - NOT_EQUIVALENT requires either engine to produce evidence.
            #   - When only the miter passes BMC, that is UNDETERMINED, not
            #     EQUIVALENT.
            #
            # Decision matrix:
            #   equiv = EQUIVALENT                      → EQUIVALENT (sound via
            #                                             equiv_struct / induct)
            #   equiv = NOT_EQ , miter = NOT_EQ         → NOT_EQ + miter cex
            #   equiv = NOT_EQ , miter = EQUIVALENT     → UNDETERMINED
            #                                             (engine disagreement —
            #                                              miter's BMC is not a
            #                                              sound proof)
            #   equiv = NOT_EQ , miter = UNDETERMINED   → UNDETERMINED
            #   equiv = UNDETERMINED, miter = NOT_EQ    → NOT_EQ + cex (sound:
            #                                             miter's cex is from a
            #                                             reachable init state)
            #   equiv = UNDETERMINED, miter = EQUIVALENT→ UNDETERMINED
            #                                             (B9: BMC pass is not
            #                                              a forever proof)
            #   equiv = UNDETERMINED, miter = UNDETERM. → UNDETERMINED
            #   equiv = ERROR                           → fall back to miter; if
            #                                             miter is sound on this
            #                                             design class it can
            #                                             still produce a cex.
            #                                             Miter EQUIVALENT after
            #                                             equiv ERROR is also
            #                                             demoted to UNDETERM.
            equiv_result = _run_equiv_flow(
                gold_file, gate_file, gold_module, gate_module,
                timeout_seconds, t0, defines_file=defines_file,
                equiv_simple_seq=equiv_simple_seq,
                equiv_induct_depth=equiv_induct_depth,
            )

            if equiv_result.status == FECStatus.EQUIVALENT:
                return equiv_result

            # equiv was NOT_EQUIVALENT, UNDETERMINED or ERROR → cross-check
            # with miter+SAT. The miter flow runs `async2sync` and `clk2fflogic`
            # so it handles designs (e.g. async-reset counters) that trip
            # `equiv_simple`'s "No SAT model available for async FF" error.
            logger.info(
                "Equiv flow returned %s; cross-checking with miter+SAT",
                equiv_result.status.value,
            )
            # B9-followup-2: strict wall-clock budget. The miter cross-check
            # MUST share the user-declared `timeout_seconds`, not get a fresh
            # one — otherwise a slow equiv + slow miter can overrun the budget
            # by ~2x (observed: picorv32 regs__B at 370-430 s vs. a 120 s
            # budget; see runs/b9_depth_budget_tuning/ and
            # runs/b9_followup_2_strict_timeout/). When no budget remains,
            # skip miter and surface UNDETERMINED with the budget value in
            # the reason — never EQUIVALENT, never silent (B9 contract).
            elapsed = time.time() - t0
            remaining = timeout_seconds - elapsed
            if remaining <= 0:
                return FECResult(
                    status=FECStatus.UNDETERMINED,
                    method=FECMethod.COMBINED,
                    message=(
                        f"Wall-clock budget timeout_seconds={timeout_seconds}s "
                        f"exhausted after equiv_flow ({elapsed:.1f}s elapsed); "
                        "skipped miter+SAT cross-check to honour the budget. "
                        "Treating as UNDETERMINED — bounded BMC success alone "
                        "is never a forever-equivalence proof (B9). "
                        f"Original equiv verdict: {equiv_result.status.value}."
                    ),
                    equivalent_points=equiv_result.equivalent_points,
                    total_points=equiv_result.total_points,
                    unresolved_points=equiv_result.unresolved_points,
                    gold_module=gold_module,
                    gate_module=gate_module,
                    yosys_log=equiv_result.yosys_log,
                    yosys_script=equiv_result.yosys_script,
                    runtime_seconds=elapsed,
                )
            miter_budget = max(1, int(remaining))
            miter_result = _run_miter_flow(
                gold_file, gate_file, gold_module, gate_module,
                miter_budget, t0, defines_file=defines_file,
                bmc_depth=bmc_depth,
            )

            # equiv ERROR (e.g. async FF in equiv_simple): miter's flow uses
            # async2sync and may succeed. But a miter EQUIVALENT here is BMC
            # only — demote to UNDETERMINED.
            if equiv_result.status == FECStatus.ERROR:
                miter_result.method = FECMethod.COMBINED
                if miter_result.status == FECStatus.NOT_EQUIVALENT:
                    return miter_result
                if miter_result.status == FECStatus.EQUIVALENT:
                    return FECResult(
                        status=FECStatus.UNDETERMINED,
                        method=FECMethod.COMBINED,
                        message=(
                            "equiv_flow errored; miter+SAT BMC passed at "
                            f"-seq {bmc_depth} -set-init-zero but that is "
                            "not a sound forever-equivalence proof on a "
                            "sequential design at any bounded depth. "
                            "Treating as UNDETERMINED to avoid a false-safe "
                            "result (see B9). Original equiv error: "
                            + (equiv_result.message or "")[:200]
                        ),
                        gold_module=gold_module,
                        gate_module=gate_module,
                        yosys_log=miter_result.yosys_log,
                        yosys_script=miter_result.yosys_script,
                        runtime_seconds=time.time() - t0,
                    )
                # miter UNDETERMINED or ERROR — return the equiv error message
                # but with miter's exploration logged.
                return equiv_result

            # equiv was UNDETERMINED → cross-checked with miter.
            if equiv_result.status == FECStatus.UNDETERMINED:
                if miter_result.status == FECStatus.NOT_EQUIVALENT:
                    miter_result.method = FECMethod.COMBINED
                    return miter_result
                if miter_result.status == FECStatus.EQUIVALENT:
                    # B9 fix: miter BMC pass is NOT a forever-equivalence proof
                    # for sequential designs. Return UNDETERMINED so the caller
                    # (CI gate, AI repair loop, audit trail) treats this as
                    # "needs review" rather than "safe".
                    return FECResult(
                        status=FECStatus.UNDETERMINED,
                        method=FECMethod.COMBINED,
                        message=(
                            "equiv_flow could not prove equivalence "
                            f"({equiv_result.unresolved_points} unproven cells "
                            f"after equiv_induct -seq {equiv_induct_depth}); "
                            f"miter+SAT BMC at -seq {bmc_depth} "
                            "-set-init-zero found no counterexample, "
                            "but that is not a sound forever-equivalence proof "
                            "on a sequential design at any bounded depth. A "
                            f"divergence first appearing at cycle > {bmc_depth} "
                            "from the all-zero init state is not detected "
                            "(see B9). Treating as UNDETERMINED to prevent a "
                            "false-safe verdict."
                        ),
                        equivalent_points=equiv_result.equivalent_points,
                        total_points=equiv_result.total_points,
                        unresolved_points=equiv_result.unresolved_points,
                        gold_module=gold_module,
                        gate_module=gate_module,
                        yosys_log=miter_result.yosys_log or equiv_result.yosys_log,
                        yosys_script=miter_result.yosys_script,
                        runtime_seconds=time.time() - t0,
                    )
                # miter UNDETERMINED or ERROR
                miter_result.method = FECMethod.COMBINED
                if miter_result.status == FECStatus.UNDETERMINED:
                    miter_result.message = (
                        "Both engines inconclusive: equiv flow gave up after "
                        f"equiv_induct -seq {equiv_induct_depth}; miter+SAT "
                        f"at -seq {bmc_depth} did not finish within "
                        f"{timeout_seconds}s. "
                        "Consider larger timeout, larger equiv_induct depth, "
                        "hierarchical FEC, or manual review."
                    )
                return miter_result

            # equiv was NOT_EQUIVALENT (but B1 says that's unreliable on its own)
            if miter_result.status == FECStatus.NOT_EQUIVALENT:
                # Both engines agree on a real mismatch — return miter's
                # counterexample, which is the actionable evidence.
                miter_result.method = FECMethod.COMBINED
                return miter_result

            if miter_result.status == FECStatus.EQUIVALENT:
                # Engine disagreement: equiv reported unproven cells and the
                # miter BMC found no counterexample within `bmc_depth` cycles.
                # Neither is a sound forever-equivalence proof on a sequential
                # design (B9). Truthful answer is UNDETERMINED.
                return FECResult(
                    status=FECStatus.UNDETERMINED,
                    method=FECMethod.COMBINED,
                    message=(
                        "Engine disagreement — equiv-flow gave up "
                        f"({equiv_result.unresolved_points} unproven $equiv "
                        f"cells), miter+SAT BMC at -seq {bmc_depth} "
                        "-set-init-zero found no counterexample. BMC pass "
                        "is not a sound forever-equivalence proof on a "
                        "sequential design at any bounded depth (see B9). "
                        "Treating as UNDETERMINED."
                    ),
                    equivalent_points=miter_result.equivalent_points,
                    total_points=equiv_result.total_points,
                    unresolved_points=equiv_result.unresolved_points,
                    gold_module=gold_module,
                    gate_module=gate_module,
                    yosys_log=(miter_result.yosys_log or equiv_result.yosys_log),
                    yosys_script=miter_result.yosys_script,
                    runtime_seconds=time.time() - t0,
                )

            # miter UNDETERMINED, equiv NOT_EQ → both inconclusive
            return FECResult(
                status=FECStatus.UNDETERMINED,
                method=FECMethod.COMBINED,
                message=(
                    "Both engines inconclusive: equiv flow reported "
                    f"{equiv_result.unresolved_points} unproven cells; "
                    "miter+SAT did not finish. Cannot prove either way."
                ),
                equivalent_points=equiv_result.equivalent_points,
                total_points=equiv_result.total_points,
                unresolved_points=equiv_result.unresolved_points,
                gold_module=gold_module,
                gate_module=gate_module,
                yosys_log=(miter_result.yosys_log or equiv_result.yosys_log),
                yosys_script=miter_result.yosys_script,
                runtime_seconds=time.time() - t0,
            )

    except Exception as e:
        logger.error(f"FEC failed: {e}")
        return FECResult(
            status=FECStatus.ERROR,
            message=str(e),
            runtime_seconds=time.time() - t0,
        )
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ═══════════════════════════════════════════════════════════════════════════════
# FLOW RUNNERS
# ═══════════════════════════════════════════════════════════════════════════════

def _run_equiv_flow(
    gold_file: str,
    gate_file: str,
    gold_module: str,
    gate_module: str,
    timeout_seconds: int,
    t0: float,
    defines_file: Optional[str] = None,
    equiv_simple_seq: int = 5,
    equiv_induct_depth: int = 10,
) -> FECResult:
    """Run the equiv_make / equiv_struct / equiv_simple / equiv_induct flow."""
    import time

    script = _build_equiv_script(
        gold_file, gate_file, gold_module, gate_module, timeout_seconds,
        defines_file=defines_file,
        equiv_simple_seq=equiv_simple_seq,
        equiv_induct_depth=equiv_induct_depth,
    )

    returncode, log, stderr = _run_yosys_script(script, timeout_seconds)

    # Parse results
    status, eq_points, total_points, unresolved = _parse_equiv_status(log)

    # Check for Yosys-level errors (parse failures, etc.). Non-zero exit code
    # alone is *not* an error: `equiv_status -assert` exits non-zero whenever
    # any cell is unproven, which is now classified as UNDETERMINED (B1) — and
    # equiv_simple can also report SAT failures that the parser absorbs into
    # NOT_EQUIVALENT / UNDETERMINED. We only flag ERROR when the parser had
    # nothing meaningful to look at (no equiv_status section reached), which is
    # how true parse / read failures present.
    if (
        returncode != 0
        and status not in (FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED)
    ):
        # Look for specific error messages
        if "ERROR" in stderr or "ERROR" in log:
            error_lines = [
                line.strip() for line in (stderr + log).split('\n')
                if 'ERROR' in line or 'error' in line.lower()
            ]
            error_msg = "; ".join(error_lines[:3]) if error_lines else f"Yosys exit code {returncode}"
            return FECResult(
                status=FECStatus.ERROR,
                method=FECMethod.EQUIV_FLOW,
                message=error_msg,
                yosys_log=log[-5000:],
                yosys_script=script,
                runtime_seconds=time.time() - t0,
            )

    # A second class of true errors: parser settled on UNDETERMINED but the log
    # contains a fatal Yosys error AND no equiv cells were even discovered.
    # This catches read-time failures (bad Verilog, missing module) while still
    # letting `equiv_status -assert` non-zero exits through.
    if (
        status == FECStatus.UNDETERMINED
        and total_points == 0
        and ("ERROR:" in log or "ERROR:" in stderr)
        and "equiv_status" not in log.split("ERROR:", 1)[1][:200]
    ):
        # Match both `ERROR: ...` and `<file>:<line>: ERROR: ...` forms — Yosys
        # emits the latter for read_verilog parse failures (e.g. B4's
        # undefined-macro error).
        error_lines = [
            line.strip() for line in (stderr + log).split('\n')
            if "ERROR:" in line
        ]
        return FECResult(
            status=FECStatus.ERROR,
            method=FECMethod.EQUIV_FLOW,
            message="; ".join(error_lines[:3]) or f"Yosys exit code {returncode}",
            yosys_log=log[-5000:],
            yosys_script=script,
            runtime_seconds=time.time() - t0,
        )

    return FECResult(
        status=status,
        method=FECMethod.EQUIV_FLOW,
        message="" if status == FECStatus.EQUIVALENT else f"{unresolved} unresolved points",
        equivalent_points=eq_points,
        total_points=total_points,
        unresolved_points=unresolved,
        gold_module=gold_module,
        gate_module=gate_module,
        yosys_log=log[-5000:],
        yosys_script=script,
        runtime_seconds=time.time() - t0,
    )


def _run_miter_flow(
    gold_file: str,
    gate_file: str,
    gold_module: str,
    gate_module: str,
    timeout_seconds: int,
    t0: float,
    defines_file: Optional[str] = None,
    bmc_depth: int = 50,
) -> FECResult:
    """Run the miter circuit + SAT solver flow."""
    import time

    script = _build_miter_script(
        gold_file, gate_file, gold_module, gate_module, timeout_seconds,
        defines_file=defines_file,
        bmc_depth=bmc_depth,
    )

    returncode, log, stderr = _run_yosys_script(script, timeout_seconds)

    # Parse SAT results
    status, cex = _parse_miter_sat(log)

    # Check for Yosys-level errors
    if returncode != 0 and status not in (FECStatus.EQUIVALENT, FECStatus.NOT_EQUIVALENT):
        if "ERROR" in stderr or "ERROR" in log:
            error_lines = [
                line.strip() for line in (stderr + log).split('\n')
                if 'ERROR' in line or 'error' in line.lower()
            ]
            error_msg = "; ".join(error_lines[:3]) if error_lines else f"Yosys exit code {returncode}"
            return FECResult(
                status=FECStatus.ERROR,
                method=FECMethod.MITER_SAT,
                message=error_msg,
                yosys_log=log[-5000:],
                yosys_script=script,
                runtime_seconds=time.time() - t0,
            )

    return FECResult(
        status=status,
        method=FECMethod.MITER_SAT,
        counterexample=cex,
        gold_module=gold_module,
        gate_module=gate_module,
        yosys_log=log[-5000:],
        yosys_script=script,
        runtime_seconds=time.time() - t0,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE WRAPPERS
# ═══════════════════════════════════════════════════════════════════════════════

def assert_equivalent(
    gold_code: str,
    gate_code: str,
    context: str = "optimization",
    timeout_seconds: int = 120,
) -> FECResult:
    """
    Assert that two designs are equivalent. Returns FECResult.

    This is the function called by validation and Stage 3 as a hard gate.
    Unlike formal_equivalence_check(), this adds context-specific messaging.

    Args:
        gold_code: Reference (pre-optimization) Verilog.
        gate_code: Modified (post-optimization) Verilog.
        context: "optimization", "healing", "synthesis" — for error messages.
        timeout_seconds: SAT solver timeout.

    Returns:
        FECResult — check result.passed for the hard gate decision.
    """
    result = formal_equivalence_check(
        gold_code, gate_code,
        timeout_seconds=timeout_seconds,
    )

    # Enhance message with context
    if result.status == FECStatus.NOT_EQUIVALENT:
        result.message = (
            f"[{context}] Formal equivalence check FAILED: "
            f"{result.message or 'designs produce different outputs'}. "
            f"The {context} transformation changed the design's functional behavior."
        )
    elif result.status == FECStatus.ERROR:
        result.message = (
            f"[{context}] FEC error (treated as FAIL for hard gate): "
            f"{result.message}"
        )
    elif result.status == FECStatus.UNDETERMINED:
        result.message = (
            f"[{context}] FEC could not determine equivalence "
            f"(treated as FAIL for hard gate): {result.message}"
        )

    return result
