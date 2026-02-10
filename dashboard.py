"""
TapeOut AI — Autonomous RTL Design Platform
Production Web Dashboard

Usage:  python3 dashboard.py [--port 8080]
"""

import json, os, sys, time, shutil, threading, tempfile, queue
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
import cgi

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

state = {
    "status": "idle", "progress": [], "result": None,
    "decisions_pending": [], "decisions_resolved": {},
    "output_dir": "", "output_files": [], "upload_dir": "", "ai_chat": [],
}
lock = threading.Lock()
decision_queue = queue.Queue()
decision_answer = {}
decision_events = {}

def update(**kw):
    with lock: state.update(kw)

def add_log(msg, stage="", status="running"):
    with lock: state["progress"].append({"msg": msg, "stage": stage, "status": status, "t": time.time()})

def ai_call(text, req_type="chat", context=""):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return {"error": "ANTHROPIC_API_KEY not set. Add it to .env", "fallback": True}
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=key)
        if req_type == "constraint":
            system = """You are an expert chip design engineer. Convert natural language constraints into SDC format. Output ONLY valid SDC commands (no explanation). If user mentions clock, use create_clock. For I/O timing, set_input_delay/set_output_delay. For false paths, set_false_path. Make reasonable assumptions, note them as SDC comments."""
            prompt = f"Convert to SDC:\n{text}"
        elif req_type == "decision":
            system = """You are an expert chip design engineer advising on a physical design decision. Analyze the situation and recommend the BEST option. Be direct and concise."""
            prompt = text
        else:
            system = """You are an expert RTL design engineer. The user is using TapeOut AI, an autonomous hardware design tool (healing, verification, optimization, physical design). Answer concisely and practically. Use short paragraphs. Bold key terms with **term**."""
            prompt = text
            if context: prompt = f"Current pipeline context:\n{context}\n\nUser: {text}"
        resp = client.messages.create(model="claude-sonnet-4-20250514", max_tokens=1000, system=system, messages=[{"role": "user", "content": prompt}])
        return {"response": resp.content[0].text, "type": req_type}
    except Exception as e:
        return {"error": str(e)}

def ai_analyze_decision(decision):
    opts = "\n".join(f"  [{o['id']}] {o['label']} — {o.get('impact','')}" for o in decision.get('options', []))
    text = f"Pipeline hit this issue:\nPROBLEM: {decision['message']}\n\nOPTIONS:\n{opts}\n\nWhich option is best? Explain in 1-2 sentences."
    result = ai_call(text, "decision")
    return result.get("response", "")

def pipeline_decision_callback(decision):
    did = decision["id"]
    ai_advice = ai_analyze_decision(decision)
    decision["ai_advice"] = ai_advice
    with lock: state["decisions_pending"].append(decision)
    add_log(f"Decision needed: {decision['message']}", "decision", "needs_input")
    update(status="needs_input")
    evt = threading.Event()
    decision_events[did] = evt
    evt.wait(timeout=300)
    choice = decision_answer.get(did)
    if choice:
        add_log(f"User chose: {choice}", "decision", "done")
        with lock: state["decisions_pending"] = [d for d in state["decisions_pending"] if d["id"] != did]
        update(status="running")
        return choice
    else:
        add_log("Decision timed out, using AI recommendation", "decision", "warn")
        rec = decision.get("recommendation", {})
        return rec.get("choice", decision["options"][0]["id"] if decision.get("options") else None)

import io, re as _re

class StreamCapture(io.TextIOBase):
    """Captures stdout in real-time, parses orchestrator output into structured add_log calls."""
    def __init__(self, original):
        self.original = original
        self.buf = ""
        # Map keywords in orchestrator print output to stage + status
        self._stage_patterns = [
            # Foundation / init
            (_re.compile(r'(foundation|building foundation|pyverilog|ast pars)', _re.I), "foundation", None),
            (_re.compile(r'(yosys|synthesis|synth)', _re.I), "foundation", None),
            (_re.compile(r'(verilator|lint)', _re.I), "foundation", None),
            # Stage 1 healing
            (_re.compile(r'(stage.?1|healing|heal|designer.?agent|verifier.?agent|reasoner.?agent|healer.?agent|rtl.?heal)', _re.I), "stage1", None),
            (_re.compile(r'(iteration.?\d|heal.*iteration)', _re.I), "stage1", None),
            # Stage 2 verification
            (_re.compile(r'(stage.?2|verification|cdc|clock.?domain|synchronizer)', _re.I), "stage2", None),
            (_re.compile(r'(testbench|test.?bench|test.?gen)', _re.I), "stage2", None),
            (_re.compile(r'(simulation|simulate|iverilog|vcd)', _re.I), "stage2", None),
            (_re.compile(r'(coverage|cover)', _re.I), "stage2", None),
            # Stage 3 optimization
            (_re.compile(r'(stage.?3|optimi[sz]|power.?opt|area.?opt|clock.?gat|operand.?iso|resource.?shar)', _re.I), "stage3", None),
            (_re.compile(r'(tech.?lib|freepdk|multi.?vt|fsm.?re.?encod|glitch.?reduc)', _re.I), "stage3", None),
            # Stage 4 timing
            (_re.compile(r'(timing|opensta|sta |slack|clock.?tree|frequency.?achiev)', _re.I), "timing", None),
            # Stage 5 physical
            (_re.compile(r'(physical|placement|routing|openroad|drc|lvs|gds|layout|magic)', _re.I), "stage4", None),
        ]
        self._status_patterns = [
            (_re.compile(r'(✅|complete|success|passed|done|fixed|generated)', _re.I), "done"),
            (_re.compile(r'(❌|error|fail|crash|exception|traceback)', _re.I), "error"),
            (_re.compile(r'(⚠|warn|attention|issue|problem)', _re.I), "warn"),
            (_re.compile(r'(running|start|begin|init|analyz|detect|generat|applying|processing)', _re.I), "running"),
        ]

    def write(self, s):
        self.original.write(s)
        self.original.flush()
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            line = line.strip()
            if not line or line.startswith("═") or line.startswith("─") or line.startswith("---"):
                continue
            # Remove ANSI escape codes
            clean = _re.sub(r'\x1b\[[0-9;]*m', '', line)
            if not clean.strip():
                continue
            # Detect stage
            stage = ""
            for pat, stg, _ in self._stage_patterns:
                if pat.search(clean):
                    stage = stg
                    break
            # Detect status
            status = "running"
            for pat, st in self._status_patterns:
                if pat.search(clean):
                    status = st
                    break
            # Truncate very long lines
            msg = clean[:200]
            try:
                add_log(msg, stage, status)
            except Exception:
                pass
        return len(s)

    def flush(self):
        self.original.flush()

    def fileno(self):
        return self.original.fileno()

    def isatty(self):
        return False


