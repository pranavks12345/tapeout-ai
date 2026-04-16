"""
TapeOut AI — Autonomous RTL Design Platform
Production Web Dashboard with Interactive Pipeline Control

Usage:  python3 dashboard.py [--port 8080]
"""

import json, os, sys, time, shutil, threading, tempfile, queue, io, re
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
from email.parser import BytesParser
from email.policy import default as default_policy

try:
    from shared.config import get_ai_client, AI_MODEL, AI_TOKENS_ANALYSIS
except ImportError:
    get_ai_client = lambda: None
    AI_MODEL = "claude-sonnet-4-20250514"
    AI_TOKENS_ANALYSIS = 2000

# ═══════════════════════════════════════════════════════════════
# STATE
# ═══════════════════════════════════════════════════════════════

state = {
    "status": "idle",
    "progress": [], "result": None,
    "decisions_pending": [], "decisions_resolved": {},
    "output_dir": "", "output_files": [],
    "upload_dir": "", "uploaded_files": [],
    "ai_chat": [], "wizard_step": 0, "user_context": "",
}
lock = threading.Lock()
decision_events = {}
decision_answer = {}

def update(**kw):
    with lock: state.update(kw)

def add_log(msg, stage="", status="running"):
    with lock: state["progress"].append({"msg": msg, "stage": stage, "status": status, "t": time.time()})

def classify_file(filename):
    name = filename.lower()
    if name.endswith(('.sdc', '.xdc', '.upf')): return "constraints"
    if name.endswith('.vcd'): return "vcd"
    if name.endswith(('.lib', '.lef')): return "lib"
    if any(kw in name for kw in ('_tb', 'testbench', '_test', 'tb_', 'test_')): return "testbench"
    if name.endswith(('.v', '.sv', '.vh')): return "rtl"
    return "other"

def ai_call(text, req_type="chat", context=""):
    try:
        client = get_ai_client()
        if not client: return {"error": "AI not available. Check ANTHROPIC_API_KEY."}
        systems = {
            "constraint": "You are an expert chip design engineer. Convert natural language constraints into SDC format. Output ONLY valid SDC commands.",
            "decision": "You are an expert chip design engineer advising on a pipeline decision. Recommend the BEST option. Be direct, 1-2 sentences.",
            "chat": "You are TapeOut AI, an autonomous chip design assistant. Answer concisely. Use **bold** for key terms.",
        }
        system = systems.get(req_type, systems["chat"])
        prompt = f"Pipeline results:\n{context}\n\nUser: {text}" if context and req_type == "chat" else text
        if req_type == "constraint": prompt = f"Convert to SDC:\n{text}"
        resp = client.messages.create(model=AI_MODEL, max_tokens=AI_TOKENS_ANALYSIS, system=system, messages=[{"role": "user", "content": prompt}])
        return {"response": resp.content[0].text, "type": req_type}
    except Exception as e:
        return {"error": str(e)}

def ai_analyze_decision(decision):
    opts = "\n".join(f"  [{o['id']}] {o['label']} — {o.get('impact','')}" for o in decision.get('options', []))
    text = f"Stage result:\n{decision.get('message','')}\n\nOPTIONS:\n{opts}\n\nWhich is best? 1-2 sentences."
    return ai_call(text, "decision").get("response", "")

def pipeline_decision_callback(decision):
    """Called at EVERY stage boundary. Pauses, shows to user, waits."""
    did = decision["id"]
    decision["ai_advice"] = ai_analyze_decision(decision)
    with lock: state["decisions_pending"].append(decision)
    add_log(f"[{decision.get('stage','?')}] Review: {decision.get('message','')}", decision.get('stage',''), "gate")
    update(status="review")
    evt = threading.Event()
    decision_events[did] = evt
    evt.wait()  # No timeout — waits until user responds
    choice = decision_answer.get(did, "continue")
    add_log(f"User decision: {choice}", decision.get('stage',''), "done")
    with lock: state["decisions_pending"] = [d for d in state["decisions_pending"] if d["id"] != did]
    update(status="running")
    return choice

