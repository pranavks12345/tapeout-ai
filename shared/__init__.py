"""
TapeOut AI shared utilities.

Centralizes AI client management, Verilog validation, and temp file handling
across all pipeline stages.
"""

from shared.config import (
    AI_MODEL,
    AI_TOKENS_CODE_GEN,
    AI_TOKENS_ANALYSIS,
    AI_TOKENS_SHORT,
    get_ai_client,
    reset_ai_client,
    extract_json_from_response,
    extract_json_array_from_response,
    extract_verilog_from_response,
    ai_call,
)

from shared.validation import (
    validate_verilog_structure,
    validate_verilog_equivalence,
    validate_modified_verilog,
    compile_check,
    extract_module_info,
    detect_systemverilog,
    sanitize_to_verilog2001,
    ModuleInfo,
    ValidationResult,
)

from shared.temp_manager import TempFileManager

__all__ = [
    # Config
    "AI_MODEL", "AI_TOKENS_CODE_GEN", "AI_TOKENS_ANALYSIS", "AI_TOKENS_SHORT",
    "get_ai_client", "reset_ai_client",
    "extract_json_from_response", "extract_json_array_from_response",
    "extract_verilog_from_response", "ai_call",
    # Validation
    "validate_verilog_structure", "validate_verilog_equivalence",
    "validate_modified_verilog", "compile_check", "extract_module_info",
    "detect_systemverilog", "sanitize_to_verilog2001",
    "ModuleInfo", "ValidationResult",
    # Temp
    "TempFileManager",
]
