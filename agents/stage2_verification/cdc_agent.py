"""
═══════════════════════════════════════════════════════════════════════════
CDC AGENT — TAPEOUT AI STAGE 2
═══════════════════════════════════════════════════════════════════════════
Detect clock domain crossings, classify signals, generate synchronizers.
Uses foundation AST + AI classification.

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════
"""

from typing import Dict, List, Optional
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
import subprocess, re, os, sys, logging

# ── Shared utilities ──
from shared.config import (
    get_ai_client, AI_MODEL, AI_TOKENS_SHORT,
    extract_json_from_response,
)

# ── Foundation ──
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from foundation.foundation_orchestrator import build_foundation

logger = logging.getLogger("tapeout_ai.cdc")


class SignalType(Enum):
    CONTROL = "control"; PULSE = "pulse"; COUNTER = "counter"
    DATA_BUS = "data_bus"; RESET = "reset"; CLOCK = "clock"; UNKNOWN = "unknown"

class RiskLevel(Enum):
    CRITICAL = "critical"; HIGH = "high"; MEDIUM = "medium"; LOW = "low"

@dataclass
class CDCCrossing:
    signal: str
    width: int
    from_domain: str
    to_domain: str
    signal_type: SignalType
    risk_level: RiskLevel
    confidence: float
    method: str
    fanout: int = 0
    drivers: List[str] = field(default_factory=list)
    readers: List[str] = field(default_factory=list)
    fix_code: str = ""

@dataclass
class CDCResult:
    crossings: List[CDCCrossing] = field(default_factory=list)
    from_foundation: int = 0
    from_verilator: int = 0
    fixes_generated: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0


class SignalClassifier:
    def __init__(self, ai_client=None):
        self.ai_client = ai_client

    def classify(self, name: str, width: int, sig=None):
        stype, conf = self._pattern(name, width)
        if conf >= 0.75:
            return stype, conf, 'pattern'
        if self.ai_client and sig:
            ai = self._ai(name, width, sig)
            if ai: return ai
        return stype, conf, 'pattern_fallback'

    def _pattern(self, name, width):
        n = name.lower()
        if 'clk' in n or 'clock' in n: return SignalType.CLOCK, 0.99
        if 'rst' in n or 'reset' in n: return SignalType.RESET, 0.98
        if width == 1:
            if any(k in n for k in ('enable','en','valid','ready','ack','req','done','busy','start','sel','we','re','oe')):
                return SignalType.CONTROL, 0.92
            if any(k in n for k in ('pulse','strobe','irq','trigger','tick')):
                return SignalType.PULSE, 0.95
            return SignalType.CONTROL, 0.65
        else:
            if any(k in n for k in ('cnt','count','ptr','pointer','addr','index','offset','phase')):
                return SignalType.COUNTER, 0.90
            if any(k in n for k in ('data','bus','word','fifo','payload','dout','din','rdata','wdata')):
                return SignalType.DATA_BUS, 0.75
            return SignalType.UNKNOWN, 0.50

    def _ai(self, name, width, sig):
        try:
            drv = getattr(sig, 'drivers', []) or []
            rdr = getattr(sig, 'readers', []) or []
            fo = getattr(sig, 'fanout', 0)
            resp = self.ai_client.messages.create(
                model=AI_MODEL, max_tokens=AI_TOKENS_SHORT,
                messages=[{"role":"user","content":
                    f"Classify CDC signal for synchronizer.\n"
                    f"Signal: {name}, Width: {width}, Fanout: {fo}, "
                    f"Drivers: {drv[:3]}, Readers: {rdr[:3]}\n"
                    f"Return ONLY JSON: {{\"signal_type\":\"control|pulse|counter|data_bus|reset\",\"confidence\":0.9}}"}])
            data = extract_json_from_response(resp.content[0].text)
            if data:
                tmap = {'control':SignalType.CONTROL,'pulse':SignalType.PULSE,
                        'counter':SignalType.COUNTER,'data_bus':SignalType.DATA_BUS,
                        'reset':SignalType.RESET,'clock':SignalType.CLOCK}
                return (tmap.get(data.get('signal_type',''), SignalType.UNKNOWN),
                        float(data.get('confidence', 0.85)), 'ai')
        except Exception as e:
            logger.debug(f"AI CDC classification failed: {e}")
        return None


