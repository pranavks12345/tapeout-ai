"""
═══════════════════════════════════════════════════════════════════════════
SIMULATION AGENT — TAPEOUT AI STAGE 2
═══════════════════════════════════════════════════════════════════════════
Runs iverilog, parses VCD, enriches foundation with REAL runtime data.
Computes 6-dimensional coverage from VCD + foundation.

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════
"""

from typing import Dict, List, Optional, Set, Tuple
from pathlib import Path
from dataclasses import dataclass, field
import subprocess, tempfile, time, re, os, sys, shutil, logging

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from foundation.foundation_orchestrator import build_foundation
from foundation.vcd_parser import parse_vcd, VCDAnalysis, SignalActivity

logger = logging.getLogger("tapeout_ai.simulation")


# ═══════════════════════════════════════════════════════════════════════════
# DATA STRUCTURES
# ═══════════════════════════════════════════════════════════════════════════

@dataclass
class FSMCoverageData:
    """Real FSM state coverage from VCD binary decode."""
    state_variable: str
    total_states: int
    states_visited: Set[str] = field(default_factory=set)
    states_defined: List[str] = field(default_factory=list)
    states_missed: List[str] = field(default_factory=list)
    transitions_seen: List[Tuple[str, str]] = field(default_factory=list)
    total_transitions_defined: int = 0
    transitions_missed: List[Tuple[int, int]] = field(default_factory=list)

    @property
    def state_coverage(self) -> float:
        return len(self.states_visited) / self.total_states if self.total_states > 0 else 0.0

    @property
    def transition_coverage(self) -> float:
        if self.total_transitions_defined == 0:
            return 0.0
        return min(1.0, len(set(self.transitions_seen)) / self.total_transitions_defined)


@dataclass
class CoverageData:
    """6-dimensional coverage from enriched foundation."""
    signal_toggle: float = 0.0
    signals_total: int = 0
    signals_toggled: int = 0
    untoggled: List[str] = field(default_factory=list)
    low_toggle: List[Tuple[str, int]] = field(default_factory=list)
    line_coverage: float = 0.0
    lines_total: int = 0
    lines_covered: int = 0
    fsm_data: List[FSMCoverageData] = field(default_factory=list)
    fsm_state_coverage: Optional[float] = None
    fsm_transition_coverage: Optional[float] = None
    path_coverage: Optional[float] = None
    paths_total: int = 0
    paths_covered: int = 0
    uncovered_paths: List[str] = field(default_factory=list)
    branch_coverage: Optional[float] = None
    branches_total: int = 0
    branches_covered: int = 0
    total_power_mw: float = 0.0
    overall: float = 0.0

    def compute_overall(self):
        weights = []
        if self.signals_total > 0:
            weights.append((self.signal_toggle, 0.25))
        if self.lines_total > 0:
            weights.append((self.line_coverage, 0.25))
        else:
            weights.append((self.signal_toggle, 0.25))
        if self.fsm_state_coverage is not None:
            weights.append((self.fsm_state_coverage, 0.20))
        else:
            weights.append((self.line_coverage if self.lines_total > 0 else self.signal_toggle, 0.20))
        if self.path_coverage is not None:
            weights.append((self.path_coverage, 0.15))
        else:
            weights.append((self.signal_toggle, 0.15))
        if self.branch_coverage is not None:
            weights.append((self.branch_coverage, 0.15))
        else:
            weights.append((self.signal_toggle, 0.15))
        self.overall = min(1.0, sum(v * w for v, w in weights))


@dataclass
class SimulationResult:
    success: bool = False
    compile_ok: bool = False
    stdout: str = ""
    stderr: str = ""
    runtime_seconds: float = 0.0
    tests_total: int = 0
    tests_passed: int = 0
    tests_failed: int = 0
    vcd_file: Optional[Path] = None
    vcd_analysis: Optional[VCDAnalysis] = None
    coverage: Optional[CoverageData] = None
    foundation_db: object = None
    errors: List[str] = field(default_factory=list)


# ═══════════════════════════════════════════════════════════════════════════
# TEST OUTPUT PARSER
# ═══════════════════════════════════════════════════════════════════════════

class SmartTestParser:
    def parse(self, output: str) -> Tuple[int, int, int]:
        """Returns (total, passed, failed)."""
        m = re.search(r'PASS[:\s]+(\d+).*?FAIL[:\s]+(\d+)', output, re.I)
        if m: return int(m.group(1))+int(m.group(2)), int(m.group(1)), int(m.group(2))
        m = re.search(r'(\d+)\s+tests?,\s+(\d+)\s+passed', output, re.I)
        if m: return int(m.group(1)), int(m.group(2)), int(m.group(1))-int(m.group(2))
        m = re.search(r'(\d+)\s*/\s*(\d+)\s+(?:tests?\s+)?passed', output, re.I)
        if m: return int(m.group(2)), int(m.group(1)), int(m.group(2))-int(m.group(1))
        p = len(re.findall(r'\bPASS\b', output))
        f = len(re.findall(r'\bFAIL\b', output))
        if p + f > 0: return p+f, p, f
        errs = len(re.findall(r'\bERROR\b', output, re.I))
        if errs > 0: return errs, 0, errs
        return 0, 0, 0


