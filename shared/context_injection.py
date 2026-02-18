"""
═══════════════════════════════════════════════════════════════════════════════
CONTEXT INJECTION — TapeOut AI

Universal helper that safely passes user_context to any stage/agent.
Uses inspect.signature to check if the target accepts user_context,
only passes it if so. This means we can update agents one by one
without anything crashing.
═══════════════════════════════════════════════════════════════════════════════
"""

import inspect
from typing import Any, Callable


def safe_call_with_context(func: Callable, *args, user_context: str = "", **kwargs) -> Any:
    """Call func, passing user_context only if func accepts it."""
    sig = inspect.signature(func)
    if 'user_context' in sig.parameters:
        kwargs['user_context'] = user_context
    elif any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        kwargs['user_context'] = user_context
    return func(*args, **kwargs)


def build_prompt_context(user_context: str) -> str:
    """Format user_context for injection into AI prompts.
    Returns empty string if no context, formatted block otherwise."""
    if not user_context or not user_context.strip():
        return ""
    return f"""

USER REQUIREMENTS (from designer — prioritize these over defaults):
{user_context.strip()}
"""
