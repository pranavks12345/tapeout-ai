"""
===============================================================================
COST TRACKER — TapeOut AI

Wraps the Anthropic client to count tokens and compute cost per call.
Tracks usage by agent / stage so the benchmark runner can report cost
per stage. Fail-safe: if pricing data is missing or counting fails,
the call still goes through.

Why at the client level:
  All 15 agents call the same singleton via shared.config.get_ai_client().
  Wrapping there means every agent gets tracked automatically, no per-agent
  changes needed.

Cost data source:
  Anthropic public pricing (2025) for Claude models. Updated via the
  PRICING_PER_MTOK dict — keep in sync with anthropic.com/pricing.

Usage:
    from shared.cost_tracker import (
        get_cost_tracker, set_active_stage, get_stage_cost_report,
    )

    tracker = get_cost_tracker()
    set_active_stage("stage1_healing")
    # ... agents make calls ...
    print(get_stage_cost_report())

Author: TapeOut AI
===============================================================================
"""

import logging
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

logger = logging.getLogger("tapeout_ai.cost_tracker")


# =============================================================================
# PRICING (USD per 1M tokens)
# =============================================================================
# Source: Anthropic public pricing. Update when models or prices change.
# Format: { model_id_substring: (input_per_mtok, output_per_mtok) }

PRICING_PER_MTOK = {
    # Claude Sonnet 4 family
    "claude-sonnet-4":          (3.00, 15.00),
    "claude-sonnet-4-5":        (3.00, 15.00),
    "claude-sonnet-4-20250514": (3.00, 15.00),
    "claude-sonnet-4-7":        (3.00, 15.00),

    # Claude Opus 4 family
    "claude-opus-4":            (15.00, 75.00),
    "claude-opus-4-5":          (15.00, 75.00),
    "claude-opus-4-7":          (15.00, 75.00),

    # Claude Haiku 4 family
    "claude-haiku-4":           (0.25, 1.25),
    "claude-haiku-4-5":         (1.00, 5.00),

    # Older Claude 3 fallbacks
    "claude-3-5-sonnet":        (3.00, 15.00),
    "claude-3-5-haiku":         (0.80, 4.00),
    "claude-3-opus":            (15.00, 75.00),
    "claude-3-haiku":           (0.25, 1.25),
}


def _get_pricing(model: str) -> Optional[tuple]:
    """Return (input_per_mtok, output_per_mtok) for a model, or None."""
    if not model:
        return None
    # Try exact match first, then prefix match (longest substring wins)
    if model in PRICING_PER_MTOK:
        return PRICING_PER_MTOK[model]
    matches = [(k, v) for k, v in PRICING_PER_MTOK.items() if k in model or model.startswith(k)]
    if matches:
        # Prefer the longest matching key
        matches.sort(key=lambda kv: len(kv[0]), reverse=True)
        return matches[0][1]
    return None


# =============================================================================
# DATA MODEL
# =============================================================================

@dataclass
class CallRecord:
    """A single tracked API call."""
    stage: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


@dataclass
class StageStats:
    """Aggregated stats for one pipeline stage."""
    stage: str
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    by_model: Dict[str, Dict[str, int]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(int)))


# =============================================================================
# TRACKER
# =============================================================================

