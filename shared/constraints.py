"""
═══════════════════════════════════════════════════════════════════════════════
CONSTRAINT MANAGER — TapeOut AI Shared Module

Central system for handling ALL user input:
- Parses any format (SDC files, NLP text, structured params)
- Routes constraints to the right pipeline stages
- Injects relevant context into each agent's AI prompts
- Verifies constraints are satisfied after each stage
- Handles mid-pipeline updates (new constraints, overrides)

Every agent queries this instead of managing user input independently.

Usage:
    from shared.constraints import ConstraintManager
    
    cm = ConstraintManager()
    cm.add_from_text("200MHz clock, prioritize power, test overflow edge case")
    cm.add_from_sdc_file(Path("constraints.sdc"))
    
    # Each agent asks for what it needs
    healer_ctx = cm.get_context_for("healing")
    tb_ctx = cm.get_context_for("testbench")
    
    # After each stage, verify
    violations = cm.verify_timing(timing_result)
═══════════════════════════════════════════════════════════════════════════════
"""

import re
import logging
from typing import Optional, List, Dict, Any, Set
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger("tapeout_ai.constraints")


# ═══════════════════════════════════════════════════════════════════════════════
# CONSTRAINT DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════════

class ConstraintType(Enum):
    TIMING = "timing"
    OPTIMIZATION = "optimization"
    VERIFICATION = "verification"
    DESIGN_INTENT = "design_intent"
    PHYSICAL = "physical"


class Priority(Enum):
    POWER = "power"
    AREA = "area"
    BALANCED = "balanced"
    SPEED = "speed"


@dataclass
class TimingConstraint:
    """Structured timing requirements."""
    target_freq_mhz: Optional[float] = None
    clock_name: Optional[str] = None
    clock_period_ns: Optional[float] = None
    input_delay_ns: Optional[float] = None
    output_delay_ns: Optional[float] = None
    max_transition_ns: Optional[float] = None
    false_paths: List[str] = field(default_factory=list)  # signal names
    multicycle_paths: List[dict] = field(default_factory=list)
    raw_sdc: Optional[str] = None  # full SDC content if provided


@dataclass
class OptimizationConstraint:
    """What the user wants optimized and how."""
    priority: Priority = Priority.BALANCED
    optimize_power: bool = True
    optimize_area: bool = True
    max_power_mw: Optional[float] = None
    max_area_um2: Optional[float] = None
    power_techniques_exclude: List[str] = field(default_factory=list)
    area_techniques_exclude: List[str] = field(default_factory=list)


@dataclass
class VerificationDirective:
    """What the user wants tested."""
    focus_areas: List[str] = field(default_factory=list)   # "test overflow", "verify SPI"
    edge_cases: List[str] = field(default_factory=list)    # "counter overflow", "reset during transfer"
    target_coverage: float = 0.85
    specific_scenarios: List[str] = field(default_factory=list)  # free-form test descriptions


@dataclass
class DesignIntent:
    """User-provided knowledge about the design."""
    notes: List[str] = field(default_factory=list)  # "reset is active-low", "state machine has 8 states"
    known_issues: List[str] = field(default_factory=list)  # "the FIFO pointer wraps incorrectly"
    expected_behavior: List[str] = field(default_factory=list)  # "PWM output should be 50% duty cycle"
    interface_info: List[str] = field(default_factory=list)  # "SPI slave, active-low chip select"


@dataclass
class ConstraintSet:
    """Complete set of all user constraints."""
    timing: TimingConstraint = field(default_factory=TimingConstraint)
    optimization: OptimizationConstraint = field(default_factory=OptimizationConstraint)
    verification: VerificationDirective = field(default_factory=VerificationDirective)
    design_intent: DesignIntent = field(default_factory=DesignIntent)
    raw_inputs: List[str] = field(default_factory=list)  # everything user said, unprocessed
    satisfied: Dict[str, bool] = field(default_factory=dict)  # constraint_id → met?


# ═══════════════════════════════════════════════════════════════════════════════
# NLP PARSER (rule-based + AI fallback)
# ═══════════════════════════════════════════════════════════════════════════════

# Patterns for rule-based extraction (fast, no AI needed)
_FREQ_PATTERN = re.compile(
    r'(\d+(?:\.\d+)?)\s*(?:mhz|MHz|Mhz)', re.IGNORECASE)
