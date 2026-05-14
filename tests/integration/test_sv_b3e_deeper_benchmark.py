"""
═══════════════════════════════════════════════════════════════════════════════
B3E — Deeper SystemVerilog benchmark + semantic-loss trap integration tests

For every module in the B3E cohort (runs/b3e_deeper_sv_benchmark/cohort.py):
  1. Identity:  formal_equivalence_check(gold = gate)
                 → must return EQUIVALENT (or, on a strict superset of the
                 cohort, UNDETERMINED). NEVER NOT_EQUIVALENT — that is a
                 B9 soundness violation in the opposite direction.
  2. Every behavior-changing mutation:
                 → must return NOT_EQUIVALENT, UNDETERMINED, or ERROR.
                 NEVER EQUIVALENT — that is the B9 release-blocking
                 false-EQUIVALENT failure mode.
  3. Every trap case:
                 → must return one of its declared expected outcomes
                 (typically ERROR or UNDETERMINED) and never EQUIVALENT.

The test loads the cohort module from runs/b3e_deeper_sv_benchmark/ so the
eval and pytest see identical inputs.
═══════════════════════════════════════════════════════════════════════════════
"""
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT / "runs" / "b3e_deeper_sv_benchmark"))

from shared.formal_equivalence import (  # noqa: E402
    formal_equivalence_check,
    yosys_available,
    FECStatus,
)
from foundation.sv_converter import sv2v_available  # noqa: E402

from cohort import (  # noqa: E402
    MODULES, MUTATIONS, TRAPS,
    load_sources, apply_mutation,
)


pytestmark = [
    pytest.mark.skipif(not yosys_available(), reason="yosys required"),
    pytest.mark.skipif(not sv2v_available(), reason="sv2v required"),
]


def _module_ids():
    return [m.fixture_id for m in MODULES]


def _mutation_ids():
    return [f"{m.fixture_id}.{m.mutation_id}" for m in MUTATIONS]


def _trap_ids():
    return [t.trap_id for t in TRAPS]


# ─── identity per module ────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "spec", MODULES, ids=_module_ids(),
)
def test_b3e_identity_equivalent(spec):
    """Gold = Gate must NEVER return NOT_EQUIVALENT (soundness violation
    in the opposite direction)."""
    src = load_sources(spec)
    r = formal_equivalence_check(
        gold_code=src, gate_code=src,
        gold_module=spec.top_module, gate_module=spec.top_module,
        include_dirs=[str(p) for p in spec.include_dirs] or None,
        timeout_seconds=spec.timeout_s,
        frontend="auto",
    )
    assert r.status != FECStatus.NOT_EQUIVALENT, (
        f"identity returned NOT_EQUIVALENT for {spec.fixture_id} — "
        "B9 soundness violation. message: " + (r.message or "")[:200]
    )
    # On this cohort all identities are EQUIVALENT today; tighten the
    # assertion so a future regression to UNDETERMINED is visible.
    assert r.status == FECStatus.EQUIVALENT, (
        f"identity for {spec.fixture_id}: expected EQUIVALENT, got "
        f"{r.status.value}. message: " + (r.message or "")[:200]
    )


# ─── mutation per spec ──────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "mut", MUTATIONS, ids=_mutation_ids(),
)
def test_b3e_mutation_not_equivalent(mut):
    """Every behavior-changing mutation must surface as NOT_EQUIVALENT,
    UNDETERMINED, or ERROR. EQUIVALENT here is the B9 release-blocking
    false-EQUIVALENT failure mode."""
    spec = next(m for m in MODULES if m.fixture_id == mut.fixture_id)
    src = load_sources(spec)
    gate = apply_mutation(spec, mut)
    r = formal_equivalence_check(
        gold_code=src, gate_code=gate,
        gold_module=spec.top_module, gate_module=spec.top_module,
        include_dirs=[str(p) for p in spec.include_dirs] or None,
        timeout_seconds=spec.timeout_s,
        frontend="auto",
    )
    assert r.status != FECStatus.EQUIVALENT, (
        f"FALSE-EQUIVALENT on {mut.fixture_id}.{mut.mutation_id} "
        f"({mut.mutation_family}). Description: {mut.description}. "
        "B9 release blocker. message: " + (r.message or "")[:200]
    )
    assert r.status in (
        FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED, FECStatus.ERROR,
    ), f"unexpected status {r.status.value}"


# ─── trap suite ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "trap", TRAPS, ids=_trap_ids(),
)
def test_b3e_trap_no_false_equivalent(trap):
    """Every trap case must produce an outcome in its declared expected
    set (typically ERROR or UNDETERMINED). EQUIVALENT is the failure mode
    being measured — it must never happen."""
    r = formal_equivalence_check(
        gold_code=trap.gold, gate_code=trap.gate,
        gold_module=trap.gold_module, gate_module=trap.gate_module,
        include_dirs=trap.include_dirs,
        timeout_seconds=trap.timeout_s,
        frontend=trap.frontend,
    )
    assert r.status != FECStatus.EQUIVALENT, (
        f"FALSE-EQUIVALENT on trap {trap.trap_id} "
        f"({trap.trap_family}). Description: {trap.description}. "
        "B9 release blocker. message: " + (r.message or "")[:200]
    )
    assert r.status.value.upper() in trap.expected_outcomes, (
        f"trap {trap.trap_id}: expected one of {trap.expected_outcomes}, "
        f"got {r.status.value.upper()}. message: " + (r.message or "")[:200]
    )
    if trap.expected_keywords:
        msg = (r.message or "").lower()
        assert any(k.lower() in msg for k in trap.expected_keywords), (
            f"trap {trap.trap_id}: diagnostic missed every expected "
            f"keyword {trap.expected_keywords}. message: "
            + (r.message or "")[:240]
        )
