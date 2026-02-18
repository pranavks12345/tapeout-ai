"""
═══════════════════════════════════════════════════════════════════════════
REASONER AGENT — TAPEOUT AI
═══════════════════════════════════════════════════════════════════════════

Root cause analysis for Verilog errors.

Takes verification errors from VerifierAgent, uses foundation context +
optional Knowledge Graph + Claude AI to determine:
  - Root cause (why the error happened)
  - Fix strategy (how to fix it)
  - Fix steps (concrete steps for HealerAgent)
  - Confidence level

Flow: deterministic first (free, instant), AI only when needed.

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════
"""

from typing import Dict, List, Optional
from pathlib import Path
from dataclasses import dataclass, field
from collections import defaultdict
import sys, os, time, json, re, logging

# ── Shared utilities ──
from shared.config import (
    get_ai_client, AI_MODEL,
    AI_TOKENS_ANALYSIS,
    extract_json_from_response,
)

# ── Foundation ──
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from foundation.foundation_orchestrator import build_foundation

# ── KG (optional) ──
try:
    from utils.neo4j_client import Neo4jKnowledgeGraph
    _HAS_KG = True
except ImportError:
    _HAS_KG = False
    Neo4jKnowledgeGraph = None

logger = logging.getLogger("tapeout_ai.reasoner")


# ═══════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class SignalContext:
    name: str = ""
    exists: bool = False
    signal_type: str = "unknown"
    width: int = 1
    module: str = ""
    is_port: bool = False
    port_direction: Optional[str] = None
    drivers: List[str] = field(default_factory=list)
    readers: List[str] = field(default_factory=list)
    fanout: int = 0
    logic_depth: int = 0
    clock_domain: Optional[str] = None


@dataclass
class DesignOverview:
    total_modules: int = 0
    total_signals: int = 0
    total_clock_domains: int = 0
    has_multiple_clocks: bool = False
    clock_names: List[str] = field(default_factory=list)
    cdc_crossings: int = 0
    all_signal_names: List[str] = field(default_factory=list)


@dataclass
class ReasoningInsight:
    error_messages: List[str] = field(default_factory=list)
    root_cause: str = ""
    explanation: str = ""
    fix_strategy: str = ""
    fix_steps: List[str] = field(default_factory=list)
    confidence: float = 0.5
    fix_complexity: str = "MEDIUM"
    signal_context: Optional[SignalContext] = None
    kg_patterns_used: int = 0
    kg_fix_example_before: str = ""
    kg_fix_example_after: str = ""
    alternative_causes: List[Dict] = field(default_factory=list)


@dataclass
class ReasoningResult:
    has_issues: bool = False
    insights: List[ReasoningInsight] = field(default_factory=list)

    @property
    def primary_insight(self) -> Optional[ReasoningInsight]:
        return self.insights[0] if self.insights else None

    @property
    def overall_confidence(self) -> float:
        return max((i.confidence for i in self.insights), default=0.0)

    @property
    def root_cause(self) -> str:
        return self.primary_insight.root_cause if self.primary_insight else "Unknown"

    @property
    def recommended_fix(self) -> str:
        return self.primary_insight.fix_strategy if self.primary_insight else ""

    @property
    def fix_priority(self) -> str:
        c = self.overall_confidence
        if c >= 0.8: return "high"
        if c >= 0.5: return "medium"
        return "low"

    def to_dict(self) -> Dict:
        """Convert to dict for HealerAgent consumption."""
        pi = self.primary_insight
        d = {
            'has_issues': self.has_issues,
            'root_cause': pi.root_cause if pi else 'Unknown',
            'explanation': pi.explanation if pi else '',
            'fix_strategy': pi.fix_strategy if pi else '',
            'fix_steps': pi.fix_steps if pi else [],
            'fix_complexity': pi.fix_complexity if pi else 'MEDIUM',
            'overall_confidence': self.overall_confidence,
            'recommended_fix': self.recommended_fix,
            'fix_priority': self.fix_priority,
            'signal_context': None,
        }
        if pi and pi.signal_context and pi.signal_context.exists:
            d['signal_context'] = {
                'name': pi.signal_context.name,
                'type': pi.signal_context.signal_type,
                'width': pi.signal_context.width,
                'drivers': pi.signal_context.drivers,
                'readers': pi.signal_context.readers,
                'module': pi.signal_context.module,
                'clock_domain': pi.signal_context.clock_domain,
            }
        if pi and pi.kg_fix_example_before:
            d['kg_example_before'] = pi.kg_fix_example_before
            d['kg_example_after'] = pi.kg_fix_example_after
        return d


