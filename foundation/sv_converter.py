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
from typing import List, Optional, Tuple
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
