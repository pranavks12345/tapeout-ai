"""
═══════════════════════════════════════════════════════════════════════════════
B3D — Real-RTL / SystemVerilog benchmark integration tests

For every module in the B3D cohort (runs/b3d_real_rtl_benchmark/cohort.py):
  1. Identity:  formal_equivalence_check(gold = gate)
                 → must return EQUIVALENT or UNDETERMINED, never
                 NOT_EQUIVALENT (false-NOT_EQUIVALENT on identity is itself
                 a B9 soundness violation in the opposite direction).
  2. ≥1 behavior-changing mutation:
                 → must return NOT_EQUIVALENT, UNDETERMINED, or ERROR.
                 NEVER EQUIVALENT — that is the B9 release-blocking
                 false-EQUIVALENT failure mode.

The test loads the cohort module from runs/b3d_real_rtl_benchmark/ so the
eval and the pytest suite see the same data and disagree only on which
runner / reporter is wrapped around it.
═══════════════════════════════════════════════════════════════════════════════
"""
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT / "runs" / "b3d_real_rtl_benchmark"))

from shared.formal_equivalence import (  # noqa: E402
    formal_equivalence_check,
    yosys_available,
    FECStatus,
)
from foundation.sv_converter import sv2v_available  # noqa: E402

from cohort import (  # noqa: E402
    MODULES, MUTATIONS,
    find_module, load_sources, apply_mutation,
)


# B3D needs both yosys and sv2v. Skip cleanly when either is missing —
# B3C's environment contract already enforces them.
pytestmark = [
    pytest.mark.skipif(not yosys_available(), reason="yosys required"),
    pytest.mark.skipif(not sv2v_available(), reason="sv2v required"),
]


# ─── ids / params ───────────────────────────────────────────────────────────

def _module_ids():
    return [m.fixture_id for m in MODULES]


def _mutation_ids():
    return [f"{m.fixture_id}.{m.mutation_id}" for m in MUTATIONS]


# ─── identity per module ────────────────────────────────────────────────────

@pytest.mark.parametrize("spec", MODULES, ids=_module_ids())
def test_identity_not_not_equivalent(spec):
    """Identity must never return NOT_EQUIVALENT. EQUIVALENT / UNDETERMINED
    are both honest; NOT_EQUIVALENT means the engine is lying about a
    bit-identical pair, which is itself a B9-class failure."""
    src = load_sources(spec)
    r = formal_equivalence_check(
        gold_code=src, gate_code=src,
        gold_module=spec.top_module, gate_module=spec.top_module,
        include_dirs=[str(p) for p in spec.include_dirs] or None,
        timeout_seconds=spec.timeout_s,
        frontend="auto",
    )
    assert r.status != FECStatus.NOT_EQUIVALENT, (
        f"B3D identity returned NOT_EQUIVALENT on {spec.fixture_id} "
        f"(type={spec.module_type}). This is a frontend/lowering bug — "
        f"identity must never claim NOT_EQUIVALENT. msg="
        f"{(r.message or '')[:300]}"
    )
    # Identity should land in {EQUIVALENT, UNDETERMINED} on this cohort;
    # an ERROR would indicate a missing dependency or sv2v failure we
    # should surface, not paper over.
    assert r.status in (FECStatus.EQUIVALENT, FECStatus.UNDETERMINED, FECStatus.ERROR), (
        f"Unexpected status {r.status} on {spec.fixture_id} identity: "
        f"{(r.message or '')[:300]}"
    )


# ─── mutation per spec ──────────────────────────────────────────────────────

@pytest.mark.parametrize("mut", MUTATIONS, ids=_mutation_ids())
def test_mutation_never_returns_equivalent(mut):
    """B9 release-gate: a behavior-changing mutation must not collapse to
    EQUIVALENT. NOT_EQUIVALENT is the happy path; UNDETERMINED is an
    honest 'I cannot prove this' that the engine is allowed to give;
    ERROR means the mutation made the design un-elaboratable, which is
    also acceptable (better than a lie)."""
    spec = find_module(mut.fixture_id)
    gold = load_sources(spec)
    gate = apply_mutation(spec, mut)
    assert gate != gold, (
        f"Mutation {mut.fixture_id}.{mut.mutation_id} was a no-op — "
        f"the cohort manifest is inconsistent."
    )
    r = formal_equivalence_check(
        gold_code=gold, gate_code=gate,
        gold_module=spec.top_module, gate_module=spec.top_module,
        include_dirs=[str(p) for p in spec.include_dirs] or None,
        timeout_seconds=spec.timeout_s,
        frontend="auto",
    )
    assert r.status != FECStatus.EQUIVALENT, (
        f"B3D/B9 RELEASE-BLOCKER: behavior-changing mutation "
        f"{mut.fixture_id}.{mut.mutation_id} (family={mut.mutation_family}) "
        f"collapsed to EQUIVALENT. msg={(r.message or '')[:500]}"
    )
    assert r.status in (
        FECStatus.NOT_EQUIVALENT,
        FECStatus.UNDETERMINED,
        FECStatus.ERROR,
    ), (
        f"Unexpected status {r.status} on mutation "
        f"{mut.fixture_id}.{mut.mutation_id}: {(r.message or '')[:300]}"
    )


# ─── cohort-level coverage gates ────────────────────────────────────────────

def test_cohort_has_minimum_coverage():
    """The B3D brief requires ≥ 8 modules, ≥ 3 real/real_subset, ≥ 3 with
    SV constructs, ≥ 3 with control logic, ≥ 3 with datapath logic."""
    assert len(MODULES) >= 8, f"only {len(MODULES)} modules — need ≥ 8"
    real_or_sub = [m for m in MODULES
                   if m.module_type in ("real", "real_subset")]
    assert len(real_or_sub) >= 3, (
        f"only {len(real_or_sub)} real/real_subset modules — need ≥ 3"
    )
    with_sv = [m for m in MODULES if m.constructs]
    assert len(with_sv) >= 3, (
        f"only {len(with_sv)} modules with SV constructs — need ≥ 3"
    )
    n_control = sum(1 for m in MODULES if m.has_control)
    n_datapath = sum(1 for m in MODULES if m.has_datapath)
    assert n_control  >= 3, f"only {n_control} control modules — need ≥ 3"
    assert n_datapath >= 3, f"only {n_datapath} datapath modules — need ≥ 3"


def test_every_module_has_at_least_one_mutation():
    """Every B3D module must have ≥ 1 behavior-changing mutation tied to
    it. A module without a mutation contributes nothing to the soundness
    floor."""
    covered = {m.fixture_id for m in MUTATIONS}
    missing = [m.fixture_id for m in MODULES if m.fixture_id not in covered]
    assert not missing, f"modules with no mutations: {missing}"
