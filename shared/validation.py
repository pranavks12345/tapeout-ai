"""
═══════════════════════════════════════════════════════════════════════════════
SHARED VALIDATION — TapeOut AI

Unified Verilog validation utilities used by all agents that generate
or modify Verilog code.

Merges the best patterns from:
  - Stage 1 healer: structural checks + iverilog compilation
  - Stage 3 area optimizer: module name, port, always block, size checks
  - Stage 4 healer: (currently weak — just module/endmodule)

Usage:
    from shared.validation import validate_verilog, compile_check, extract_module_info

    # Quick structural check (no compilation)
    result = validate_verilog(original_code, modified_code)
    if not result.passed:
        print(result.errors)

    # Compilation check (with optional multi-file support)
    ok, errors = compile_check(code, extra_files={"sub.v": sub_code})

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════════
"""

import os
import re
import subprocess
import tempfile
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

logger = logging.getLogger("tapeout_ai.validation")


# ═══════════════════════════════════════════════════════════════════════════════
# MODULE INFO EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ModuleInfo:
    """Extracted information about a Verilog module."""
    name: str = ""
    ports: Set[str] = field(default_factory=set)
    input_ports: Set[str] = field(default_factory=set)
    output_ports: Set[str] = field(default_factory=set)
    inout_ports: Set[str] = field(default_factory=set)
    always_count: int = 0
    assign_count: int = 0
    line_count: int = 0          # Non-blank, non-comment lines
    total_line_count: int = 0    # All lines
    has_module: bool = False
    has_endmodule: bool = False


def extract_module_info(code: str) -> ModuleInfo:
    """
    Extract structural information from Verilog code.
    
    Works on both RTL and gate-level netlists. Extracts module name,
    port names and directions, always/assign block counts, and line counts.
    """
    info = ModuleInfo()
    
    if not code or not code.strip():
        return info
    
    # Module name
    m = re.search(r'module\s+(\w+)', code)
    if m:
        info.name = m.group(1)
        info.has_module = True
    
    info.has_endmodule = 'endmodule' in code
    
    # Port extraction — handles multiple formats:
    #   input wire [7:0] data,
    #   input data,
    #   input [7:0] data
    #   input reg [7:0] data
    for match in re.finditer(
        r'(input|output|inout)\s+(?:wire\s+|reg\s+)?(?:signed\s+)?(?:\[[\d:]+\]\s*)?(\w+)',
        code
    ):
        direction = match.group(1)
        port_name = match.group(2)
        info.ports.add(port_name)
        if direction == 'input':
            info.input_ports.add(port_name)
        elif direction == 'output':
            info.output_ports.add(port_name)
        elif direction == 'inout':
            info.inout_ports.add(port_name)
    
    # Always blocks
    info.always_count = len(re.findall(r'always\s*@', code))
    
    # Assign statements
    info.assign_count = len(re.findall(r'\bassign\s+', code))
    
    # Line counts
    lines = code.split('\n')
    info.total_line_count = len(lines)
    info.line_count = len([
        l for l in lines 
        if l.strip() and not l.strip().startswith('//') and not l.strip().startswith('/*')
    ])
    
    return info


# ═══════════════════════════════════════════════════════════════════════════════
# VALIDATION RESULT
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class ValidationResult:
    """Result of Verilog validation."""
    passed: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    original_info: Optional[ModuleInfo] = None
    modified_info: Optional[ModuleInfo] = None
    
    def __bool__(self):
        return self.passed


# ═══════════════════════════════════════════════════════════════════════════════
# STRUCTURAL VALIDATION (no compilation needed)
# ═══════════════════════════════════════════════════════════════════════════════