class StreamCapture(io.TextIOBase):
    def __init__(self, original):
        self.original = original; self.buf = ""
        self._pats = [
            (re.compile(r'(foundation|pyverilog|ast pars)', re.I), "foundation"),
            (re.compile(r'(yosys|synthesis|synth)', re.I), "foundation"),
            (re.compile(r'(verilator|lint)', re.I), "foundation"),
            (re.compile(r'(stage.?1|healing|heal|designer|verifier|reasoner|healer|rtl.?heal)', re.I), "stage1"),
            (re.compile(r'(iteration.?\d)', re.I), "stage1"),
            (re.compile(r'(stage.?2|verification|cdc|synchronizer)', re.I), "stage2"),
            (re.compile(r'(testbench|test.?bench)', re.I), "stage2"),
            (re.compile(r'(simulation|iverilog|vcd)', re.I), "stage2"),
            (re.compile(r'(coverage)', re.I), "stage2"),
            (re.compile(r'(stage.?3|optimi[sz]|power.?opt|area.?opt|clock.?gat)', re.I), "stage3"),
            (re.compile(r'(timing|opensta|slack|wns)', re.I), "timing"),
            (re.compile(r'(physical|placement|routing|openroad|drc|lvs|gds|magic)', re.I), "stage4"),
        ]
        self._dn = re.compile(r'(complete|done|passed|success|✅)', re.I)
        self._er = re.compile(r'(error|failed|fatal|❌)', re.I)
        self._wn = re.compile(r'(warn|⚠|skip)', re.I)
    def write(self, text):
        if self.original: self.original.write(text)
        self.buf += text
        while '\n' in self.buf:
            line, self.buf = self.buf.split('\n', 1)
            msg = line.strip()
            if not msg or msg.startswith('═') or msg.startswith('─'): continue
            stage = ""
            for pat, stg in self._pats:
                if pat.search(msg): stage = stg; break
            status = "running"
            if self._dn.search(msg): status = "done"
            elif self._er.search(msg): status = "error"
            elif self._wn.search(msg): status = "warn"
            add_log(msg, stage, status)
        return len(text)
    def flush(self):
        if self.original: self.original.flush()
    def isatty(self): return False

