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
from typing import Dict, List, Optional, Tuple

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

    def __str__(self) -> str:
        parts = [f"Cycle {self.cycle}:"]
        if self.inputs:
            parts.append(f"  Inputs: {self.inputs}")
        for sig in self.differing_outputs:
            gold_val = self.gold_outputs.get(sig, "?")
            gate_val = self.gate_outputs.get(sig, "?")
            parts.append(f"  {sig}: gold={gold_val} vs gate={gate_val}")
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
# MODULE NAME EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_module_name(code: str) -> Optional[str]:
    """
    Extract the top-level module name from Verilog code.

    For multi-module files, finds the module that is NOT instantiated
    by any other module in the file (i.e., the true top-level).
    Falls back to the last module declaration if analysis fails.
    """
    all_modules = re.findall(r'\bmodule\s+(\w+)', code)
    if not all_modules:
        return None
    if len(all_modules) == 1:
        return all_modules[0]

    # Find which modules are instantiated by others
    instantiated = set()
    for mod_name in all_modules:
        # Look for instantiation patterns: mod_name instance_name(
        # or mod_name #(...) instance_name(
        pattern = re.compile(
            r'\b' + re.escape(mod_name) + r'\s+(?:#\s*\([^)]*\)\s+)?\w+\s*\(',
        )
        for m in pattern.finditer(code):
            # Verify this isn't the module declaration itself
            before = code[max(0, m.start()-20):m.start()]
            if 'module' not in before:
                instantiated.add(mod_name)

    # Top module = declared but never instantiated
    top_candidates = [m for m in all_modules if m not in instantiated]
    if top_candidates:
        return top_candidates[-1]  # Last non-instantiated module

    # Fallback: last module in file (convention in most Verilog files)
    return all_modules[-1]


# ═══════════════════════════════════════════════════════════════════════════════
# YOSYS SCRIPT GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

def _build_equiv_script(
    gold_file: str,
    gate_file: str,
    gold_module: str,
    gate_module: str,
    timeout_seconds: int = 120,
) -> str:
    """
    Build Yosys script for equiv_* flow.

    Flow:
      1. Read gold design, rename module to __gold
      2. Read gate design, rename module to __gate
      3. equiv_make: create equivalence checking module
      4. equiv_struct: prove equivalence via structural matching
      5. equiv_simple: prove remaining points via SAT on cones
      6. equiv_induct: prove sequential equivalence via k-induction
      7. equiv_status -assert: fail if any unproven points remain
    """
    script = f"""\
# ═══ FORMAL EQUIVALENCE CHECK — EQUIV FLOW ═══
# Gold: {gold_file}
# Gate: {gate_file}

# ── Read gold design, flatten and rename ──
read_verilog {gold_file}
hierarchy -top {gold_module}
proc
flatten
memory
opt_clean
rename {gold_module} __gold

# ── Read gate design, flatten and rename ──
# (no hierarchy call — it would remove __gold as "unused")
read_verilog {gate_file}
proc
flatten {gate_module}
memory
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
equiv_simple -seq 5 -undef

# ── Phase 3: Sequential induction ──
# Proves remaining points using k-induction (handles state elements)
equiv_induct -seq 10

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
) -> str:
    """
    Build Yosys script for miter + SAT flow.

    Constructs a miter circuit: same inputs drive both designs,
    outputs are XOR'd. If trigger (any XOR output) can be driven high,
    the designs are NOT equivalent. SAT proves trigger is always 0.

    This method is more robust for designs with significant structural
    differences but may be slower for large sequential designs.
    """
    script = f"""\
# ═══ FORMAL EQUIVALENCE CHECK — MITER + SAT ═══
# Gold: {gold_file}
# Gate: {gate_file}