_DELAY_PATTERN = re.compile(
    r'(\d+(?:\.\d+)?)\s*(?:ns|nanosecond)', re.IGNORECASE)
_POWER_KW = re.compile(
    r'\b(?:low.?power|power.?efficient|minimize.?power|prioritize.?power|power.?first)\b', re.IGNORECASE)
_AREA_KW = re.compile(
    r'\b(?:small.?area|minimize.?area|compact|prioritize.?area|area.?first)\b', re.IGNORECASE)
_SPEED_KW = re.compile(
    r'\b(?:fast|high.?speed|maximize.?freq|speed.?first|performance)\b', re.IGNORECASE)
_RESET_LOW = re.compile(
    r'\b(?:active.?low|active_low|negative.?reset|rst_n|reset_n|inverted.?reset)\b', re.IGNORECASE)
_RESET_HIGH = re.compile(
    r'\b(?:active.?high|active_high|positive.?reset)\b', re.IGNORECASE)
_TEST_KW = re.compile(
    r'\b(?:test|verify|check|make sure|ensure|validate|exercise)\b', re.IGNORECASE)
_EDGE_CASE_KW = re.compile(
    r'\b(?:edge.?case|overflow|underflow|boundary|corner|wrap|max|min|saturate|full|empty)\b', re.IGNORECASE)
_DONT_CARE = re.compile(
    r"(?:don'?t|do not|no need to|skip|ignore|I don'?t care about)\s+(\w+)", re.IGNORECASE)
_CLOCK_NAME = re.compile(
    r'\b(?:clock|clk)\s+(?:is|named?|called?)\s+["\']?(\w+)["\']?', re.IGNORECASE)
_SDC_KEYWORDS = re.compile(
    r'\b(?:create_clock|set_input_delay|set_output_delay|set_false_path|set_multicycle_path)\b')


def _parse_text_rules(text: str, cs: ConstraintSet):
    """Fast rule-based extraction — no AI needed."""

    # Frequency
    freq_m = _FREQ_PATTERN.search(text)
    if freq_m:
        cs.timing.target_freq_mhz = float(freq_m.group(1))
        cs.timing.clock_period_ns = 1000.0 / cs.timing.target_freq_mhz

    # Delays
    delay_matches = _DELAY_PATTERN.findall(text)
    if delay_matches and 'input' in text.lower():
        cs.timing.input_delay_ns = float(delay_matches[0])
    if delay_matches and 'output' in text.lower():
        idx = 1 if len(delay_matches) > 1 else 0
        cs.timing.output_delay_ns = float(delay_matches[idx])

    # Clock name
    clk_m = _CLOCK_NAME.search(text)
    if clk_m:
        cs.timing.clock_name = clk_m.group(1)

    # Optimization priority
    if _POWER_KW.search(text):
        cs.optimization.priority = Priority.POWER
    elif _AREA_KW.search(text):
        cs.optimization.priority = Priority.AREA
    elif _SPEED_KW.search(text):
        cs.optimization.priority = Priority.SPEED

    # "Don't care" patterns
    dont_care = _DONT_CARE.findall(text)
    for item in dont_care:
        item_l = item.lower()
        if 'power' in item_l:
            cs.optimization.optimize_power = False
        elif 'area' in item_l:
            cs.optimization.optimize_area = False

    # Reset polarity
    if _RESET_LOW.search(text):
        cs.design_intent.notes.append("Reset is active-low")
    elif _RESET_HIGH.search(text):
        cs.design_intent.notes.append("Reset is active-high")

    # Verification directives
    sentences = re.split(r'[.;,]', text)
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if _TEST_KW.search(sent):
            cs.verification.focus_areas.append(sent)
        if _EDGE_CASE_KW.search(sent):
            cs.verification.edge_cases.append(sent)

    # General design notes (sentences with "should", "must", "expect", "is a")
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if re.search(r'\b(?:should|must|expect|is a|has \d+|designed to)\b', sent, re.IGNORECASE):
            if sent not in cs.design_intent.notes:
                cs.design_intent.notes.append(sent)