class SyncGenerator:
    def generate(self, c: CDCCrossing) -> str:
        fn = {SignalType.CONTROL: self._two_ff, SignalType.PULSE: self._pulse,
              SignalType.COUNTER: self._gray, SignalType.DATA_BUS: self._handshake,
              SignalType.RESET: self._reset}.get(c.signal_type, self._two_ff)
        return fn(c)

    def _two_ff(self, c):
        return (f"// 2FF Synchronizer: {c.signal} ({c.from_domain}->{c.to_domain})\n"
                f"reg {c.signal}_sync1, {c.signal}_sync2;\n"
                f"always @(posedge {c.to_domain}) begin\n"
                f"    {c.signal}_sync1 <= {c.signal};\n"
                f"    {c.signal}_sync2 <= {c.signal}_sync1;\nend\n"
                f"// Use {c.signal}_sync2 in {c.to_domain} domain\n")

    def _pulse(self, c):
        return (f"// Pulse Synchronizer: {c.signal}\n"
                f"reg {c.signal}_toggle, {c.signal}_s1, {c.signal}_s2, {c.signal}_s3;\n"
                f"always @(posedge {c.from_domain})\n"
                f"    if ({c.signal}) {c.signal}_toggle <= ~{c.signal}_toggle;\n"
                f"always @(posedge {c.to_domain}) begin\n"
                f"    {c.signal}_s1 <= {c.signal}_toggle;\n"
                f"    {c.signal}_s2 <= {c.signal}_s1;\n"
                f"    {c.signal}_s3 <= {c.signal}_s2;\nend\n"
                f"wire {c.signal}_synced = {c.signal}_s2 ^ {c.signal}_s3;\n")

    def _gray(self, c):
        w = c.width
        return (f"// Gray Code Synchronizer: {c.signal}[{w-1}:0]\n"
                f"function [{w-1}:0] bin2gray_{c.signal}(input [{w-1}:0] b);\n"
                f"    bin2gray_{c.signal} = b ^ (b >> 1);\nendfunction\n"
                f"function [{w-1}:0] gray2bin_{c.signal}(input [{w-1}:0] g);\n"
                f"    integer i; for(i=0;i<{w};i=i+1) gray2bin_{c.signal}[i] = ^(g>>i);\nendfunction\n"
                f"reg [{w-1}:0] {c.signal}_gray, {c.signal}_g1, {c.signal}_g2;\n"
                f"always @(posedge {c.from_domain}) {c.signal}_gray <= bin2gray_{c.signal}({c.signal});\n"
                f"always @(posedge {c.to_domain}) begin\n"
                f"    {c.signal}_g1 <= {c.signal}_gray;\n"
                f"    {c.signal}_g2 <= {c.signal}_g1;\nend\n"
                f"wire [{w-1}:0] {c.signal}_synced = gray2bin_{c.signal}({c.signal}_g2);\n")

    def _handshake(self, c):
        w = c.width
        return (f"// Handshake Synchronizer: {c.signal}[{w-1}:0]\n"
                f"reg [{w-1}:0] {c.signal}_hold;\n"
                f"reg {c.signal}_req, {c.signal}_ack_s1, {c.signal}_ack_s2;\n"
                f"always @(posedge {c.from_domain}) begin\n"
                f"    if ({c.signal}_update && !{c.signal}_req) begin\n"
                f"        {c.signal}_hold <= {c.signal}; {c.signal}_req <= 1'b1;\n"
                f"    end else if ({c.signal}_ack_s2) {c.signal}_req <= 1'b0;\n"
                f"    {c.signal}_ack_s1 <= {c.signal}_ack; {c.signal}_ack_s2 <= {c.signal}_ack_s1;\nend\n"
                f"reg {c.signal}_req_s1, {c.signal}_req_s2, {c.signal}_ack;\n"
                f"reg [{w-1}:0] {c.signal}_synced;\n"
                f"always @(posedge {c.to_domain}) begin\n"
                f"    {c.signal}_req_s1 <= {c.signal}_req; {c.signal}_req_s2 <= {c.signal}_req_s1;\n"
                f"    if ({c.signal}_req_s2 && !{c.signal}_ack) begin\n"
                f"        {c.signal}_synced <= {c.signal}_hold; {c.signal}_ack <= 1'b1;\n"
                f"    end else if (!{c.signal}_req_s2) {c.signal}_ack <= 1'b0;\nend\n")

    def _reset(self, c):
        return (f"// Async Reset Synchronizer: {c.signal} -> {c.to_domain}\n"
                f"reg {c.signal}_s1, {c.signal}_s2;\n"
                f"always @(posedge {c.to_domain} or posedge {c.signal}) begin\n"
                f"    if ({c.signal}) begin {c.signal}_s1<=1'b1; {c.signal}_s2<=1'b1; end\n"
                f"    else begin {c.signal}_s1<=1'b0; {c.signal}_s2<={c.signal}_s1; end\nend\n")


