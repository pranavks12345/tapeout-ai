"""
═══════════════════════════════════════════════════════════════════════════════
PHYSICAL REASONER AGENT — RTL-AUTOPILOT

AI-powered root cause analysis for physical design failures.

Uses:
  1. Claude API for intelligent multi-factor reasoning
  2. Knowledge Graph for pattern-matched fix recommendations
  3. Rule-based fallback when API/KG unavailable

Analyzes:
  - Synthesis failures (unmapped cells, loops, blackboxes)
  - Timing violations (setup, hold, skew, fanout)
  - Placement failures (utilization, congestion, legalization)
  - CTS failures (skew, insertion delay, buffer overflow)
  - Routing failures (DRC, congestion, opens, shorts, antenna)
  - Power grid issues (IR drop, connectivity)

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
from typing import Dict, List, Optional, Tuple, Any

logger = logging.getLogger("PhysicalReasoner")


# ═══════════════════════════════════════════════════════════════════════════════
# ENUMS
# ═══════════════════════════════════════════════════════════════════════════════

class FailureStage(Enum):
    SYNTHESIS = "synthesis"
    FLOORPLAN = "floorplan"
    PLACEMENT = "placement"
    CTS = "cts"
    ROUTING = "routing"
    POST_LAYOUT_TIMING = "post_layout_timing"
    DRC = "drc"
    UNKNOWN = "unknown"

class FailureCategory(Enum):
    TIMING = "timing"
    AREA = "area"
    CONGESTION = "congestion"
    DRC = "drc"
    SYNTHESIS = "synthesis"
    CLOCK = "clock"
    POWER = "power"
    IO = "io"
    UNKNOWN = "unknown"

class FixLevel(Enum):
    RTL = "rtl"
    CONSTRAINTS = "constraints"
    FLOORPLAN = "floorplan"
    PLACEMENT = "placement"
    CTS = "cts"
    ROUTING = "routing"
    MULTI_LEVEL = "multi_level"


# ═══════════════════════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class RootCause:
    description: str
    category: FailureCategory
    evidence: List[str]
    confidence: float  # 0.0-1.0
    affected_signals: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        return {
            "description": self.description,
            "category": self.category.value,
            "evidence": self.evidence,
            "confidence": self.confidence,
            "affected_signals": self.affected_signals,
            "metrics": self.metrics,
        }


@dataclass
class FixRecommendation:
    fix_level: FixLevel
    strategy: str
    description: str
    specific_actions: List[str]
    confidence: float
    urgency: str  # critical / high / medium / low
    code_changes_required: bool = False
    parameter_changes: Dict[str, Any] = field(default_factory=dict)
    example_before: Optional[str] = None
    example_after: Optional[str] = None

    def to_dict(self):
        d = {
            "fix_level": self.fix_level.value,
            "strategy": self.strategy,
            "description": self.description,
            "specific_actions": self.specific_actions,
            "confidence": self.confidence,
            "urgency": self.urgency,
            "code_changes_required": self.code_changes_required,
            "parameter_changes": self.parameter_changes,
        }
        if self.example_before:
            d["example_before"] = self.example_before
        if self.example_after:
            d["example_after"] = self.example_after
        return d


@dataclass
class Hypothesis:
    root_cause: RootCause
    fix_recommendations: List[FixRecommendation]
    probability: float
    supporting_evidence: List[str]

    def to_dict(self):
        return {
            "root_cause": self.root_cause.to_dict(),
            "fix_recommendations": [f.to_dict() for f in self.fix_recommendations],
            "probability": self.probability,
            "supporting_evidence": self.supporting_evidence,
        }


@dataclass
class PhysicalReasoningResult:
    success: bool
    failure_stage: FailureStage
    failure_category: FailureCategory
    hypotheses: List[Hypothesis]
    best_hypothesis: Optional[Hypothesis]
    recommended_fix_level: FixLevel
    summary: str
    detailed_analysis: str
    metrics_analyzed: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    # New: floorplan suggestions
    suggested_die_area_um: Optional[Tuple[float, float]] = None
    suggested_core_utilization: Optional[float] = None

    def to_dict(self):
        d = {
            "success": self.success,
            "failure_stage": self.failure_stage.value,
            "failure_category": self.failure_category.value,
            "hypotheses": [h.to_dict() for h in self.hypotheses],
            "best_hypothesis": self.best_hypothesis.to_dict() if self.best_hypothesis else None,
            "recommended_fix_level": self.recommended_fix_level.value,
            "summary": self.summary,
            "detailed_analysis": self.detailed_analysis,
            "metrics_analyzed": self.metrics_analyzed,
            "warnings": self.warnings,
        }
        if self.suggested_die_area_um:
            d["suggested_die_area_um"] = self.suggested_die_area_um
        if self.suggested_core_utilization:
            d["suggested_core_utilization"] = self.suggested_core_utilization
        return d


# ═══════════════════════════════════════════════════════════════════════════════
# DIE AREA ESTIMATOR
# Uses Sky130 cell library characteristics to compute realistic die area
# ═══════════════════════════════════════════════════════════════════════════════

class DieAreaEstimator:
    """
    Estimates die area from synthesis results using real Sky130 metrics.

    Sky130 site:  0.46µm × 2.72µm  =  1.2512 µm²
    Average cell: ~3.5 µm²  (weighted across typical designs)
    """

    SITE_WIDTH_UM = 0.46
    SITE_HEIGHT_UM = 2.72
    AVG_CELL_AREA_UM2 = 3.5   # weighted average across sky130_fd_sc_hd
    CORE_MARGIN_UM = 10.0      # margin between die edge and core

    @staticmethod
    def estimate(num_cells: int,
                 target_utilization: float = 0.55,
                 aspect_ratio: float = 1.0) -> Dict[str, Any]:
        """
        Returns dict with die_area (x, y), core_area (x0,y0,x1,y1),
        utilization, and die side lengths in µm.
        """
        if num_cells <= 0:
            num_cells = 50  # minimum sane value

        total_cell_area = num_cells * DieAreaEstimator.AVG_CELL_AREA_UM2
        core_area_needed = total_cell_area / target_utilization

        # core dimensions
        core_side = math.sqrt(core_area_needed / aspect_ratio)
        core_w = core_side * aspect_ratio
        core_h = core_side

        # snap to site grid
        core_w = math.ceil(core_w / DieAreaEstimator.SITE_WIDTH_UM) * DieAreaEstimator.SITE_WIDTH_UM
        core_h = math.ceil(core_h / DieAreaEstimator.SITE_HEIGHT_UM) * DieAreaEstimator.SITE_HEIGHT_UM

        margin = DieAreaEstimator.CORE_MARGIN_UM
        die_w = core_w + 2 * margin
        die_h = core_h + 2 * margin

        return {
            "die_width_um": round(die_w, 2),
            "die_height_um": round(die_h, 2),
            "die_area_str": f"0 0 {die_w:.2f} {die_h:.2f}",
            "core_area_str": f"{margin} {margin} {margin + core_w:.2f} {margin + core_h:.2f}",
            "core_width_um": round(core_w, 2),
            "core_height_um": round(core_h, 2),
            "estimated_utilization": target_utilization,
            "num_cells": num_cells,
        }


# ═══════════════════════════════════════════════════════════════════════════════
# PHYSICAL REASONER AGENT
# ═══════════════════════════════════════════════════════════════════════════════

class PhysicalReasonerAgent:
    """
    AI-powered root cause analysis for physical design failures.

    Pipeline:
      1. Identify failure stage + category
      2. Query Knowledge Graph for matching error patterns & fixes
      3. Use Claude API for deep reasoning about root cause
      4. Estimate correct die area from cell count
      5. Rank hypotheses and return actionable recommendations
    """

    def __init__(self, verbose: bool = True, kg=None):
        self.verbose = verbose
        self._kg = kg
        self._anthropic_client = None
        self._init_claude_client()

    def _init_claude_client(self):
        """Initialize Claude API client for intelligent reasoning."""
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            logger.info("ANTHROPIC_API_KEY not set — reasoner will use rule-based fallback")
            return
        try:
            import anthropic
            self._anthropic_client = anthropic.Anthropic(api_key=api_key)
            logger.info("Claude API client initialized for physical reasoning")
        except ImportError:
            logger.info("anthropic package not installed — pip install anthropic")
        except Exception as e:
            logger.warning(f"Claude client init failed: {e}")

    def set_knowledge_graph(self, kg):
        """Attach a PhysicalDesignKnowledgeGraph instance."""
        self._kg = kg

    # ───────────────────────────────────────────────────────────────
    # PUBLIC API
    # ───────────────────────────────────────────────────────────────

    def analyze(
        self,
        physical_result: Dict,
        design_info: Optional[Dict] = None,
        verilog_code: Optional[str] = None,
    ) -> PhysicalReasoningResult:
        """Main entry point: analyze a physical design failure."""
        design_info = design_info or {}

        # 1. Identify stage & category
        stage = self._identify_failure_stage(physical_result)
        category = self._categorize_failure(physical_result, stage)
        metrics = self._extract_metrics(physical_result)

        # 2. Die area estimation
        num_cells = metrics.get("num_cells", design_info.get("num_cells", 0))
        die_est = DieAreaEstimator.estimate(num_cells) if num_cells > 0 else None

        # 3. Query KG for pattern-matched fixes
        kg_fixes = self._query_kg(category, metrics)

        # 4. Claude API deep reasoning (if available)
        ai_analysis = self._claude_reason(
            stage, category, metrics, physical_result, design_info, verilog_code
        )

        # 5. Build hypotheses
        hypotheses = self._build_hypotheses(
            stage, category, metrics, design_info, kg_fixes, ai_analysis
        )

        if not hypotheses:
            hypotheses = [self._generic_hypothesis(stage, metrics)]

        hypotheses.sort(key=lambda h: h.probability, reverse=True)
        best = hypotheses[0]

        # 6. Determine fix level
        fix_level = self._determine_fix_level(hypotheses)

        summary = self._build_summary(best, stage, die_est)
        detail = self._build_detail(hypotheses, metrics)

        return PhysicalReasoningResult(
            success=True,
            failure_stage=stage,
            failure_category=category,
            hypotheses=hypotheses,
            best_hypothesis=best,
            recommended_fix_level=fix_level,
            summary=summary,
            detailed_analysis=detail,
            metrics_analyzed=metrics,
            warnings=self._warnings(hypotheses),
            suggested_die_area_um=(die_est["die_width_um"], die_est["die_height_um"]) if die_est else None,
            suggested_core_utilization=0.55 if die_est else None,
        )

    # ───────────────────────────────────────────────────────────────
    # KNOWLEDGE GRAPH QUERIES
    # ───────────────────────────────────────────────────────────────

    def _query_kg(self, category: FailureCategory, metrics: Dict) -> List[Dict]:
        """Query the PD Knowledge Graph for matching fixes."""
        if not self._kg:
            return []
        try:
            error_type = category.value
            wns = metrics.get("wns")
            util = metrics.get("utilization")
            path_depth = metrics.get("path_depth")

            result = self._kg.find_fixes_for_error(
                error_type=error_type,
                wns=wns,
                utilization=util,
                path_depth=path_depth,
            )
            fixes = []
            for rec in result.fix_recommendations:
                fixes.append({
                    "fix_type": rec.fix_type,
                    "fix_level": rec.fix_level,
                    "description": rec.description,
                    "confidence": rec.confidence,
                    "success_rate": rec.success_rate,
                    "example_before": rec.example_before,
                    "example_after": rec.example_after,
                    "requires_restart_from": rec.requires_restart_from,
                    "latency_impact": rec.latency_impact,
                    "area_impact": rec.area_impact,
                })
            if fixes:
                logger.info(f"KG returned {len(fixes)} fix recommendations")
            return fixes
        except Exception as e:
            logger.warning(f"KG query failed: {e}")
            return []

    # ───────────────────────────────────────────────────────────────
    # CLAUDE API REASONING
    # ───────────────────────────────────────────────────────────────

    def _claude_reason(
        self,
        stage: FailureStage,
        category: FailureCategory,
        metrics: Dict,
        physical_result: Dict,
        design_info: Dict,
        verilog_code: Optional[str],
    ) -> Optional[Dict]:
        """Use Claude to reason about the root cause and suggest fixes."""
        if not self._anthropic_client:
            return None
        try:
            prompt = self._build_reasoning_prompt(
                stage, category, metrics, physical_result, design_info, verilog_code
            )
            response = self._anthropic_client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=2000,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.content[0].text
            return self._parse_claude_response(text)
        except Exception as e:
            logger.warning(f"Claude reasoning failed: {e}")
            return None

    def _build_reasoning_prompt(
        self, stage, category, metrics, physical_result, design_info, verilog_code
    ) -> str:
        errors = physical_result.get("errors", [])
        error_text = "\n".join(str(e) for e in errors[:10]) if errors else "No explicit errors captured"

        code_snippet = ""
        if verilog_code:
            lines = verilog_code.strip().split("\n")
            code_snippet = "\n".join(lines[:80])
            if len(lines) > 80:
                code_snippet += f"\n... ({len(lines) - 80} more lines)"

        return f"""You are an expert ASIC physical design engineer analyzing a failure in an OpenROAD-based RTL-to-GDSII flow targeting Sky130 130nm.