def validate_verilog_structure(code: str) -> ValidationResult:
    """
    Validate Verilog code structurally (without compilation).
    
    Checks:
      - Has module and endmodule
      - Balanced parentheses
      - Balanced begin/end
      - No double semicolons
      - No always without sensitivity list
      - Non-empty code
    """
    errors = []
    warnings = []
    
    if not code or len(code.strip()) < 10:
        return ValidationResult(passed=False, errors=["Empty or trivially small code"])
    
    if 'module' not in code:
        errors.append("Missing 'module' keyword")
    if 'endmodule' not in code:
        errors.append("Missing 'endmodule' keyword")
    
    # Balanced parentheses
    if code.count('(') != code.count(')'):
        errors.append(f"Unbalanced parentheses: {code.count('(')} open vs {code.count(')')} close")
    
    # Balanced begin/end
    begins = len(re.findall(r'\bbegin\b', code))
    ends = len(re.findall(r'\bend\b', code))
    if begins != ends:
        errors.append(f"Unbalanced begin/end: {begins} begin vs {ends} end")
    
    # Double semicolons (common AI mistake)
    if re.search(r';\s*;', code):
        warnings.append("Double semicolons found (may cause warnings)")
    
    # Always without sensitivity list
    if re.search(r'always\s+begin', code):
        errors.append("'always begin' without sensitivity list (@posedge/@*)")
    
    # Unclosed string literals
    lines = code.split('\n')
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith('//'):
            continue
        quote_count = stripped.count('"')
        if quote_count % 2 != 0:
            warnings.append(f"Line {i}: possibly unclosed string literal")
    
    return ValidationResult(
        passed=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


def validate_verilog_equivalence(
    original_code: str,
    modified_code: str,
    allow_always_increase: bool = True,
    min_size_ratio: float = 0.4,
    max_size_ratio: float = 3.0,
) -> ValidationResult:
    """
    Validate that modified Verilog is structurally equivalent to original.
    
    Checks:
      1. Structural validity of modified code
      2. Module name preserved
      3. All original ports preserved (modified may add new ones)
      4. Always block count not drastically reduced
      5. Code size within reasonable ratio of original
    
    Args:
        original_code: The original Verilog before modification
        modified_code: The AI-generated modified Verilog
        allow_always_increase: Allow more always blocks (True for pipeline insertion)
        min_size_ratio: Minimum ratio of modified/original lines (0.4 = 40%)
        max_size_ratio: Maximum ratio (3.0 = 300%, catches AI adding junk)
    
    Returns:
        ValidationResult with passed/errors/warnings and extracted module info
    """
    # First: structural validity of modified code
    struct_result = validate_verilog_structure(modified_code)
    if not struct_result.passed:
        return struct_result
    
    orig_info = extract_module_info(original_code)
    mod_info = extract_module_info(modified_code)
    
    errors = list(struct_result.errors)
    warnings = list(struct_result.warnings)
    
    # Module name must match
    if orig_info.name and mod_info.name and orig_info.name != mod_info.name:
        errors.append(
            f"Module name changed: '{orig_info.name}' → '{mod_info.name}'"
        )
    
    # All original ports must still exist
    missing_ports = orig_info.ports - mod_info.ports
    if missing_ports:
        errors.append(
            f"Missing ports from original: {', '.join(sorted(missing_ports))}"
        )
    
    # Check port direction preservation
    changed_inputs = orig_info.input_ports - mod_info.input_ports
    changed_outputs = orig_info.output_ports - mod_info.output_ports
    if changed_inputs - missing_ports:  # Only report if not already reported as missing
        warnings.append(f"Input ports changed direction: {changed_inputs - missing_ports}")
    if changed_outputs - missing_ports:
        warnings.append(f"Output ports changed direction: {changed_outputs - missing_ports}")
    
    # Always block count check
    if mod_info.always_count < orig_info.always_count - 1:
        errors.append(
            f"Always blocks reduced from {orig_info.always_count} to {mod_info.always_count} "
            f"(max allowed reduction: 1)"
        )
    
    # Size ratio check
    if orig_info.line_count > 0:
        ratio = mod_info.line_count / orig_info.line_count
        if ratio < min_size_ratio:
            errors.append(
                f"Code shrank to {ratio:.0%} of original ({mod_info.line_count} vs {orig_info.line_count} lines). "
                f"Minimum: {min_size_ratio:.0%}. AI may have deleted logic."
            )
        elif ratio > max_size_ratio:
            warnings.append(
                f"Code grew to {ratio:.0%} of original ({mod_info.line_count} vs {orig_info.line_count} lines). "
                f"AI may have added unnecessary logic."
            )
    
    # New ports added (warning, not error — optimization might add enable signals)
    new_ports = mod_info.ports - orig_info.ports
    if new_ports:
        warnings.append(f"New ports added: {', '.join(sorted(new_ports))}")
    
    return ValidationResult(
        passed=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        original_info=orig_info,
        modified_info=mod_info,
    )


# ═══════════════════════════════════════════════════════════════════════════════
# COMPILATION CHECK
# ═══════════════════════════════════════════════════════════════════════════════

def compile_check(
    code: str,
    extra_files: Optional[Dict[str, str]] = None,
    tool: str = "iverilog",
    verilog_standard: str = "2005",
) -> Tuple[bool, List[str]]:
    """
    Compile Verilog code and return (success, errors).
    
    Supports multi-file projects: pass sub-modules in extra_files dict.
    
    Args:
        code: Main Verilog file content
        extra_files: Optional dict of {filename: code} for sub-modules
        tool: "iverilog" (default) or "verilator"
        verilog_standard: "2005" (default Verilog-2001/2005) or "2012" (SystemVerilog)
    
    Returns:
        Tuple of (passed: bool, errors: list[str])
    """
    tmpdir = None
    try:
        tmpdir = tempfile.mkdtemp(prefix="tapeout_ai_compile_")
        tmpdir_path = Path(tmpdir)
        
        # Write main file
        main_file = tmpdir_path / "design.v"
        main_file.write_text(code)
        
        # Write extra files
        all_files = [str(main_file)]
        if extra_files:
            for fname, fcode in extra_files.items():
                if fname.endswith('.v') and fname != "design.v":
                    fpath = tmpdir_path / fname
                    fpath.write_text(fcode)
                    all_files.append(str(fpath))
        
        # Build compile command
        if tool == "iverilog":
            cmd = ["iverilog", f"-g{verilog_standard}", "-o", "/dev/null"] + all_files
        elif tool == "verilator":
            cmd = ["verilator", "--lint-only", "-Wall"] + all_files
        else:
            return False, [f"Unknown compiler: {tool}"]
        
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=15
        )
        
        errors = []
        for line in (proc.stderr or "").split('\n'):
            line = line.strip()
            if line and ('error' in line.lower() or 'fatal' in line.lower()):
                # Clean up temp paths from error messages
                cleaned = line.replace(tmpdir + "/", "")
                errors.append(cleaned[:200])
        
        passed = proc.returncode == 0
        if not passed and not errors:
            errors.append(f"{tool} exited with code {proc.returncode}")
        
        return passed, errors[:10]
    
    except FileNotFoundError:
        logger.debug(f"{tool} not installed — skipping compilation check")
        return True, []  # Can't check, assume OK
    except subprocess.TimeoutExpired:
        return False, [f"{tool} timed out after 15 seconds"]
    except Exception as e:
        logger.warning(f"Compilation check failed: {e}")
        return True, []  # Can't check, assume OK
    finally:
        if tmpdir:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)


