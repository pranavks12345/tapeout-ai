"""
Shared utilities for Stage 2 verification agents.
Eliminates fragile cross-module imports.
"""
import re, json, os

def extract_json(text: str) -> dict:
    """Extract JSON from AI response text. Handles markdown, trailing commas."""
    if not text:
        return {}
    text = text.strip()
    # Strip markdown code blocks
    m = re.search(r'```(?:json)?\s*\n?(.*?)\n?\s*```', text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    # Try direct parse
    for candidate in [text]:
        # Fix trailing commas
        cleaned = re.sub(r',\s*}', '}', candidate)
        cleaned = re.sub(r',\s*]', ']', cleaned)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass
    # Try to find JSON object in text
    m = re.search(r'\{[^{}]*\}', text)
    if m:
        try:
            return json.loads(m.group())
        except:
            pass
    return {}


def extract_json_array(text: str) -> list:
    """Extract JSON array from AI response text."""
    if not text:
        return []
    text = text.strip()
    m = re.search(r'```(?:json)?\s*\n?(.*?)\n?\s*```', text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    text = re.sub(r',\s*}', '}', text)
    text = re.sub(r',\s*]', ']', text)
    try:
        result = json.loads(text)
        if isinstance(result, list):
            return result
    except:
        pass
    m = re.search(r'\[\s*\{.*\}\s*\]', text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except:
            pass
    return []


def extract_verilog(text: str) -> str:
    """Extract Verilog code from AI response."""
    # Try code blocks first
    blocks = re.findall(r'```(?:verilog|systemverilog|v)?\s*\n(.*?)\n\s*```', text, re.DOTALL)
    for b in blocks:
        if 'module' in b:
            return b.strip()
    # Try timescale to endmodule
    m = re.search(r'(`timescale[\s\S]*?endmodule)', text)
    if m:
        return m.group(1).strip()
    # Try module to endmodule
    m = re.search(r'(module\s+\w+[\s\S]*?endmodule)', text)
    if m:
        return m.group(1).strip()
    return text.strip()


def get_ai_client():
    """Get Anthropic client if available."""
    try:
        import anthropic
        key = os.environ.get("ANTHROPIC_API_KEY")
        if key:
            return anthropic.Anthropic(api_key=key)
    except ImportError:
        pass
    return None


AI_MODEL = "claude-sonnet-4-20250514"