def run_pipeline(config):
    update(status="running", progress=[], result=None, decisions_pending=[], decisions_resolved={}, output_files=[])
    add_log("Initializing pipeline...", "init", "running")
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout = StreamCapture(old_out); sys.stderr = StreamCapture(old_err)
    try:
        from orchestrator.pipeline_orchestrator import PipelineOrchestrator
        ud = state.get("upload_dir", "")
        if not ud or not Path(ud).exists():
            add_log("No upload directory", "error", "error"); update(status="error"); return
        vf = sorted(Path(ud).glob("*.v")) + sorted(Path(ud).glob("*.sv"))
        if not vf:
            add_log("No RTL files found", "error", "error"); update(status="error"); return
        inp = str(vf[0]) if len(vf) == 1 else ud
        freq = config.get("freq", 100); goal = config.get("goal", "balanced")
        sdc_files = sorted(Path(ud).glob("*.sdc")) + sorted(Path(ud).glob("*.xdc"))
        vcd_files = sorted(Path(ud).glob("*.vcd"))
        pw = goal in ("power", "balanced"); ar = goal in ("area", "balanced")
        add_log(f"Input: {Path(inp).name}, {freq}MHz, {goal}, {len(vf)} files", "init", "done")
        od = Path(config.get("output", "output")); od.mkdir(parents=True, exist_ok=True); update(output_dir=str(od))
        ai_sdc = config.get("ai_sdc", "")
        if ai_sdc and ud: (Path(ud) / "ai_constraints.sdc").write_text(ai_sdc)
        orch = PipelineOrchestrator(
            target_freq_mhz=freq, optimize_power=pw, optimize_area=ar, verbose=True,
            user_callback=pipeline_decision_callback,
            sdc_files=sdc_files, vcd_files=vcd_files,
            user_constraints=config.get("constraints", "") + "\n" + state.get("user_context", ""))
        add_log("Foundation: building design database...", "foundation", "running")
        result = orch.run(str(inp), output_dir=str(od))
        files = [{"name": f.name, "size": f.stat().st_size, "ext": f.suffix.lstrip(".")} for f in sorted(od.iterdir()) if f.is_file()]
        st = "complete" if result.success else "needs_attention"
        update(result=result.get_metrics() if hasattr(result, 'get_metrics') else {}, output_files=files, status=st)
        add_log(f"Pipeline {'complete' if result.success else 'finished with issues'}", "complete", "done" if result.success else "warn")
        try:
            from report_generator import generate_report
            generate_report(result, str(od / "report.html"))
        except Exception: pass
    except Exception as e:
        add_log(f"Error: {e}", "error", "error"); update(status="error")
        import traceback; traceback.print_exc(file=old_out)
    finally:
        sys.stdout = old_out; sys.stderr = old_err

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/api/status":
            with lock: self._json(state)
        elif p == "/api/files":
            od = state.get("output_dir", "")
            files = [{"name": f.name, "size": f.stat().st_size, "ext": f.suffix.lstrip(".")} for f in sorted(Path(od).iterdir()) if f.is_file()] if od and Path(od).exists() else []
            self._json({"files": files})
        elif p.startswith("/api/download/"):
            fn = p.replace("/api/download/", ""); fp = Path(state.get("output_dir", "")) / fn
            if fp.exists():
                self.send_response(200); self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{fn}"'); self.end_headers(); self.wfile.write(fp.read_bytes())
            else: self.send_error(404)
        elif p in ("/", "/index.html"): self._html(HTML)
        else: self.send_error(404)

    def do_POST(self):
        p = urlparse(self.path).path
        if p == "/api/upload": self._handle_upload()
        elif p == "/api/wizard":
            body = self._body(); step = state.get("wizard_step", 0); resp = body.get("response", "").strip()
            if step == 1: update(wizard_step=2)
            elif step == 2:
                if resp and resp.lower() not in ('skip', 'no', 'none'):
                    sdc = ai_call(resp, "constraint")
                    if sdc.get("response"): update(config={**state.get("config",{}), "ai_sdc": sdc["response"]})
                    with lock: state["user_context"] += "\n" + resp
                update(wizard_step=3)
            elif step == 3:
                if resp and resp.lower() not in ('skip', 'no', 'none'):
                    with lock: state["user_context"] += "\n" + resp
                update(wizard_step=4)
            elif step == 4: update(wizard_step=5)
            self._json({"wizard_step": state.get("wizard_step", 0), "ready": state.get("wizard_step", 0) >= 5})
        elif p == "/api/run":
            body = self._body()
            body["constraints"] = body.get("constraints", "") + "\n" + state.get("user_context", "")
            threading.Thread(target=run_pipeline, args=(body,), daemon=True).start()
            self._json({"started": True})
        elif p == "/api/decide":
            body = self._body(); did = body.get("decision_id", ""); choice = body.get("choice", "")
            feedback = body.get("feedback", "")
            if did and choice:
                if choice == "retry" and feedback:
                    with lock: state["user_context"] += "\n" + feedback
                decision_answer[did] = choice
                with lock: state["decisions_resolved"][did] = choice
                if did in decision_events: decision_events[did].set()
                self._json({"ok": True})
            else: self._json({"error": "need decision_id and choice"}, 400)
        elif p == "/api/ai":
            body = self._body(); text = body.get("text", "")
            # If in review, chat can also make decisions
            if state.get("status") == "review" and state.get("decisions_pending"):
                tl = text.lower().strip(); pending = state["decisions_pending"]
                if pending:
                    did = pending[0]["id"]
                    if tl in ('approve','yes','ok','continue','next','lgtm','go'):
                        decision_answer[did] = "continue"
                        if did in decision_events: decision_events[did].set()
                        result = {"response": "Approved. Continuing.", "type": "decision"}
                    elif tl.startswith(('retry','redo','again')):
                        with lock: state["user_context"] += "\n" + text
                        decision_answer[did] = "retry"
                        if did in decision_events: decision_events[did].set()
                        result = {"response": f"Retrying with: {text}", "type": "decision"}
                    elif tl.startswith(('skip','stop')):
                        decision_answer[did] = "skip"
                        if did in decision_events: decision_events[did].set()
                        result = {"response": "Skipping.", "type": "decision"}
                    else:
                        ctx = json.dumps(state.get("result",{}), default=str)[:800]
                        result = ai_call(text, "chat", ctx)
                else:
                    ctx = json.dumps(state.get("result",{}), default=str)[:800]
                    result = ai_call(text, "chat", ctx)
            else:
                ctx = json.dumps(state.get("result",{}), default=str)[:800] if state.get("result") else ""
                result = ai_call(text, body.get("type","chat"), ctx)
            with lock:
                state["ai_chat"].append({"role":"user","content":text})
                state["ai_chat"].append({"role":"assistant","content":result.get("response",result.get("error",""))})
            self._json(result)
        else: self.send_error(404)

    def _handle_upload(self):
        ct = self.headers.get("Content-Type", "")
        if "multipart" not in ct: self._json({"error": "multipart required"}, 400); return
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)
        # Parse multipart using email module (cgi removed in Python 3.13)
        header_bytes = f"Content-Type: {ct}\r\n\r\n".encode()
        msg = BytesParser(policy=default_policy).parsebytes(header_bytes + body)
        ud = state.get("upload_dir","")
        if not ud: ud = tempfile.mkdtemp(prefix="tapeout_"); update(upload_dir=ud)
        d = Path(ud); saved = []; categorized = {}
        for part in msg.iter_attachments():
            fn_raw = part.get_filename()
            if not fn_raw: continue
            fn = Path(fn_raw).name
            payload = part.get_payload(decode=True)
            if payload:
                (d/fn).write_bytes(payload)
                cat = classify_file(fn); saved.append(fn); categorized.setdefault(cat,[]).append(fn)
                with lock: state["uploaded_files"].append({"filename":fn,"category":cat,"size":(d/fn).stat().st_size})
        if categorized.get("rtl") and state.get("wizard_step",0)==0:
            update(wizard_step=2 if categorized.get("testbench") else 1)
        self._json({"uploaded":saved,"categorized":categorized,"wizard_step":state.get("wizard_step",0)})

    def _body(self):
        n = int(self.headers.get("Content-Length",0)); return json.loads(self.rfile.read(n)) if n else {}
    def _json(self, data, code=200):
        b = json.dumps(data, default=str).encode(); self.send_response(code)
        self.send_header("Content-Type","application/json"); self.send_header("Access-Control-Allow-Origin","*")
        self.end_headers(); self.wfile.write(b)
    def _html(self, c):
        b = c.encode(); self.send_response(200); self.send_header("Content-Type","text/html"); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass


# ═══════════════════════════════════════════════════════════════
# EMBEDDED HTML — read from dashboard_preview.html at build time,
# or use inline fallback
# ═══════════════════════════════════════════════════════════════

_HTML_FILE = Path(__file__).parent / "dashboard_preview.html"
if _HTML_FILE.exists():
    HTML = _HTML_FILE.read_text()
else:
    # Minimal fallback
    HTML = """<!DOCTYPE html><html><head><title>TapeOut AI</title></head>
    <body style="background:#0c1017;color:#e8edf3;font-family:sans-serif;padding:40px">
    <h1>TapeOut AI</h1><p>dashboard_preview.html not found. Place it next to dashboard.py.</p>
    <p>API endpoints: /api/status, /api/upload, /api/run, /api/decide, /api/ai</p>
    </body></html>"""


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="TapeOut AI Dashboard")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    print(f"\n  ══════════════════════════════════════")
    print(f"  🔥 TapeOut AI Dashboard")
    print(f"  http://localhost:{args.port}")
    print(f"  ══════════════════════════════════════\n")

    server = HTTPServer(("", args.port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutdown.")
        server.server_close()
