"""
═══════════════════════════════════════════════════════════════════════════════
PHYSICAL HEALER AGENT — RTL-AUTOPILOT

AI-powered fix generation for physical design failures.

Uses Claude API to generate actual Verilog modifications, SDC updates,
and OpenROAD parameter changes. Falls back to KG examples + templates
when API is unavailable.

Fix Strategies:
  RTL:        pipeline insertion, logic restructuring, retiming, FSM re-encoding
  Constraint: frequency reduction, I/O relaxation, false paths, multicycle
  Floorplan:  auto die sizing, utilization reduction, PDN stripes
  Placement:  density reduction, spreading, iteration tuning
  CTS:        buffer sizing, skew targeting, rebalancing
  Routing:    effort increase, layer adjustment, antenna diodes

Author: RTL-Autopilot Team
Date: February 8, 2026
═══════════════════════════════════════════════════════════════════════════════
"""

import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import re
import json
import logging
import math
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

from agents.stage4_physical.physical_reasoner_agent import (
    FixLevel, FixRecommendation, PhysicalReasoningResult, DieAreaEstimator,
)

logger = logging.getLogger("PhysicalHealer")


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

class FixType(Enum):
    RTL_MODIFICATION = "rtl_modification"
    CONSTRAINT_UPDATE = "constraint_update"
    PARAMETER_CHANGE = "parameter_change"
    FLOORPLAN_CHANGE = "floorplan_change"
    HYBRID = "hybrid"


class FixStrategy(Enum):
    PIPELINE_INSERTION = "pipeline_insertion"
    LOGIC_RESTRUCTURING = "logic_restructuring"
    FREQUENCY_REDUCTION = "frequency_reduction"
    AREA_INCREASE = "area_increase"
    PLACEMENT_OPTIMIZATION = "placement_optimization"
    ROUTING_OPTIMIZATION = "routing_optimization"
    CTS_OPTIMIZATION = "cts_optimization"
    BUFFER_INSERTION = "buffer_insertion"
    IO_CONSTRAINT_RELAX = "io_constraint_relax"
    DENSITY_REDUCTION = "density_reduction"
    AI_GENERATED = "ai_generated"


