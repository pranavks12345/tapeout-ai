"""
═══════════════════════════════════════════════════════════════════════════
COVERAGE AGENT — TAPEOUT AI STAGE 2
═══════════════════════════════════════════════════════════════════════════
Multi-dimensional coverage analysis + AI gap reasoning + targeted test generation.

Uses REAL data:
  - Signal toggles from VCD (via simulation agent enrichment)
  - FSM state values decoded from VCD binary
  - Critical path coverage from foundation graph
  - Branch coverage from always block analysis
  - AI-powered gap reasoning and targeted test generation

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════
"""

import json
from typing import Dict, List, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
import os, sys, re, logging

# ── Shared utilities ──
from shared.config import (
    get_ai_client, AI_MODEL, AI_TOKENS_SHORT, AI_TOKENS_ANALYSIS,
    extract_json_from_response, extract_json_array_from_response,
)

# ── Foundation ──
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from foundation.foundation_orchestrator import build_foundation

logger = logging.getLogger("tapeout_ai.coverage")


class CoverageType(Enum):
    SIGNAL = "signal_toggle"
    FSM_STATE = "fsm_state"
    FSM_TRANSITION = "fsm_transition"
    PATH = "path"
    BRANCH = "branch"
    LINE = "line"


@dataclass
class CoverageGap:
    gap_type: CoverageType
    description: str
    severity: str  # critical, high, medium, low
    signal_name: Optional[str] = None
    details: Dict = field(default_factory=dict)
    ai_reasoning: Optional[str] = None
    suggested_test: Optional[str] = None


@dataclass
class GeneratedTest:
    name: str
    code: str
    targets: List[str]
    reasoning: str
    expected_improvement: float = 0.05


@dataclass
class CoverageResult:
    coverage_data: object = None  # CoverageData
    gaps: List[CoverageGap] = field(default_factory=list)
    generated_tests: List[GeneratedTest] = field(default_factory=list)
    current_coverage: float = 0.0
    projected_coverage: float = 0.0

    @property
    def metrics(self):
        """Alias for backward compatibility."""
        return self.coverage_data