def _parse_sdc_content(sdc_text: str, cs: ConstraintSet):
    """Extract structured constraints from SDC content."""
    cs.timing.raw_sdc = sdc_text

    # Extract clock definition
    clk_m = re.search(r'create_clock\s+.*?-period\s+([\d.]+).*?(\w+)\s*\]', sdc_text)
    if clk_m:
        period = float(clk_m.group(1))
        cs.timing.clock_period_ns = period
        cs.timing.target_freq_mhz = 1000.0 / period

    clk_name_m = re.search(r'create_clock\s+.*?-name\s+(\w+)', sdc_text)
    if clk_name_m:
        cs.timing.clock_name = clk_name_m.group(1)

    # Input delay
    id_m = re.search(r'set_input_delay\s+.*?([\d.]+)', sdc_text)
    if id_m:
        cs.timing.input_delay_ns = float(id_m.group(1))

    # Output delay
    od_m = re.search(r'set_output_delay\s+.*?([\d.]+)', sdc_text)
    if od_m:
        cs.timing.output_delay_ns = float(od_m.group(1))

    # False paths
    for m in re.finditer(r'set_false_path.*?(\w+)\s*[}\]]', sdc_text):
        cs.timing.false_paths.append(m.group(1))


# ═══════════════════════════════════════════════════════════════════════════════
# AI PARSER (for complex/ambiguous inputs)
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_text_ai(text: str, cs: ConstraintSet):
    """Use AI to extract constraints from complex NLP input.
    Only called when rule-based parsing finds nothing useful."""

    from shared.config import get_ai_client, AI_MODEL, AI_TOKENS_ANALYSIS, extract_json_from_response

    client = get_ai_client()
    if not client:
        return

    prompt = f"""Extract structured constraints from this user input for a chip design tool.

USER INPUT: "{text}"

Return JSON with ONLY fields that are explicitly stated or clearly implied:
{{
    "target_freq_mhz": null or number,
    "clock_name": null or string,
    "priority": null or "power" or "area" or "balanced" or "speed",
    "skip_power_opt": false,
    "skip_area_opt": false,
    "test_focus": [],
    "edge_cases": [],
    "design_notes": [],
    "known_issues": [],
    "is_question": false,
    "is_override": false,
    "override_action": null
}}

Only include values the user explicitly stated. Do not guess."""

    try:
        resp = client.messages.create(
            model=AI_MODEL, max_tokens=AI_TOKENS_ANALYSIS,
            messages=[{"role": "user", "content": prompt}])
        data = extract_json_from_response(resp.content[0].text)
        if not data:
            return

        if data.get('target_freq_mhz'):
            cs.timing.target_freq_mhz = float(data['target_freq_mhz'])
            cs.timing.clock_period_ns = 1000.0 / cs.timing.target_freq_mhz
        if data.get('clock_name'):
            cs.timing.clock_name = data['clock_name']
        if data.get('priority'):
            try:
                cs.optimization.priority = Priority(data['priority'])
            except ValueError:
                pass
        if data.get('skip_power_opt'):
            cs.optimization.optimize_power = False
        if data.get('skip_area_opt'):
            cs.optimization.optimize_area = False
        for item in data.get('test_focus', []):
            cs.verification.focus_areas.append(item)
        for item in data.get('edge_cases', []):
            cs.verification.edge_cases.append(item)
        for item in data.get('design_notes', []):
            cs.design_intent.notes.append(item)
        for item in data.get('known_issues', []):
            cs.design_intent.known_issues.append(item)

    except Exception as e:
        logger.debug(f"AI constraint parsing failed: {e}")


# ═══════════════════════════════════════════════════════════════════════════════
# MID-PIPELINE INPUT CLASSIFIER
# ═══════════════════════════════════════════════════════════════════════════════

class InputAction(Enum):
    QUESTION = "question"           # user asking about current state
    NEW_CONSTRAINT = "constraint"   # new requirement to add
    OVERRIDE = "override"           # change pipeline behavior
    FILE_UPDATE = "file_update"     # new/updated design file