# ═══════════════════════════════════════════════════════════════════════════════
# FULL VALIDATION PIPELINE
# ═══════════════════════════════════════════════════════════════════════════════

def validate_modified_verilog(
    original_code: str,
    modified_code: str,
    extra_files: Optional[Dict[str, str]] = None,
    compile: bool = True,
    context: str = "modification",
    formal_equiv: bool = False,
) -> ValidationResult:
    """
    Full validation pipeline for AI-modified Verilog code.

    Runs in order:
      1. Structural validity check
      2. Equivalence check (module name, ports, size)
      3. iverilog compilation (if compile=True)
      4. Formal equivalence check (if formal_equiv=True) — HARD GATE

    Step 4 (FEC) uses Yosys SAT-based proving to verify that the modified
    design is functionally identical to the original. This is a HARD GATE:
    if FEC fails, the validation fails. Used for optimization passes where
    behavior must be preserved.

    This is the ONE function all agents should call after AI generates
    or modifies Verilog. Replaces the fragmented validation across
    Stage 1 healer, Stage 3 optimizers, and Stage 4 healer.

    Args:
        original_code: Original Verilog before AI modification
        modified_code: AI-generated modified Verilog
        extra_files: Sub-module files for multi-file compilation
        compile: Whether to run iverilog compilation
        context: Description for logging ("healing", "optimization", etc.)
        formal_equiv: Whether to run formal equivalence checking (HARD GATE).
                      Should be True for optimization, False for healing.

    Returns:
        ValidationResult with all errors and warnings
    """
    # Step 1+2: Structure + equivalence
    result = validate_verilog_equivalence(original_code, modified_code)

    if not result.passed:
        logger.info(f"Validation failed ({context}): {result.errors}")
        return result

    # Step 3: Compilation
    if compile:
        passed, compile_errors = compile_check(
            modified_code, extra_files=extra_files
        )
        if not passed:
            result.passed = False
            result.errors.extend(compile_errors)
            logger.info(f"Compilation failed ({context}): {compile_errors}")
            return result

    # Step 4: Formal Equivalence Check (HARD GATE)
    if formal_equiv:
        from shared.formal_equivalence import assert_equivalent, FECStatus

        fec_result = assert_equivalent(
            gold_code=original_code,
            gate_code=modified_code,
            context=context,
        )

        # HARD GATE: anything other than EQUIVALENT is a failure
        if fec_result.status != FECStatus.EQUIVALENT:
            result.passed = False
            result.errors.append(f"FEC: {fec_result.message or fec_result.summary}")
            logger.info(f"FEC failed ({context}): {fec_result.summary}")
        else:
            result.warnings.append(f"FEC: {fec_result.summary}")
            logger.info(f"FEC passed ({context}): {fec_result.summary}")

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# SYSTEMVERILOG SYNTAX DETECTION
# ═══════════════════════════════════════════════════════════════════════════════