class ClockDomainEnhancer:
    def enhance(self, unified_db):
        raw_db = unified_db.enriched.db
        enhanced = 0
        for mod_name, raw_mod in raw_db.modules.items():
            for ab in raw_mod.always_blocks:
                clock = self._extract_clock(ab.sensitivity_list)
                if clock:
                    for sig_name in ab.signals_assigned:
                        sig = unified_db.get_signal(sig_name)
                        if sig and not getattr(sig, 'clock_domain', None):
                            sig.clock_domain = clock
                            enhanced += 1
        return enhanced

    def _extract_clock(self, sens_list):
        for item in sens_list:
            low = item.lower()
            if 'rst' in low or 'reset' in low: continue
            if 'clk' in low or 'clock' in low: return item
        non_rst = [s for s in sens_list if 'rst' not in s.lower() and 'reset' not in s.lower()]
        return non_rst[0] if len(non_rst) == 1 else None


class UltimateCDCAgent:
    def __init__(self, verbose=True):
        self.verbose = verbose
        self.ai_client = get_ai_client()
        self.classifier = SignalClassifier(self.ai_client)
        self.generator = SyncGenerator()
        self.enhancer = ClockDomainEnhancer()

    def detect_and_fix(self, design_path: Path, unified_db=None) -> CDCResult:
        if self.verbose:
            print("      🔍 CDC: detecting crossings...", end=" ", flush=True)
        if unified_db is None:
            unified_db = build_foundation(design_path, run_tools=False, verbose=False)
        self.enhancer.enhance(unified_db)
        f_cdcs = unified_db.get_cdc_crossings()
        v_cdcs = self._verilator(design_path)
        merged = {c['signal']: c for c in f_cdcs}
        for c in v_cdcs:
            if c['signal'] not in merged: merged[c['signal']] = c
        all_c = list(merged.values())
        if not all_c:
            if self.verbose: print("✅ no violations")
            return CDCResult()
        classified = [self._classify_fix(c, unified_db) for c in all_c]
        cr = sum(1 for c in classified if c.risk_level==RiskLevel.CRITICAL)
        hi = sum(1 for c in classified if c.risk_level==RiskLevel.HIGH)
        md = sum(1 for c in classified if c.risk_level==RiskLevel.MEDIUM)
        lo = sum(1 for c in classified if c.risk_level==RiskLevel.LOW)
        fx = sum(1 for c in classified if c.fix_code)
        if self.verbose:
            print(f"found {len(classified)} ({cr}C/{hi}H/{md}M/{lo}L), {fx} fixes")
        return CDCResult(crossings=classified, from_foundation=len(f_cdcs),
                         from_verilator=len(v_cdcs), fixes_generated=fx,
                         critical=cr, high=hi, medium=md, low=lo)

    def _verilator(self, path):
        try:
            r = subprocess.run(["verilator","--lint-only","-Wall",str(path)],
                               capture_output=True, text=True, timeout=30)
            cdcs = []
            for line in r.stderr.split('\n'):
                if 'CDC' in line.upper() or 'UNOPT' in line:
                    m = re.search(r"'(\w+)'", line)
                    if m: cdcs.append({'signal':m.group(1),'from_domain':'unknown','to_domain':'unknown'})
            return cdcs
        except Exception:
            return []

    def _classify_fix(self, cdict, unified_db):
        name = cdict['signal']
        sig = unified_db.get_signal(name)
        w = getattr(sig, 'width', 1) if sig else 1
        fo = getattr(sig, 'fanout', 0) if sig else 0
        drv = getattr(sig, 'drivers', []) if sig else []
        rdr = getattr(sig, 'readers', []) if sig else []
        fd = cdict.get('from_domain', (getattr(sig, 'clock_domain', None) if sig else None) or 'unknown')
        td = cdict.get('to_domain', 'unknown')
        st, conf, method = self.classifier.classify(name, w, sig)
        if fo > 10 or (w > 1 and st not in (SignalType.COUNTER,)):
            risk = RiskLevel.CRITICAL
        elif st == SignalType.RESET: risk = RiskLevel.HIGH
        elif st == SignalType.CONTROL and w == 1: risk = RiskLevel.MEDIUM
        else: risk = RiskLevel.LOW
        c = CDCCrossing(signal=name, width=w, from_domain=fd, to_domain=td,
                        signal_type=st, risk_level=risk, confidence=conf,
                        method=method, fanout=fo, drivers=drv, readers=rdr)
        if fd != 'unknown' and td != 'unknown':
            c.fix_code = self.generator.generate(c)
        return c
