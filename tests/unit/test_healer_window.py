"""
Unit tests for healer's sliding-attempt-window behavior.

Verifies that even across 10+ iterations, the prompt does not include
more than PREVIOUS_ATTEMPTS_WINDOW prior failed attempts. This bounds
prompt size on long iteration loops.
"""

import sys
from pathlib import Path

# Make the project root importable
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import pytest

from agents.stage1_healing.ultimate_healer_agent import (
    HealingAttempt,
    HealingStrategy,
    UltimateHealerAgent,
    PREVIOUS_ATTEMPTS_WINDOW,
)


def _make_attempt(i: int) -> HealingAttempt:
    """Build a fake failed attempt for iteration i."""
    return HealingAttempt(
        iteration=i,
        strategy=HealingStrategy.DIRECT,
        generated_code=f"// attempt {i}\nmodule m(input a, output y); assign y = a; endmodule",
        reasoning=f"reasoning {i}",
        confidence=0.5,
        validation_passed=False,
        validation_errors=[f"error_{i}_a", f"error_{i}_b"],
        generation_time_ms=100.0,
    )


def _build_prompt(healer: UltimateHealerAgent, code: str, attempts):
    """Helper to call the healer's private prompt builder with minimum args."""
    return healer._build_prompt(
        code=code,
        errors=[{"message": "test error", "line": 1, "tool": "iverilog"}],
        reasoning=None,
        design_ctx="",
        kg_patterns=[],
        strategy=HealingStrategy.DIRECT,
        previous_attempts=attempts,
    )


def test_window_bound_after_10_iterations():
    """The prompt must include at most PREVIOUS_ATTEMPTS_WINDOW prior attempts."""
    healer = UltimateHealerAgent(kg_client=None)
    code = "module m(input a, output y); assign y = a; endmodule"

    # Simulate 10 iterations of failed attempts
    attempts = [_make_attempt(i) for i in range(10)]
    prompt = _build_prompt(healer, code, attempts)

    # Count how many "  - direct: " bullet lines appear in the FAILED block
    failed_section_idx = prompt.find("THESE APPROACHES ALREADY FAILED")
    assert failed_section_idx >= 0, "Failed-attempts section missing from prompt"

    failed_section = prompt[failed_section_idx:]
    bullet_count = failed_section.count("\n  - ")
    assert bullet_count <= PREVIOUS_ATTEMPTS_WINDOW, (
        f"Prompt contains {bullet_count} prior attempts, expected at most "
        f"{PREVIOUS_ATTEMPTS_WINDOW}"
    )


def test_window_keeps_most_recent_attempts():
    """The window should keep the most recent attempts, not the oldest."""
    healer = UltimateHealerAgent(kg_client=None)
    code = "module m(input a, output y); assign y = a; endmodule"

    attempts = [_make_attempt(i) for i in range(10)]
    prompt = _build_prompt(healer, code, attempts)

    # The most recent attempt's error markers should be in the prompt
    most_recent_idx = 9
    assert f"error_{most_recent_idx}_a" in prompt, (
        f"Most recent attempt (iter {most_recent_idx}) missing from prompt"
    )

    # The oldest attempt should be dropped
    oldest_idx = 0
    assert f"error_{oldest_idx}_a" not in prompt, (
        f"Oldest attempt (iter {oldest_idx}) should have been dropped from window"
    )


def test_window_handles_fewer_than_window_size():
    """If fewer attempts exist than the window size, all are included."""
    healer = UltimateHealerAgent(kg_client=None)
    code = "module m(input a, output y); assign y = a; endmodule"

    attempts = [_make_attempt(i) for i in range(2)]
    prompt = _build_prompt(healer, code, attempts)

    # Both attempts should be present
    assert "error_0_a" in prompt
    assert "error_1_a" in prompt


def test_window_handles_empty_attempts():
    """No prior attempts → no FAILED section."""
    healer = UltimateHealerAgent(kg_client=None)
    code = "module m(input a, output y); assign y = a; endmodule"

    prompt = _build_prompt(healer, code, [])
    assert "THESE APPROACHES ALREADY FAILED" not in prompt


def test_prompt_size_does_not_grow_unboundedly():
    """
    Prompt size with 20 attempts should not be much bigger than with the
    window size. Bound: prompt(20) < prompt(window) + small slack.
    """
    healer = UltimateHealerAgent(kg_client=None)
    code = "module m(input a, output y); assign y = a; endmodule"

    # Baseline: prompt with exactly window-size attempts
    attempts_window = [_make_attempt(i) for i in range(PREVIOUS_ATTEMPTS_WINDOW)]
    prompt_window = _build_prompt(healer, code, attempts_window)

    # 20 attempts — should be windowed down
    attempts_many = [_make_attempt(i) for i in range(20)]
    prompt_many = _build_prompt(healer, code, attempts_many)

    # The two prompts should be the same size (give or take iteration-number digits)
    size_diff = abs(len(prompt_many) - len(prompt_window))
    assert size_diff < 200, (
        f"Prompt grew by {size_diff} chars between {PREVIOUS_ATTEMPTS_WINDOW} "
        f"and 20 attempts — window is not bounding size"
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
