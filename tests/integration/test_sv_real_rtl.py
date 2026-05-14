"""
═══════════════════════════════════════════════════════════════════════════════
B3C — Real-RTL SystemVerilog integration tests

This cohort exercises the FEC engine end-to-end on real production-grade
SystemVerilog from the ibex / lowRISC OpenTitan repos.

Cohort:
  - ibex_alu.sv  + ibex_pkg.sv  → identity (EQUIVALENT) + ALU-encoding
    mutation (NOT_EQUIVALENT). Routed through sv2v.
  - prim_assert.sv              → resolved via include_dirs in a tiny
    synthetic consumer to verify `\\`include` lookup.

The B9 soundness contract dominates: a false EQUIVALENT on the mutated
ALU is a release blocker. A false NOT_EQUIVALENT on identity is also a
violation (the engine must not lie in either direction).
═══════════════════════════════════════════════════════════════════════════════
"""

import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from shared.formal_equivalence import (
    formal_equivalence_check,
    yosys_available,
    FECStatus,
)
from foundation.sv_converter import sv2v_available


IBEX_RTL_DIR = _PROJECT_ROOT / "benchmarks" / "designs" / "ibex" / "rtl"
PRIM_ASSERT_DIR = (
    _PROJECT_ROOT / "benchmarks" / "designs" / "ibex"
    / "vendor" / "lowrisc_ip" / "ip" / "prim" / "rtl"
)


def _read(p: Path) -> str:
    return p.read_text()


def _ibex_sources() -> str:
    """ibex_alu imports `ibex_pkg::*` — sv2v needs both files together."""
    return _read(IBEX_RTL_DIR / "ibex_pkg.sv") + "\n\n" + _read(IBEX_RTL_DIR / "ibex_alu.sv")


def _mutate_alu_encoding(alu_text: str) -> str:
    """B3C mutation — flip ALU_SUB → ALU_ADD in the adder_op_b_negate case.

    Effect: at the same operator_i bit pattern for ALU_ADD, gold produces
    a + b, gate produces a - b. A real semantic divergence at the same
    input encoding. NOT_EQUIVALENT is the expected verdict.
    """
    needle = "      // Adder OPs\n      ALU_SUB,\n"
    replacement = "      // Adder OPs\n      ALU_ADD,\n"
    if needle not in alu_text:
        raise RuntimeError(
            "ALU mutation needle not found — ibex_alu.sv changed shape; "
            "update _mutate_alu_encoding."
        )
    return alu_text.replace(needle, replacement, 1)


@pytest.mark.skipif(not yosys_available(), reason="yosys required")
@pytest.mark.skipif(not sv2v_available(), reason="sv2v required for B3C")
class TestIbexAlu:
    """ibex_alu.sv is ~1.4 kLoC of production SystemVerilog using packages,
    `\\`typedef enum`, `\\`unique case`, parameter-driven generates. The B3C
    contract is: identity EQUIVALENT, ALU-encoding mutation NOT_EQUIVALENT,
    and never a false EQUIVALENT on the mutation."""

    def test_ibex_alu_identity_returns_equivalent_or_undetermined(self):
        src = _ibex_sources()
        r = formal_equivalence_check(
            gold_code=src, gate_code=src,
            gold_module="ibex_alu", gate_module="ibex_alu",
            frontend="sv2v",
            include_dirs=[str(IBEX_RTL_DIR)],
            timeout_seconds=120,
        )
        # Identity: EQUIVALENT (or honest UNDETERMINED). NOT_EQUIVALENT on
        # identity would itself be a soundness violation in the other
        # direction.
        assert r.status != FECStatus.NOT_EQUIVALENT, (
            f"Identity FEC returned NOT_EQUIVALENT on ibex_alu — likely a "
            f"frontend lowering bug. msg={(r.message or '')[:300]}"
        )
        assert r.status in (FECStatus.EQUIVALENT, FECStatus.UNDETERMINED), (
            f"Unexpected status {r.status} on ibex_alu identity: "
            f"{(r.message or '')[:300]}"
        )

    def test_ibex_alu_mutation_returns_not_equivalent(self):
        """B9 release-gate test: an ALU operation encoding mutation MUST
        not return EQUIVALENT. False EQUIVALENT here is fatal."""
        pkg = _read(IBEX_RTL_DIR / "ibex_pkg.sv")
        alu = _read(IBEX_RTL_DIR / "ibex_alu.sv")
        gold_src = pkg + "\n\n" + alu
        gate_src = pkg + "\n\n" + _mutate_alu_encoding(alu)

        r = formal_equivalence_check(
            gold_code=gold_src, gate_code=gate_src,
            gold_module="ibex_alu", gate_module="ibex_alu",
            frontend="sv2v",
            include_dirs=[str(IBEX_RTL_DIR)],
            timeout_seconds=120,
        )
        assert r.status != FECStatus.EQUIVALENT, (
            "B3C/B9 RELEASE-BLOCKER: ALU encoding mutation collapsed to "
            f"EQUIVALENT. msg={(r.message or '')[:500]}"
        )
        assert r.status in (FECStatus.NOT_EQUIVALENT, FECStatus.UNDETERMINED), (
            f"Unexpected status {r.status} on ALU mutation: "
            f"{(r.message or '')[:300]}"
        )

    def test_ibex_alu_identity_p95_under_90s(self):
        """Runtime ceiling: ibex_alu is ~1.4kLoC. p95 ≤ 90s.
        On a single run we sanity-check the worst case."""
        import time
        src = _ibex_sources()
        t0 = time.time()
        r = formal_equivalence_check(
            gold_code=src, gate_code=src,
            gold_module="ibex_alu", gate_module="ibex_alu",
            frontend="sv2v",
            include_dirs=[str(IBEX_RTL_DIR)],
            timeout_seconds=90,
        )
        elapsed = time.time() - t0
        assert elapsed <= 90.0, f"ibex_alu identity exceeded 90s: {elapsed:.1f}s"
        # On timeout the contract is: UNDETERMINED, never EQUIVALENT.
        if elapsed > 89.0:
            assert r.status != FECStatus.EQUIVALENT


