"""
═══════════════════════════════════════════════════════════════════════════════
DRC AGENT — RTL-AUTOPILOT

Post-route Design Rule Check using Magic VLSI + OpenROAD inline DRC.

Runs DRC, parses violations, classifies by severity, determines if
violations are autonomously fixable or require user decision.

Architecture:
  1. Primary: OpenROAD's built-in DRC during detailed routing
  2. Secondary: Magic DRC on DEF/GDS for full Sky130 rule deck
  3. Parser extracts violations into structured data
  4. Classifier assigns severity + fixability
  5. Auto-fixable violations → generate fix params for healer
  6. Ambiguous violations → escalate with options

Author: RTL-Autopilot Team
Date: February 8, 2026
═══════════════════════════════════════════════════════════════════════════════
"""

import os
import re
import json
import logging
import subprocess
from enum import Enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger("DRCAgent")


class DRCCategory(Enum):
    SPACING = "spacing"
    WIDTH = "width"
    ENCLOSURE = "enclosure"
    DENSITY = "density"
    ANTENNA = "antenna"
    OVERLAP = "overlap"
    WELL = "well"
    OTHER = "other"


class DRCSeverity(Enum):
    CRITICAL = "critical"     # Fab failure
    MAJOR = "major"           # High yield risk
    MINOR = "minor"           # Low yield impact
    WAIVED = "waived"         # Acceptable


class Fixability(Enum):
    AUTO = "auto"             # Agent can fix autonomously
    USER_CHOICE = "user"      # Needs user decision between options
    MANUAL = "manual"         # Requires human engineer


@dataclass
class DRCViolation:
    rule: str
    category: DRCCategory
    severity: DRCSeverity
    fixability: Fixability
    layer: str
    description: str
    count: int = 1
    location: Optional[Tuple[float, float]] = None
    auto_fix_strategy: Optional[str] = None
    user_options: Optional[List[str]] = None

    def to_dict(self):
        d = {
            "rule": self.rule, "category": self.category.value,
            "severity": self.severity.value, "fixability": self.fixability.value,
            "layer": self.layer, "description": self.description, "count": self.count,
        }
        if self.auto_fix_strategy:
            d["auto_fix_strategy"] = self.auto_fix_strategy
        if self.user_options:
            d["user_options"] = self.user_options
        return d


@dataclass
class DRCResult:
    success: bool                      # DRC ran successfully
    clean: bool                        # Zero violations
    total_violations: int
    critical_count: int
    major_count: int
    minor_count: int
    violations: List[DRCViolation]
    auto_fixable: List[DRCViolation]   # Can fix without user
    needs_user: List[DRCViolation]     # Needs user decision
    needs_manual: List[DRCViolation]   # Beyond autonomous capability
    fix_params: Dict[str, Any] = field(default_factory=dict)
    user_escalation: Optional[Dict] = None
    raw_log: str = ""

    def to_dict(self):
        return {
            "success": self.success, "clean": self.clean,
            "total_violations": self.total_violations,
            "critical": self.critical_count, "major": self.major_count,
            "minor": self.minor_count,
            "violations": [v.to_dict() for v in self.violations[:20]],
            "auto_fixable_count": len(self.auto_fixable),
            "needs_user_count": len(self.needs_user),
            "needs_manual_count": len(self.needs_manual),
            "fix_params": self.fix_params,
            "user_escalation": self.user_escalation,
        }


# Sky130 DRC rules and how to handle each
SKY130_DRC_RULES = {
    # rule_pattern → (category, severity, fixability, auto_fix, user_options)
    "spacing": (DRCCategory.SPACING, DRCSeverity.MAJOR, Fixability.AUTO,
                "increase_routing_spacing", None),
    "width": (DRCCategory.WIDTH, DRCSeverity.MAJOR, Fixability.AUTO,
              "widen_wire", None),
    "enclosure": (DRCCategory.ENCLOSURE, DRCSeverity.CRITICAL, Fixability.AUTO,
                  "fix_via_enclosure", None),
    "overlap": (DRCCategory.OVERLAP, DRCSeverity.CRITICAL, Fixability.AUTO,
                "reroute_overlap", None),
    "antenna": (DRCCategory.ANTENNA, DRCSeverity.MAJOR, Fixability.AUTO,
                "insert_antenna_diode", None),
    "density_over": (DRCCategory.DENSITY, DRCSeverity.MINOR, Fixability.AUTO,
                     "add_fill_metal", None),
    "density_under": (DRCCategory.DENSITY, DRCSeverity.MINOR, Fixability.AUTO,
                      "add_fill_metal", None),
    "nwell": (DRCCategory.WELL, DRCSeverity.CRITICAL, Fixability.MANUAL,
              None, None),
    "pwell": (DRCCategory.WELL, DRCSeverity.CRITICAL, Fixability.MANUAL,
              None, None),
}