@dataclass
class HealingResult:
    success: bool
    fix_type: FixType
    strategy: FixStrategy
    confidence: float
    summary: str
    modified_rtl: Optional[str] = None
    modified_sdc: Optional[str] = None
    parameter_changes: Dict[str, Any] = field(default_factory=dict)
    detailed_explanation: str = ""
    die_area_str: Optional[str] = None
    core_area_str: Optional[str] = None

    def to_dict(self):
        return {
            "success": self.success,
            "fix_type": self.fix_type.value,
            "strategy": self.strategy.value,
            "confidence": self.confidence,
            "summary": self.summary,
            "has_rtl_change": self.modified_rtl is not None,
            "has_sdc_change": self.modified_sdc is not None,
            "parameter_changes": self.parameter_changes,
            "die_area_str": self.die_area_str,
            "core_area_str": self.core_area_str,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# PHYSICAL HEALER AGENT
# ═══════════════════════════════════════════════════════════════════════════════

class PhysicalHealerAgent:
    """
    Generates actual fixes for physical design failures.

    Pipeline:
      1. Parse the reasoner's analysis to determine strategy
      2. If RTL change needed → use Claude API to generate correct Verilog
      3. If constraint change → generate SDC
      4. If floorplan change → compute die area from cell count
      5. If physical param change → return OpenROAD TCL parameters
    """

    def __init__(self, verbose: bool = True, kg=None):
        self.verbose = verbose
        self._kg = kg
        self._anthropic_client = None
        self._init_claude_client()

    def _init_claude_client(self):
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            return
        try:
            import anthropic
            self._anthropic_client = anthropic.Anthropic(api_key=api_key)
            logger.info("Claude API initialized for healing")
        except Exception as e:
            logger.info(f"Claude client not available: {e}")

    def set_knowledge_graph(self, kg):
        self._kg = kg

    # ───────────────────────────────────────────────────────────────
    # PUBLIC API
    # ───────────────────────────────────────────────────────────────

    def heal(
        self,
        verilog_code: str,
        analysis: Dict,
        context: Optional[Dict] = None,
    ) -> HealingResult:
        """
        Generate a fix based on reasoner analysis.

        Args:
            verilog_code: Current RTL code
            analysis: PhysicalReasoningResult.to_dict()
            context: Extra context (wns, utilization, target_freq, etc.)

        Returns:
            HealingResult with modified code/constraints/parameters
        """
        context = context or {}
        strategy = self._determine_strategy(analysis, context)
        logger.info(f"Healing strategy: {strategy.value}")

        if strategy == FixStrategy.PIPELINE_INSERTION:
            return self._heal_pipeline(verilog_code, analysis, context)
        elif strategy == FixStrategy.LOGIC_RESTRUCTURING:
            return self._heal_restructure(verilog_code, analysis, context)
        elif strategy == FixStrategy.FREQUENCY_REDUCTION:
            return self._heal_frequency(verilog_code, analysis, context)
        elif strategy == FixStrategy.AREA_INCREASE:
            return self._heal_area(analysis, context)
        elif strategy == FixStrategy.DENSITY_REDUCTION:
            return self._heal_density(analysis, context)
        elif strategy == FixStrategy.PLACEMENT_OPTIMIZATION:
            return self._heal_placement(analysis, context)
        elif strategy == FixStrategy.ROUTING_OPTIMIZATION:
            return self._heal_routing(analysis, context)
        elif strategy == FixStrategy.IO_CONSTRAINT_RELAX:
            return self._heal_io_constraints(verilog_code, analysis, context)
        elif strategy == FixStrategy.CTS_OPTIMIZATION:
            return self._heal_cts(analysis, context)
        elif strategy == FixStrategy.BUFFER_INSERTION:
            return self._heal_buffer(analysis, context)
        else:
            # AI-generated: use Claude to figure it out
            return self._heal_with_claude(verilog_code, analysis, context)

    def _determine_strategy(self, analysis: Dict, context: Dict) -> FixStrategy:
        """Pick the best strategy from the analysis."""
        best = analysis.get("best_hypothesis", {})
        if not best:
            return FixStrategy.AI_GENERATED

        fixes = best.get("fix_recommendations", [])
        if not fixes:
            return FixStrategy.AI_GENERATED

        top_fix = fixes[0]
        strategy_name = top_fix.get("strategy", "")

        strategy_map = {
            "pipeline_insertion": FixStrategy.PIPELINE_INSERTION,
            "logic_restructuring": FixStrategy.LOGIC_RESTRUCTURING,
            "frequency_reduction": FixStrategy.FREQUENCY_REDUCTION,
            "area_increase": FixStrategy.AREA_INCREASE,
            "area_auto_size": FixStrategy.AREA_INCREASE,
            "die_area_increase": FixStrategy.AREA_INCREASE,
            "density_reduction": FixStrategy.DENSITY_REDUCTION,
            "placement_optimization": FixStrategy.PLACEMENT_OPTIMIZATION,
            "spread_placement": FixStrategy.PLACEMENT_OPTIMIZATION,
            "routing_optimization": FixStrategy.ROUTING_OPTIMIZATION,
            "route_effort_high": FixStrategy.ROUTING_OPTIMIZATION,
            "routing_effort": FixStrategy.ROUTING_OPTIMIZATION,
            "io_constraint_relax": FixStrategy.IO_CONSTRAINT_RELAX,
            "cts_buffer_sizing": FixStrategy.CTS_OPTIMIZATION,
            "cts_rebalance": FixStrategy.CTS_OPTIMIZATION,
            "buffer_insertion": FixStrategy.BUFFER_INSERTION,
        }

        return strategy_map.get(strategy_name, FixStrategy.AI_GENERATED)

    # ───────────────────────────────────────────────────────────────
    # RTL FIXES (Claude-powered)
    # ───────────────────────────────────────────────────────────────

    def _heal_pipeline(self, code: str, analysis: Dict, ctx: Dict) -> HealingResult:
        """Insert pipeline registers using Claude API or template fallback."""
        if self._anthropic_client:
            return self._claude_rtl_fix(code, analysis, ctx, "pipeline_insertion")
        return self._template_pipeline(code, ctx)

    def _heal_restructure(self, code: str, analysis: Dict, ctx: Dict) -> HealingResult:
        """Restructure logic using Claude API or template fallback."""
        if self._anthropic_client:
            return self._claude_rtl_fix(code, analysis, ctx, "logic_restructuring")
        return HealingResult(
            success=False,
            fix_type=FixType.RTL_MODIFICATION,
            strategy=FixStrategy.LOGIC_RESTRUCTURING,
            confidence=0.3,
            summary="Logic restructuring requires Claude API",
        )

    def _heal_with_claude(self, code: str, analysis: Dict, ctx: Dict) -> HealingResult:
        """Let Claude decide the best fix."""
        if self._anthropic_client:
            return self._claude_rtl_fix(code, analysis, ctx, "auto")
        return HealingResult(
            success=False,
            fix_type=FixType.HYBRID,
            strategy=FixStrategy.AI_GENERATED,
            confidence=0.2,
            summary="No fix could be generated without Claude API",
        )

    def _claude_rtl_fix(self, code: str, analysis: Dict, ctx: Dict,
                         strategy: str) -> HealingResult:
        """Use Claude to generate an actual Verilog fix."""
        try:
            best = analysis.get("best_hypothesis", {})
            root_cause = best.get("root_cause", {}).get("description", "unknown")
            wns = ctx.get("wns", "unknown")
            freq = ctx.get("target_frequency_mhz", 100)

            # Get KG examples if available
            kg_examples = ""
            if self._kg:
                try:
                    examples = self._kg.get_fix_examples(strategy, limit=2)
                    for ex in examples:
                        kg_examples += f"\nExample fix:\nBefore: {ex.get('before','')}\nAfter: {ex.get('after','')}\n"
                except Exception:
                    pass

            prompt = f"""You are an expert Verilog RTL designer. Fix this design for a physical design failure.

FAILURE: {root_cause}
STRATEGY: {strategy}
WNS: {wns}ns at {freq}MHz target
{f'KNOWN GOOD EXAMPLES:{kg_examples}' if kg_examples else ''}

CURRENT VERILOG:
```verilog
{code}
```

INSTRUCTIONS:
- Apply the {strategy} strategy to fix the timing/physical issue
- For pipeline_insertion: add register stages to break the longest combinational path
- For logic_restructuring: convert chain operations to tree structures
- For auto: use whatever strategy best fixes the root cause
- Preserve ALL module ports exactly (same names, widths, directions)
- Preserve ALL functionality (same behavior, possibly with added latency)
- Output ONLY the complete modified Verilog module, nothing else
- No explanations, no markdown fences, just the Verilog code"""

            response = self._anthropic_client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=4000,
                messages=[{"role": "user", "content": prompt}],
            )
            new_code = response.content[0].text.strip()

            # Clean markdown fences if present
            if new_code.startswith("```"):
                new_code = re.sub(r"^```(?:verilog)?\s*\n?", "", new_code)
                new_code = re.sub(r"\n?```\s*$", "", new_code)

            # Validate: must contain module keyword and endmodule
            if "module" not in new_code or "endmodule" not in new_code:
                logger.warning("Claude output doesn't look like valid Verilog")
                return HealingResult(
                    success=False,
                    fix_type=FixType.RTL_MODIFICATION,
                    strategy=FixStrategy.AI_GENERATED,
                    confidence=0.2,
                    summary="Claude generated invalid Verilog",
                )

            return HealingResult(
                success=True,
                fix_type=FixType.RTL_MODIFICATION,
                strategy=FixStrategy(strategy) if strategy in [e.value for e in FixStrategy] else FixStrategy.AI_GENERATED,
                confidence=0.78,
                summary=f"AI-generated {strategy} fix for: {root_cause[:80]}",
                modified_rtl=new_code,
                detailed_explanation=f"Claude applied {strategy} to resolve {root_cause}",
            )

        except Exception as e:
            logger.warning(f"Claude RTL fix failed: {e}")
            if strategy == "pipeline_insertion":
                return self._template_pipeline(code, ctx)
            return HealingResult(
                success=False,
                fix_type=FixType.RTL_MODIFICATION,
                strategy=FixStrategy.AI_GENERATED,
                confidence=0.1,
                summary=f"AI fix generation failed: {e}",
            )

    def _template_pipeline(self, code: str, ctx: Dict) -> HealingResult:
        """Fallback: template-based pipeline insertion for simple designs."""
        # Find always blocks with complex logic
        always_pattern = r'(always\s*@\s*\(posedge\s+(\w+).*?\))\s*begin(.*?)end'
        matches = re.findall(always_pattern, code, re.DOTALL)

        if not matches:
            return HealingResult(
                success=False,
                fix_type=FixType.RTL_MODIFICATION,
                strategy=FixStrategy.PIPELINE_INSERTION,
                confidence=0.2,
                summary="No suitable always blocks found for pipelining",
            )

        # This is a basic fallback — Claude API is strongly preferred
        return HealingResult(
            success=False,
            fix_type=FixType.RTL_MODIFICATION,
            strategy=FixStrategy.PIPELINE_INSERTION,
            confidence=0.3,
            summary="Template pipeline insertion not confident enough — needs Claude API",
            detailed_explanation="Set ANTHROPIC_API_KEY for AI-powered RTL modifications",
        )

    # ───────────────────────────────────────────────────────────────
    # CONSTRAINT FIXES
    # ───────────────────────────────────────────────────────────────

    def _heal_frequency(self, code: str, analysis: Dict, ctx: Dict) -> HealingResult:
        """Reduce target frequency in SDC."""
        wns = ctx.get("wns", -1.0)
        freq = ctx.get("target_frequency_mhz", 100)
        clock_name = ctx.get("clock_name", "clk")

        # Calculate achievable frequency
        period = 1000.0 / freq
        needed_period = period + abs(wns) * 1.15  # 15% margin
        new_freq = 1000.0 / needed_period

        new_period = 1000.0 / new_freq
        uncertainty = new_period * 0.10
        input_delay = new_period * 0.15
        output_delay = new_period * 0.15

        sdc = f"""# RTL-Autopilot generated SDC — frequency reduced to {new_freq:.1f}MHz
create_clock -name {clock_name} -period {new_period:.3f} [get_ports {clock_name}]
set_clock_uncertainty {uncertainty:.3f} [get_clocks {clock_name}]
set_input_delay {input_delay:.3f} -clock {clock_name} [all_inputs]
set_output_delay {output_delay:.3f} -clock {clock_name} [all_outputs]
set_max_fanout 100 [current_design]
set_max_transition {min(new_period * 0.1, 0.5):.3f} [current_design]
"""
        return HealingResult(
            success=True,
            fix_type=FixType.CONSTRAINT_UPDATE,
            strategy=FixStrategy.FREQUENCY_REDUCTION,
            confidence=0.95,
            summary=f"Reduced frequency from {freq:.0f}MHz to {new_freq:.0f}MHz",
            modified_sdc=sdc,
            parameter_changes={"target_frequency_mhz": round(new_freq, 1)},
        )

    def _heal_io_constraints(self, code: str, analysis: Dict, ctx: Dict) -> HealingResult:
        """Relax I/O delay constraints."""
        freq = ctx.get("target_frequency_mhz", 100)
        clock_name = ctx.get("clock_name", "clk")
        period = 1000.0 / freq

        sdc = f"""# RTL-Autopilot — relaxed I/O constraints
create_clock -name {clock_name} -period {period:.3f} [get_ports {clock_name}]
set_clock_uncertainty {period * 0.08:.3f} [get_clocks {clock_name}]
set_input_delay {period * 0.10:.3f} -clock {clock_name} [all_inputs]
set_output_delay {period * 0.10:.3f} -clock {clock_name} [all_outputs]
set_max_fanout 100 [current_design]
"""
        return HealingResult(
            success=True,
            fix_type=FixType.CONSTRAINT_UPDATE,
            strategy=FixStrategy.IO_CONSTRAINT_RELAX,
            confidence=0.85,
            summary="Relaxed I/O delay constraints from 20% to 10% of period",
            modified_sdc=sdc,
        )

    # ───────────────────────────────────────────────────────────────
    # FLOORPLAN FIXES
    # ───────────────────────────────────────────────────────────────

    def _heal_area(self, analysis: Dict, ctx: Dict) -> HealingResult:
        """Auto-size die area based on cell count."""
        num_cells = ctx.get("num_cells", 0)
        best = analysis.get("best_hypothesis", {})

        # Try to get die estimation from the analysis
        param_changes = {}
        for fix in best.get("fix_recommendations", []):
            pc = fix.get("parameter_changes", {})
            if "die_area_str" in pc:
                param_changes = pc
                break

        if not param_changes and num_cells > 0:
            param_changes = DieAreaEstimator.estimate(num_cells, target_utilization=0.55)

        if not param_changes:
            return HealingResult(
                success=False,
                fix_type=FixType.FLOORPLAN_CHANGE,
                strategy=FixStrategy.AREA_INCREASE,
                confidence=0.3,
                summary="Cannot estimate die area without cell count",
            )

        return HealingResult(
            success=True,
            fix_type=FixType.FLOORPLAN_CHANGE,
            strategy=FixStrategy.AREA_INCREASE,
            confidence=0.92,
            summary=f"Auto-sized die to {param_changes.get('die_width_um', '?')}×"
                    f"{param_changes.get('die_height_um', '?')}µm "
                    f"for {num_cells} cells at 55% utilization",
            parameter_changes=param_changes,
            die_area_str=param_changes.get("die_area_str"),
            core_area_str=param_changes.get("core_area_str"),
        )

    # ───────────────────────────────────────────────────────────────
    # PLACEMENT FIXES
    # ───────────────────────────────────────────────────────────────

    def _heal_density(self, analysis: Dict, ctx: Dict) -> HealingResult:
        return HealingResult(
            success=True,
            fix_type=FixType.PARAMETER_CHANGE,
            strategy=FixStrategy.DENSITY_REDUCTION,
            confidence=0.80,
            summary="Reduced placement density target to 0.4",
            parameter_changes={"placement_density": 0.4, "overflow_iter": 200},
        )

    def _heal_placement(self, analysis: Dict, ctx: Dict) -> HealingResult:
        return HealingResult(
            success=True,
            fix_type=FixType.PARAMETER_CHANGE,
            strategy=FixStrategy.PLACEMENT_OPTIMIZATION,
            confidence=0.75,
            summary="Enabled timing-driven placement with high effort",
            parameter_changes={
                "timing_driven_placement": True,
                "placement_density": 0.5,
                "overflow_iter": 200,
            },
        )

    # ───────────────────────────────────────────────────────────────
    # ROUTING FIXES
    # ───────────────────────────────────────────────────────────────

    def _heal_routing(self, analysis: Dict, ctx: Dict) -> HealingResult:
        return HealingResult(
            success=True,
            fix_type=FixType.PARAMETER_CHANGE,
            strategy=FixStrategy.ROUTING_OPTIMIZATION,
            confidence=0.72,
            summary="Increased routing effort with congestion-aware settings",
            parameter_changes={
                "routing_effort": "high",
                "congestion_aware": True,
            },
        )

    # ───────────────────────────────────────────────────────────────
    # CTS FIXES
    # ───────────────────────────────────────────────────────────────

    def _heal_cts(self, analysis: Dict, ctx: Dict) -> HealingResult:
        return HealingResult(
            success=True,
            fix_type=FixType.PARAMETER_CHANGE,
            strategy=FixStrategy.CTS_OPTIMIZATION,
            confidence=0.78,
            summary="CTS: larger buffers (clkbuf_8), tighter skew target (100ps)",
            parameter_changes={
                "cts_buffer": "sky130_fd_sc_hd__clkbuf_8",
                "cts_skew_target_ps": 100,
            },
        )

    def _heal_buffer(self, analysis: Dict, ctx: Dict) -> HealingResult:
        return HealingResult(
            success=True,
            fix_type=FixType.PARAMETER_CHANGE,
            strategy=FixStrategy.BUFFER_INSERTION,
            confidence=0.80,
            summary="Buffer insertion for hold fix / fanout reduction",
            parameter_changes={
                "max_fanout": 50,
                "hold_buffer": "sky130_fd_sc_hd__buf_4",
            },
        )

    # ───────────────────────────────────────────────────────────────
    # STATS
    # ───────────────────────────────────────────────────────────────

    def get_stats(self):
        return {"healer": "PhysicalHealerAgent v2 (Claude-powered)"}
