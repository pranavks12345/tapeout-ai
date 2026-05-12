"""
═══════════════════════════════════════════════════════════════════════════════
SHARED CONFIG — TapeOut AI

Centralized AI client, model constants, and response parsing utilities.
Every agent imports from here instead of managing its own API key / model.

Usage:
    from shared.config import get_ai_client, AI_MODEL, extract_json, extract_verilog

    client = get_ai_client()  # Returns Anthropic client or None
    if client:
        resp = client.messages.create(model=AI_MODEL, ...)

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════════
"""

import os
import re
import json
import logging

# Ensure .env is loaded before any API key lookup
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger("tapeout_ai.config")

# ═══════════════════════════════════════════════════════════════════════════════
# AI MODEL CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

# Single source of truth for model version.
# Change this when upgrading models across all 15 agents.
AI_MODEL = "claude-sonnet-4-20250514"

# Default token limits by use case
AI_TOKENS_CODE_GEN = 8000      # RTL generation (healer, optimizer, testbench)
AI_TOKENS_ANALYSIS = 2000      # Reasoning, classification, root cause
AI_TOKENS_SHORT = 300          # Signal classification, quick judgments
AI_TOKENS_LARGE_CODE = 12000   # Full testbench generation

# Timeout for AI calls (seconds)
AI_TIMEOUT = 60

# ═══════════════════════════════════════════════════════════════════════════════
# AI CLIENT FACTORY
# ═══════════════════════════════════════════════════════════════════════════════

_cached_client = None
_client_checked = False


def get_ai_client():
    """
    Get Anthropic client singleton. Returns None if unavailable.
    
    Checks for ANTHROPIC_API_KEY env var. Caches the client so we don't
    create a new one on every call across 15 agents.
    
    Usage:
        client = get_ai_client()
        if client:
            resp = client.messages.create(model=AI_MODEL, max_tokens=2000,
                messages=[{"role": "user", "content": prompt}])
            text = resp.content[0].text
    """
    global _cached_client, _client_checked
    
    if _client_checked:
        return _cached_client
    
    _client_checked = True
    
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        logger.info("ANTHROPIC_API_KEY not set — AI features disabled, using rule-based fallbacks")
        return None
    
    try:
        import anthropic
        real_client = anthropic.Anthropic(api_key=api_key)
        # Wrap with cost tracker so every agent's calls are recorded
        try:
            from shared.cost_tracker import TrackedAnthropicClient
            _cached_client = TrackedAnthropicClient(real_client)
        except Exception as e:
            logger.debug(f"Cost tracker wrap failed (using raw client): {e}")
            _cached_client = real_client
        logger.info(f"AI client initialized (model: {AI_MODEL})")
        return _cached_client
    except ImportError:
        logger.warning("anthropic package not installed — pip install anthropic")
        return None
    except Exception as e:
        logger.warning(f"AI client init failed: {e}")
        return None


def reset_ai_client():
    """Reset cached client (useful for testing or key rotation)."""
    global _cached_client, _client_checked
    _cached_client = None
    _client_checked = False


# ═══════════════════════════════════════════════════════════════════════════════
# AI RESPONSE EXTRACTION
# ═══════════════════════════════════════════════════════════════════════════════

def extract_json_from_response(text: str) -> dict:
    """
    Extract JSON object from AI response text.
    
    Handles:
      - Raw JSON
      - ```json ... ``` markdown fences
      - Trailing commas (common AI mistake)
      - JSON embedded in surrounding prose
    
    Returns empty dict on failure (never raises).
    """
    if not text:
        return {}
    
    text = text.strip()
    
    # Strip markdown code blocks
    m = re.search(r'```(?:json)?\s*\n?(.*?)\n?\s*```', text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    
    # Fix trailing commas (common AI artifact)
    cleaned = re.sub(r',\s*}', '}', text)
    cleaned = re.sub(r',\s*]', ']', cleaned)
    
    # Try direct parse
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    
    # Try to find JSON object in surrounding text
    # Use a greedy pattern to catch nested objects
    m = re.search(r'\{(?:[^{}]|\{[^{}]*\})*\}', text)
    if m:
        try:
            candidate = re.sub(r',\s*}', '}', m.group())
            candidate = re.sub(r',\s*]', ']', candidate)
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
    
    return {}


def extract_json_array_from_response(text: str) -> list:
    """
    Extract JSON array from AI response text.
    
    Handles same formats as extract_json_from_response but expects a list.
    Returns empty list on failure.
    """
    if not text:
        return []
    
    text = text.strip()
    
    # Strip markdown fences
    m = re.search(r'```(?:json)?\s*\n?(.*?)\n?\s*```', text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    
    # Fix trailing commas
    text = re.sub(r',\s*}', '}', text)
    text = re.sub(r',\s*]', ']', text)
    
    try:
        result = json.loads(text)
        if isinstance(result, list):
            return result
    except json.JSONDecodeError:
        pass
    
    # Try to find array in surrounding text
    m = re.search(r'\[\s*\{.*?\}\s*\]', text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except json.JSONDecodeError:
            pass
    
    return []


def extract_verilog_from_response(text: str) -> str:
    """
    Extract Verilog code from AI response text.
    
    Priority:
      1. ```verilog ... ``` code blocks containing module/endmodule
      2. ```v ... ``` or ``` ... ``` code blocks containing module/endmodule
      3. `timescale ... endmodule (catches full file output)
      4. module ... endmodule (raw output without fences)
      5. Full text as-is (last resort)
    
    Returns extracted code stripped of fences, or original text if nothing found.
    """
    if not text:
        return ""
    
    # Try explicitly-tagged Verilog code blocks first
    blocks = re.findall(
        r'```(?:verilog|systemverilog|v)?\s*\n(.*?)\n\s*```', 
        text, re.DOTALL
    )
    for b in blocks:
        if 'module' in b and 'endmodule' in b:
            return b.strip()
    
    # Try any code block that contains module/endmodule
    blocks = re.findall(r'```\s*\n(.*?)\n\s*```', text, re.DOTALL)
    for b in blocks:
        if 'module' in b and 'endmodule' in b:
            return b.strip()
    
    # Try timescale to endmodule (full file output)
    m = re.search(r'(`timescale[\s\S]*?endmodule)', text)
    if m:
        return m.group(1).strip()
    
    # Try module to endmodule — get the LAST endmodule for multi-module output
    m = re.search(r'(module\s+\w+[\s\S]*endmodule)', text)
    if m:
        return m.group(1).strip()
    
    return text.strip()


# ═══════════════════════════════════════════════════════════════════════════════
# AI CALL HELPER
# ═══════════════════════════════════════════════════════════════════════════════

def ai_call(prompt: str, max_tokens: int = AI_TOKENS_ANALYSIS,
            system: str = None, temperature: float = None) -> str:
    """
    Convenience wrapper for a single AI call. Returns response text or "".
    
    Usage:
        text = ai_call("Classify this signal: clk_en", max_tokens=300)
        if text:
            result = extract_json_from_response(text)
    """
    client = get_ai_client()
    if not client:
        return ""
    
    try:
        kwargs = {
            "model": AI_MODEL,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system
        if temperature is not None:
            kwargs["temperature"] = temperature
        
        resp = client.messages.create(**kwargs)
        return resp.content[0].text.strip()
    except Exception as e:
        logger.warning(f"AI call failed: {e}")
        return ""