FAILURE CONTEXT:
- Stage: {stage.value}
- Category: {category.value}
- Target frequency: {design_info.get('target_frequency_mhz', 'unknown')} MHz
- Key metrics: {json.dumps(metrics, indent=2)}

ERRORS FROM TOOL:
{error_text}

{f'VERILOG (first 80 lines):{chr(10)}{code_snippet}' if code_snippet else ''}

Analyze the root cause and provide your response as JSON with this exact structure:
{{
  "root_cause": "concise description of what went wrong and why",
  "confidence": 0.0 to 1.0,
  "evidence": ["evidence point 1", "evidence point 2"],
  "fix_strategy": "best fix strategy name (e.g. pipeline_insertion, frequency_reduction, area_increase, buffer_insertion, cts_rebalance, density_reduction, route_effort_high)",
  "fix_description": "what to do",
  "fix_actions": ["step 1", "step 2", "step 3"],
  "fix_level": "rtl | constraint | floorplan | placement | cts | routing",
  "code_change_required": true/false,
  "secondary_fix": "optional second strategy if first is insufficient"
}}

Be specific. Reference actual metrics. If WNS is provided, calculate achievable frequency.
Respond ONLY with the JSON object, no other text."""

    def _parse_claude_response(self, text: str) -> Optional[Dict]:
        """Parse Claude's JSON response."""
        text = text.strip()
        # Strip markdown fences
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to find JSON in response
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
            logger.warning("Could not parse Claude response as JSON")
            return None

    # ───────────────────────────────────────────────────────────────
    # HYPOTHESIS BUILDING
    # ───────────────────────────────────────────────────────────────

    def _build_hypotheses(
        self, stage, category, metrics, design_info, kg_fixes, ai_analysis
    ) -> List[Hypothesis]:
        hypotheses = []

        # AI-powered hypothesis (highest priority)
        if ai_analysis:
            hypotheses.append(self._hypothesis_from_ai(ai_analysis, stage, category))

        # KG-powered hypothesis
        if kg_fixes:
            hypotheses.append(self._hypothesis_from_kg(kg_fixes, category, metrics))

        # Rule-based hypotheses (always generated as fallback)
        rule_hyps = self._rule_based_hypotheses(stage, category, metrics, design_info)
        hypotheses.extend(rule_hyps)

        return hypotheses

    def _hypothesis_from_ai(self, ai: Dict, stage: FailureStage,
                             category: FailureCategory) -> Hypothesis:
        """Convert Claude's analysis into a Hypothesis."""
        level_map = {
            "rtl": FixLevel.RTL, "constraint": FixLevel.CONSTRAINTS,
            "floorplan": FixLevel.FLOORPLAN, "placement": FixLevel.PLACEMENT,
            "cts": FixLevel.CTS, "routing": FixLevel.ROUTING,
        }
        fix_level = level_map.get(ai.get("fix_level", ""), FixLevel.MULTI_LEVEL)

        root_cause = RootCause(
            description=ai.get("root_cause", "AI-identified root cause"),
            category=category,
            evidence=ai.get("evidence", []),
            confidence=ai.get("confidence", 0.75),
        )
        fix = FixRecommendation(
            fix_level=fix_level,
            strategy=ai.get("fix_strategy", "ai_recommended"),
            description=ai.get("fix_description", ""),
            specific_actions=ai.get("fix_actions", []),
            confidence=ai.get("confidence", 0.75),
            urgency="critical" if ai.get("code_change_required") else "high",
            code_changes_required=ai.get("code_change_required", False),
        )
        fixes = [fix]
        if ai.get("secondary_fix"):
            fixes.append(FixRecommendation(
                fix_level=fix_level,
                strategy=ai["secondary_fix"],
                description=f"Secondary: {ai['secondary_fix']}",
                specific_actions=[],
                confidence=ai.get("confidence", 0.5) * 0.8,
                urgency="medium",
            ))

        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=ai.get("confidence", 0.75),
            supporting_evidence=ai.get("evidence", []),
        )

    def _hypothesis_from_kg(self, kg_fixes: List[Dict],
                             category: FailureCategory,
                             metrics: Dict) -> Hypothesis:
        """Convert KG fix recommendations into a Hypothesis."""
        top = kg_fixes[0]
        level_map = {
            "rtl": FixLevel.RTL, "constraint": FixLevel.CONSTRAINTS,
            "floorplan": FixLevel.FLOORPLAN, "config": FixLevel.PLACEMENT,
        }
        fix_level = level_map.get(top.get("fix_level", ""), FixLevel.MULTI_LEVEL)

        root_cause = RootCause(
            description=f"KG pattern match: {category.value} failure",
            category=category,
            evidence=[f"Matched {len(kg_fixes)} fix patterns in knowledge graph"],
            confidence=top.get("confidence", 0.7),
            metrics=metrics,
        )
        fixes = []
        for kf in kg_fixes[:3]:
            fl = level_map.get(kf.get("fix_level", ""), FixLevel.MULTI_LEVEL)
            fixes.append(FixRecommendation(
                fix_level=fl,
                strategy=kf.get("fix_type", "kg_fix"),
                description=kf.get("description", ""),
                specific_actions=[kf["description"]],
                confidence=kf.get("confidence", 0.5),
                urgency="high",
                code_changes_required=(kf.get("fix_level") == "rtl"),
                example_before=kf.get("example_before"),
                example_after=kf.get("example_after"),
            ))
        return Hypothesis(
            root_cause=root_cause,
            fix_recommendations=fixes,
            probability=top.get("confidence", 0.7),
            supporting_evidence=[f"Success rate: {top.get('success_rate', 'N/A')}"],
        )

    def _rule_based_hypotheses(self, stage, category, metrics, design_info):
        """Rule-based fallback hypotheses."""
        hyps = []
        wns = metrics.get("wns", 0)
        tns = metrics.get("tns", 0)
        util = metrics.get("utilization", 0)
        num_cells = metrics.get("num_cells", 0)
        target_freq = design_info.get("target_frequency_mhz", 100)

        if category == FailureCategory.TIMING and wns < 0:
            deficit = abs(wns)

            if deficit > 2.0:
                # Severe — needs RTL change
                achievable = 1000.0 / (1000.0 / target_freq - wns) if target_freq > 0 else 0
                hyps.append(Hypothesis(
                    root_cause=RootCause(
                        description=f"Severe timing violation: WNS={wns:.3f}ns. "
                                    f"Combinational path too deep for {target_freq}MHz.",
                        category=FailureCategory.TIMING,
                        evidence=[
                            f"WNS = {wns:.3f}ns",
                            f"TNS = {tns:.3f}ns",
                            f"Achievable freq ≈ {achievable:.0f}MHz",
                            "Deficit > 2ns → architectural issue, not optimizable at physical level",
                        ],
                        confidence=0.88,
                        metrics=metrics,
                    ),
                    fix_recommendations=[
                        FixRecommendation(
                            fix_level=FixLevel.RTL,
                            strategy="pipeline_insertion",
                            description="Insert pipeline register to break critical path",
                            specific_actions=[
                                "Identify deepest combinational path",
                                "Insert register at midpoint",
                                "Update downstream control for +1 cycle latency",
                            ],
                            confidence=0.88,
                            urgency="critical",
                            code_changes_required=True,
                        ),
                        FixRecommendation(
                            fix_level=FixLevel.CONSTRAINTS,
                            strategy="frequency_reduction",
                            description=f"Reduce target to {achievable:.0f}MHz",
                            specific_actions=[
                                f"Change clock period to {1000.0/achievable:.2f}ns",
                                "Re-run synthesis and timing",
                            ],
                            confidence=0.95,
                            urgency="medium",
                            parameter_changes={"target_frequency_mhz": round(achievable)},
                        ),
                    ],
                    probability=0.85,
                    supporting_evidence=[f"WNS={wns:.3f}ns at {target_freq}MHz"],
                ))

            elif deficit > 0.5:
                hyps.append(Hypothesis(
                    root_cause=RootCause(
                        description=f"Moderate timing violation: WNS={wns:.3f}ns. "
                                    "May be fixable with optimization or minor RTL change.",
                        category=FailureCategory.TIMING,
                        evidence=[f"WNS={wns:.3f}ns", f"TNS={tns:.3f}ns"],
                        confidence=0.78,
                        metrics=metrics,
                    ),
                    fix_recommendations=[
                        FixRecommendation(
                            fix_level=FixLevel.RTL,
                            strategy="logic_restructuring",
                            description="Restructure logic to reduce depth",
                            specific_actions=[
                                "Convert chain ops to tree structure",
                                "Use carry-lookahead for wide adders",
                                "Balance mux trees",
                            ],
                            confidence=0.75,
                            urgency="high",
                            code_changes_required=True,
                        ),
                        FixRecommendation(
                            fix_level=FixLevel.CONSTRAINTS,
                            strategy="frequency_reduction",
                            description="Reduce frequency by 10-15%",
                            specific_actions=["Relax clock period"],
                            confidence=0.90,
                            urgency="medium",
                        ),
                    ],
                    probability=0.72,
                    supporting_evidence=[f"WNS={wns:.3f}ns — moderate deficit"],
                ))

            else:
                hyps.append(Hypothesis(
                    root_cause=RootCause(
                        description=f"Minor timing violation: WNS={wns:.3f}ns. "
                                    "Likely fixable with physical optimization.",
                        category=FailureCategory.TIMING,
                        evidence=[f"WNS={wns:.3f}ns, deficit < 0.5ns"],
                        confidence=0.82,
                        metrics=metrics,
                    ),
                    fix_recommendations=[
                        FixRecommendation(
                            fix_level=FixLevel.PLACEMENT,
                            strategy="placement_optimization",
                            description="Re-run placement with timing-driven mode",
                            specific_actions=["Enable timing-driven placement", "Increase effort"],
                            confidence=0.80,
                            urgency="high",
                        ),
                        FixRecommendation(
                            fix_level=FixLevel.CONSTRAINTS,
                            strategy="io_constraint_relax",
                            description="Relax I/O constraints",
                            specific_actions=["Reduce input/output delay from 20% to 10%"],
                            confidence=0.85,
                            urgency="medium",
                        ),
                    ],
                    probability=0.78,
                    supporting_evidence=["Small deficit — physical fixes likely sufficient"],
                ))

        if category in (FailureCategory.AREA, FailureCategory.CONGESTION):
            if util > 80 or (stage == FailureStage.PLACEMENT):
                die_est = DieAreaEstimator.estimate(num_cells) if num_cells > 0 else None
                desc = f"Placement failure: utilization {util:.0f}%"
                if die_est:
                    desc += f". Recommended die: {die_est['die_width_um']:.0f}×{die_est['die_height_um']:.0f}µm"

                hyps.append(Hypothesis(
                    root_cause=RootCause(
                        description=desc,
                        category=FailureCategory.AREA,
                        evidence=[
                            f"Utilization: {util:.0f}% (recommended < 70%)",
                            f"Cell count: {num_cells}",
                        ],
                        confidence=0.85,
                        metrics=metrics,
                    ),
                    fix_recommendations=[
                        FixRecommendation(
                            fix_level=FixLevel.FLOORPLAN,
                            strategy="area_auto_size",
                            description="Auto-size die for 55% utilization",
                            specific_actions=[
                                f"Set die area to {die_est['die_area_str']}" if die_est else "Increase die area",
                                f"Set core area to {die_est['core_area_str']}" if die_est else "Increase core area",
                            ],
                            confidence=0.92,
                            urgency="critical",
                            parameter_changes=die_est or {},
                        ),
                    ],
                    probability=0.85,
                    supporting_evidence=[f"Utilization {util:.0f}% exceeds safe threshold"],
                ))

        return hyps

    def _generic_hypothesis(self, stage, metrics):
        return Hypothesis(
            root_cause=RootCause(
                description=f"Physical design failure at {stage.value}",
                category=FailureCategory.UNKNOWN,
                evidence=["No specific pattern matched"],
                confidence=0.3,
                metrics=metrics,
            ),
            fix_recommendations=[FixRecommendation(
                fix_level=FixLevel.MULTI_LEVEL,
                strategy="investigation",
                description="Review logs and investigate manually",
                specific_actions=["Check OpenROAD logs", "Review SDC constraints"],
                confidence=0.3,
                urgency="high",
            )],
            probability=0.3,
            supporting_evidence=["No pattern match — manual review needed"],
        )

    # ───────────────────────────────────────────────────────────────
    # HELPERS
    # ───────────────────────────────────────────────────────────────

    def _identify_failure_stage(self, pr: Dict) -> FailureStage:
        stopped = pr.get("stopped_at_stage")
        if stopped:
            try:
                return FailureStage(stopped)
            except ValueError:
                pass
        timing = pr.get("timing") or pr.get("timing_report", {})
        if timing and timing.get("wns", 0) < 0:
            return FailureStage.POST_LAYOUT_TIMING
        synth = pr.get("synthesis") or pr.get("synthesis_report", {})
        if synth and not synth.get("passed", True):
            return FailureStage.SYNTHESIS
        return FailureStage.UNKNOWN

    def _categorize_failure(self, pr: Dict, stage: FailureStage) -> FailureCategory:
        timing = pr.get("timing") or pr.get("timing_report", {})
        if timing and timing.get("wns", 0) < 0:
            return FailureCategory.TIMING
        placement = pr.get("placement") or pr.get("placement_report", {})
        if placement and placement.get("utilization", 0) > 80:
            return FailureCategory.AREA
        routing = pr.get("routing") or pr.get("routing_report", {})
        if routing and routing.get("num_drc_violations", 0) > 0:
            return FailureCategory.DRC
        map_ = {
            FailureStage.SYNTHESIS: FailureCategory.SYNTHESIS,
            FailureStage.FLOORPLAN: FailureCategory.AREA,
            FailureStage.PLACEMENT: FailureCategory.CONGESTION,
            FailureStage.CTS: FailureCategory.CLOCK,
            FailureStage.ROUTING: FailureCategory.CONGESTION,
            FailureStage.POST_LAYOUT_TIMING: FailureCategory.TIMING,
        }
        return map_.get(stage, FailureCategory.UNKNOWN)

    def _extract_metrics(self, pr: Dict) -> Dict:
        m = {}
        for key in ("timing", "timing_report"):
            t = pr.get(key, {})
            if t:
                m["wns"] = t.get("wns", m.get("wns"))
                m["tns"] = t.get("tns", m.get("tns"))
                m["num_violations"] = t.get("num_setup_violations", 0)
        for key in ("synthesis", "synthesis_report"):
            s = pr.get(key, {})
            if s:
                m["num_cells"] = s.get("num_cells", m.get("num_cells"))
        for key in ("placement", "placement_report"):
            p = pr.get(key, {})
            if p:
                m["utilization"] = p.get("utilization", m.get("utilization"))
        return {k: v for k, v in m.items() if v is not None}

    def _determine_fix_level(self, hypotheses):
        if not hypotheses:
            return FixLevel.MULTI_LEVEL
        scores = {}
        for h in hypotheses:
            for f in h.fix_recommendations:
                scores[f.fix_level] = scores.get(f.fix_level, 0) + h.probability * f.confidence
        return max(scores, key=scores.get) if scores else FixLevel.MULTI_LEVEL

    def _build_summary(self, best, stage, die_est):
        s = f"Failure at {stage.value}: {best.root_cause.description}"
        if best.fix_recommendations:
            top = best.fix_recommendations[0]
            s += f" → Fix: {top.description} (conf: {top.confidence:.0%})"
        if die_est:
            s += f" | Die: {die_est['die_width_um']:.0f}×{die_est['die_height_um']:.0f}µm"
        return s

    def _build_detail(self, hypotheses, metrics):
        lines = ["PHYSICAL DESIGN FAILURE ANALYSIS", "=" * 50]
        for i, h in enumerate(hypotheses[:3], 1):
            lines.append(f"\nHYPOTHESIS {i} (prob: {h.probability:.0%})")
            lines.append(f"  Cause: {h.root_cause.description}")
            for j, f in enumerate(h.fix_recommendations[:2], 1):
                lines.append(f"  Fix {j}: [{f.fix_level.value}] {f.description}")
        return "\n".join(lines)

    def _warnings(self, hypotheses):
        w = []
        for h in hypotheses:
            if h.root_cause.confidence < 0.4:
                w.append("Low confidence — consider manual review")
            for f in h.fix_recommendations:
                if f.code_changes_required and f.urgency == "critical":
                    w.append(f"Critical RTL change: {f.description}")
        return list(set(w))[:5]


# ═══════════════════════════════════════════════════════════════════════════════
# CONVENIENCE
# ═══════════════════════════════════════════════════════════════════════════════

def analyze_physical_failure(physical_result, design_info=None):
    return PhysicalReasonerAgent(verbose=False).analyze(physical_result, design_info)

def estimate_die_area(num_cells, target_utilization=0.55):
    return DieAreaEstimator.estimate(num_cells, target_utilization)