class CostTracker:
    """
    Thread-safe in-memory cost tracker. One singleton per process.
    Stage attribution uses a thread-local active-stage so concurrent
    pipelines don't mix.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._records: list[CallRecord] = []
        self._tls = threading.local()

    def set_active_stage(self, stage: str):
        """Set the active stage for this thread. All subsequent calls attribute here."""
        self._tls.stage = stage

    def get_active_stage(self) -> str:
        return getattr(self._tls, "stage", "unknown")

    def record(self, model: str, input_tokens: int, output_tokens: int):
        """Record a call attributed to the currently active stage."""
        pricing = _get_pricing(model)
        if pricing is None:
            cost = 0.0
            logger.debug(f"No pricing for model '{model}' — recording zero cost")
        else:
            in_per, out_per = pricing
            cost = (input_tokens / 1_000_000) * in_per + (output_tokens / 1_000_000) * out_per

        rec = CallRecord(
            stage=self.get_active_stage(),
            model=model or "unknown",
            input_tokens=int(input_tokens or 0),
            output_tokens=int(output_tokens or 0),
            cost_usd=cost,
        )
        with self._lock:
            self._records.append(rec)

    def get_total_cost_usd(self) -> float:
        with self._lock:
            return sum(r.cost_usd for r in self._records)

    def get_total_calls(self) -> int:
        with self._lock:
            return len(self._records)

    def get_stage_stats(self) -> Dict[str, StageStats]:
        """Aggregate records by stage."""
        result: Dict[str, StageStats] = {}
        with self._lock:
            for r in self._records:
                if r.stage not in result:
                    result[r.stage] = StageStats(stage=r.stage)
                s = result[r.stage]
                s.calls += 1
                s.input_tokens += r.input_tokens
                s.output_tokens += r.output_tokens
                s.cost_usd += r.cost_usd
                s.by_model[r.model]["input_tokens"] += r.input_tokens
                s.by_model[r.model]["output_tokens"] += r.output_tokens
                s.by_model[r.model]["calls"] += 1
        return result

    def report_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable cost report."""
        stages = self.get_stage_stats()
        return {
            "total_cost_usd": round(self.get_total_cost_usd(), 6),
            "total_calls": self.get_total_calls(),
            "by_stage": {
                name: {
                    "calls": s.calls,
                    "input_tokens": s.input_tokens,
                    "output_tokens": s.output_tokens,
                    "cost_usd": round(s.cost_usd, 6),
                    "by_model": {
                        m: {k: v for k, v in d.items()}
                        for m, d in s.by_model.items()
                    },
                }
                for name, s in stages.items()
            },
        }

    def reset(self):
        """Clear all records. Useful between benchmark runs."""
        with self._lock:
            self._records.clear()
            self._tls = threading.local()


# =============================================================================
# SINGLETON
# =============================================================================

_global_tracker: Optional[CostTracker] = None
_global_lock = threading.Lock()


def get_cost_tracker() -> CostTracker:
    """Get or create the global cost tracker."""
    global _global_tracker
    with _global_lock:
        if _global_tracker is None:
            _global_tracker = CostTracker()
        return _global_tracker


def set_active_stage(stage: str):
    """Convenience: set the active stage on the global tracker."""
    get_cost_tracker().set_active_stage(stage)


def get_stage_cost_report() -> Dict[str, Any]:
    """Convenience: return cost report dict from the global tracker."""
    return get_cost_tracker().report_dict()


def reset_cost_tracker():
    """Convenience: reset the global tracker."""
    get_cost_tracker().reset()


# =============================================================================
# CLIENT WRAPPING
# =============================================================================

class TrackedMessages:
    """
    Wraps the .messages namespace of an Anthropic client to record
    tokens after every .create() call. All other attributes pass through.
    """

    def __init__(self, real_messages):
        self._real = real_messages

    def __getattr__(self, name):
        return getattr(self._real, name)

    def create(self, *args, **kwargs):
        resp = self._real.create(*args, **kwargs)
        try:
            model = kwargs.get("model") or getattr(resp, "model", "unknown")
            usage = getattr(resp, "usage", None)
            if usage is not None:
                in_tok = getattr(usage, "input_tokens", 0) or 0
                out_tok = getattr(usage, "output_tokens", 0) or 0
                get_cost_tracker().record(model, in_tok, out_tok)
        except Exception as e:
            logger.debug(f"Cost tracking failed (non-fatal): {e}")
        return resp


class TrackedAnthropicClient:
    """
    Proxy that wraps an Anthropic client. Replaces .messages with a
    TrackedMessages instance; everything else passes through unchanged.
    """

    def __init__(self, real_client):
        self._real = real_client
        self.messages = TrackedMessages(real_client.messages)

    def __getattr__(self, name):
        # Fallback for any attribute not explicitly wrapped
        return getattr(self._real, name)