class DRCAgent:
    """
    Runs DRC and classifies results for autonomous/user-guided fixing.
    
    Usage:
        agent = DRCAgent()
        result = agent.run_drc(def_path, design_name)
        
        if result.auto_fixable:
            # Apply fixes automatically
            healer.apply_drc_fixes(result.fix_params)
        
        if result.needs_user:
            # Present options to user
            show_user(result.user_escalation)
    """

    def __init__(self, docker_image: str = "efabless/openlane:latest",
                 pdk_path: Optional[str] = None, verbose: bool = True):
        self.docker_image = docker_image
        self.pdk_path = pdk_path or os.environ.get("PDK_ROOT", "/pdk")
        self.verbose = verbose

    def run_drc(self, def_path: str, design_name: str,
                gds_path: Optional[str] = None) -> DRCResult:
        """
        Run DRC on a placed & routed design.
        
        Tries OpenROAD inline DRC first, then Magic if available.
        """
        violations = []
        raw_log = ""

        # Method 1: Parse DRC from OpenROAD routing log (already in DEF)
        log_path = Path(def_path).parent / "flow.log"
        if log_path.exists():
            openroad_viols = self._parse_openroad_drc(log_path.read_text())
            violations.extend(openroad_viols)
            raw_log += f"[OpenROAD] Found {len(openroad_viols)} violations\n"

        # Method 2: Run Magic DRC if GDS exists
        if gds_path and Path(gds_path).exists():
            magic_viols, magic_log = self._run_magic_drc(gds_path, design_name)
            violations.extend(magic_viols)
            raw_log += magic_log

        # Classify violations
        auto_fixable = [v for v in violations if v.fixability == Fixability.AUTO]
        needs_user = [v for v in violations if v.fixability == Fixability.USER_CHOICE]
        needs_manual = [v for v in violations if v.fixability == Fixability.MANUAL]

        # Generate auto-fix parameters
        fix_params = self._generate_fix_params(auto_fixable)

        # Generate user escalation if needed
        user_escalation = None
        if needs_user:
            user_escalation = self._generate_user_escalation(needs_user, violations)

        critical = sum(1 for v in violations if v.severity == DRCSeverity.CRITICAL)
        major = sum(1 for v in violations if v.severity == DRCSeverity.MAJOR)
        minor = sum(1 for v in violations if v.severity == DRCSeverity.MINOR)

        result = DRCResult(
            success=True,
            clean=len(violations) == 0,
            total_violations=len(violations),
            critical_count=critical,
            major_count=major,
            minor_count=minor,
            violations=violations,
            auto_fixable=auto_fixable,
            needs_user=needs_user,
            needs_manual=needs_manual,
            fix_params=fix_params,
            user_escalation=user_escalation,
            raw_log=raw_log,
        )

        if self.verbose:
            status = "CLEAN ✅" if result.clean else f"{len(violations)} violations"
            print(f"     DRC: {status} "
                  f"(auto-fix: {len(auto_fixable)}, user: {len(needs_user)}, "
                  f"manual: {len(needs_manual)})")

        return result

    def _parse_openroad_drc(self, log_text: str) -> List[DRCViolation]:
        """Parse DRC violations from OpenROAD log output."""
        violations = []
        
        # OpenROAD DRC patterns
        patterns = [
            # "Number of DRC violations: 5"
            (r"(?:DRC|drc)\s*violation[s]?\s*[:=]\s*(\d+)", None),
            # Specific violations like "Short on met1"
            (r"(Short)\s+on\s+(\w+)", DRCCategory.OVERLAP),
            # "Spacing violation on met2"  
            (r"(Spacing)\s+violation\s+on\s+(\w+)", DRCCategory.SPACING),
            # "Metal width violation"
            (r"(Width)\s+violation\s+on\s+(\w+)", DRCCategory.WIDTH),
            # "Antenna violation on net X"
            (r"(Antenna)\s+(?:violation|ratio)\s+(?:on\s+)?(\w+)", DRCCategory.ANTENNA),
            # GRT overflow
            (r"(GRT)\s+overflow\s*[:=]?\s*(\d+)", DRCCategory.OTHER),
        ]

        for line in log_text.split("\n"):
            for pattern, cat in patterns:
                match = re.search(pattern, line, re.IGNORECASE)
                if match and cat:
                    rule_name = match.group(1).lower()
                    layer = match.group(2) if match.lastindex >= 2 else "unknown"
                    
                    rule_info = SKY130_DRC_RULES.get(rule_name, 
                        (cat, DRCSeverity.MAJOR, Fixability.AUTO, "generic_reroute", None))
                    
                    violations.append(DRCViolation(
                        rule=rule_name,
                        category=rule_info[0],
                        severity=rule_info[1],
                        fixability=rule_info[2],
                        layer=layer,
                        description=line.strip(),
                        auto_fix_strategy=rule_info[3],
                        user_options=rule_info[4],
                    ))

        # Also count bulk DRC number
        bulk_match = re.search(r"Number\s+of\s+DRC\s+violations?\s*[:=]\s*(\d+)", 
                               log_text, re.IGNORECASE)
        if bulk_match:
            total = int(bulk_match.group(1))
            if total > 0 and not violations:
                # Got a count but couldn't parse individual violations
                violations.append(DRCViolation(
                    rule="unclassified",
                    category=DRCCategory.OTHER,
                    severity=DRCSeverity.MAJOR,
                    fixability=Fixability.AUTO,
                    layer="unknown",
                    description=f"{total} unclassified DRC violations",
                    count=total,
                    auto_fix_strategy="increase_routing_effort",
                ))

        return violations

    def _run_magic_drc(self, gds_path: str, design_name: str
                       ) -> Tuple[List[DRCViolation], str]:
        """Run Magic DRC on GDS file."""
        violations = []
        
        tcl_script = f"""
gds read {gds_path}
load {design_name}
select top cell
drc check
set drc_count [drc find total]
puts "MAGIC_DRC_TOTAL: $drc_count"
drc listall why
quit
"""
        try:
            result = subprocess.run(
                ["docker", "run", "--rm",
                 "-v", f"{Path(gds_path).parent}:/work",
                 "-v", f"{self.pdk_path}:/pdk",
                 self.docker_image,
                 "magic", "-dnull", "-noconsole", "-T", 
                 "/tmp/pdk/sky130A/libs.tech/magic/sky130A.tech",
                 "-rcfile", "/tmp/pdk/sky130A/libs.tech/magic/sky130A.magicrc"],
                input=tcl_script,
                capture_output=True, text=True, timeout=120,
            )
            
            log = result.stdout + result.stderr
            
            # Parse Magic output
            for line in log.split("\n"):
                # Magic format: "Metal1 spacing < 0.14um (2 violations)"
                match = re.search(
                    r"(\w+)\s+(spacing|width|enclosure|overlap|antenna)"
                    r".*?(\d+)\s+violation", line, re.IGNORECASE)
                if match:
                    layer = match.group(1).lower()
                    rule_type = match.group(2).lower()
                    count = int(match.group(3))
                    
                    rule_info = SKY130_DRC_RULES.get(rule_type,
                        (DRCCategory.OTHER, DRCSeverity.MAJOR, 
                         Fixability.AUTO, "generic_reroute", None))
                    
                    violations.append(DRCViolation(
                        rule=f"{layer}.{rule_type}",
                        category=rule_info[0],
                        severity=rule_info[1],
                        fixability=rule_info[2],
                        layer=layer,
                        description=line.strip(),
                        count=count,
                        auto_fix_strategy=rule_info[3],
                    ))
            
            return violations, f"[Magic DRC] {log[:500]}\n"
            
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            logger.warning(f"Magic DRC failed: {e}")
            # Return a sentinel so clean=False (we don't know if it's actually clean)
            timeout_viol = DRCViolation(
                rule="magic.timeout",
                category=DRCCategory.OTHER,
                severity=DRCSeverity.MINOR,
                fixability=Fixability.MANUAL,
                layer="tool",
                description=f"Magic DRC timed out ({e}). DRC status unknown.",
                count=0,
                auto_fix_strategy=None,
            )
            return [timeout_viol], f"[Magic DRC] Timed out: {e}\n"

    def _generate_fix_params(self, auto_fixable: List[DRCViolation]) -> Dict:
        """Generate OpenROAD parameters to fix auto-fixable violations."""
        params = {}
        
        strategies = set(v.auto_fix_strategy for v in auto_fixable if v.auto_fix_strategy)
        
        if "increase_routing_spacing" in strategies or "widen_wire" in strategies:
            params["routing_effort"] = "high"
            params["min_routing_layer"] = "met2"  # Avoid li1 congestion
        
        if "insert_antenna_diode" in strategies:
            params["antenna_check"] = True
            params["antenna_diode_cell"] = "sky130_fd_sc_hd__diode_2"
        
        if "reroute_overlap" in strategies:
            params["detailed_route_iterations"] = 10
        
        if "add_fill_metal" in strategies:
            params["add_fill"] = True
        
        if "fix_via_enclosure" in strategies:
            params["via_optimization"] = True
        
        if "increase_routing_effort" in strategies:
            params["routing_effort"] = "high"
            params["detailed_route_iterations"] = 10
        
        return params

    def _generate_user_escalation(self, needs_user: List[DRCViolation],
                                   all_violations: List[DRCViolation]) -> Dict:
        """Generate user-facing escalation with options."""
        critical = [v for v in needs_user if v.severity == DRCSeverity.CRITICAL]
        
        return {
            "message": f"DRC found {len(all_violations)} violations, "
                       f"{len(needs_user)} need your input",
            "critical_violations": [v.to_dict() for v in critical],
            "options": [
                {
                    "id": "reroute_aggressive",
                    "label": "Re-route with aggressive settings (may increase runtime 3x)",
                    "impact": "Fixes most spacing/width violations",
                },
                {
                    "id": "increase_area",
                    "label": "Increase die area 20% and re-run P&R",
                    "impact": "More routing resources, likely fixes congestion DRC",
                },
                {
                    "id": "accept_minor",
                    "label": "Accept minor violations, fix critical only",
                    "impact": "Faster, but may have yield impact",
                },
                {
                    "id": "manual_review",
                    "label": "Export for manual review in KLayout",
                    "impact": "You fix it — full control",
                },
            ],
        }