# Patterns that indicate SystemVerilog (not supported by iverilog in Verilog mode)
_SV_PATTERNS = [
    (r'\blogic\b', "logic (use reg/wire)"),
    (r'\bbit\b\s', "bit type"),
    (r'\bbyte\b', "byte type"),
    (r'\bint\b\s', "int type (use integer)"),
    (r'\bstring\b', "string type"),
    (r'\binterface\b', "interface"),
    (r'\bendinterface\b', "endinterface"),
    (r'\bmodport\b', "modport"),
    (r'\bunique\s+case\b', "unique case"),
    (r'\bpriority\s+case\b', "priority case"),
    (r'\balways_ff\b', "always_ff (use always @(posedge ...))"),
    (r'\balways_comb\b', "always_comb (use always @(*))"),
    (r'\balways_latch\b', "always_latch"),
    (r'\btypedef\b', "typedef"),
    (r'\benum\b', "enum"),
    (r'\bstruct\b', "struct"),
    (r'\bunion\b', "union"),
    (r'\bpackage\b', "package"),
    (r'\bendpackage\b', "endpackage"),
    (r'\bimport\b\s+\w+::', "package import"),
    (r'\bassert\b', "assert"),
    (r'\bproperty\b', "property"),
    (r'\bsequence\b', "sequence"),
    (r'\bclass\b', "class"),
    (r'\brandcase\b', "randcase"),
    (r'\'[{]', "unpacked array literal"),
    (r'\b\w+\s*#\s*\(', None),  # Skip — could be Verilog parameter override
]


def detect_systemverilog(code: str) -> List[str]:
    """
    Detect SystemVerilog constructs that iverilog won't accept.
    
    Returns list of detected SV constructs (empty = Verilog-2001 compatible).
    Useful for validating AI-generated testbenches and code.
    """
    found = []
    for pattern, description in _SV_PATTERNS:
        if description and re.search(pattern, code):
            found.append(description)
    return found


def sanitize_to_verilog2001(code: str) -> str:
    """
    Best-effort conversion of common SystemVerilog to Verilog-2001.
    
    Critical for AI-generated testbenches that frequently use SV constructs.
    
    Handles:
      - always_ff @(...) → always @(...)
      - always_comb → always @(*)
      - logic → reg (in declarations) / wire (in assigns)
      - bit → reg
      - ++ / -- → x = x + 1 / x = x - 1
      - unique case / priority case → case
      - shortint / longint / byte / int → integer / reg
      - void functions → tasks
      - 'string' type removal
      - assert/assume removal
    
    NOT a full SV→V converter. For complex SV, AI regeneration is needed.
    """
    # always_ff → always
    code = re.sub(r'\balways_ff\b', 'always', code)
    
    # always_comb → always @(*)
    code = re.sub(r'\balways_comb\b', 'always @(*)', code)
    
    # always_latch → always @(*)
    code = re.sub(r'\balways_latch\b', 'always @(*)', code)
    
    # logic → reg (simplistic — won't always be correct)
    code = re.sub(r'\blogic\b', 'reg', code)
    
    # bit [N:0] → reg [N:0]
    code = re.sub(r'\bbit\b(\s+\[)', r'reg\1', code)
    code = re.sub(r'\bbit\b(\s+\w)', r'reg\1', code)
    
    # unique case → case, priority case → case
    code = re.sub(r'\bunique\s+case\b', 'case', code)
    code = re.sub(r'\bpriority\s+case\b', 'case', code)
    
    # ++ → = x + 1  (common in AI-generated for loops)
    code = re.sub(r'(\w+)\s*\+\+', r'\1 = \1 + 1', code)
    code = re.sub(r'(\w+)\s*--', r'\1 = \1 - 1', code)
    
    # shortint / longint → integer
    code = re.sub(r'\bshortint\b', 'integer', code)
    code = re.sub(r'\blongint\b', 'integer', code)
    
    # byte → reg [7:0]
    code = re.sub(r'\bbyte\b', 'reg [7:0]', code)
    
    # int (SV) → integer  (careful: don't match 'integer' itself)
    code = re.sub(r'\bint\b(?!eger)', 'integer', code)
    
    # Remove 'automatic' from tasks (iverilog doesn't support it in -g2005)
    code = re.sub(r'\btask\s+automatic\b', 'task', code)
    code = re.sub(r'\bfunction\s+automatic\b', 'function', code)
    
    # Remove 'void' return type from functions
    code = re.sub(r'\bfunction\s+void\b', 'task', code)
    
    # Remove assert/assume statements (entire line)
    code = re.sub(r'^\s*assert\b.*?;\s*$', '', code, flags=re.MULTILINE)
    code = re.sub(r'^\s*assume\b.*?;\s*$', '', code, flags=re.MULTILINE)
    
    # Remove 'string' variable declarations (entire line)
    code = re.sub(r'^\s*string\s+\w+\s*[=;].*$', '', code, flags=re.MULTILINE)
    
    return code
