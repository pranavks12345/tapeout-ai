"""
===============================================================================
SYSTEMVERILOG → VERILOG-2001 CONVERTER — TapeOut AI

Wraps the `sv2v` external tool (Zachary Snow's SV→V transpiler). When the
dialect detector classifies an input as SystemVerilog, this module converts
it to Verilog-2001 in a temp file before the parser runs.

Why a separate module:
  - Keeps the converter abstraction-clean (could swap sv2v for something
    else without touching foundation_orchestrator)
  - Provides a single place to handle conversion failures with useful errors
  - Caches conversion results (same input bytes → same output, no need to
    re-shell-out on every call within one process)

Reference: https://github.com/zachjs/sv2v
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import hashlib
import logging
import shutil
import subprocess
import tempfile

logger = logging.getLogger("tapeout_ai.sv_converter")


@dataclass
class ConversionResult:
    """Result of converting a SystemVerilog file to Verilog-2001."""
    success: bool
    converted_path: Optional[Path] = None
    converted_text: str = ""
    stderr: str = ""
    error: str = ""
    tool: str = ""


# In-process cache: {sha256(source_bytes): ConversionResult}
_cache: dict = {}


def sv2v_available() -> bool:
    """Return True if sv2v is on PATH."""
    return shutil.which("sv2v") is not None


def convert_sv_to_v(sv_path: Path, timeout_s: int = 30) -> ConversionResult:
    """
    Convert a SystemVerilog source file to Verilog-2001.

    Uses sv2v. Result is written to a fresh temp file. The caller is
    responsible for deciding when to delete it (it's in /tmp so the OS
    will clean up eventually).

    Returns a ConversionResult. On success:
      - .converted_path: Path to the Verilog-2001 output (in /tmp)
      - .converted_text: The converted source as a string
    On failure:
      - .error: human-readable diagnosis
      - .stderr: tool's stderr output
    """
    sv_path = Path(sv_path)
    if not sv_path.exists():
        return ConversionResult(
            success=False,
            error=f"Source file does not exist: {sv_path}",
        )

    if not sv2v_available():
        return ConversionResult(
            success=False,
            error="sv2v is not installed. Install with `brew install sv2v` "
                  "(or build from https://github.com/zachjs/sv2v).",
            tool="sv2v",
        )

    # Cache hit?
    src_bytes = sv_path.read_bytes()
    cache_key = hashlib.sha256(src_bytes).hexdigest()
    if cache_key in _cache:
        return _cache[cache_key]

    try:
        proc = subprocess.run(
            ["sv2v", str(sv_path)],
            capture_output=True, text=True, timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        result = ConversionResult(
            success=False,
            error=f"sv2v timed out after {timeout_s}s on {sv_path.name}",
            tool="sv2v",
        )
        _cache[cache_key] = result
        return result
    except FileNotFoundError:
        return ConversionResult(
            success=False,
            error="sv2v not found at runtime",
            tool="sv2v",
        )

    if proc.returncode != 0:
        result = ConversionResult(
            success=False,
            error=f"sv2v exited with code {proc.returncode}",
            stderr=proc.stderr[-2000:] if proc.stderr else "",
            tool="sv2v",
        )
        _cache[cache_key] = result
        return result

    converted = proc.stdout
    if not converted.strip() or "module" not in converted:
        result = ConversionResult(
            success=False,
            error="sv2v produced empty or invalid output (no module found)",
            stderr=proc.stderr[-2000:] if proc.stderr else "",
            tool="sv2v",
        )
        _cache[cache_key] = result
        return result

    # Write to a temp file the caller can hand to the parser.
    # Preserve the original stem so error messages reference the right design.
    tmp_dir = Path(tempfile.mkdtemp(prefix="sv2v_"))
    out_path = tmp_dir / (sv_path.stem + ".v")
    out_path.write_text(converted)

    result = ConversionResult(
        success=True,
        converted_path=out_path,
        converted_text=converted,
        stderr=proc.stderr[-2000:] if proc.stderr else "",
        tool="sv2v",
    )
    _cache[cache_key] = result
    return result


# ─── B3B: string-mode converters used by shared/formal_equivalence.py ─────────
#
# The FEC engine takes raw RTL strings (gold_code / gate_code), so these
# helpers operate on strings rather than file paths. Both helpers must:
#   - leave the input strings untouched on failure
#   - return a short diagnostic on failure (never raise)
#   - NEVER silently produce empty / placeholder output

@dataclass
class SVStringConversion:
    """Result of a string-mode SV → Verilog-2001 conversion."""
    success: bool
    verilog: str = ""
    diagnostic: str = ""
    tool: str = ""
    artifact_dir: Optional[Path] = None  # kept for audit; caller may delete


def convert_sv_string_sv2v(
    sv_text: str,
    include_dirs: Optional[List[str]] = None,
    sv_defines: Optional[Dict[str, str]] = None,
    timeout_s: int = 30,
) -> SVStringConversion:
    """
    Convert a SystemVerilog string to Verilog-2001 via the `sv2v` binary.

    Returns an SVStringConversion. On failure, .verilog is empty and
    .diagnostic carries the tool's stderr tail. The artifact directory is
    preserved on /tmp for auditability.
    """
    if not sv2v_available():
        return SVStringConversion(
            success=False, tool="sv2v",
            diagnostic="sv2v binary is not on PATH",
        )

    artifact_dir = Path(tempfile.mkdtemp(prefix="b3b_sv2v_"))
    in_path = artifact_dir / "in.sv"
    in_path.write_text(sv_text)

    incdir_args = [f"--incdir={d}" for d in (include_dirs or [])]
    define_args = [f"--define={k}={v}" if v else f"--define={k}"
                   for k, v in (sv_defines or {}).items()]
    # --exclude=assert tells sv2v to leave assertions in place; FEC handles
    # them via the -formal Yosys flag downstream.
    cmd = ["sv2v", "--exclude=assert", *incdir_args, *define_args, str(in_path)]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return SVStringConversion(
            success=False, tool="sv2v",
            diagnostic=f"sv2v timed out after {timeout_s}s",
            artifact_dir=artifact_dir,
        )
    except FileNotFoundError:
        return SVStringConversion(
            success=False, tool="sv2v",
            diagnostic="sv2v not found at runtime",
            artifact_dir=artifact_dir,
        )

    if proc.returncode != 0:
        return SVStringConversion(
            success=False, tool="sv2v",
            diagnostic=f"sv2v exit={proc.returncode}: {(proc.stderr or '')[-300:]}",
            artifact_dir=artifact_dir,
        )

    out = proc.stdout
    if not out.strip() or "module" not in out:
        return SVStringConversion(
            success=False, tool="sv2v",
            diagnostic="sv2v produced empty or invalid output (no module)",
            artifact_dir=artifact_dir,
        )

    out_path = artifact_dir / "out.v"
    out_path.write_text(out)
    return SVStringConversion(
        success=True, verilog=out, tool="sv2v",
        artifact_dir=artifact_dir,
    )


def convert_sv_string_yosys_native(
    sv_text: str,
    include_dirs: Optional[List[str]] = None,
    sv_defines: Optional[Dict[str, str]] = None,
    enable_formal: bool = False,
    timeout_s: int = 60,
) -> SVStringConversion:
    """
    Convert a SystemVerilog string to Verilog-2001 via Yosys-native `-sv`
    (degraded fallback for when sv2v is unavailable).

    Default flags: `-sv -noassert -noassume -norestrict`. We DROP
    assertions silently because they are not part of synthesizable RTL —
    formal equivalence checking only cares about state and outputs, never
    properties. Dropping `assert (...)` is sound for FEC.

    We do NOT pass `-formal` by default because `-formal` implicitly
    defines the `FORMAL` macro, which activates ``ifdef FORMAL` branches
    in real RTL (e.g. ibex / lowRISC FSM benchmarks). Those branches
    typically contain `default clocking` / SVA constructs that Yosys
    cannot parse — silently flipping them on would force false ERROR
    or false UNDETERMINED on otherwise-handleable designs.

    `enable_formal=True` opts back into the `-formal` mode for callers
    that explicitly want assertion-aware elaboration.

    Returns an SVStringConversion. The artifact dir is kept for audit.
    """
    artifact_dir = Path(tempfile.mkdtemp(prefix="b3b_yosys_sv_"))
    sv_path = artifact_dir / "in.sv"
    sv_path.write_text(sv_text)
    out_path = artifact_dir / "out.v"

    # Build the script piece by piece — Yosys -I and -D are options to
    # read_verilog itself (not standalone commands).
    read_opts = ["-sv"]
    if enable_formal:
        read_opts.append("-formal")
    else:
        # Silently drop assertions for FEC. They are not synthesizable
        # state and FEC only cares about state + outputs.
        read_opts.extend(["-noassert", "-noassume", "-norestrict"])
    for d in (include_dirs or []):
        read_opts.append(f"-I{d}")
    for k, v in (sv_defines or {}).items():
        read_opts.append(f"-D{k}={v}" if v else f"-D{k}")
    read_cmd = "read_verilog " + " ".join(read_opts) + f" {sv_path}"
    script = "\n".join([
        read_cmd,
        "hierarchy -check",
        "proc",
        "opt_clean",
        f"write_verilog -noattr {out_path}",
    ])
    log_path = artifact_dir / "yosys.log"

    try:
        proc = subprocess.run(
            ["yosys", "-q", "-p", script],
            capture_output=True, text=True, timeout=timeout_s,
        )
    except FileNotFoundError:
        return SVStringConversion(
            success=False, tool="yosys-sv",
            diagnostic="yosys not on PATH",
            artifact_dir=artifact_dir,
        )
    except subprocess.TimeoutExpired:
        return SVStringConversion(
            success=False, tool="yosys-sv",
            diagnostic=f"yosys -sv timed out after {timeout_s}s",
            artifact_dir=artifact_dir,
        )

    log_path.write_text(
        "CMD: yosys -q -p '<script>'\n\n"
        f"SCRIPT:\n{script}\n\n"
        f"STDOUT:\n{proc.stdout}\n\nSTDERR:\n{proc.stderr}"
    )
    if proc.returncode != 0 or not out_path.exists():
        diag = (proc.stderr or proc.stdout or "")[-300:].replace("\n", " | ")
        return SVStringConversion(
            success=False, tool="yosys-sv",
            diagnostic=f"yosys-sv conversion failed: {diag}",
            artifact_dir=artifact_dir,
        )

    out = out_path.read_text()
    if not out.strip() or "module" not in out:
        return SVStringConversion(
            success=False, tool="yosys-sv",
            diagnostic="yosys-sv produced empty output (no module)",
            artifact_dir=artifact_dir,
        )

    return SVStringConversion(
        success=True, verilog=out, tool="yosys-sv",
        artifact_dir=artifact_dir,
    )


def convert_files_if_needed(rtl_files: List[Path]) -> Tuple[List[Path], List[str]]:
    """
    Given a list of RTL source files, convert any SystemVerilog ones to
    Verilog-2001. Returns (rewritten_paths, diagnostics).

    `rewritten_paths` is the same list with SV files swapped for their
    converted .v counterparts (kept in /tmp). Verilog-2001 files pass through
    unchanged.

    `diagnostics` is a list of human-readable messages (one per converted
    or failed-to-convert file) suitable for logging.
    """
    from foundation.dialect_detector import detect_dialect_file, HDLDialect

    new_paths: List[Path] = []
    diagnostics: List[str] = []

    for f in rtl_files:
        report = detect_dialect_file(f)
        if report.dialect != HDLDialect.SYSTEMVERILOG:
            new_paths.append(Path(f))
            continue

        feat_summary = ", ".join(sorted(report.sv_features)[:5])
        result = convert_sv_to_v(Path(f))
        if result.success and result.converted_path is not None:
            new_paths.append(result.converted_path)
            diagnostics.append(
                f"converted SV→V: {Path(f).name} "
                f"(features: {feat_summary})"
            )
            logger.info(
                f"Converted SystemVerilog file {Path(f).name} → "
                f"{result.converted_path.name} (features: {feat_summary})"
            )
        else:
            # Conversion failed — keep the original path and surface the error.
            new_paths.append(Path(f))
            diagnostics.append(
                f"SV→V FAILED: {Path(f).name} ({result.error}). "
                f"File will be passed to parser as-is and will likely fail."
            )
            logger.warning(
                f"sv2v failed on {Path(f).name}: {result.error}"
            )

    return new_paths, diagnostics