# ═══════════════════════════════════════════════════════════════════════════
# SIMULATION AGENT
# ═══════════════════════════════════════════════════════════════════════════

class UltimateSimulationAgent:

    def __init__(self, verbose=True):
        self.verbose = verbose
        self.parser = SmartTestParser()

    def run(self, design_path: Path, testbench_path: Path,
            unified_db=None, timeout: int = 30) -> SimulationResult:
        if self.verbose:
            print("      🔬 Sim:", end=" ", flush=True)
        t0 = time.time()

        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            vvp = tmpdir / "sim.vvp"

            # Compile (try -g2005 first, fallback to -g2012)
            comp = self._compile(design_path, testbench_path, vvp, timeout)
            if comp is None:
                return self._fail("iverilog not found", t0)
            if comp.returncode != 0:
                # Retry with -g2012
                comp = self._compile(design_path, testbench_path, vvp, timeout, gen="2012")
            if comp.returncode != 0:
                if self.verbose: print("❌ compile")
                return SimulationResult(
                    compile_ok=False, stdout=comp.stdout, stderr=comp.stderr,
                    runtime_seconds=time.time()-t0,
                    errors=[l.strip() for l in comp.stderr.split('\n') if l.strip()])

            # Run
            try:
                run = subprocess.run(
                    ["vvp", str(vvp)], capture_output=True, text=True,
                    timeout=timeout, cwd=str(tmpdir))
            except subprocess.TimeoutExpired:
                if self.verbose: print("⏰")
                return SimulationResult(compile_ok=True, stderr="timeout",
                    runtime_seconds=time.time()-t0, errors=["Simulation timeout"])

            total, passed, failed = self.parser.parse(run.stdout)

            # Find + persist VCD
            vcd_path = self._find_vcd(tmpdir)
            persistent_vcd = None
            vcd_analysis = None
            if vcd_path:
                persistent_vcd = Path(tempfile.gettempdir()) / f"rtl_sim_{int(time.time()*1000)}.vcd"
                shutil.copy(vcd_path, persistent_vcd)
                try:
                    vcd_analysis = parse_vcd(persistent_vcd, verbose=False)
                except Exception:
                    pass

            # Enrich + coverage
            coverage = None
            if unified_db:
                if vcd_analysis:
                    self._enrich(unified_db, vcd_analysis)
                coverage = self._compute_coverage(unified_db, vcd_analysis)

            runtime = time.time() - t0
            if self.verbose:
                st = "✅" if run.returncode == 0 else "⚠️"
                cov_str = f" cov={coverage.overall:.0%}" if coverage else ""
                print(f"{st} ({runtime:.1f}s, {passed}P/{failed}F{cov_str})")

            return SimulationResult(
                success=(run.returncode == 0), compile_ok=True,
                stdout=run.stdout, stderr=run.stderr, runtime_seconds=runtime,
                tests_total=total, tests_passed=passed, tests_failed=failed,
                vcd_file=persistent_vcd, vcd_analysis=vcd_analysis,
                coverage=coverage, foundation_db=unified_db)

    def _compile(self, design, tb, vvp, timeout, gen="2005"):
        try:
            return subprocess.run(
                ["iverilog", f"-g{gen}", "-o", str(vvp), str(design), str(tb)],
                capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError:
            return None
        except subprocess.TimeoutExpired:
            return None

    def _find_vcd(self, tmpdir: Path) -> Optional[Path]:
        for name in ["dump.vcd", "test.vcd", "sim.vcd", "waveform.vcd"]:
            p = tmpdir / name
            if p.exists() and p.stat().st_size > 0:
                return p
        vcds = list(tmpdir.glob("*.vcd"))
        return vcds[0] if vcds else None

    def _enrich(self, unified_db, vcd_analysis: VCDAnalysis):
        """Map VCD signals to foundation — handles scope prefixes."""
        for vcd_name, act in vcd_analysis.signals.items():
            # Build candidate names: full, leaf, and intermediate scopes
            parts = vcd_name.split('.')
            candidates = [vcd_name]
            for i in range(1, len(parts)):
                candidates.append('.'.join(parts[i:]))
            candidates.append(parts[-1])

            for name in candidates:
                sig = unified_db.get_signal(name)
                if sig:
                    sig.toggle_count = act.toggle_count
                    sig.switching_activity = act.toggle_rate
                    sig.glitch_count = act.glitch_count
                    sig.average_value = act.average_value
                    break

    def _compute_coverage(self, unified_db, vcd_analysis: Optional[VCDAnalysis]) -> CoverageData:
        cov = CoverageData()
        all_sigs = unified_db.get_all_signals()

        # Signal toggle (exclude clock-only inputs that naturally don't appear in DUT scope)
        testable = [s for s in all_sigs if s.signal_type != 'input' or s.toggle_count > 0]
        toggled = [s for s in testable if s.toggle_count > 0]
        cov.signals_total = len(testable)
        cov.signals_toggled = len(toggled)
        cov.signal_toggle = min(1.0, len(toggled) / len(testable) if testable else 0)
        cov.untoggled = [s.name for s in testable if s.toggle_count == 0]
        cov.low_toggle = [(s.name, s.toggle_count) for s in all_sigs if 0 < s.toggle_count < 5]

        # Line coverage
        cov_drv = set(); tot_drv = set()
        for s in all_sigs:
            if s.drivers: tot_drv.update(s.drivers)
            if s.toggle_count > 0 and s.drivers: cov_drv.update(s.drivers)
        cov.lines_total = len(tot_drv)
        cov.lines_covered = len(cov_drv)
        cov.line_coverage = min(1.0, len(cov_drv) / len(tot_drv) if tot_drv else cov.signal_toggle)

        # FSM coverage (REAL from VCD values)
        cov.fsm_data = self._compute_fsm_coverage(unified_db, vcd_analysis)
        if cov.fsm_data:
            cov.fsm_state_coverage = min(1.0, sum(f.state_coverage for f in cov.fsm_data) / len(cov.fsm_data))
            cov.fsm_transition_coverage = min(1.0, sum(f.transition_coverage for f in cov.fsm_data) / len(cov.fsm_data))

        # Path coverage — fixed: no anonymous class hack
        paths = unified_db.get_critical_paths(20)
        cov.paths_total = len(paths)
        for p in paths:
            exercised = False
            for s in p.signal_chain:
                sig = unified_db.get_signal(s)
                if sig and getattr(sig, 'toggle_count', 0) > 0:
                    exercised = True
                    break
            if exercised:
                cov.paths_covered += 1
            else:
                cov.uncovered_paths.append(f"{p.startpoint} → {p.endpoint}")
        cov.path_coverage = min(1.0, cov.paths_covered / cov.paths_total) if cov.paths_total else None

        # Branch coverage
        cov.branches_total, cov.branches_covered = self._estimate_branch_coverage(unified_db)
        cov.branch_coverage = min(1.0, cov.branches_covered / cov.branches_total) if cov.branches_total else None

        # Power
        cov.total_power_mw = unified_db.get_total_power_estimate()

        cov.compute_overall()
        return cov

    def _compute_fsm_coverage(self, unified_db, vcd_analysis) -> List[FSMCoverageData]:
        result = []
        for fsm in unified_db.enriched.fsms:
            leaf = fsm.state_signal.rsplit('.', 1)[-1] if '.' in fsm.state_signal else fsm.state_signal
            fcd = FSMCoverageData(
                state_variable=leaf, total_states=fsm.num_states,
                states_defined=[str(s.value) for s in fsm.states],
                total_transitions_defined=len(fsm.transitions))

            if not vcd_analysis:
                result.append(fcd)
                continue

            # Find state signal in VCD (try all scope levels)
            vcd_act = None
            for vcd_name, act in vcd_analysis.signals.items():
                vcd_leaf = vcd_name.rsplit('.', 1)[-1] if '.' in vcd_name else vcd_name
                if vcd_leaf == leaf:
                    vcd_act = act
                    break

            if not vcd_act or not vcd_act.transitions:
                result.append(fcd)
                continue

            # Decode binary VCD values to integer state values
            prev_val = None
            for trans in vcd_act.transitions:
                try:
                    if trans.value in ('x', 'X', 'z', 'Z'):
                        continue
                    int_val = int(trans.value, 2)
                except (ValueError, TypeError):
                    continue
                fcd.states_visited.add(str(int_val))
                if prev_val is not None and prev_val != str(int_val):
                    fcd.transitions_seen.append((prev_val, str(int_val)))
                prev_val = str(int_val)

            fcd.states_missed = [s for s in fcd.states_defined if s not in fcd.states_visited]
            seen_set = set(fcd.transitions_seen)
            for t in fsm.transitions:
                if (str(t.from_state), str(t.to_state)) not in seen_set:
                    fcd.transitions_missed.append((t.from_state, t.to_state))

            result.append(fcd)
        return result

    def _estimate_branch_coverage(self, unified_db) -> Tuple[int, int]:
        total, covered = 0, 0
        for mod_name, raw_mod in unified_db.enriched.db.modules.items():
            for ab in raw_mod.always_blocks:
                cond_sigs = ab.signals_read
                total += max(len(cond_sigs), 1)
                for sig_name in cond_sigs:
                    sig = unified_db.get_signal(sig_name)
                    if sig and getattr(sig, 'toggle_count', 0) > 0:
                        covered += 1
        return total, covered

    def _fail(self, msg, t0):
        if self.verbose: print(f"❌ {msg}")
        return SimulationResult(stderr=msg, runtime_seconds=time.time()-t0, errors=[msg])