def classify_input_via_api(text: str) -> Dict[str, Any]:
    """
    FORCED API CALL to classify any user input.
    Returns structured classification — no regex guessing.
    
    Returns:
        {
            "action": "question|constraint|override|file_update",
            "category": "timing|optimization|verification|design_intent|physical|general",
            "affects_stages": ["healing", "verification", ...],
            "extracted": {
                "freq_mhz": null or number,
                "clock_name": null or string,
                "priority": null or "power"|"area"|"balanced"|"speed",
                "skip_power": false,
                "skip_area": false,
                "test_directives": [],
                "edge_cases": [],
                "design_notes": [],
                "known_issues": []
            },
            "requires_rerun": false,
            "rerun_from": null or stage name
        }
    """
    from shared.config import get_ai_client, AI_MODEL, AI_TOKENS_SHORT, extract_json_from_response

    # Quick non-AI shortcuts for trivial cases
    text_stripped = text.strip()
    if not text_stripped:
        return {"action": "question", "category": "general", "affects_stages": [],
                "extracted": {}, "requires_rerun": False, "rerun_from": None}

    client = get_ai_client()
    if not client:
        # Fallback to rule-based if no API
        return _classify_rules_fallback(text)

    try:
        resp = client.messages.create(
            model=AI_MODEL, max_tokens=AI_TOKENS_SHORT,
            messages=[{"role": "user", "content": f"""Classify this user input for a chip design automation tool.

USER INPUT: "{text_stripped}"

Return ONLY a JSON object:
{{
  "action": "question" or "constraint" or "override" or "file_update",
  "category": "timing" or "optimization" or "verification" or "design_intent" or "physical" or "general",
  "affects_stages": [],
  "extracted": {{
    "freq_mhz": null,
    "clock_name": null,
    "priority": null,
    "skip_power": false,
    "skip_area": false,
    "test_directives": [],
    "edge_cases": [],
    "design_notes": [],
    "known_issues": []
  }},
  "requires_rerun": false,
  "rerun_from": null
}}

Rules:
- "action": "question" if asking about status/results. "constraint" if adding requirements. "override" if changing behavior (stop/skip/restart). "file_update" if providing new files.
- "affects_stages": which stages need this info: "healing", "verification", "optimization", "timing", "physical"
- "extracted": only fill fields the user explicitly stated
- "requires_rerun": true only if this changes something already completed
- "rerun_from": earliest affected stage if rerun needed

Respond with ONLY the JSON."""}])

        result = extract_json_from_response(resp.content[0].text)
        if result and "action" in result:
            return result
    except Exception as e:
        logger.debug(f"API classification failed: {e}")

    return _classify_rules_fallback(text)


def _classify_rules_fallback(text: str) -> Dict[str, Any]:
    """Rule-based fallback when API is unavailable."""
    text_l = text.lower().strip()
    result = {
        "action": "constraint", "category": "general",
        "affects_stages": [], "extracted": {},
        "requires_rerun": False, "rerun_from": None
    }

    if text_l.endswith('?') or text_l.startswith(('what', 'how', 'why', 'can you', 'show', 'tell')):
        result["action"] = "question"
    elif any(kw in text_l for kw in ['stop', 'cancel', 'skip', 'restart', 'rerun', 'redo']):
        result["action"] = "override"
    elif any(ext in text_l for ext in ['.v', '.sdc', '.vcd', 'upload']):
        result["action"] = "file_update"

    # Extract what we can with regex
    freq_m = _FREQ_PATTERN.search(text)
    if freq_m:
        result["extracted"]["freq_mhz"] = float(freq_m.group(1))
        result["category"] = "timing"
        result["affects_stages"] = ["timing", "physical"]

    if _POWER_KW.search(text):
        result["extracted"]["priority"] = "power"
        result["category"] = "optimization"
    elif _AREA_KW.search(text):
        result["extracted"]["priority"] = "area"
        result["category"] = "optimization"

    return result


def classify_mid_pipeline_input(text: str) -> InputAction:
    """Classify via API and return simple action enum."""
    result = classify_input_via_api(text)
    action_map = {
        "question": InputAction.QUESTION,
        "constraint": InputAction.NEW_CONSTRAINT,
        "override": InputAction.OVERRIDE,
        "file_update": InputAction.FILE_UPDATE,
    }
    return action_map.get(result.get("action", "constraint"), InputAction.NEW_CONSTRAINT)


# ═══════════════════════════════════════════════════════════════════════════════
# CONSTRAINT MANAGER
# ═══════════════════════════════════════════════════════════════════════════════

