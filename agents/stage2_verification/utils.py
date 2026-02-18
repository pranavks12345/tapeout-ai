"""
Stage 2 utils — backward compatibility shim.
All functionality now lives in shared.config.
This file exists so any old imports still work.
"""

from shared.config import (
    get_ai_client,
    AI_MODEL,
    extract_json_from_response as extract_json,
    extract_json_array_from_response as extract_json_array,
    extract_verilog_from_response as extract_verilog,
)

__all__ = ['get_ai_client', 'AI_MODEL', 'extract_json', 'extract_json_array', 'extract_verilog']