def run_pipeline(config):
    update(status="running", progress=[], result=None, decisions_pending=[], decisions_resolved={}, output_files=[])
    add_log("Initializing pipeline...", "init", "running")

    # Install stdout capture so orchestrator prints become real-time log entries
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    capture = StreamCapture(old_stdout)
    sys.stdout = capture
    sys.stderr = StreamCapture(old_stderr)

    try:
        from orchestrator.pipeline_orchestrator import PipelineOrchestrator
        ud = state.get("upload_dir", "")
        freq = config.get("freq", 100)
        goal = config.get("goal", "balanced")
        ai_sdc = config.get("ai_sdc", "")
        if ai_sdc and ud:
            (Path(ud) / "ai_constraints.sdc").write_text(ai_sdc)
            add_log("AI constraints saved", "init", "done")
        inp = None
        if ud and Path(ud).exists():
            vf = list(Path(ud).glob("*.v")) + list(Path(ud).glob("*.sv"))
            if vf: inp = str(vf[0]) if len(vf) == 1 else ud
            else: add_log("No RTL files in upload", "error", "error"); update(status="error"); return
        if not inp: add_log("No input files", "error", "error"); update(status="error"); return
        add_log(f"Input: {Path(inp).name}, {freq}MHz, goal={goal}", "init", "done")
        od = Path(config.get("output", "output"))
        od.mkdir(parents=True, exist_ok=True)
        update(output_dir=str(od))
        orch = PipelineOrchestrator(target_freq_mhz=freq, verbose=True, user_callback=pipeline_decision_callback)

        add_log("Foundation: building design database...", "foundation", "running")
        result = orch.run(str(inp), output_dir=str(od))

        files = [{"name": f.name, "size": f.stat().st_size, "ext": f.suffix.lstrip(".")} for f in sorted(od.iterdir()) if f.is_file()]
        st = "complete" if result.success else "needs_attention"
        update(result=result.get_metrics(), output_files=files, status=st)
        add_log(f"{'Pipeline complete' if result.success else 'Pipeline finished with issues'} — {result.total_time_seconds:.1f}s", "complete", "done" if result.success else "warn")
        if result.stage4 and result.stage4.user_decisions_needed:
            for dec in result.stage4.user_decisions_needed:
                if dec["id"] not in state.get("decisions_resolved", {}):
                    dec["ai_advice"] = ai_analyze_decision(dec)
                    with lock: state["decisions_pending"].append(dec)
            update(status="needs_input")
        try:
            from report_generator import generate_report
            generate_report(result, str(od / "report.html"))
        except Exception: pass
    except Exception as e:
        add_log(f"Error: {e}", "error", "error")
        update(status="error")
        import traceback; traceback.print_exc(file=old_stdout)
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr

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
            fn = p.replace("/api/download/", "")
            fp = Path(state.get("output_dir", "")) / fn
            if fp.exists():
                self.send_response(200); self.send_header("Content-Type", "application/octet-stream"); self.send_header("Content-Disposition", f'attachment; filename="{fn}"'); self.end_headers(); self.wfile.write(fp.read_bytes())
            else: self.send_error(404)
        elif p == "/" or p == "/index.html": self._html(HTML)
        else: self.send_error(404)
    def do_POST(self):
        p = urlparse(self.path).path
        if p == "/api/upload": self._upload()
        elif p == "/api/run":
            body = self._body()
            threading.Thread(target=run_pipeline, args=(body,), daemon=True).start()
            self._json({"started": True})
        elif p == "/api/decide":
            body = self._body()
            did, choice = body.get("decision_id", ""), body.get("choice", "")
            if did and choice:
                decision_answer[did] = choice
                with lock: state["decisions_resolved"][did] = choice
                if did in decision_events: decision_events[did].set()
                self._json({"ok": True})
            else: self._json({"error": "need decision_id and choice"}, 400)
        elif p == "/api/ai":
            body = self._body()
            ctx = ""
            if state.get("result"): ctx = json.dumps(state["result"], default=str)[:500]
            result = ai_call(body.get("text", ""), body.get("type", "chat"), ctx)
            with lock:
                state["ai_chat"].append({"role": "user", "content": body.get("text", "")})
                state["ai_chat"].append({"role": "assistant", "content": result.get("response", result.get("error", ""))})
            self._json(result)
        else: self.send_error(404)
    def _upload(self):
        ct = self.headers.get("Content-Type", "")
        if "multipart" not in ct: self._json({"error": "multipart required"}, 400); return
        form = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": ct})
        d = Path(tempfile.mkdtemp(prefix="rtl_")); saved = []
        items = form["files"] if "files" in form else []
        if not isinstance(items, list): items = [items]
        for item in items:
            if item.filename:
                fn = Path(item.filename).name; (d / fn).write_bytes(item.file.read()); saved.append(fn)
        update(upload_dir=str(d)); self._json({"uploaded": saved})
    def _body(self):
        n = int(self.headers.get("Content-Length", 0)); return json.loads(self.rfile.read(n)) if n else {}
    def _json(self, data, code=200):
        b = json.dumps(data, default=str).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Access-Control-Allow-Origin", "*"); self.end_headers(); self.wfile.write(b)
    def _html(self, c):
        b = c.encode(); self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TapeOut AI</title>
<link href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600;700&family=Geist+Mono:wght@400;500;600&display=swap" rel="stylesheet">
<style>
:root{
  --bg:#0f1118;--bg1:#151821;--bg2:#1a1e2a;--bg3:#212636;--bg4:#2a3042;
  --surface:#181c27;--surface2:#1e2330;--surface3:#252a3a;
  --bdr:rgba(255,255,255,.06);--bdr2:rgba(255,255,255,.09);--bdr3:rgba(255,255,255,.14);
  --t1:#f1f3f8;--t2:#a0aabe;--t3:#6b7590;--t4:#444e65;
  --accent:#5b8def;--accent2:#4a78d4;--accentS:rgba(91,141,239,.10);--accentG:rgba(91,141,239,.35);
  --green:#3ecf8e;--greenS:rgba(62,207,142,.08);--greenB:rgba(62,207,142,.28);
  --amber:#f0b429;--amberS:rgba(240,180,41,.08);--amberB:rgba(240,180,41,.25);
  --red:#ef6461;--redS:rgba(239,100,97,.08);
  --purple:#a78bfa;--purpleS:rgba(167,139,250,.08);--purpleB:rgba(167,139,250,.22);
  --cyan:#38bdf8;--cyanS:rgba(56,189,248,.06);
  --font:'Instrument Sans',system-ui,sans-serif;--mono:'Geist Mono','SF Mono',monospace;
}
*{margin:0;padding:0;box-sizing:border-box}
html,body{height:100%;overflow:hidden}
body{background:var(--bg);color:var(--t1);font-family:var(--font);font-size:14px;line-height:1.55}
body::before{content:'';position:fixed;top:0;left:0;right:0;height:50vh;background:radial-gradient(ellipse 80% 50% at 50% -10%,rgba(91,141,239,.07),transparent);pointer-events:none;z-index:0}
::-webkit-scrollbar{width:5px}::-webkit-scrollbar-track{background:transparent}::-webkit-scrollbar-thumb{background:var(--bdr2);border-radius:9px}

.app{display:grid;grid-template-rows:54px 1fr;height:100vh;position:relative;z-index:1}