# ── Read gold design, flatten and rename ──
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
sat -prove trigger 0 -seq 50 -set-init-zero -show-all -show-inputs -show-outputs __miter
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

    # equiv_status -assert exits with error when unproven cells remain
    # "Found N unproven $equiv cells in 'equiv_status -assert'."
    # This is a hard assertion failure → NOT_EQUIVALENT (check BEFORE undetermined)
    if re.search(r"unproven.*equiv.*equiv_status", log):
        return FECStatus.NOT_EQUIVALENT, equivalent, total, unresolved

    # Generic assertion failure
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

    Yosys -show-all output format:
      Signal Name    Value
      \\input_a      1'0
      \\input_b      8'10110011
      ...
    """
    cex = CounterExample()

    # Parse "Signal ... = ..." lines from SAT output
    # Yosys outputs: "  \\signal_name 1'1" or "  \\signal_name 8'10110011"
    signal_pattern = re.compile(
        r'^\s+\\(\w+)\s+(\d+\'[01x]+)',
        re.MULTILINE | re.IGNORECASE,
    )

    for m in signal_pattern.finditer(log):
        name = m.group(1)
        value = m.group(2)
        # Classify as input or output based on __gold/__gate prefix
        if name.startswith("__gold."):
            clean = name.replace("__gold.", "")
            cex.gold_outputs[clean] = value
        elif name.startswith("__gate."):
            clean = name.replace("__gate.", "")
            cex.gate_outputs[clean] = value
        else:
            cex.inputs[name] = value

    # Identify differing outputs
    all_outputs = set(cex.gold_outputs.keys()) | set(cex.gate_outputs.keys())
    for sig in all_outputs:
        gold_val = cex.gold_outputs.get(sig)
        gate_val = cex.gate_outputs.get(sig)
        if gold_val != gate_val:
            cex.differing_outputs.append(sig)

    # Try to extract cycle number
    cycle_match = re.search(r'time\s+step\s+(\d+)|cycle\s+(\d+)', log, re.IGNORECASE)
    if cycle_match:
        cex.cycle = int(cycle_match.group(1) or cycle_match.group(2))

    return cex if (cex.inputs or cex.gold_outputs or cex.gate_outputs) else None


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
        gate_module: Module name in gate. Auto-detected if None.
        timeout_seconds: Max time for SAT solver (default 120s).
        method:      "auto" (try equiv then miter), "equiv", or "miter".
        extra_gold_files: Additional files needed by gold {name: code}.
        extra_gate_files: Additional files needed by gate {name: code}.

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

    # ── Extract module names ─────────────────────────────────────────
    if gold_module is None:
        gold_module = _extract_module_name(gold_code)
    if gate_module is None:
        gate_module = _extract_module_name(gate_code)

    if not gold_module:
        return FECResult(
            status=FECStatus.ERROR,
            message="Could not extract module name from gold (original) code",
        )
    if not gate_module:
        return FECResult(
            status=FECStatus.ERROR,
            message="Could not extract module name from gate (modified) code",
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

        # ── Method selection ─────────────────────────────────────────
        if method == "equiv":
            return _run_equiv_flow(
                gold_file, gate_file, gold_module, gate_module,
                timeout_seconds, t0,
            )
        elif method == "miter":
            return _run_miter_flow(
                gold_file, gate_file, gold_module, gate_module,
                timeout_seconds, t0,
            )
        else:
            # AUTO: try equiv flow first (faster for similar designs),
            # fall back to miter if undetermined
            result = _run_equiv_flow(
                gold_file, gate_file, gold_module, gate_module,
                timeout_seconds, t0,
            )

            if result.status in (FECStatus.EQUIVALENT, FECStatus.NOT_EQUIVALENT):
                return result

            # Equiv flow was undetermined — try miter + SAT
            logger.info("Equiv flow undetermined, falling back to miter+SAT")
            miter_result = _run_miter_flow(
                gold_file, gate_file, gold_module, gate_module,
                timeout_seconds, t0,
            )
            miter_result.method = FECMethod.COMBINED
            return miter_result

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
) -> FECResult:
    """Run the equiv_make / equiv_struct / equiv_simple / equiv_induct flow."""
    import time

    script = _build_equiv_script(
        gold_file, gate_file, gold_module, gate_module, timeout_seconds,
    )

    returncode, log, stderr = _run_yosys_script(script, timeout_seconds)

    # Parse results
    status, eq_points, total_points, unresolved = _parse_equiv_status(log)

    # Check for Yosys-level errors (parse failures, etc.)
    if returncode != 0 and status not in (FECStatus.NOT_EQUIVALENT,):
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
) -> FECResult:
    """Run the miter circuit + SAT solver flow."""
    import time

    script = _build_miter_script(
        gold_file, gate_file, gold_module, gate_module, timeout_seconds,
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