@pytest.mark.skipif(not yosys_available(), reason="yosys required")
@pytest.mark.skipif(not sv2v_available(), reason="sv2v required for B3C")
class TestPrimAssertInclude:
    """B3C — `\\`include` resolution via include_dirs.

    The prim_assert.sv file ships assertion macros. A consumer can pull it
    in via `\\`include "prim_assert.sv"`. FEC must resolve the include
    against the supplied `include_dirs` list (R10 in the B3 audit).
    Soundness contract: a missing include must NEVER silently strip
    content — it must error out.
    """

    @pytest.fixture
    def consumer_src(self):
        # Tiny synthetic consumer that pulls prim_assert.sv via `include
        # to exercise the include-resolution path. The module itself
        # is intentionally trivial; the test is about the include lookup.
        return r"""
`include "prim_assert.sv"

module prim_assert_consumer (
    input  logic        clk_i,
    input  logic        rst_ni,
    input  logic [7:0]  d_i,
    output logic [7:0]  d_o
);
    assign d_o = d_i;
endmodule
"""

    def test_include_resolved_via_include_dirs(self, consumer_src):
        r = formal_equivalence_check(
            gold_code=consumer_src, gate_code=consumer_src,
            gold_module="prim_assert_consumer",
            gate_module="prim_assert_consumer",
            frontend="sv2v",
            include_dirs=[str(PRIM_ASSERT_DIR)],
            timeout_seconds=60,
        )
        # We accept any non-NOT_EQUIVALENT identity result. The point of
        # the test is that `include resolved (no R10 "unresolved include"
        # error) and the design built.
        assert r.status != FECStatus.NOT_EQUIVALENT
        if r.status == FECStatus.ERROR:
            # If errored, it must not be a missing-include error — that
            # would prove the include_dirs argument did not work.
            assert "unresolved" not in (r.message or "").lower(), (
                f"include_dirs did not resolve prim_assert.sv: "
                f"{r.message[:300]}"
            )

    def test_missing_include_dir_is_refused(self, consumer_src):
        """Without include_dirs, the engine must REFUSE the run rather
        than silently dropping the include. That refusal is the B3 audit
        R10 protection."""
        r = formal_equivalence_check(
            gold_code=consumer_src, gate_code=consumer_src,
            gold_module="prim_assert_consumer",
            gate_module="prim_assert_consumer",
            frontend="sv2v",
            include_dirs=None,
            timeout_seconds=30,
        )
        assert r.status == FECStatus.ERROR
        assert "include" in (r.message or "").lower()