class UltimateCoverageAgent:
    """
    Multi-dimensional coverage analysis with AI-powered gap reasoning.
    Works with CoverageData from simulation agent (already has real FSM data).
    """

    def __init__(self, verbose=True):
        self.verbose = verbose
        self.ai_client = get_ai_client()

    def analyze(self, design_path: Path, unified_db=None,
                vcd_file: Optional[Path] = None,
                existing_coverage=None) -> CoverageResult:
        if self.verbose:
            print("      📊 Coverage:", end=" ", flush=True)

        if unified_db is None:
            unified_db = build_foundation(design_path, run_tools=False, verbose=False)

        coverage_data = existing_coverage
        if coverage_data is None:
            if vcd_file and vcd_file.exists():
                try:
                    from foundation.vcd_parser import parse_vcd
                    vcd = parse_vcd(vcd_file, verbose=False)
                    for vname, act in vcd.signals.items():
                        leaf = vname.rsplit('.', 1)[-1] if '.' in vname else vname
                        sig = unified_db.get_signal(vname) or unified_db.get_signal(leaf)
                        if sig:
                            sig.toggle_count = act.toggle_count
                            sig.switching_activity = act.toggle_rate
                            sig.glitch_count = act.glitch_count
                except Exception as e:
                    logger.debug(f"VCD enrichment failed: {e}")

            from agents.stage2_verification.simulation_agent import UltimateSimulationAgent
            sim = UltimateSimulationAgent(verbose=False)
            vcd_analysis = None
            if vcd_file and vcd_file.exists():
                from foundation.vcd_parser import parse_vcd
                try:
                    vcd_analysis = parse_vcd(vcd_file, verbose=False)
                except Exception as e:
                    logger.debug(f"VCD parse failed: {e}")
            coverage_data = sim._compute_coverage(unified_db, vcd_analysis)

        # Find gaps
        gaps = self._find_gaps(unified_db, coverage_data)

        # AI reasoning on top gaps
        if self.ai_client:
            for gap in gaps[:8]:
                self._ai_reason_gap(gap, unified_db)

        # Generate targeted tests
        tests = []
        if self.ai_client and gaps:
            tests = self._generate_tests(gaps[:5], unified_db, design_path)

        current = coverage_data.overall if coverage_data else 0
        projected = min(1.0, current + sum(t.expected_improvement for t in tests))

        if self.verbose:
            if coverage_data:
                parts = [f"sig={coverage_data.signal_toggle:.0%}",
                         f"line={coverage_data.line_coverage:.0%}"]
                if coverage_data.fsm_state_coverage is not None:
                    parts.append(f"fsm={coverage_data.fsm_state_coverage:.0%}")
                if coverage_data.branch_coverage is not None:
                    parts.append(f"branch={coverage_data.branch_coverage:.0%}")
                parts.append(f"overall={coverage_data.overall:.0%}")
                print(f"{', '.join(parts)}")
                print(f"         {len(gaps)} gaps, {len(tests)} targeted tests")
            else:
                print("no coverage data")

        return CoverageResult(
            coverage_data=coverage_data, gaps=gaps, generated_tests=tests,
            current_coverage=current, projected_coverage=projected)

    # ═══════════════════════════════════════════════════════════════════
    # GAP ANALYSIS
    # ═══════════════════════════════════════════════════════════════════

    def _find_gaps(self, unified_db, cov_data) -> List[CoverageGap]:
        if not cov_data:
            return []

        gaps = []

        # 1. High-priority untoggled signals
        for sname in cov_data.untoggled[:20]:
            sig = unified_db.get_signal(sname)
            if not sig: continue
            fo = getattr(sig, 'fanout', 0)
            if fo > 5:
                sev = "critical"
            elif getattr(sig, 'is_port', False):
                sev = "high"
            elif fo > 0:
                sev = "medium"
            else:
                sev = "low"
            gaps.append(CoverageGap(
                gap_type=CoverageType.SIGNAL, severity=sev,
                description=f"Signal '{sname}' (type={sig.signal_type}, w={sig.width}, fanout={fo}) never toggled",
                signal_name=sname,
                details={'width': sig.width, 'fanout': fo, 'type': sig.signal_type,
                         'drivers': getattr(sig, 'drivers', [])[:5],
                         'readers': getattr(sig, 'readers', [])[:5]}))

        # 2. FSM state gaps (REAL from VCD)
        for fcd in cov_data.fsm_data:
            for missed in fcd.states_missed:
                gaps.append(CoverageGap(
                    gap_type=CoverageType.FSM_STATE, severity="critical",
                    description=f"FSM state {missed} (var={fcd.state_variable}) never reached",
                    details={'fsm_var': fcd.state_variable, 'state_value': missed,
                             'states_visited': list(fcd.states_visited)}))
            for fr, to in fcd.transitions_missed:
                gaps.append(CoverageGap(
                    gap_type=CoverageType.FSM_TRANSITION, severity="high",
                    description=f"FSM transition {fr}->{to} (var={fcd.state_variable}) never taken",
                    details={'from': fr, 'to': to, 'fsm_var': fcd.state_variable}))

        # 3. Uncovered critical paths
        for path_desc in cov_data.uncovered_paths[:5]:
            gaps.append(CoverageGap(
                gap_type=CoverageType.PATH, severity="medium",
                description=f"Critical path '{path_desc}' not exercised"))

        # 4. Low toggle signals
        for name, count in cov_data.low_toggle[:5]:
            sig = unified_db.get_signal(name)
            if sig and getattr(sig, 'fanout', 0) > 2:
                gaps.append(CoverageGap(
                    gap_type=CoverageType.SIGNAL, severity="medium",
                    description=f"Signal '{name}' barely toggled ({count}x), fanout={sig.fanout}",
                    signal_name=name))

        gaps.sort(key=lambda g: {"critical": 0, "high": 1, "medium": 2, "low": 3}[g.severity])
        return gaps

    # ═══════════════════════════════════════════════════════════════════
    # AI GAP REASONING
    # ═══════════════════════════════════════════════════════════════════

    def _ai_reason_gap(self, gap, unified_db):
        if not self.ai_client: return
        ctx_parts = [gap.description]
        if gap.details:
            ctx_parts.append(f"Details: {json.dumps(gap.details, default=str)}")
        try:
            resp = self.ai_client.messages.create(
                model=AI_MODEL, max_tokens=AI_TOKENS_SHORT,
                messages=[{"role": "user", "content":
                    f"Coverage gap in RTL design:\n{'  '.join(ctx_parts)}\n\n"
                    f"Return ONLY JSON: {{\"reasoning\":\"why this gap exists\","
                    f"\"test_scenario\":\"specific stimulus to cover it\"}}"}])
            data = extract_json_from_response(resp.content[0].text)
            gap.ai_reasoning = data.get("reasoning")
            gap.suggested_test = data.get("test_scenario")
        except Exception as e:
            logger.debug(f"AI gap reasoning failed: {e}")

    # ═══════════════════════════════════════════════════════════════════
    # TARGETED TEST GENERATION
    # ═══════════════════════════════════════════════════════════════════

    def _generate_tests(self, gaps, unified_db, design_path):
        if not self.ai_client: return []

        gap_text = "\n".join(f"- [{g.severity}] {g.description}"
                             + (f"\n  AI: {g.ai_reasoning}" if g.ai_reasoning else "")
                             for g in gaps)

        top = unified_db.enriched.db.top_module
        inputs = [(p.name, p.width) for p in unified_db.get_input_ports()]
        outputs = [(p.name, p.width) for p in unified_db.get_output_ports()]

        source = ""
        try:
            source = design_path.read_text()[:2000]
        except Exception:
            pass

        prompt = (
            f"Generate 2-4 targeted Verilog test sequences for these coverage gaps.\n\n"
            f"MODULE: {top}\nINPUTS: {inputs}\nOUTPUTS: {outputs}\n\n"
            f"SOURCE:\n```verilog\n{source}\n```\n\n"
            f"COVERAGE GAPS:\n{gap_text}\n\n"
            f"Return a JSON array of tests. Each test is a short Verilog initial block "
            f"sequence (NOT a full testbench). Include comments explaining what it tests.\n"
            f"Format: [{{\"name\":\"test_name\",\"code\":\"// comment\\n#10 sig=1; ...\","
            f"\"targets\":[\"gap desc\"],\"reasoning\":\"why this covers the gap\","
            f"\"expected_improvement\":0.05}}]\n\n"
            f"Return ONLY the JSON array."
        )

        try:
            resp = self.ai_client.messages.create(
                model=AI_MODEL, max_tokens=AI_TOKENS_ANALYSIS,
                messages=[{"role": "user", "content": prompt}])
            arr = extract_json_array_from_response(resp.content[0].text)
            if arr:
                return [GeneratedTest(
                    name=t.get("name", "test"),
                    code=t.get("code", ""),
                    targets=t.get("targets", []),
                    reasoning=t.get("reasoning", ""),
                    expected_improvement=float(t.get("expected_improvement", 0.05))
                ) for t in arr]
        except Exception as e:
            logger.debug(f"AI test generation failed: {e}")
        return []