/* ═══ TOPBAR ═══ */
.top{display:flex;align-items:center;justify-content:space-between;padding:0 24px;background:rgba(21,24,33,.85);backdrop-filter:blur(16px);border-bottom:1px solid var(--bdr);z-index:100}
.top-l{display:flex;align-items:center;gap:20px}
.logo{display:flex;align-items:center;gap:10px;text-decoration:none}
.logo-m{width:30px;height:30px;background:linear-gradient(135deg,#5b8def,#7c6cf7);border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:800;color:#fff;box-shadow:0 2px 12px rgba(91,141,239,.3)}
.logo-t{font-size:16px;font-weight:700;letter-spacing:-.5px;color:var(--t1)}
.logo-tag{font-size:10px;font-weight:500;color:var(--t3);letter-spacing:1px;text-transform:uppercase;margin-left:2px;padding:2px 8px;background:var(--bg3);border-radius:4px}

.nav{display:flex;gap:1px;background:var(--bg2);padding:3px;border-radius:9px;border:1px solid var(--bdr)}
.nb{padding:7px 18px;font-size:13px;font-weight:500;color:var(--t3);cursor:pointer;border:0;background:0;border-radius:7px;font-family:var(--font);transition:.15s;white-space:nowrap}
.nb:hover{color:var(--t2)}
.nb.on{color:var(--t1);background:var(--bg4);box-shadow:0 1px 4px rgba(0,0,0,.3)}
.nb .ndot{width:7px;height:7px;border-radius:50%;display:none;margin-left:4px}
.nb .ndot.on{display:inline-block}

.top-r{display:flex;align-items:center;gap:12px}
.pill{display:inline-flex;align-items:center;gap:6px;padding:5px 14px;border-radius:20px;font-size:11px;font-weight:600;letter-spacing:.4px;text-transform:uppercase}
.pill .pd{width:7px;height:7px;border-radius:50%}
.p-idle{color:var(--t3);background:rgba(107,117,144,.06)}.p-idle .pd{background:var(--t3)}
.p-running{color:var(--accent);background:var(--accentS)}.p-running .pd{background:var(--accent);animation:pul 1.4s ease infinite}
.p-complete{color:var(--green);background:var(--greenS)}.p-complete .pd{background:var(--green)}
.p-error{color:var(--red);background:var(--redS)}.p-error .pd{background:var(--red)}
.p-needs_input{color:var(--purple);background:var(--purpleS)}.p-needs_input .pd{background:var(--purple);animation:pul 1.4s ease infinite}
.p-needs_attention{color:var(--amber);background:var(--amberS)}.p-needs_attention .pd{background:var(--amber)}
@keyframes pul{0%,100%{opacity:1}50%{opacity:.2}}

/* ═══ VIEWS ═══ */
.cnt{overflow:hidden;position:relative}
.vw{display:none;height:100%;overflow-y:auto;padding:32px 36px 48px}
.vw.on{display:block}

/* ═══ CARDS ═══ */
.cd{background:var(--surface);border:1px solid var(--bdr);border-radius:14px;padding:24px;margin-bottom:16px;transition:border-color .2s}
.cd:hover{border-color:var(--bdr2)}
.ch{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:1.4px;color:var(--t3);margin-bottom:16px;display:flex;align-items:center;justify-content:space-between}
.ch .tg{font-size:10px;padding:3px 9px;border-radius:5px}

.g2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.g31{display:grid;grid-template-columns:3fr 1fr;gap:16px}
.g12{display:grid;grid-template-columns:1fr 2fr;gap:16px}
@media(max-width:950px){.g2,.g31,.g12{grid-template-columns:1fr}}

/* ═══════════════════════════════════════════════════════════════
   DESIGN VIEW — Hero + Upload + Pipeline showcase
   ═══════════════════════════════════════════════════════════════ */

.hero{margin-bottom:28px}
.hero h1{font-size:32px;font-weight:700;letter-spacing:-.8px;line-height:1.2;margin-bottom:6px}
.hero h1 em{font-style:normal;background:linear-gradient(135deg,var(--accent),#a78bfa);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}
.hero p{font-size:15px;color:var(--t2);max-width:600px;line-height:1.6}

/* Value props */
.vprops{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:28px}
.vp{background:var(--surface);border:1px solid var(--bdr);border-radius:12px;padding:18px 16px;text-align:center;transition:all .2s}
.vp:hover{border-color:var(--bdr3);transform:translateY(-1px)}
.vp-num{font-size:28px;font-weight:700;font-family:var(--mono);letter-spacing:-1px;margin-bottom:2px}
.vp-num.c1{color:var(--accent)}.vp-num.c2{color:var(--green)}.vp-num.c3{color:var(--amber)}.vp-num.c4{color:var(--purple)}
.vp-label{font-size:11px;color:var(--t3);font-weight:500;letter-spacing:.3px}
@media(max-width:800px){.vprops{grid-template-columns:1fr 1fr}}

/* Upload zone */
.uz{border:2px dashed var(--bdr3);border-radius:14px;padding:40px 20px;text-align:center;cursor:pointer;transition:.2s;background:rgba(91,141,239,.015)}
.uz:hover,.uz.ov{border-color:var(--accent);background:rgba(91,141,239,.04);box-shadow:0 0 30px rgba(91,141,239,.06)}
.uz.has{border-style:solid;border-color:var(--bdr2);padding:16px;text-align:left}
.uz input[type=file]{display:none}
.uz-ic{width:52px;height:52px;margin:0 auto 14px;background:linear-gradient(135deg,var(--accentS),rgba(167,139,250,.08));border:1px solid var(--bdr2);border-radius:14px;display:flex;align-items:center;justify-content:center;font-size:22px}
.uz-t{font-size:16px;font-weight:600;margin-bottom:4px}
.uz-s{font-size:13px;color:var(--t3)}
.uz-s code{font-family:var(--mono);font-size:11px;background:var(--bg3);padding:2px 6px;border-radius:4px;color:var(--t2);margin:0 1px}

.fl{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
.fc{display:inline-flex;align-items:center;gap:5px;padding:5px 10px;border-radius:6px;font-family:var(--mono);font-size:12px;font-weight:500}
.fc.rtl{background:var(--accentS);color:var(--accent);border:1px solid rgba(91,141,239,.18)}
.fc.sdc{background:var(--amberS);color:var(--amber);border:1px solid var(--amberB)}
.fc.vcd{background:var(--greenS);color:var(--green);border:1px solid var(--greenB)}
.fc.lib{background:var(--purpleS);color:var(--purple);border:1px solid var(--purpleB)}
.fc.oth{background:rgba(160,170,190,.04);color:var(--t2);border:1px solid var(--bdr)}

/* Pipeline showcase */
.pipe-show{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin-bottom:24px}
.ps-step{background:var(--surface);border:1px solid var(--bdr);border-radius:12px;padding:16px 12px;text-align:center;position:relative;transition:all .25s}
.ps-step:hover{border-color:var(--bdr3);transform:translateY(-2px);box-shadow:0 8px 24px rgba(0,0,0,.2)}
.ps-num{font-size:22px;font-weight:700;font-family:var(--mono);margin-bottom:4px}
.ps-name{font-size:13px;font-weight:600;margin-bottom:4px;letter-spacing:-.1px}
.ps-desc{font-size:10px;color:var(--t3);line-height:1.4}
.ps-step:nth-child(1) .ps-num{color:var(--accent)}
.ps-step:nth-child(2) .ps-num{color:#5bccef}
.ps-step:nth-child(3) .ps-num{color:var(--green)}
.ps-step:nth-child(4) .ps-num{color:var(--amber)}
.ps-step:nth-child(5) .ps-num{color:#ef8d5b}
.ps-step:nth-child(6) .ps-num{color:var(--purple)}
.ps-arrow{position:absolute;right:-12px;top:50%;transform:translateY(-50%);color:var(--t4);font-size:12px;z-index:2}
.ps-step:last-child .ps-arrow{display:none}
@media(max-width:1000px){.pipe-show{grid-template-columns:repeat(3,1fr)}.ps-arrow{display:none}}

/* NL Constraints */
.nl-l{font-size:12px;font-weight:600;color:var(--purple);margin-bottom:8px;display:flex;align-items:center;gap:6px}
.nl-l::before{content:'';width:4px;height:4px;background:var(--purple);border-radius:50%}
.nla{width:100%;background:var(--bg);border:1px solid var(--bdr2);border-radius:10px;padding:12px 14px;color:var(--t1);font-size:13px;resize:vertical;min-height:52px;outline:0;font-family:var(--font);line-height:1.5;transition:.15s}
.nla:focus{border-color:var(--purple);box-shadow:0 0 0 3px rgba(167,139,250,.08)}
.nla::placeholder{color:var(--t4)}
.nlr{display:flex;gap:7px;margin-top:10px}
.nlx{background:var(--purpleS);color:var(--purple);border:1px solid var(--purpleB);border-radius:8px;padding:8px 14px;font-size:12px;cursor:pointer;font-family:var(--font);font-weight:500;transition:.15s}
.nlx:hover{background:rgba(167,139,250,.16)}
.nlo{margin-top:12px;padding:14px;background:var(--bg);border:1px solid var(--bdr);border-radius:10px;font-family:var(--mono);font-size:12px;white-space:pre-wrap;color:var(--cyan);max-height:140px;overflow-y:auto;display:none;line-height:1.7}

/* Config panel */
.fld label{display:block;font-size:11px;color:var(--t3);margin-bottom:4px;text-transform:uppercase;letter-spacing:.8px;font-weight:600}
.fld input,.fld select{background:var(--bg);border:1px solid var(--bdr2);border-radius:9px;padding:10px 14px;color:var(--t1);font-family:var(--font);font-size:14px;outline:0;width:100%;transition:.15s}
.fld input:focus,.fld select:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accentS)}
.fld select option{background:var(--bg2)}

.rbtn{width:100%;background:linear-gradient(135deg,var(--accent),#6b7cf7);color:#fff;border:0;border-radius:11px;padding:14px;font-size:15px;font-weight:600;cursor:pointer;font-family:var(--font);transition:.2s;letter-spacing:-.1px;box-shadow:0 2px 16px rgba(91,141,239,.25)}
.rbtn:hover{box-shadow:0 4px 24px rgba(91,141,239,.35);transform:translateY(-1px)}
.rbtn:disabled{opacity:.2;cursor:not-allowed;box-shadow:none;transform:none}
.rbtn:active:not(:disabled){transform:scale(.98)}

/* ═══ PIPELINE VIEW ═══ */
.sr{display:flex;align-items:center;gap:14px;padding:14px 18px;background:var(--surface);border:1px solid var(--bdr);border-radius:12px;margin-bottom:5px;transition:.15s}
.sr:hover{border-color:var(--bdr2)}
.sr.act{border-color:var(--accentG);background:rgba(91,141,239,.03)}
.snum{width:32px;height:32px;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;font-family:var(--mono);background:var(--bg3);color:var(--t3);flex-shrink:0;transition:.2s}
.sr.sd .snum{background:var(--greenS);color:var(--green);box-shadow:0 0 12px rgba(62,207,142,.15)}
.sr.srun .snum{background:var(--accentS);color:var(--accent);box-shadow:0 0 12px rgba(91,141,239,.2)}
.sr.sf .snum{background:var(--redS);color:var(--red)}
.sr.sw .snum{background:var(--amberS);color:var(--amber)}
.sinfo{flex:1;min-width:0}
.sinfo-n{font-size:14px;font-weight:600;letter-spacing:-.1px}
.sinfo-a{font-size:11px;color:var(--t3);font-family:var(--mono);margin-top:2px}
.sbdg{font-size:10px;font-weight:600;letter-spacing:.8px;text-transform:uppercase;padding:4px 12px;border-radius:5px;flex-shrink:0}
.sbw{color:var(--t4);background:rgba(68,78,101,.15)}
.sbr{color:var(--accent);background:var(--accentS);animation:pul 1.4s ease infinite}
.sbd{color:var(--green);background:var(--greenS)}
.sbf{color:var(--red);background:var(--redS)}
.sbwa{color:var(--amber);background:var(--amberS)}

.feed{max-height:100%;overflow-y:auto}
.fi{display:flex;align-items:flex-start;gap:10px;padding:7px 12px;font-size:12px;border-radius:6px;margin-bottom:2px}
.fi:hover{background:var(--surface)}
.ft{font-family:var(--mono);font-size:10px;color:var(--t4);flex-shrink:0;min-width:56px;padding-top:2px}
.fdot{width:6px;height:6px;border-radius:50%;margin-top:6px;flex-shrink:0}
.fdot.dr{background:var(--accent)}.fdot.dd{background:var(--green)}.fdot.de{background:var(--red)}.fdot.dw{background:var(--amber)}.fdot.dp{background:var(--purple)}
.fmsg{color:var(--t2);line-height:1.5;flex:1;min-width:0;word-break:break-word}

/* Decisions */
.dc{background:var(--surface);border:1px solid var(--purpleB);border-radius:14px;padding:22px;margin-bottom:14px}
.dc-t{font-size:14px;font-weight:600;margin-bottom:12px;display:flex;align-items:center;gap:8px}
.dc-t::before{content:'';width:8px;height:8px;background:var(--purple);border-radius:50%;animation:pul 1.4s ease infinite}
.aadv{padding:12px 14px;background:var(--cyanS);border:1px solid rgba(56,189,248,.12);border-radius:9px;margin-bottom:14px;font-size:12px;color:var(--t2);line-height:1.6}
.aadv strong{color:var(--cyan)}.aadv::before{content:'AI RECOMMENDATION';display:block;font-size:9px;font-weight:700;letter-spacing:1.5px;color:var(--cyan);margin-bottom:5px}
.dopt{display:block;width:100%;text-align:left;padding:12px 16px;background:var(--bg2);border:1px solid var(--bdr);border-radius:9px;margin:5px 0;cursor:pointer;color:var(--t1);font-family:var(--font);font-size:13px;transition:.12s}
.dopt:hover{border-color:var(--purple);background:var(--purpleS)}
.dopt.rec{border-color:var(--greenB);background:var(--greenS)}

/* ═══ RESULTS ═══ */
.rban{border-radius:18px;padding:28px 32px;margin-bottom:22px;display:none;position:relative;overflow:hidden}
.rban.on{display:block}
.rban.ok{background:linear-gradient(135deg,rgba(62,207,142,.05),rgba(91,141,239,.04));border:1px solid var(--greenB)}
.rban.iss{background:linear-gradient(135deg,rgba(240,180,41,.05),rgba(239,100,97,.04));border:1px solid var(--amberB)}
.rban::before{content:'';position:absolute;top:-30%;right:-10%;width:300px;height:300px;background:radial-gradient(circle,rgba(91,141,239,.06),transparent 70%);pointer-events:none}
.rbt{font-size:22px;font-weight:700;letter-spacing:-.4px;margin-bottom:3px}
.rbs{font-size:13px;color:var(--t2);margin-bottom:20px}
.rbsts{display:flex;gap:28px;flex-wrap:wrap}
.rbst{display:flex;align-items:center;gap:10px}
.rbar{font-size:20px;font-weight:700;font-family:var(--mono)}
.rbar.dn{color:var(--green)}.rbar.up{color:var(--red)}.rbar.nt{color:var(--t3)}
.rbv{font-size:20px;font-weight:700;font-family:var(--mono);letter-spacing:-.5px}
.rbl{font-size:10px;color:var(--t3);letter-spacing:.3px;margin-top:1px}

.mc{background:var(--surface);border:1px solid var(--bdr);border-radius:11px;padding:18px;transition:.2s}
.mc:hover{border-color:var(--bdr2)}
.mcl{font-size:10px;color:var(--t3);text-transform:uppercase;letter-spacing:1px;font-weight:600;margin-bottom:8px}
.mcv{font-size:26px;font-weight:700;font-family:var(--mono);letter-spacing:-1px}
.mcc{font-size:11px;font-family:var(--mono);font-weight:600;margin-top:3px}
.mcc.gd{color:var(--green)}.mcc.bd{color:var(--red)}.mcc.nu{color:var(--t3)}

.frow{display:flex;align-items:center;padding:10px 14px;background:var(--surface);border:1px solid var(--bdr);border-radius:8px;margin-bottom:4px;transition:.15s}
.frow:hover{border-color:var(--bdr2);background:var(--surface2)}
.frow .fic{font-size:14px;margin-right:8px}
.frow .fn{font-family:var(--mono);font-size:12px;font-weight:500;flex:1}
.frow .fsz{font-size:10px;color:var(--t3);margin-right:12px}
.dlb{background:var(--accentS);color:var(--accent);border:1px solid rgba(91,141,239,.18);border-radius:6px;padding:5px 12px;font-size:11px;cursor:pointer;font-weight:600;font-family:var(--font);transition:.15s}
.dlb:hover{background:rgba(91,141,239,.18)}

/* ═══ AI CHAT ═══ */
.cq{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.cqb{background:var(--surface);color:var(--t2);border:1px solid var(--bdr);border-radius:20px;padding:6px 14px;font-size:12px;cursor:pointer;font-family:var(--font);font-weight:500;transition:.15s}
.cqb:hover{background:var(--surface2);border-color:var(--bdr2);color:var(--t1)}
.cms{flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:12px;padding:4px 0}
.cb{padding:14px 18px;border-radius:14px;font-size:13px;line-height:1.7;max-width:80%}
.cb.u{background:var(--accentS);border:1px solid rgba(91,141,239,.12);align-self:flex-end;border-bottom-right-radius:4px}
.cb.a{background:var(--surface);border:1px solid var(--bdr);align-self:flex-start;border-bottom-left-radius:4px}
.cb .sdr{font-size:10px;font-weight:600;text-transform:uppercase;letter-spacing:1px;margin-bottom:4px}
.cb.u .sdr{color:var(--accent)}.cb.a .sdr{color:var(--t3)}
.cb p{margin:4px 0}.cb strong{color:var(--cyan)}.cb code{background:var(--bg);padding:1px 5px;border-radius:4px;font-family:var(--mono);font-size:12px}
.cir{display:flex;gap:8px;margin-top:14px;padding-top:14px;border-top:1px solid var(--bdr)}
.cin{flex:1;background:var(--bg);border:1px solid var(--bdr2);border-radius:10px;padding:12px 16px;color:var(--t1);font-size:13px;font-family:var(--font);outline:0;transition:.15s}
.cin:focus{border-color:var(--accent);box-shadow:0 0 0 3px var(--accentS)}
.cin::placeholder{color:var(--t4)}
.csb{background:linear-gradient(135deg,var(--accent),#6b7cf7);color:#fff;border:0;border-radius:10px;padding:12px 22px;font-size:13px;cursor:pointer;font-weight:600;font-family:var(--font);transition:.15s}
.csb:hover{box-shadow:0 2px 12px rgba(91,141,239,.3)}

.hidden{display:none!important}
.es{text-align:center;padding:44px 20px;color:var(--t4)}
.es .eic{font-size:30px;margin-bottom:10px;opacity:.3}
.es p{font-size:13px}
@keyframes fin{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
.fin{animation:fin .25s ease}
</style>
</head>
<body>
<div class="app">

<!-- TOPBAR -->
<div class="top">
  <div class="top-l">
    <div class="logo"><div class="logo-m">S</div><div class="logo-t">TapeOut</div><span class="logo-tag">Autonomous RTL</span></div>
    <nav class="nav">
      <button class="nb on" onclick="go('design')">Design</button>
      <button class="nb" onclick="go('pipeline')">Pipeline<span class="ndot" id="pipeDot"></span></button>
      <button class="nb" onclick="go('results')">Results<span class="ndot" id="resDot"></span></button>
      <button class="nb" onclick="go('ai')">AI Chat</button>
    </nav>
  </div>
  <div class="top-r">
    <div class="pill p-idle" id="pill"><span class="pd"></span><span id="ptxt">Ready</span></div>
  </div>
</div>

<div class="cnt">

<!-- ═══ DESIGN VIEW ═══ -->
<div class="vw on" id="vDesign">

  <div class="hero">
    <h1>Ship hardware <em>10x faster</em></h1>
    <p>Upload your Verilog, set a target frequency, and let our autonomous AI agents heal, verify, optimize, and physically design your chip — in under 5 minutes.</p>
  </div>

  <!-- Value props -->
  <div class="vprops">
    <div class="vp"><div class="vp-num c1">11</div><div class="vp-label">Optimization Techniques</div></div>
    <div class="vp"><div class="vp-num c2">6</div><div class="vp-label">Pipeline Stages</div></div>
    <div class="vp"><div class="vp-num c3">12</div><div class="vp-label">Autonomous Agents</div></div>
    <div class="vp"><div class="vp-num c4">&lt;5m</div><div class="vp-label">End-to-End Runtime</div></div>
  </div>

  <!-- Pipeline showcase — BIG and prominent -->
  <div class="pipe-show">
    <div class="ps-step"><div class="ps-num">0</div><div class="ps-name">Foundation</div><div class="ps-desc">AST parsing, Yosys synthesis, Verilator lint</div><div class="ps-arrow">&#9654;</div></div>
    <div class="ps-step"><div class="ps-num">1</div><div class="ps-name">RTL Healing</div><div class="ps-desc">4 agents: Designer, Verifier, Reasoner, Healer</div><div class="ps-arrow">&#9654;</div></div>
    <div class="ps-step"><div class="ps-num">2</div><div class="ps-name">Verification</div><div class="ps-desc">CDC, testbench gen, simulation, coverage</div><div class="ps-arrow">&#9654;</div></div>
    <div class="ps-step"><div class="ps-num">3</div><div class="ps-name">Optimization</div><div class="ps-desc">5 power + 6 area techniques, real tech lib</div><div class="ps-arrow">&#9654;</div></div>
    <div class="ps-step"><div class="ps-num">4</div><div class="ps-name">Timing</div><div class="ps-desc">OpenSTA analysis, clock tree synthesis</div><div class="ps-arrow">&#9654;</div></div>
    <div class="ps-step"><div class="ps-num">5</div><div class="ps-name">Physical</div><div class="ps-desc">Placement, routing, DRC, GDS generation</div></div>
  </div>

  <!-- Upload + Config row -->
  <div class="g31">
    <div>
      <div class="cd">
        <div class="ch">Upload Design</div>
        <div class="uz" id="dz" onclick="document.getElementById('finp').click()">
          <div class="uz-ic">&#8593;</div>
          <div class="uz-t">Drop files here or click to browse</div>
          <div class="uz-s"><code>.v</code> <code>.sv</code> <code>.vh</code> <code>.sdc</code> <code>.xdc</code> <code>.upf</code> <code>.vcd</code> <code>.lib</code> <code>.lef</code></div>
          <input type="file" id="finp" multiple accept=".v,.sv,.vh,.sdc,.xdc,.upf,.vcd,.tcl,.lib,.lef,.def">
        </div>
        <div class="fl" id="fchips"></div>
      </div>
      <div class="cd">
        <div class="nl-l">Natural Language Constraints</div>
        <textarea class="nla" id="nlText" placeholder="e.g. '100MHz clock on clk, 2ns input delay, optimize for low power'"></textarea>
        <div class="nlr">
          <button class="nlx" onclick="nlC('constraint')">Convert to SDC</button>
          <button class="nlx" onclick="nlC('guidance')">Analyze Design</button>
        </div>
        <div class="nlo" id="nlOut"></div>
      </div>
    </div>
    <div>
      <div class="cd" style="position:sticky;top:32px">
        <div class="ch">Configuration</div>
        <div class="fld" style="margin-bottom:14px"><label>Target Frequency (MHz)</label><input type="number" id="freq" value="100" min="1"></div>
        <div class="fld" style="margin-bottom:18px"><label>Optimization Goal</label>
          <select id="goal"><option value="balanced">Balanced</option><option value="power">Low Power</option><option value="area">Minimum Area</option><option value="speed">Maximum Speed</option></select>
        </div>
        <button class="rbtn" id="goBtn" onclick="run()" disabled>Run Autonomous Pipeline</button>
        <div style="text-align:center;margin-top:8px;font-size:11px;color:var(--t4)">Estimated ~5 minutes</div>
      </div>
    </div>
  </div>
</div>

<!-- ═══ PIPELINE VIEW ═══ -->
<div class="vw" id="vPipeline">
  <div style="margin-bottom:20px"><h2 style="font-size:20px;font-weight:700;letter-spacing:-.3px">Pipeline Execution</h2><p style="font-size:13px;color:var(--t3);margin-top:2px">Live monitoring of autonomous agent activity</p></div>
  <div class="g31">
    <div>
      <div class="cd">
        <div class="ch">Stage Progress <span class="tg" id="sc" style="color:var(--t3);background:var(--bg3)">0 / 6</span></div>
        <div id="stages">
          <div class="sr" data-s="foundation"><div class="snum">0</div><div class="sinfo"><div class="sinfo-n">Foundation</div><div class="sinfo-a">AST parser · Yosys · Verilator</div></div><div class="sbdg sbw">WAIT</div></div>
          <div class="sr" data-s="stage1"><div class="snum">1</div><div class="sinfo"><div class="sinfo-n">RTL Healing</div><div class="sinfo-a">Designer → Verifier → Reasoner → Healer</div></div><div class="sbdg sbw">WAIT</div></div>
          <div class="sr" data-s="stage2"><div class="snum">2</div><div class="sinfo"><div class="sinfo-n">Verification</div><div class="sinfo-a">CDC → Testbench → Simulation → Coverage</div></div><div class="sbdg sbw">WAIT</div></div>
          <div class="sr" data-s="stage3"><div class="snum">3</div><div class="sinfo"><div class="sinfo-n">Optimization</div><div class="sinfo-a">Power (5 techniques) + Area (6 techniques)</div></div><div class="sbdg sbw">WAIT</div></div>
          <div class="sr" data-s="timing"><div class="snum">4</div><div class="sinfo"><div class="sinfo-n">Timing Analysis</div><div class="sinfo-a">OpenSTA · clock tree synthesis</div></div><div class="sbdg sbw">WAIT</div></div>
          <div class="sr" data-s="stage4"><div class="snum">5</div><div class="sinfo"><div class="sinfo-n">Physical Design</div><div class="sinfo-a">Placement → Routing → DRC → GDS</div></div><div class="sbdg sbw">WAIT</div></div>
        </div>
      </div>
      <div class="hidden" id="decArea"></div>
    </div>
    <div>
      <div class="cd" style="height:calc(100vh - 160px);display:flex;flex-direction:column">
        <div class="ch">Activity Feed</div>
        <div class="feed" id="feed" style="flex:1;overflow-y:auto">
          <div class="fi"><div class="ft">—</div><div class="fdot dr"></div><div class="fmsg">Waiting for pipeline start...</div></div>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- ═══ RESULTS VIEW ═══ -->
<div class="vw" id="vResults">
  <div style="margin-bottom:20px"><h2 style="font-size:20px;font-weight:700;letter-spacing:-.3px">Results</h2><p style="font-size:13px;color:var(--t3);margin-top:2px">Pipeline output and optimization metrics</p></div>
  <div class="rban" id="rban"><div class="rbt" id="rbt">Pipeline Complete</div><div class="rbs" id="rbs"></div><div class="rbsts" id="rbsts"></div></div>
  <div class="g2">
    <div class="cd"><div class="ch">Performance Metrics</div><div id="mg" class="es"><div class="eic">&#9776;</div><p>Run the pipeline to see metrics</p></div></div>
    <div class="cd"><div class="ch">Output Files</div><div id="fa" class="es"><div class="eic">&#128193;</div><p>No output files yet</p></div></div>
  </div>
</div>

<!-- ═══ AI CHAT VIEW ═══ -->
<div class="vw" id="vAi">
  <div style="margin-bottom:20px"><h2 style="font-size:20px;font-weight:700;letter-spacing:-.3px">AI Design Assistant</h2><p style="font-size:13px;color:var(--t3);margin-top:2px">Ask about your design, constraints, or pipeline results</p></div>
  <div class="cd" style="height:calc(100vh - 180px);display:flex;flex-direction:column">
    <div class="cq" id="cqk">
      <button class="cqb" onclick="cQ('What should I check before running?')">Pre-run checklist</button>
      <button class="cqb" onclick="cQ('How can I improve timing closure?')">Fix timing</button>
      <button class="cqb" onclick="cQ('Suggest power optimization strategies')">Power strategies</button>
      <button class="cqb" onclick="cQ('Explain CDC violations and fixes')">CDC help</button>
    </div>
    <div class="cms" id="cmsgs">
      <div class="cb a"><div class="sdr">TapeOut AI</div><p>Ready to help with your RTL design. Ask about constraints, optimization, timing, coverage, or anything about the pipeline.</p></div>
    </div>
    <div class="cir">
      <input type="text" class="cin" id="cinp" placeholder="Ask about your design..." onkeydown="if(event.key==='Enter')cSend()">
      <button class="csb" onclick="cSend()">Send</button>
    </div>
  </div>
</div>

</div></div>
<script>
let files=[],poll=null,aiSdc='',t0=null,lastPL=0,lastDecJSON='';

function go(id){
  document.querySelectorAll('.nb').forEach(b=>b.classList.remove('on'));
  document.querySelectorAll('.vw').forEach(v=>v.classList.remove('on'));
  document.querySelector('.nb[onclick*="'+id+'"]').classList.add('on');
  document.getElementById('v'+id.charAt(0).toUpperCase()+id.slice(1)).classList.add('on');
}

const dz=document.getElementById('dz'),finp=document.getElementById('finp');
dz.ondragover=e=>{e.preventDefault();dz.classList.add('ov')};
dz.ondragleave=()=>dz.classList.remove('ov');
dz.ondrop=e=>{e.preventDefault();dz.classList.remove('ov');hf(e.dataTransfer.files)};
finp.onchange=e=>hf(e.target.files);

function hf(fl){
  files=Array.from(fl);
  const tm={v:'rtl',sv:'rtl',vh:'rtl',sdc:'sdc',xdc:'sdc',vcd:'vcd',lib:'lib',lef:'lib',def:'lib'};
  if(files.length){dz.classList.add('has');dz.innerHTML='<div style="display:flex;align-items:center;gap:9px"><span style="font-size:16px">&#128194;</span><span style="font-weight:600;font-size:14px">'+files.length+' file'+(files.length>1?'s':'')+' selected</span><span style="font-size:11px;color:var(--t3);margin-left:auto;cursor:pointer;padding:4px 8px;border-radius:6px;border:1px solid var(--bdr);transition:.15s" onmouseover="this.style.borderColor=\'var(--bdr3)\'" onmouseout="this.style.borderColor=\'var(--bdr)\'" onclick="event.stopPropagation();cf()">Clear</span></div><input type="file" id="finp" multiple accept=".v,.sv,.vh,.sdc,.xdc,.upf,.vcd,.tcl,.lib,.lef,.def">';document.getElementById('finp').onchange=e=>hf(e.target.files)}
  document.getElementById('fchips').innerHTML=files.map(f=>{const x=f.name.split('.').pop(),c=tm[x]||'oth',sz=f.size>1024?(f.size/1024).toFixed(1)+'KB':f.size+'B';return'<div class="fc '+c+'">'+f.name+' <span style="opacity:.35;font-size:9px;margin-left:2px">'+sz+'</span></div>'}).join('');
  document.getElementById('goBtn').disabled=!files.length;
}
function cf(){files=[];document.getElementById('dz').classList.remove('has');document.getElementById('dz').innerHTML='<div class="uz-ic">&#8593;</div><div class="uz-t">Drop files here or click to browse</div><div class="uz-s"><code>.v</code> <code>.sv</code> <code>.vh</code> <code>.sdc</code> <code>.xdc</code> <code>.upf</code> <code>.vcd</code> <code>.lib</code> <code>.lef</code></div><input type="file" id="finp" multiple accept=".v,.sv,.vh,.sdc,.xdc,.upf,.vcd,.tcl,.lib,.lef,.def">';document.getElementById('finp').onchange=e=>hf(e.target.files);document.getElementById('fchips').innerHTML='';document.getElementById('goBtn').disabled=true}

async function nlC(t){const txt=document.getElementById('nlText').value;if(!txt.trim())return;const o=document.getElementById('nlOut');o.style.display='block';o.textContent='Generating...';try{const r=await fetch('/api/ai',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:txt,type:t})}).then(r=>r.json());if(r.error)o.textContent='Error: '+r.error;else{o.textContent=r.response;if(t==='constraint')aiSdc=r.response}}catch(e){o.textContent='Request failed'}}

async function run(){
  if(!files.length)return;document.getElementById('goBtn').disabled=true;go('pipeline');t0=Date.now();lastPL=0;
  document.querySelectorAll('.sr').forEach(el=>{el.className='sr';const b=el.querySelector('.sbdg');b.className='sbdg sbw';b.textContent='WAIT'});
  document.getElementById('sc').textContent='0 / 6';document.getElementById('feed').innerHTML='';document.getElementById('decArea').innerHTML='';document.getElementById('decArea').classList.add('hidden');
  aF('Uploading files...','dr');
  const fd=new FormData();files.forEach(f=>fd.append('files',f));
  const u=await fetch('/api/upload',{method:'POST',body:fd}).then(r=>r.json());
  aF('Uploaded: '+u.uploaded.join(', '),'dd');
  const freq=parseFloat(document.getElementById('freq').value)||100,goal=document.getElementById('goal').value;
  aF('Starting pipeline — '+freq+'MHz, '+goal+' mode','dr');
  await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({freq,goal,output:'output',ai_sdc:aiSdc})});
  if(poll)clearInterval(poll);poll=setInterval(ps,400);
}

let lastFeedMsg='';
function ps(){
  fetch('/api/status').then(r=>r.json()).then(d=>{
    document.getElementById('pill').className='pill p-'+d.status;
    const lb={idle:'Ready',running:'Running',complete:'Complete',error:'Error',needs_input:'Action Required',needs_attention:'Attention'};
    let st=lb[d.status]||d.status;if(d.status==='running'&&t0)st='Running '+((Date.now()-t0)/1000|0)+'s';
    document.getElementById('ptxt').textContent=st;
    const pd=document.getElementById('pipeDot');
    if(d.status==='running'||d.status==='needs_input'){pd.classList.add('on');pd.style.background=d.status==='needs_input'?'var(--purple)':'var(--accent)';pd.style.animation='pul 1.4s ease infinite'}else pd.classList.remove('on');
    uS(d.progress||[]);
    /* Feed: show new items, skip duplicates and decoration lines */
    if(d.progress&&d.progress.length>lastPL){
      for(let i=lastPL;i<d.progress.length;i++){
        const x=d.progress[i];
        const m=(x.msg||'').trim();
        /* Skip empty, decoration, or duplicate lines */
        if(!m||m.length<3||/^[═─\-\*]{3,}$/.test(m))continue;
        if(m===lastFeedMsg)continue;
        lastFeedMsg=m;
        aF(m,{done:'dd',error:'de',warn:'dw',needs_input:'dp',running:'dr'}[x.status]||'dr');
      }
      lastPL=d.progress.length;
    }
    /* Decisions: only re-render if changed */
    const decJSON=JSON.stringify(d.decisions_pending||[]);
    if(d.decisions_pending&&d.decisions_pending.length&&decJSON!==lastDecJSON){lastDecJSON=decJSON;sDec(d.decisions_pending)}
    else if(!d.decisions_pending||!d.decisions_pending.length){document.getElementById('decArea').classList.add('hidden');lastDecJSON=''}
    if(d.result)rR(d.result);if(d.output_files&&d.output_files.length)rF(d.output_files);
    if(['complete','needs_attention'].includes(d.status)){clearInterval(poll);document.getElementById('goBtn').disabled=false;const rd=document.getElementById('resDot');rd.classList.add('on');rd.style.background=d.status==='complete'?'var(--green)':'var(--amber)';pd.classList.remove('on');setTimeout(()=>go('results'),1200)}
    if(d.status==='error'){clearInterval(poll);document.getElementById('goBtn').disabled=false;pd.classList.remove('on')}
  });
}

function uS(prog){
  /* Robust stage detection: maps log stage field + message content to UI stage IDs.
     Also: when a later stage starts running, mark all earlier stages as done. */
  const stageOrder=['foundation','stage1','stage2','stage3','timing','stage4'];
  const f={};
  prog.forEach(p=>{
    const s=p.stage||'';const m=(p.msg||'').toLowerCase();const combined=s+' '+m;
    let sid='';
    if(/foundation|pyverilog|ast.?pars|yosys|synth|verilator|lint|design.?database/.test(combined))sid='foundation';
    else if(/stage.?1|healing|heal|designer|verifier|reasoner|healer|rtl.?heal|iteration/.test(combined))sid='stage1';
    else if(/stage.?2|verif|cdc|clock.?domain|testbench|test.?bench|simulat|coverage|synchron/.test(combined))sid='stage2';
    else if(/stage.?3|optimi|power.?opt|area.?opt|clock.?gat|operand|resource.?shar|tech.?lib|freepdk/.test(combined))sid='stage3';
    else if(/timing|opensta|sta\b|slack|clock.?tree|frequency/.test(combined))sid='timing';
    else if(/physical|placement|routing|openroad|drc|lvs|gds|layout|magic|stage.?4|stage.?5/.test(combined))sid='stage4';
    if(sid){
      /* Promote to best status: running < warn < done; error stays */
      const cur=f[sid];
      const newSt=p.status;
      if(!cur)f[sid]=newSt;
      else if(newSt==='done')f[sid]='done';
      else if(newSt==='error')f[sid]='error';
      else if(newSt==='warn'&&cur!=='done'&&cur!=='error')f[sid]='warn';
      else if(newSt==='running'&&!cur)f[sid]='running';
    }
  });
  /* Auto-complete earlier stages: if stage3 is running, foundation/stage1/stage2 should be done */
  let latestRunning=-1;
  stageOrder.forEach((sid,i)=>{if(f[sid]==='running')latestRunning=i});
  if(latestRunning>0){
    for(let i=0;i<latestRunning;i++){
      const sid=stageOrder[i];
      if(!f[sid]||f[sid]==='running')f[sid]='done';
    }
  }
  /* Also mark earlier stages done if a later stage is done */
  let latestDone=-1;
  stageOrder.forEach((sid,i)=>{if(f[sid]==='done')latestDone=i});
  if(latestDone>0){
    for(let i=0;i<latestDone;i++){
      const sid=stageOrder[i];
      if(!f[sid]||f[sid]==='running')f[sid]='done';
    }
  }
  let dc=0;
  document.querySelectorAll('.sr').forEach(el=>{
    const s=el.dataset.s,st=f[s],b=el.querySelector('.sbdg');el.className='sr';
    if(st==='done'){el.classList.add('sd');b.className='sbdg sbd';b.textContent='DONE';dc++}
    else if(st==='running'){el.classList.add('srun','act');b.className='sbdg sbr';b.textContent='RUNNING'}
    else if(st==='error'){el.classList.add('sf');b.className='sbdg sbf';b.textContent='FAIL'}
    else if(st==='warn'){el.classList.add('sw');b.className='sbdg sbwa';b.textContent='WARN';dc++}
    else{b.className='sbdg sbw';b.textContent='WAIT'}
  });document.getElementById('sc').textContent=dc+' / 6';
}

function aF(msg,cls){const f=document.getElementById('feed'),t=new Date().toLocaleTimeString('en-US',{hour12:false,hour:'2-digit',minute:'2-digit',second:'2-digit'}),d=document.createElement('div');d.className='fi fin';d.innerHTML='<div class="ft">'+t+'</div><div class="fdot '+(cls||'dr')+'"></div><div class="fmsg">'+msg+'</div>';f.appendChild(d);f.scrollTop=f.scrollHeight}

function sDec(decs){const a=document.getElementById('decArea');a.classList.remove('hidden');a.innerHTML=decs.map(d=>{const adv=d.ai_advice?'<div class="aadv">'+d.ai_advice+'</div>':'';const rc=d.recommendation;const opts=(d.options||[]).map(o=>{const ir=rc&&rc.choice===o.id;return'<button class="dopt'+(ir?' rec':'')+'" onclick="sDc(\''+d.id+"','"+o.id+"')\"><span style=\"color:var(--purple);font-weight:700;font-family:var(--mono)\">"+o.id+"</span> — "+o.label+(ir?' ★':'')+'<div style="font-size:10px;color:var(--t3);margin-top:2px">'+(o.impact||'')+'</div></button>'}).join('');return'<div class="dc fin"><div class="dc-t">Pipeline waiting: '+d.message+'</div>'+adv+opts+'</div>'}).join('')}
function sDc(did,ch){fetch('/api/decide',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({decision_id:did,choice:ch})}).then(()=>{aF('Decision: '+ch,'dd');document.getElementById('decArea').classList.add('hidden')})}

function rR(m){
  const b=document.getElementById('rban');b.classList.add('on');
  if(m.success){b.className='rban on ok';document.getElementById('rbt').textContent='Pipeline Complete'}
  else{b.className='rban on iss';document.getElementById('rbt').textContent='Completed with Issues'}
  document.getElementById('rbs').textContent='Completed in '+(m.total_time_s||0).toFixed(1)+'s across '+(m.modules||'?')+' module(s)';
  const sts=[];
  if(m.s1_errors_fixed)sts.push({l:'Errors Fixed',v:m.s1_errors_fixed,a:'dn'});
  if(m.s2_cdc_violations_fixed)sts.push({l:'CDC Fixed',v:m.s2_cdc_violations_fixed,a:'dn'});
  if(m.s2_coverage_pct)sts.push({l:'Coverage',v:m.s2_coverage_pct+'%',a:'nt'});
  if(m.s3_power_reduction_pct)sts.push({l:'Power',v:'-'+m.s3_power_reduction_pct+'%',a:'dn'});
  if(m.s3_area_reduction_pct)sts.push({l:'Area',v:'-'+m.s3_area_reduction_pct+'%',a:'dn'});
  const fq=m.timing_achieved_freq_mhz||m.s4_achieved_freq_mhz;if(fq)sts.push({l:'Frequency',v:fq.toFixed(0)+'MHz',a:'nt'});
  document.getElementById('rbsts').innerHTML=sts.map(s=>'<div class="rbst"><div class="rbar '+s.a+'">'+(s.a==='dn'?'↓':s.a==='up'?'↑':'→')+'</div><div><div class="rbv">'+s.v+'</div><div class="rbl">'+s.l+'</div></div></div>').join('');
  const mg=document.getElementById('mg'),cs=[];
  if(m.s1_errors_fixed!==undefined)cs.push(mC('Errors Fixed',m.s1_errors_fixed,'','gd'));
  if(m.s2_cdc_violations_found!==undefined)cs.push(mC('CDC Violations',m.s2_cdc_violations_found,m.s2_cdc_violations_fixed?m.s2_cdc_violations_fixed+' fixed':'','gd'));
  if(m.s2_coverage_pct!==undefined)cs.push(mC('Test Coverage',m.s2_coverage_pct+'%',m.s2_coverage_pct>=90?'Target met':'Below target',m.s2_coverage_pct>=90?'gd':'bd'));
  if(m.s3_power_before_mw!==undefined)cs.push(mC('Power',(m.s3_power_after_mw||0).toFixed(2)+'mW',m.s3_power_reduction_pct?'-'+m.s3_power_reduction_pct+'%':'','gd'));
  if(m.s3_area_before!==undefined)cs.push(mC('Area',m.s3_area_after||'—',m.s3_area_reduction_pct?'-'+m.s3_area_reduction_pct+'%':'','gd'));
  const wns=m.timing_wns_ns||m.s4_wns_ns;if(wns!==undefined)cs.push(mC('Worst Slack',wns.toFixed(2)+'ns',wns>=0?'Timing met':'Violation',wns>=0?'gd':'bd'));
  if(fq)cs.push(mC('Achieved Freq',fq.toFixed(0)+'MHz','','nu'));
  const cl=m.timing_num_cells||m.s4_num_cells;if(cl)cs.push(mC('Cell Count',cl,'','nu'));
  if(cs.length){mg.className='';mg.style.cssText='display:grid;grid-template-columns:repeat(auto-fill,minmax(155px,1fr));gap:10px';mg.innerHTML=cs.join('')}
  const cq=document.getElementById('cqk'),bs=['<button class="cqb" onclick="cQ(\'Summarize the results\')">Summary</button>'];
  if(m.s2_coverage_pct&&m.s2_coverage_pct<95)bs.push('<button class="cqb" onclick="cQ(\'How to improve coverage?\')">Improve coverage</button>');
  if(m.s2_cdc_violations_found)bs.push('<button class="cqb" onclick="cQ(\'Explain CDC violations\')">CDC details</button>');
  if(m.s3_power_reduction_pct)bs.push('<button class="cqb" onclick="cQ(\'What power optimizations were applied?\')">Power details</button>');
  if(wns!==undefined&&wns<0)bs.push('<button class="cqb" onclick="cQ(\'How to fix timing violations?\')">Fix timing</button>');
  bs.push('<button class="cqb" onclick="cQ(\'What should I do next?\')">Next steps</button>');cq.innerHTML=bs.join('');
}
function mC(l,v,c,ct){return'<div class="mc"><div class="mcl">'+l+'</div><div class="mcv">'+v+'</div>'+(c?'<div class="mcc '+ct+'">'+c+'</div>':'')+'</div>'}
function rF(files){const ic={v:'&#128196;',sv:'&#128196;',json:'&#128202;',html:'&#127760;',sdc:'&#9202;',gds:'&#127981;',def:'&#128208;',vcd:'&#128200;'};const fa=document.getElementById('fa');fa.className='';fa.innerHTML=files.map(f=>{const sz=f.size>1024?(f.size/1024).toFixed(1)+'KB':f.size+'B';return'<div class="frow"><span class="fic">'+(ic[f.ext]||'&#128206;')+'</span><span class="fn">'+f.name+'</span><span class="fsz">'+sz+'</span><button class="dlb" onclick="window.open(\'/api/download/'+f.name+'\')">Download</button></div>'}).join('')}

function fmt(t){let h=t.replace(/&/g,'&amp;').replace(/</g,'&lt;');h=h.replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>');h=h.replace(/`(.+?)`/g,'<code>$1</code>');return h.split(/\n\n+/).map(p=>'<p>'+p.replace(/\n/g,'<br>')+'</p>').join('')}
async function cSend(){const el=document.getElementById('cinp'),txt=el.value.trim();if(!txt)return;el.value='';const ca=document.getElementById('cmsgs');ca.innerHTML+='<div class="cb u fin"><div class="sdr">You</div><p>'+txt+'</p></div>';ca.innerHTML+='<div class="cb a fin" id="aiL"><div class="sdr">TapeOut AI</div><p style="color:var(--t3)">Thinking...</p></div>';ca.scrollTop=ca.scrollHeight;try{const r=await fetch('/api/ai',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:txt,type:'chat'})}).then(r=>r.json());const ld=document.getElementById('aiL');if(ld)ld.remove();ca.innerHTML+='<div class="cb a fin"><div class="sdr">TapeOut AI</div>'+fmt(r.response||r.error||'No response')+'</div>';ca.scrollTop=ca.scrollHeight}catch(e){const ld=document.getElementById('aiL');if(ld)ld.remove();ca.innerHTML+='<div class="cb a fin"><div class="sdr">TapeOut AI</div><p>Connection error</p></div>'}}
function cQ(q){document.getElementById('cinp').value=q;cSend()}
</script>
</body></html>"""


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8080)
    a = p.parse_args()
    print(f"\n  ◆ TapeOut AI Dashboard → http://localhost:{a.port}\n")
    s = HTTPServer(("0.0.0.0", a.port), Handler)
    try: s.serve_forever()
    except KeyboardInterrupt: s.shutdown()

if __name__ == "__main__":
    main()