class ConstraintManager:
    """
    Central constraint system for the entire pipeline.
    
    Usage:
        cm = ConstraintManager()
        
        # At pipeline start — parse all initial inputs
        cm.add_from_text("200MHz, prioritize power, test the overflow case")
        cm.add_from_sdc_file(Path("constraints.sdc"))
        cm.add_from_params(target_freq_mhz=200.0, optimize_power=True)
        
        # Each agent gets its relevant context
        ctx = cm.get_context_for("testbench")
        # → includes verification directives in a prompt-ready string
        
        # After each stage — verify constraints
        violations = cm.verify_after_stage("timing", timing_result)
        
        # Mid-pipeline — user sends new input
        action = cm.process_mid_pipeline_input("also test the reset path")
        # → returns InputAction.NEW_CONSTRAINT, constraints updated
    """

    def __init__(self):
        self.constraints = ConstraintSet()
        self._change_listeners = []  # callbacks when constraints change

    # ─── INPUT METHODS ────────────────────────────────────────────────

    def add_from_text(self, text: str):
        """Parse free-form text into structured constraints using API classifier."""
        if not text or not text.strip():
            return
        self.constraints.raw_inputs.append(text.strip())

        # Is this actually SDC content?
        if _SDC_KEYWORDS.search(text):
            _parse_sdc_content(text, self.constraints)
            return

        # Rule-based first (fast, catches obvious patterns)
        _parse_text_rules(text, self.constraints)

        # API classification for deeper extraction
        classification = classify_input_via_api(text)
        extracted = classification.get("extracted", {})

        if extracted.get("freq_mhz"):
            self.constraints.timing.target_freq_mhz = float(extracted["freq_mhz"])
            self.constraints.timing.clock_period_ns = 1000.0 / self.constraints.timing.target_freq_mhz
        if extracted.get("clock_name"):
            self.constraints.timing.clock_name = extracted["clock_name"]
        if extracted.get("priority"):
            try:
                self.constraints.optimization.priority = Priority(extracted["priority"])
            except ValueError:
                pass
        if extracted.get("skip_power"):
            self.constraints.optimization.optimize_power = False
        if extracted.get("skip_area"):
            self.constraints.optimization.optimize_area = False
        for item in extracted.get("test_directives", []):
            if item not in self.constraints.verification.focus_areas:
                self.constraints.verification.focus_areas.append(item)
        for item in extracted.get("edge_cases", []):
            if item not in self.constraints.verification.edge_cases:
                self.constraints.verification.edge_cases.append(item)
        for item in extracted.get("design_notes", []):
            if item not in self.constraints.design_intent.notes:
                self.constraints.design_intent.notes.append(item)
        for item in extracted.get("known_issues", []):
            if item not in self.constraints.design_intent.known_issues:
                self.constraints.design_intent.known_issues.append(item)

    def add_from_sdc_file(self, path: Path):
        """Parse an SDC constraint file."""
        if not path.exists():
            logger.warning(f"SDC file not found: {path}")
            return
        content = path.read_text()
        _parse_sdc_content(content, self.constraints)
        self.constraints.raw_inputs.append(f"[SDC file: {path.name}]")

    def add_from_sdc_content(self, content: str):
        """Parse SDC content string directly."""
        _parse_sdc_content(content, self.constraints)

    def add_from_vcd_file(self, path: Path):
        """Note that VCD was provided (actual parsing happens in foundation)."""
        self.constraints.raw_inputs.append(f"[VCD file: {path.name}]")

    def add_from_params(self, target_freq_mhz: float = None,
                        optimize_power: bool = None,
                        optimize_area: bool = None,
                        target_coverage: float = None):
        """Add constraints from explicit pipeline parameters."""
        if target_freq_mhz is not None:
            self.constraints.timing.target_freq_mhz = target_freq_mhz
            self.constraints.timing.clock_period_ns = 1000.0 / target_freq_mhz
        if optimize_power is not None:
            self.constraints.optimization.optimize_power = optimize_power
        if optimize_area is not None:
            self.constraints.optimization.optimize_area = optimize_area
        if target_coverage is not None:
            self.constraints.verification.target_coverage = target_coverage

    # ─── CONTEXT GENERATION (for agent AI prompts) ────────────────────

    def get_context_for(self, stage: str) -> str:
        """Get a prompt-ready context string for a specific stage.
        Returns empty string if no relevant constraints exist."""

        cs = self.constraints
        parts = []

        if stage == "healing":
            # Design intent helps healer understand what the code should do
            if cs.design_intent.notes:
                parts.append("DESIGN INTENT (from user):")
                for n in cs.design_intent.notes:
                    parts.append(f"  - {n}")
            if cs.design_intent.known_issues:
                parts.append("KNOWN ISSUES (from user):")
                for n in cs.design_intent.known_issues:
                    parts.append(f"  - {n}")
            if cs.timing.target_freq_mhz:
                parts.append(f"TARGET: {cs.timing.target_freq_mhz}MHz")

        elif stage == "testbench":
            if cs.verification.focus_areas:
                parts.append("USER VERIFICATION REQUIREMENTS:")
                for f in cs.verification.focus_areas:
                    parts.append(f"  - {f}")
            if cs.verification.edge_cases:
                parts.append("EDGE CASES TO TEST:")
                for e in cs.verification.edge_cases:
                    parts.append(f"  - {e}")
            if cs.design_intent.expected_behavior:
                parts.append("EXPECTED BEHAVIOR:")
                for b in cs.design_intent.expected_behavior:
                    parts.append(f"  - {b}")
            if cs.design_intent.interface_info:
                parts.append("INTERFACE INFO:")
                for i in cs.design_intent.interface_info:
                    parts.append(f"  - {i}")
            if cs.design_intent.notes:
                parts.append("DESIGN NOTES:")
                for n in cs.design_intent.notes:
                    parts.append(f"  - {n}")

        elif stage == "optimization":
            prio = cs.optimization.priority.value
            parts.append(f"OPTIMIZATION PRIORITY: {prio}")
            if not cs.optimization.optimize_power:
                parts.append("SKIP: power optimization (user request)")
            if not cs.optimization.optimize_area:
                parts.append("SKIP: area optimization (user request)")
            if cs.optimization.max_power_mw:
                parts.append(f"POWER BUDGET: {cs.optimization.max_power_mw}mW max")
            if cs.optimization.max_area_um2:
                parts.append(f"AREA BUDGET: {cs.optimization.max_area_um2}um2 max")
            if cs.timing.target_freq_mhz:
                parts.append(f"TIMING TARGET: {cs.timing.target_freq_mhz}MHz "
                             f"(do not break timing paths)")

        elif stage == "timing":
            if cs.timing.target_freq_mhz:
                parts.append(f"TARGET FREQUENCY: {cs.timing.target_freq_mhz}MHz")
            if cs.timing.clock_name:
                parts.append(f"CLOCK NAME: {cs.timing.clock_name}")
            if cs.timing.false_paths:
                parts.append(f"FALSE PATHS: {', '.join(cs.timing.false_paths)}")

        elif stage == "physical":
            if cs.timing.target_freq_mhz:
                parts.append(f"TIMING TARGET: {cs.timing.target_freq_mhz}MHz")
            prio = cs.optimization.priority.value
            parts.append(f"OPTIMIZATION PRIORITY: {prio}")

        return "\n".join(parts) if parts else ""

    # ─── SDC GENERATION ───────────────────────────────────────────────

    def get_sdc_content(self, reset_name: str = "rst") -> Optional[str]:
        """Get SDC content — user-provided or generated from constraints.
        Returns None if no timing constraints exist."""
        cs = self.constraints.timing

        # User provided raw SDC — use as-is
        if cs.raw_sdc:
            return cs.raw_sdc

        # Generate from structured constraints
        if not cs.target_freq_mhz:
            return None

        period = cs.clock_period_ns or (1000.0 / cs.target_freq_mhz)
        clk = cs.clock_name or "clk"
        in_delay = cs.input_delay_ns or (period * 0.2)
        out_delay = cs.output_delay_ns or (period * 0.2)
        uncertainty = period * 0.1
        max_trans = min(period * 0.1, 0.5)

        sdc = f"""# TapeOut AI Generated SDC (from user constraints)
# Target: {cs.target_freq_mhz} MHz ({period:.3f} ns period)

create_clock -name {clk} -period {period:.3f} [get_ports {{{clk}}}]
set_clock_uncertainty {uncertainty:.3f} [get_clocks {clk}]
set_input_delay -clock {clk} {in_delay:.3f} [all_inputs]
set_output_delay -clock {clk} {out_delay:.3f} [all_outputs]
set_false_path -from [get_ports {{{reset_name}}}]
"""
        for fp in cs.false_paths:
            sdc += f"set_false_path -from [get_ports {{{fp}}}]\n"

        sdc += f"set_max_fanout 100 [current_design]\n"
        sdc += f"set_max_transition {max_trans:.3f} [current_design]\n"

        return sdc

    # ─── VERIFICATION ─────────────────────────────────────────────────

    def verify_after_stage(self, stage: str, result) -> List[str]:
        """Check if constraints are satisfied after a stage completes.
        Returns list of violation descriptions (empty = all good)."""

        violations = []
        cs = self.constraints

        if stage == "timing" and result:
            if cs.timing.target_freq_mhz and hasattr(result, 'timing_passed'):
                if not result.timing_passed:
                    violations.append(
                        f"TIMING: Target {cs.timing.target_freq_mhz}MHz not met "
                        f"(WNS={getattr(result, 'wns_ns', '?')}ns)")
                    cs.satisfied['timing_target'] = False
                else:
                    cs.satisfied['timing_target'] = True

        elif stage == "optimization" and result:
            if cs.optimization.max_power_mw and hasattr(result, 'power'):
                if result.power and result.power.optimized_power.total_mw > cs.optimization.max_power_mw:
                    violations.append(
                        f"POWER: {result.power.optimized_power.total_mw:.4f}mW "
                        f"exceeds budget {cs.optimization.max_power_mw}mW")
                    cs.satisfied['power_budget'] = False
                else:
                    cs.satisfied['power_budget'] = True

        elif stage == "verification" and result:
            if hasattr(result, 'coverage_score'):
                target = cs.verification.target_coverage
                actual = result.coverage_score
                if actual < target:
                    violations.append(
                        f"COVERAGE: {actual:.0%} below target {target:.0%}")
                    cs.satisfied['coverage_target'] = False
                else:
                    cs.satisfied['coverage_target'] = True

        return violations

    # ─── MID-PIPELINE INPUT ───────────────────────────────────────────

    def process_mid_pipeline_input(self, text: str) -> Dict[str, Any]:
        """Process user input mid-pipeline using API classifier.
        Updates constraints if needed, returns full classification result."""

        classification = classify_input_via_api(text)
        action = classification.get("action", "constraint")

        if action in ("constraint", "override"):
            self.add_from_text(text)
            logger.info(f"Mid-pipeline {action}: {text[:80]}")

        return classification

    def get_stages_needing_rerun(self, new_text: str) -> List[str]:
        """Determine which stages need re-running after a mid-pipeline constraint.
        Returns list of stage names in order."""

        text_l = new_text.lower()
        stages = []

        # Timing change → re-run timing + physical
        if any(kw in text_l for kw in ['mhz', 'frequency', 'clock', 'timing', 'delay']):
            stages.extend(["timing", "physical"])

        # Optimization change → re-run stage3 + timing + physical
        if any(kw in text_l for kw in ['power', 'area', 'optimize', 'priority']):
            stages.extend(["optimization", "timing", "physical"])

        # Verification change → re-run stage2 only
        if any(kw in text_l for kw in ['test', 'verify', 'coverage', 'testbench']):
            stages.extend(["verification"])

        # Design intent → re-run from stage1
        if any(kw in text_l for kw in ['reset', 'active', 'bug', 'fix', 'wrong', 'should be']):
            stages.extend(["healing", "verification", "optimization", "timing", "physical"])

        # Deduplicate while preserving order
        seen = set()
        result = []
        for s in stages:
            if s not in seen:
                seen.add(s)
                result.append(s)
        return result

    # ─── SUMMARY ──────────────────────────────────────────────────────

    @property
    def summary(self) -> str:
        """Human-readable summary of all constraints."""
        parts = []
        cs = self.constraints
        if cs.timing.target_freq_mhz:
            parts.append(f"Freq: {cs.timing.target_freq_mhz}MHz")
        if cs.timing.clock_name:
            parts.append(f"Clk: {cs.timing.clock_name}")
        parts.append(f"Priority: {cs.optimization.priority.value}")
        if not cs.optimization.optimize_power:
            parts.append("Skip power")
        if not cs.optimization.optimize_area:
            parts.append("Skip area")
        if cs.verification.focus_areas:
            parts.append(f"Test: {len(cs.verification.focus_areas)} directives")
        if cs.design_intent.notes:
            parts.append(f"Intent: {len(cs.design_intent.notes)} notes")
        sat = cs.satisfied
        if sat:
            met = sum(1 for v in sat.values() if v)
            parts.append(f"Verified: {met}/{len(sat)}")
        return " | ".join(parts)

    # ─── INTERNAL ─────────────────────────────────────────────────────

    def _snapshot(self) -> str:
        """Quick fingerprint for detecting if parsing changed anything."""
        cs = self.constraints
        return (f"{cs.timing.target_freq_mhz}|{cs.timing.clock_name}|"
                f"{cs.optimization.priority}|{len(cs.verification.focus_areas)}|"
                f"{len(cs.design_intent.notes)}")