# ═══════════════════════════════════════════════════════════════════════════
# REASONER AGENT
# ═══════════════════════════════════════════════════════════════════════════

class UltimateReasonerAgent:

    # Verifier → KG error type mapping
    _KG_TYPE_MAP = {
        'syntax': 'SYNTAX', 'undefined': 'UNDEFINED_SIGNAL',
        'semantic': 'TYPE_ERROR', 'width_mismatch': 'WIDTH_MISMATCH',
        'multi_driven': 'MULTI_DRIVER', 'latch_inferred': 'LATCH',
        'cdc_risk': 'TIMING_ERROR', 'undriven': 'UNDEFINED_SIGNAL',
        'unused': 'LINT', 'timing': 'TIMING_ERROR', 'lint': 'LINT',
        'synthesis': 'OTHER', 'unknown': 'UNKNOWN',
    }

    def __init__(self):
        self.client = get_ai_client()  # From shared.config
        self.model = AI_MODEL          # From shared.config

        self.kg = None
        if _HAS_KG:
            try:
                self.kg = Neo4jKnowledgeGraph()
            except Exception as e:
                logger.info(f"KG unavailable: {e}")

        self._foundation_cache = {}

    def close(self):
        if self.kg:
            try: self.kg.close()
            except Exception: pass

    def _to_kg_type(self, verifier_type: str) -> str:
        return self._KG_TYPE_MAP.get(verifier_type, verifier_type.upper())

    # ─────────────────────────────────────────────────────────────────────
    # MAIN ENTRY POINT
    # ─────────────────────────────────────────────────────────────────────

    def analyze_failures(self,
                         verilog_code: str,
                         verification_errors: List[Dict],
                         iteration_history: List[Dict] = None,
                         project_path: Optional[Path] = None,
                         unified_db=None,
                         verbose: bool = True,
                         user_context: str = "") -> ReasoningResult:
        self._user_context = user_context

        if not verification_errors:
            return ReasoningResult(has_issues=False)

        if verbose:
            print(f"      🧠 Reasoner: analyzing {len(verification_errors)} errors...", flush=True)

        if unified_db is None and project_path:
            unified_db = self._get_foundation(project_path)

        overview = self._design_overview(unified_db)
        groups = self._group_errors(verification_errors)

        if verbose:
            print(f"         {len(groups)} error groups", flush=True)

        insights = []
        for i, group in enumerate(groups):
            primary = group[0]
            sig_ctx = self._signal_context(primary, unified_db)
            kg_data = self._query_kg(primary) if self.kg else {}

            insight = self._reason(
                group, sig_ctx, overview, kg_data,
                verilog_code, iteration_history or []
            )

            if verbose:
                print(f"         [{i+1}] {insight.root_cause[:60]}  conf={insight.confidence:.0%}")

            insights.append(insight)

        return ReasoningResult(has_issues=True, insights=insights)

    # ─────────────────────────────────────────────────────────────────────
    # DETERMINISTIC REASONING (no API needed)
    # ─────────────────────────────────────────────────────────────────────

    def _deterministic_reason(self, error_group: List[Dict],
                              sig_ctx: SignalContext,
                              overview: DesignOverview,
                              kg_data: Dict) -> ReasoningInsight:
        """
        Pure logic reasoning using foundation + KG. No API call.
        This is the FALLBACK but also the MINIMUM quality floor.
        """
        primary = error_group[0]
        cat = primary.get('category', primary.get('type', 'unknown'))
        sig = primary.get('signal_name', '')
        msg = primary.get('message', '')
        hint = primary.get('root_cause_hint', '')
        suggested = primary.get('suggested_fix', '')

        # Start with verifier's analysis
        root_cause = hint or msg
        fix_strategy = suggested
        fix_steps = [suggested] if suggested else []
        confidence = 0.5
        complexity = "MEDIUM"

        # Enrich with foundation context
        if cat == 'undefined' and sig:
            if sig_ctx.exists:
                root_cause = f"'{sig}' exists in module '{sig_ctx.module}' but is not accessible in the current scope"
                fix_strategy = f"Check scope: '{sig}' is a {sig_ctx.signal_type} in {sig_ctx.module}"
                fix_steps = [f"Verify '{sig}' is in the correct module scope",
                             f"If cross-module, use hierarchical reference or port"]
                confidence = 0.8
            else:
                similar = [n for n in overview.all_signal_names
                           if n != sig and (sig.lower() in n.lower() or n.lower() in sig.lower())]
                if similar:
                    root_cause = f"'{sig}' not declared. Similar signals: {similar[:3]}"
                    fix_strategy = f"Likely typo — did you mean '{similar[0]}'?"
                    fix_steps = [f"Replace '{sig}' with '{similar[0]}' if typo",
                                 f"Or declare: reg/wire {sig};"]
                    confidence = 0.7
                else:
                    root_cause = f"'{sig}' is used but never declared anywhere in the design"
                    fix_strategy = f"Declare '{sig}' with appropriate type and width"
                    fix_steps = [f"Add declaration: reg/wire {sig};",
                                 f"Determine correct width from usage context"]
                    confidence = 0.6
                complexity = "SIMPLE"

        elif cat == 'multi_driven' and sig:
            n_drivers = len(sig_ctx.drivers) if sig_ctx.exists else 2
            root_cause = f"'{sig}' has {n_drivers} drivers — multiple always blocks write to it"
            fix_strategy = "Consolidate into single always block"
            fix_steps = [f"Find all always blocks that assign '{sig}'",
                         "Merge into one always block with proper if/else logic",
                         "Ensure reset and clock edge are consistent"]
            confidence = 0.85
            complexity = "MODERATE"

        elif cat == 'width_mismatch':
            root_cause = hint or f"Width mismatch on '{sig}'"
            fix_strategy = suggested or "Match widths on both sides of assignment"
            confidence = 0.7
            complexity = "SIMPLE"

        elif cat == 'syntax':
            # Try to be more specific based on message
            if 'semicolon' in msg.lower() or ';' in msg:
                root_cause = "Missing semicolon"
                fix_steps = ["Add semicolon at the end of the statement"]
                confidence = 0.8
            elif 'begin' in msg.lower() or 'end' in msg.lower():
                root_cause = "Unmatched begin/end block"
                fix_steps = ["Check for balanced begin/end pairs"]
                confidence = 0.75
            elif 'paren' in msg.lower() or '(' in msg:
                root_cause = "Unmatched parenthesis"
                fix_steps = ["Check for balanced parentheses"]
                confidence = 0.75
            else:
                root_cause = "Syntax error — likely missing semicolon, unmatched begin/end, or missing parenthesis"
                fix_steps = ["Look at the error line and the line before it",
                             "Check for missing semicolons",
                             "Check for unmatched begin/end or parentheses"]
                confidence = 0.6
            fix_strategy = "Check for missing semicolons and balanced begin/end blocks"
            complexity = "TRIVIAL"

        elif cat == 'latch_inferred':
            root_cause = f"'{sig}' assigned in combinational block without covering all branches"
            fix_strategy = f"Add default assignment: {sig} = <default>; at top of always block"
            fix_steps = [f"Add '{sig} = 0;' (or appropriate default) as first line in the always block",
                         "Ensure every if/case branch assigns a value"]
            confidence = 0.85
            complexity = "SIMPLE"

        elif cat == 'undriven':
            root_cause = f"'{sig}' is declared but never assigned — will be X in simulation"
            fix_strategy = f"Add driver for '{sig}' or remove if unused"
            fix_steps = [f"Add assignment to '{sig}' in an always block or assign statement",
                         f"Or remove the declaration if '{sig}' is not needed"]
            confidence = 0.8
            complexity = "SIMPLE"

        elif cat == 'semantic' and sig:
            # Check for duplicate declarations using foundation
            if sig_ctx.exists and sig_ctx.drivers:
                root_cause = f"'{sig}' has semantic issue — may be duplicate declaration or conflicting types"
                fix_strategy = f"Check all declarations of '{sig}' — ensure only one reg/wire declaration"
                fix_steps = [f"Search for all occurrences of '{sig}' in declarations",
                             f"Remove duplicates, keeping the one with correct type"]
                confidence = 0.65
            else:
                root_cause = f"'{sig}' has a semantic issue (duplicate declaration, port mismatch, or scope error)"
                fix_strategy = "Check declaration scope and type consistency"
                fix_steps = ["Verify signal type matches usage", "Check for duplicate declarations"]
                confidence = 0.5
            complexity = "SIMPLE"

        elif cat == 'cdc_risk':
            width = sig_ctx.width if sig_ctx.exists else 1
            if width > 1:
                fix_strategy = f"Add Gray code synchronizer for {width}-bit signal '{sig}'"
                fix_steps = [f"Add Gray code encoder in source domain",
                             f"Add 2-stage synchronizer for Gray-coded value",
                             f"Add Gray code decoder in destination domain"]
                complexity = "MODERATE"
            else:
                fix_strategy = f"Add 2FF synchronizer for '{sig}'"
                fix_steps = [f"Create sync register chain: always @(posedge dest_clk) sync1 <= {sig}; sync2 <= sync1;",
                             f"Use sync2 instead of {sig} in destination domain"]
                complexity = "SIMPLE"
            confidence = 0.85

        # Enrich with KG data
        kg_before = ""
        kg_after = ""
        kg_used = 0
        if kg_data:
            gold = kg_data.get('manual_gold_standard')
            if gold and gold.get('fix_description'):
                fix_strategy = gold['fix_description']
                if gold.get('fix_before'):
                    kg_before = gold['fix_before']
                    kg_after = gold.get('fix_after', '')
                confidence = min(1.0, confidence + 0.15)
                kg_used += 1
            for s in kg_data.get('similar_errors', [])[:2]:
                if s.get('fix_description'):
                    fix_steps.append(f"KG pattern: {s['fix_description']}")
                    kg_used += 1

        return ReasoningInsight(
            error_messages=[e.get('message', '') for e in error_group],
            root_cause=root_cause,
            explanation=f"Category: {cat}, Signal: {sig}, Confidence: {confidence:.0%}",
            fix_strategy=fix_strategy,
            fix_steps=fix_steps,
            confidence=confidence,
            fix_complexity=complexity,
            signal_context=sig_ctx,
            kg_patterns_used=kg_used,
            kg_fix_example_before=kg_before,
            kg_fix_example_after=kg_after,
        )

    # ─────────────────────────────────────────────────────────────────────
    # AI REASONING (enhances deterministic with Claude)
    # ─────────────────────────────────────────────────────────────────────

    def _reason(self, error_group, sig_ctx, overview, kg_data,
                verilog_code, iteration_history) -> ReasoningInsight:
        """
        Deterministic first, AI only when needed.
        If deterministic confidence >= 0.85, skip API entirely.
        """
        deterministic = self._deterministic_reason(
            error_group, sig_ctx, overview, kg_data)

        if not self.client:
            return deterministic

        # If deterministic is already very confident, skip API call
        if deterministic.confidence >= 0.85 and deterministic.fix_steps:
            return deterministic

        try:
            ai_result = self._ai_reason(
                error_group, sig_ctx, overview, kg_data,
                verilog_code, iteration_history
            )
            # Only use AI if it's actually better
            if ai_result.confidence >= deterministic.confidence and ai_result.root_cause:
                # Merge: keep AI analysis but preserve KG examples from deterministic
                if deterministic.kg_fix_example_before and not ai_result.kg_fix_example_before:
                    ai_result.kg_fix_example_before = deterministic.kg_fix_example_before
                    ai_result.kg_fix_example_after = deterministic.kg_fix_example_after
                    ai_result.kg_patterns_used = max(ai_result.kg_patterns_used, deterministic.kg_patterns_used)
                return ai_result
            else:
                return deterministic
        except Exception as e:
            logger.debug(f"AI reasoning failed, using deterministic: {e}")
            return deterministic

    def _ai_reason(self, error_group, sig_ctx, overview,
                   kg_data, verilog_code, iteration_history) -> ReasoningInsight:

        prompt = self._build_prompt(
            error_group, sig_ctx, overview, kg_data,
            verilog_code, iteration_history)

        resp = self.client.messages.create(
            model=self.model, max_tokens=AI_TOKENS_ANALYSIS,
            temperature=0.1,
            messages=[{"role": "user", "content": prompt}]
        )
        text = resp.content[0].text.strip()
        r = extract_json_from_response(text)

        if not r:
            raise ValueError(f"Could not parse JSON from response: {text[:200]}")

        return ReasoningInsight(
            error_messages=[e.get('message', '') for e in error_group],
            root_cause=r.get('root_cause', 'Unable to determine'),
            explanation=r.get('explanation', ''),
            fix_strategy=r.get('fix_strategy', ''),
            fix_steps=r.get('fix_steps', []),
            confidence=float(r.get('confidence', r.get('confidence_score', 0.5))),
            fix_complexity=r.get('fix_complexity', 'MEDIUM'),
            signal_context=sig_ctx,
            alternative_causes=[
                {'root_cause': a.get('root_cause', ''), 'confidence': a.get('confidence', 0.3)}
                for a in r.get('alternative_hypotheses', [])[:2]
            ],
        )

    def _build_prompt(self, error_group, sig_ctx, overview,
                      kg_data, verilog_code, iteration_history) -> str:

        primary = error_group[0]

        p = f"""\
You are a senior ASIC verification engineer. Analyze this Verilog error and determine the root cause.
Respond with ONLY a JSON object, no other text.

ERROR: {primary.get('message', 'Unknown')}
CATEGORY: {primary.get('category', primary.get('type', 'unknown'))}
LINE: {primary.get('line', '?')}
SIGNAL: {primary.get('signal_name', 'N/A')}
"""
        if len(error_group) > 1:
            p += f"RELATED ERRORS ({len(error_group)} total):\n"
            for e in error_group[1:4]:
                p += f"  - Line {e.get('line', '?')}: {e.get('message', '')[:80]}\n"

        if sig_ctx.exists:
            p += f"""
SIGNAL CONTEXT (from AST):
  {sig_ctx.name}: {sig_ctx.signal_type} [{sig_ctx.width-1}:0] in {sig_ctx.module}
  Port: {'yes (' + (sig_ctx.port_direction or '?') + ')' if sig_ctx.is_port else 'no'}
  Driven by: {sig_ctx.drivers[:5] or 'NONE'}
  Read by: {sig_ctx.readers[:5] or 'NONE'}
  Clock: {sig_ctx.clock_domain or 'unknown'}
"""
        elif sig_ctx.name and sig_ctx.name != "unknown":
            similar = [n for n in overview.all_signal_names
                       if sig_ctx.name.lower() in n.lower()][:3]
            p += f"\n⚠ Signal '{sig_ctx.name}' NOT FOUND in design. Similar: {similar}\n"

        p += f"\nDESIGN: {overview.total_modules} modules, {overview.total_signals} signals, clocks={overview.clock_names[:3]}\n"

        # KG context
        if kg_data:
            gold = kg_data.get('manual_gold_standard')
            if gold:
                p += f"\nKNOWN FIX (verified): {gold.get('fix_description', '')}\n"
            for s in kg_data.get('similar_errors', [])[:2]:
                if s.get('fix_description'):
                    p += f"  Similar fix: {s['fix_description'][:80]}\n"

        # Show code context around errors — wider range for cascading errors
        err_line = primary.get('line', 0)
        all_err_lines = sorted(set(e.get('line', 0) for e in error_group if e.get('line')))
        lines = verilog_code.split('\n')

        if err_line > 0:
            min_line = min(all_err_lines) if all_err_lines else err_line
            max_line = max(all_err_lines) if all_err_lines else err_line
            start = max(0, min_line - 8)
            end = min(len(lines), max_line + 6)
            p += "\nSOURCE (lines around errors):\n"
            for i in range(start, end):
                marker = ">>>" if (i + 1) in set(all_err_lines) else "   "
                p += f"  {marker} {i+1:4d} | {lines[i]}\n"
        else:
            p += f"\nSOURCE:\n```verilog\n{verilog_code[:2000]}\n```\n"

        if iteration_history:
            p += "\nPREVIOUS FIX ATTEMPTS (do NOT suggest the same approach):\n"
            for h in iteration_history[-3:]:
                p += f"  - Strategy: {h.get('strategy', '?')}, Result: {h.get('errors_after', '?')} errors remaining\n"
                if h.get('error_messages'):
                    p += f"    Remaining errors: {h['error_messages'][:2]}\n"

        p += """
JSON FORMAT (respond with ONLY this JSON, no explanation):
{
  "root_cause": "specific technical cause",
  "explanation": "why this error occurs in the design",
  "fix_strategy": "concrete fix approach",
  "fix_steps": ["step 1", "step 2"],
  "confidence": 0.8,
  "fix_complexity": "SIMPLE|MEDIUM|COMPLEX",
  "alternative_hypotheses": [{"root_cause": "alt cause", "confidence": 0.3}]
}
"""
        # Inject user context if available
        if hasattr(self, '_user_context') and self._user_context:
            p += f"\nUSER REQUIREMENTS (consider these when diagnosing):\n{self._user_context}\n"

        return p

    # ─────────────────────────────────────────────────────────────────────
    # FOUNDATION
    # ─────────────────────────────────────────────────────────────────────

    def _get_foundation(self, project_path: Path):
        key = str(project_path)
        if key in self._foundation_cache:
            return self._foundation_cache[key]
        try:
            db = build_foundation(project_path, run_tools=True, verbose=False)
            self._foundation_cache[key] = db
            return db
        except Exception as e:
            logger.debug(f"Foundation build failed in reasoner: {e}")
            return None

    def _design_overview(self, unified_db) -> DesignOverview:
        if not unified_db:
            return DesignOverview()
        try:
            mods = unified_db.get_all_modules()
            sigs = unified_db.get_all_signals()
            clks = unified_db.get_clock_domains()
            cdcs = unified_db.get_cdc_crossings()
            return DesignOverview(
                total_modules=len(mods), total_signals=len(sigs),
                total_clock_domains=len(clks),
                has_multiple_clocks=len(clks) > 1,
                clock_names=list(clks),
                cdc_crossings=len(cdcs),
                all_signal_names=[s.name for s in sigs],
            )
        except Exception as e:
            logger.debug(f"Design overview failed: {e}")
            return DesignOverview()

    def _signal_context(self, error: Dict, unified_db) -> SignalContext:
        sig_name = error.get('signal_name')
        if not sig_name or not unified_db:
            return SignalContext(name=sig_name or "unknown", exists=False)
        try:
            sig = unified_db.get_signal(sig_name)
            if not sig:
                return SignalContext(name=sig_name, exists=False)
            return SignalContext(
                name=sig.name, exists=True,
                signal_type=str(getattr(sig.signal_type, 'value', sig.signal_type)),
                width=sig.width, module=sig.module,
                is_port=sig.is_port,
                port_direction=getattr(sig, 'port_direction', None),
                drivers=unified_db.get_signal_drivers(sig_name),
                readers=unified_db.get_signal_readers(sig_name),
                fanout=sig.fanout,
                logic_depth=getattr(sig, 'logic_depth', 0),
                clock_domain=sig.clock_domain,
            )
        except Exception as e:
            logger.debug(f"Signal context failed for '{sig_name}': {e}")
            return SignalContext(name=sig_name, exists=False)

    # ─────────────────────────────────────────────────────────────────────
    # ERROR GROUPING & KG
    # ─────────────────────────────────────────────────────────────────────

    def _group_errors(self, errors: List[Dict]) -> List[List[Dict]]:
        groups = defaultdict(list)
        for err in errors:
            key = (err.get('signal_name', ''), err.get('category', err.get('type', 'unknown')))
            groups[key].append(err)
        return list(groups.values())

    def _query_kg(self, error: Dict) -> Dict:
        if not self.kg:
            return {}
        try:
            msg = error.get('message', '')
            err_type = error.get('category', error.get('type', 'UNKNOWN'))
            err_type = self._to_kg_type(err_type)
            tool = error.get('tool', error.get('tool_source', 'iverilog'))
            return self.kg.get_comprehensive_fix_context(msg, err_type, tool)
        except Exception:
            return {}
