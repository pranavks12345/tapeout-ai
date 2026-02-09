"""
RTL-Autopilot Web Dashboard — Production Interface

Features:
  - Multi-file upload (all RTL/constraint/verification types)
  - Claude AI chat for natural language constraints + design guidance
  - Live pipeline monitoring with per-stage progress
  - Interactive decisions: pipeline BLOCKS until user responds
  - AI recommendation on every decision
  - Downloadable output files
  - Real-time console log

Usage:
  python3 dashboard.py [--port 8080]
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

# ═══════════════════════════════════════════════════════════════════════════════
# STATE
# ═══════════════════════════════════════════════════════════════════════════════

state = {
    "status": "idle",
    "progress": [],
    "result": None,
    "decisions_pending": [],
    "decisions_resolved": {},
    "output_dir": "",
    "output_files": [],
    "upload_dir": "",
    "ai_chat": [],
}
lock = threading.Lock()
decision_queue = queue.Queue()
decision_answer = {}
decision_events = {}


def update(**kw):
    with lock:
        state.update(kw)

def add_log(msg, stage="", status="running"):
    with lock:
        state["progress"].append({"msg": msg, "stage": stage, "status": status, "t": time.time()})


# ═══════════════════════════════════════════════════════════════════════════════
# CLAUDE AI
# ═══════════════════════════════════════════════════════════════════════════════

def ai_call(text, req_type="chat", context=""):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return {"error": "ANTHROPIC_API_KEY not set. Add it to .env", "fallback": True}
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=key)

        if req_type == "constraint":
            system = """You are an expert chip design engineer. Convert natural language 
constraints into SDC format. Output ONLY valid SDC commands (no explanation).
If user mentions clock, use create_clock. For I/O timing, set_input_delay/set_output_delay.
For false paths, set_false_path. Make reasonable assumptions, note them as SDC comments."""
            prompt = f"Convert to SDC:\n{text}"
        elif req_type == "decision":
            system = """You are an expert chip design engineer advising on a physical design decision.
Analyze the situation and recommend the BEST option. Be direct and concise."""
            prompt = text
        else:
            system = """You are an expert RTL design engineer. The user is using RTL-Autopilot, 
an autonomous hardware design tool (healing, verification, optimization, physical design).
Answer concisely and practically. Use short paragraphs. Bold key terms with **term**."""
            prompt = text
            if context:
                prompt = f"Current pipeline context:\n{context}\n\nUser: {text}"

        resp = client.messages.create(
            model="claude-sonnet-4-20250514", max_tokens=1000,
            system=system,
            messages=[{"role": "user", "content": prompt}])
        return {"response": resp.content[0].text, "type": req_type}
    except Exception as e:
        return {"error": str(e)}


def ai_analyze_decision(decision):
    opts = "\n".join(f"  [{o['id']}] {o['label']} — {o.get('impact','')}"
                     for o in decision.get('options', []))
    text = f"""Pipeline hit this issue:
PROBLEM: {decision['message']}

OPTIONS:
{opts}

Which option is best? Explain in 1-2 sentences."""
    result = ai_call(text, "decision")
    return result.get("response", "")


# ═══════════════════════════════════════════════════════════════════════════════
# DECISION CALLBACK
# ═══════════════════════════════════════════════════════════════════════════════

def pipeline_decision_callback(decision):
    did = decision["id"]
    ai_advice = ai_analyze_decision(decision)
    decision["ai_advice"] = ai_advice

    with lock:
        state["decisions_pending"].append(decision)

    add_log(f"⚡ Decision needed: {decision['message']}", "decision", "needs_input")
    update(status="needs_input")

    evt = threading.Event()
    decision_events[did] = evt
    evt.wait(timeout=300)

    choice = decision_answer.get(did)
    if choice:
        add_log(f"✅ User chose: {choice}", "decision", "done")
        with lock:
            state["decisions_pending"] = [d for d in state["decisions_pending"] if d["id"] != did]
        update(status="running")
        return choice
    else:
        add_log("⏰ Decision timed out, using AI recommendation", "decision", "warn")
        rec = decision.get("recommendation", {})
        return rec.get("choice", decision["options"][0]["id"] if decision.get("options") else None)


# ═══════════════════════════════════════════════════════════════════════════════
# PIPELINE RUNNER
# ═══════════════════════════════════════════════════════════════════════════════

def run_pipeline(config):
    update(status="running", progress=[], result=None,
           decisions_pending=[], decisions_resolved={}, output_files=[])
    add_log("Initializing pipeline...", "init")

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
            if vf:
                inp = str(vf[0]) if len(vf) == 1 else ud
            else:
                add_log("No RTL files in upload", "error", "error")
                update(status="error")
                return

        if not inp:
            add_log("No input files", "error", "error")
            update(status="error")
            return

        add_log(f"Input: {Path(inp).name}, {freq}MHz, goal={goal}", "init", "done")

        od = Path(config.get("output", "output"))
        od.mkdir(parents=True, exist_ok=True)
        update(output_dir=str(od))

        orch = PipelineOrchestrator(
            target_freq_mhz=freq, verbose=True,
            user_callback=pipeline_decision_callback)

        result = orch.run(str(inp), output_dir=str(od))

        files = [{"name": f.name, "size": f.stat().st_size, "ext": f.suffix.lstrip(".")}
                 for f in sorted(od.iterdir()) if f.is_file()]

        st = "complete" if result.success else "needs_attention"
        update(result=result.get_metrics(), output_files=files, status=st)
        add_log(
            f"{'✅ Success' if result.success else '⚠️ Issues'} — {result.total_time_seconds:.1f}s",
            "complete", "done" if result.success else "warn")

        if result.stage4 and result.stage4.user_decisions_needed:
            for dec in result.stage4.user_decisions_needed:
                if dec["id"] not in state.get("decisions_resolved", {}):
                    dec["ai_advice"] = ai_analyze_decision(dec)
                    with lock:
                        state["decisions_pending"].append(dec)
            update(status="needs_input")

        try:
            from report_generator import generate_report
            generate_report(result, str(od / "report.html"))
        except Exception:
            pass

    except Exception as e:
        add_log(f"Error: {e}", "error", "error")
        update(status="error")
        import traceback
        traceback.print_exc()


# ═══════════════════════════════════════════════════════════════════════════════
# HTTP HANDLER
# ═══════════════════════════════════════════════════════════════════════════════

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/api/status":
            with lock:
                self._json(state)
        elif p == "/api/files":
            od = state.get("output_dir", "")
            files = [{"name": f.name, "size": f.stat().st_size, "ext": f.suffix.lstrip(".")}
                     for f in sorted(Path(od).iterdir()) if f.is_file()] if od and Path(od).exists() else []
            self._json({"files": files})
        elif p.startswith("/api/download/"):
            fn = p.replace("/api/download/", "")
            fp = Path(state.get("output_dir", "")) / fn
            if fp.exists():
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{fn}"')
                self.end_headers()
                self.wfile.write(fp.read_bytes())
            else:
                self.send_error(404)
        elif p == "/" or p == "/index.html":
            self._html(HTML)
        else:
            self.send_error(404)

    def do_POST(self):
        p = urlparse(self.path).path
        if p == "/api/upload":
            self._upload()
        elif p == "/api/run":
            body = self._body()
            threading.Thread(target=run_pipeline, args=(body,), daemon=True).start()
            self._json({"started": True})
        elif p == "/api/decide":
            body = self._body()
            did, choice = body.get("decision_id", ""), body.get("choice", "")
            if did and choice:
                decision_answer[did] = choice
                with lock:
                    state["decisions_resolved"][did] = choice
                if did in decision_events:
                    decision_events[did].set()
                self._json({"ok": True})
            else:
                self._json({"error": "need decision_id and choice"}, 400)
        elif p == "/api/ai":
            body = self._body()
            ctx = ""
            if state.get("result"):
                ctx = json.dumps(state["result"], default=str)[:500]
            result = ai_call(body.get("text", ""), body.get("type", "chat"), ctx)
            with lock:
                state["ai_chat"].append({"role": "user", "content": body.get("text", "")})
                state["ai_chat"].append({"role": "assistant", "content": result.get("response", result.get("error", ""))})
            self._json(result)
        else:
            self.send_error(404)

    def _upload(self):
        ct = self.headers.get("Content-Type", "")
        if "multipart" not in ct:
            self._json({"error": "multipart required"}, 400)
            return
        form = cgi.FieldStorage(fp=self.rfile, headers=self.headers,
                                environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": ct})
        d = Path(tempfile.mkdtemp(prefix="rtl_"))
        saved = []
        items = form["files"] if "files" in form else []
        if not isinstance(items, list):
            items = [items]
        for item in items:
            if item.filename:
                fn = Path(item.filename).name
                (d / fn).write_bytes(item.file.read())
                saved.append(fn)
        update(upload_dir=str(d))
        self._json({"uploaded": saved})

    def _body(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n)) if n else {}

    def _json(self, data, code=200):
        b = json.dumps(data, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(b)

    def _html(self, c):
        b = c.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


# ═══════════════════════════════════════════════════════════════════════════════
# HTML
# ═══════════════════════════════════════════════════════════════════════════════

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RTL-Autopilot</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{
  --bg:#06080f;--bg2:#0c1120;--bg3:#121830;--bg4:#1a2240;
  --bdr:#1a2545;--bdr2:#263060;
  --t1:#f0f2f8;--t2:#94a3c0;--t3:#5a6a88;
  --blue:#5b9cf5;--blue2:#3d7ed9;--green:#5dd4a0;--yellow:#f0d060;
  --red:#f07070;--purple:#b090f0;--cyan:#70d8e8;
  --font:'Inter',system-ui,sans-serif;--mono:'JetBrains Mono',monospace;
}
*{margin:0;padding:0;box-sizing:border-box}
body{background:var(--bg);color:var(--t1);font-family:var(--font);font-size:14px;line-height:1.6}

/* ─── LAYOUT: sidebar | main tabs ─── */
.shell{display:grid;grid-template-columns:220px 1fr;min-height:100vh}
@media(max-width:800px){.shell{grid-template-columns:1fr}}

/* ─── SIDEBAR ─── */
.sb{background:var(--bg2);border-right:1px solid var(--bdr);padding:24px 0;display:flex;flex-direction:column;gap:0;overflow-y:auto}
.brand{padding:0 20px 20px;border-bottom:1px solid var(--bdr)}
.brand h1{font-size:16px;font-weight:700;color:var(--blue);letter-spacing:-.3px}
.brand p{font-size:11px;color:var(--t3);text-transform:uppercase;letter-spacing:1.5px;margin-top:2px}
.sb-sec{padding:16px 20px 0}
.sb-sec h3{font-size:10px;font-weight:600;text-transform:uppercase;letter-spacing:1.2px;color:var(--t3);margin-bottom:8px}
.sb-list{list-style:none;font-size:12px;color:var(--t2);line-height:2}
.sb-list span{color:var(--t3)}

/* ─── MAIN AREA ─── */
.main{display:flex;flex-direction:column;height:100vh;overflow:hidden}

/* Tabs */
.tabs{display:flex;background:var(--bg2);border-bottom:1px solid var(--bdr);padding:0 24px;gap:0}
.tab{padding:14px 22px;font-size:13px;font-weight:500;color:var(--t3);cursor:pointer;border-bottom:2px solid transparent;transition:all .15s}
.tab:hover{color:var(--t2)}
.tab.active{color:var(--blue);border-color:var(--blue)}
.tab .badge{background:var(--red);color:white;font-size:9px;font-weight:700;padding:1px 6px;border-radius:10px;margin-left:6px;display:none}
.tab .badge.show{display:inline}

/* Tab panels */
.panels{flex:1;overflow-y:auto;padding:28px 32px;min-height:0}
.panel{display:none}
.panel.active{display:block}

/* ─── CARDS ─── */
.card{background:var(--bg2);border:1px solid var(--bdr);border-radius:14px;padding:24px;margin-bottom:20px}
.ch{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:1.5px;color:var(--t3);margin-bottom:16px;display:flex;align-items:center;gap:8px}

/* ─── UPLOAD ─── */
.drop{border:2px dashed var(--bdr2);border-radius:12px;padding:44px;text-align:center;cursor:pointer;transition:all .2s;background:rgba(91,156,245,0.02)}
.drop:hover,.drop.over{border-color:var(--blue);background:rgba(91,156,245,0.05)}
.drop-title{font-size:15px;font-weight:500}
.drop-sub{font-size:12px;color:var(--t3);margin-top:6px}
.drop input{display:none}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:14px}
.chip{padding:5px 12px;border-radius:6px;font-size:12px;font-family:var(--mono)}
.chip.rtl{background:rgba(91,156,245,0.1);color:var(--blue);border:1px solid rgba(91,156,245,0.2)}
.chip.sdc{background:rgba(240,208,96,0.1);color:var(--yellow);border:1px solid rgba(240,208,96,0.2)}
.chip.vcd{background:rgba(93,212,160,0.1);color:var(--green);border:1px solid rgba(93,212,160,0.2)}
.chip.other{background:rgba(148,163,192,0.08);color:var(--t2);border:1px solid rgba(148,163,192,0.12)}

/* ─── CONTROLS ─── */
.ctrl{display:flex;gap:12px;margin-top:20px;align-items:flex-end}
.field label{display:block;font-size:11px;color:var(--t3);margin-bottom:4px;text-transform:uppercase;letter-spacing:.5px;font-weight:500}
.field input,.field select{background:var(--bg);border:1px solid var(--bdr);border-radius:8px;padding:10px 14px;color:var(--t1);font-family:var(--font);font-size:13px;outline:none;width:100%}
.field input:focus,.field select:focus{border-color:var(--blue)}
.go{flex:1;background:linear-gradient(135deg,var(--blue),var(--blue2));color:white;border:none;border-radius:10px;padding:12px;font-size:14px;font-weight:600;cursor:pointer;font-family:var(--font);transition:opacity .15s}
.go:hover{opacity:.9}
.go:disabled{opacity:.3;cursor:not-allowed}

/* ─── NL CONSTRAINTS ─── */
.nl{background:var(--bg3);border:1px solid var(--bdr);border-radius:10px;padding:16px;margin-top:16px}
.nl-label{font-size:12px;color:var(--purple);font-weight:600;margin-bottom:8px}
.nl textarea{width:100%;background:var(--bg);border:1px solid var(--bdr);border-radius:8px;padding:12px 14px;color:var(--t1);font-size:13px;resize:vertical;min-height:56px;outline:none;font-family:var(--font);line-height:1.5}
.nl textarea:focus{border-color:var(--purple)}
.nl-btns{display:flex;gap:8px;margin-top:10px}
.nl-btn{background:rgba(176,144,240,0.1);color:var(--purple);border:1px solid rgba(176,144,240,0.25);border-radius:7px;padding:8px 16px;font-size:12px;cursor:pointer;font-family:var(--font);font-weight:500;transition:background .15s}
.nl-btn:hover{background:rgba(176,144,240,0.18)}
.nl-out{margin-top:12px;padding:14px;background:var(--bg);border-radius:8px;font-family:var(--mono);font-size:12px;white-space:pre-wrap;color:var(--cyan);max-height:160px;overflow-y:auto;display:none;line-height:1.7;border:1px solid var(--bdr)}

/* ─── PIPELINE STAGES ─── */
.stage{display:flex;align-items:center;gap:12px;padding:12px 16px;background:rgba(255,255,255,0.015);border-radius:8px;margin-bottom:3px}
.stage .si{width:24px;text-align:center;font-size:15px}
.stage .sn{flex:1;font-size:13px;font-weight:500}
.badge{font-size:10px;font-weight:600;letter-spacing:.8px;padding:3px 10px;border-radius:4px}
.badge.wait{color:var(--t3);background:rgba(90,106,132,0.1)}
.badge.run{color:var(--blue);background:rgba(91,156,245,0.12);animation:pulse 1.4s ease infinite}
.badge.done{color:var(--green);background:rgba(93,212,160,0.12)}
.badge.fail{color:var(--red);background:rgba(240,112,112,0.12)}
.badge.warn{color:var(--yellow);background:rgba(240,208,96,0.12)}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.35}}

/* Status pill */
.sp{display:inline-flex;align-items:center;gap:6px;padding:4px 12px;border-radius:20px;font-size:12px;font-weight:600}
.sp .dot{width:7px;height:7px;border-radius:50%}
.sp-idle .dot{background:var(--t3)}.sp-idle{color:var(--t3);background:rgba(90,106,132,0.06)}
.sp-running .dot{background:var(--blue);animation:pulse 1.4s ease infinite}.sp-running{color:var(--blue);background:rgba(91,156,245,0.06)}
.sp-complete .dot{background:var(--green)}.sp-complete{color:var(--green);background:rgba(93,212,160,0.06)}
.sp-error .dot{background:var(--red)}.sp-error{color:var(--red);background:rgba(240,112,112,0.06)}
.sp-needs_input .dot{background:var(--purple);animation:pulse 1.4s ease infinite}.sp-needs_input{color:var(--purple);background:rgba(176,144,240,0.06)}
.sp-needs_attention .dot{background:var(--yellow)}.sp-needs_attention{color:var(--yellow);background:rgba(240,208,96,0.06)}

/* ─── METRICS ─── */
.mg{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.mc{background:var(--bg3);border-radius:10px;padding:16px}
.mc .ml{font-size:10px;color:var(--t3);text-transform:uppercase;letter-spacing:1px;margin-bottom:4px;font-weight:500}
.mc .mv{font-size:22px;font-weight:700;font-family:var(--mono)}

/* ─── FILES ─── */
.fr{display:flex;align-items:center;justify-content:space-between;padding:10px 14px;background:rgba(255,255,255,0.02);border-radius:7px;margin-bottom:3px;font-size:13px}
.fr:hover{background:rgba(255,255,255,0.04)}
.fr .fn{font-family:var(--mono);font-size:12px}
.dl{background:rgba(91,156,245,0.1);color:var(--blue);border:1px solid rgba(91,156,245,0.2);border-radius:5px;padding:4px 10px;font-size:11px;cursor:pointer;font-weight:500}

/* ─── DECISIONS ─── */
.dec{background:rgba(176,144,240,0.05);border:1px solid rgba(176,144,240,0.2);border-radius:12px;padding:20px;margin-bottom:12px}
.dec .dm{font-weight:600;font-size:14px;margin-bottom:10px}
.dec .ai-adv{padding:12px 14px;background:rgba(93,212,160,0.05);border:1px solid rgba(93,212,160,0.15);border-radius:8px;margin-bottom:12px;font-size:13px;color:var(--cyan);line-height:1.6}
.dec .ai-adv::before{content:'🤖 AI: ';color:var(--green);font-weight:600}
.dopt{display:block;width:100%;text-align:left;padding:12px 16px;background:rgba(255,255,255,0.025);border:1px solid var(--bdr);border-radius:8px;margin:5px 0;cursor:pointer;color:var(--t1);font-family:var(--font);font-size:13px;transition:all .12s}
.dopt:hover{border-color:var(--purple);background:rgba(176,144,240,0.06)}
.dopt.rec{border-color:var(--green);background:rgba(93,212,160,0.05)}
.dopt .oid{color:var(--purple);font-weight:600;font-family:var(--mono)}

/* ─── AI CHAT ─── */
.chat-msgs{display:flex;flex-direction:column;gap:14px}
.chat-bubble{padding:14px 18px;border-radius:12px;font-size:13px;line-height:1.7;max-width:100%}
.chat-bubble.user{background:rgba(91,156,245,0.08);border:1px solid rgba(91,156,245,0.15);align-self:flex-end}
.chat-bubble.user::before{content:'You';display:block;font-size:10px;font-weight:600;color:var(--blue);margin-bottom:4px;text-transform:uppercase;letter-spacing:1px}
.chat-bubble.ai{background:rgba(176,144,240,0.06);border:1px solid rgba(176,144,240,0.12)}
.chat-bubble.ai::before{content:'AI Assistant';display:block;font-size:10px;font-weight:600;color:var(--purple);margin-bottom:4px;text-transform:uppercase;letter-spacing:1px}
.chat-bubble p{margin:6px 0}
.chat-bubble strong{color:var(--cyan)}
.chat-bubble code{background:rgba(255,255,255,0.06);padding:1px 5px;border-radius:3px;font-family:var(--mono);font-size:12px}
.chat-input-row{display:flex;gap:8px;margin-top:20px}
.chat-input-row input{flex:1;background:var(--bg);border:1px solid var(--bdr);border-radius:8px;padding:12px 14px;color:var(--t1);font-size:13px;font-family:var(--font);outline:none}
.chat-input-row input:focus{border-color:var(--purple)}
.chat-input-row button{background:linear-gradient(135deg,var(--purple),#9070d0);color:white;border:none;border-radius:8px;padding:12px 20px;font-size:13px;cursor:pointer;font-weight:600;font-family:var(--font)}
.chat-quick{display:flex;gap:6px;margin-bottom:16px;flex-wrap:wrap}
.chat-qb{background:rgba(176,144,240,0.08);color:var(--purple);border:1px solid rgba(176,144,240,0.18);border-radius:6px;padding:6px 12px;font-size:11px;cursor:pointer;font-family:var(--font);transition:background .15s}
.chat-qb:hover{background:rgba(176,144,240,0.15)}

/* ─── LOG ─── */
.log{background:var(--bg);border:1px solid var(--bdr);border-radius:8px;padding:14px 16px;font-family:var(--mono);font-size:11px;max-height:200px;overflow-y:auto;color:var(--t2);white-space:pre-wrap;line-height:1.9}

.hidden{display:none!important}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:900px){.two{grid-template-columns:1fr}.sb{display:none}}
</style>
</head>
<body>
<div class="shell">

<!-- ═══ SIDEBAR ═══ -->
<div class="sb">
  <div class="brand"><h1>⚡ RTL-Autopilot</h1><p>Hardware Autopilot</p></div>
  <div class="sb-sec"><h3>Supported Files</h3>
    <ul class="sb-list">
      <li>.v .sv .vh <span>— RTL</span></li>
      <li>.sdc .xdc <span>— Constraints</span></li>
      <li>.upf <span>— Power</span></li>
      <li>.vcd <span>— Waveforms</span></li>
      <li>.lib .lef .def <span>— Libraries</span></li>
    </ul>
  </div>
  <div class="sb-sec"><h3>Pipeline</h3>
    <ul class="sb-list">
      <li>0. Foundation</li>
      <li>1. RTL Healing</li>
      <li>2. Verification</li>
      <li>3. Optimization</li>
      <li>4. Timing Analysis</li>
      <li>5. Physical Design</li>
    </ul>
  </div>
  <div class="sb-sec"><h3>AI Features</h3>
    <ul class="sb-list">
      <li>NL → SDC constraints</li>
      <li>Decision guidance</li>
      <li>Design chat</li>
      <li>KG-powered reasoning</li>
    </ul>
  </div>
</div>

<!-- ═══ MAIN ═══ -->
<div class="main">

  <!-- Tabs -->
  <div class="tabs">
    <div class="tab active" onclick="switchTab('design')">Design</div>
    <div class="tab" onclick="switchTab('pipeline')">Pipeline</div>
    <div class="tab" onclick="switchTab('results')">Results</div>
    <div class="tab" onclick="switchTab('ai')" id="tabAI">AI Chat</div>
  </div>

  <div class="panels">

    <!-- ═══ TAB: DESIGN ═══ -->
    <div class="panel active" id="panelDesign">
      <div class="card">
        <div class="ch">📂 Upload Design</div>
        <div class="drop" id="dz" onclick="document.getElementById('fi').click()">
          <div class="drop-title">Drop files here or click to browse</div>
          <div class="drop-sub">.v .sv .vh .sdc .xdc .upf .vcd .lib .lef .tcl</div>
          <input type="file" id="fi" multiple accept=".v,.sv,.vh,.sdc,.xdc,.upf,.vcd,.tcl,.lib,.lef,.def">
        </div>
        <div class="chips" id="chips"></div>

        <div class="nl">
          <div class="nl-label">🤖 Natural Language Constraints</div>
          <textarea id="nlText" placeholder="e.g. '100MHz clock on clk, 2ns input delay, optimize for low power'"></textarea>
          <div class="nl-btns">
            <button class="nl-btn" onclick="nlCall('constraint')">🔧 Convert → SDC</button>
            <button class="nl-btn" onclick="nlCall('guidance')">💡 Analyze Design</button>
          </div>
          <div class="nl-out" id="nlOut"></div>
        </div>

        <div class="ctrl">
          <div class="field" style="width:120px"><label>Frequency</label><input type="number" id="freq" value="100" min="1" placeholder="MHz"></div>
          <div class="field" style="width:130px"><label>Goal</label>
            <select id="goal"><option value="balanced">Balanced</option><option value="power">Low Power</option><option value="area">Min Area</option><option value="speed">Max Speed</option></select>
          </div>
          <button class="go" id="goBtn" onclick="go()" disabled>▶  Run Autopilot</button>
        </div>
      </div>
    </div>

    <!-- ═══ TAB: PIPELINE ═══ -->
    <div class="panel" id="panelPipeline">
      <div class="card">
        <div class="ch" style="justify-content:space-between">
          <span>📊 Pipeline Progress</span>
          <span class="sp sp-idle" id="sp"><span class="dot"></span><span id="stxt">Idle</span></span>
        </div>
        <div id="stages">
          <div class="stage" data-s="foundation"><div class="si">🏗️</div><div class="sn">Foundation</div><div class="badge wait">WAIT</div></div>
          <div class="stage" data-s="stage1"><div class="si">🔧</div><div class="sn">RTL Healing</div><div class="badge wait">WAIT</div></div>
          <div class="stage" data-s="stage2"><div class="si">✅</div><div class="sn">Verification</div><div class="badge wait">WAIT</div></div>
          <div class="stage" data-s="stage3"><div class="si">⚡</div><div class="sn">Optimization</div><div class="badge wait">WAIT</div></div>
          <div class="stage" data-s="timing"><div class="si">⏱️</div><div class="sn">Timing</div><div class="badge wait">WAIT</div></div>
          <div class="stage" data-s="stage4"><div class="si">🏭</div><div class="sn">Physical Design</div><div class="badge wait">WAIT</div></div>
        </div>
      </div>

      <!-- Decisions -->
      <div class="hidden" id="decCard">
        <div class="card" style="border-color:rgba(176,144,240,0.3)">
          <div class="ch" style="color:var(--purple)">⚡ Action Required — Pipeline is waiting</div>
          <div id="decArea"></div>
        </div>
      </div>

      <div class="card">
        <div class="ch">💻 Console</div>
        <div class="log" id="log">RTL-Autopilot ready.</div>
      </div>
    </div>

    <!-- ═══ TAB: RESULTS ═══ -->
    <div class="panel" id="panelResults">
      <div class="two" id="resArea">
        <div class="card"><div class="ch">📊 Metrics</div><div class="mg" id="mg"><div style="color:var(--t3);font-size:13px">Run pipeline to see results</div></div></div>
        <div class="card"><div class="ch">📁 Output Files</div><div id="fa"><div style="color:var(--t3);font-size:13px">No outputs yet</div></div></div>
      </div>
    </div>

    <!-- ═══ TAB: AI CHAT ═══ -->
    <div class="panel" id="panelAi">
      <div class="card">
        <div class="ch">🤖 AI Design Assistant</div>
        <div class="chat-quick">
          <button class="chat-qb" onclick="chatQ('What should I check before running?')">Pre-run check</button>
          <button class="chat-qb" onclick="chatQ('Explain the current errors')">Explain errors</button>
          <button class="chat-qb" onclick="chatQ('How can I improve timing closure?')">Fix timing</button>
          <button class="chat-qb" onclick="chatQ('Suggest power optimization strategies')">Power tips</button>
          <button class="chat-qb" onclick="chatQ('What do the coverage results mean?')">Coverage help</button>
        </div>
        <div class="chat-msgs" id="chatArea">
          <div class="chat-bubble ai"><p>Ready to help with your RTL design. Ask about constraints, optimization, timing, or anything about the pipeline.</p></div>
        </div>
        <div class="chat-input-row">
          <input type="text" id="chatIn" placeholder="Ask about your design..." onkeydown="if(event.key==='Enter')chatSend()">
          <button onclick="chatSend()">Send</button>
        </div>
      </div>
    </div>

  </div><!-- panels -->
</div><!-- main -->
</div><!-- shell -->

<script>
let files=[],poll=null,aiSdc='',lastLog='';

// ─── TABS ───
function switchTab(id){
  document.querySelectorAll('.tab').forEach(t=>t.classList.remove('active'));
  document.querySelectorAll('.panel').forEach(p=>p.classList.remove('active'));
  document.querySelector(`.tab[onclick*="${id}"]`).classList.add('active');
  document.getElementById('panel'+id.charAt(0).toUpperCase()+id.slice(1)).classList.add('active');
}

// ─── UPLOAD ───
const dz=document.getElementById('dz');
dz.ondragover=e=>{e.preventDefault();dz.classList.add('over')};
dz.ondragleave=()=>dz.classList.remove('over');
dz.ondrop=e=>{e.preventDefault();dz.classList.remove('over');addF(e.dataTransfer.files)};
document.getElementById('fi').onchange=e=>addF(e.target.files);

function addF(fl){
  files=Array.from(fl);
  const ex={v:'rtl',sv:'rtl',vh:'rtl',sdc:'sdc',xdc:'sdc',vcd:'vcd'};
  document.getElementById('chips').innerHTML=files.map(f=>{
    const e=f.name.split('.').pop();
    return`<div class="chip ${ex[e]||'other'}">${f.name}</div>`;
  }).join('');
  document.getElementById('goBtn').disabled=!files.length;
  lg('📁 '+files.map(f=>f.name).join(', '));
}

// ─── NL CONSTRAINTS ───
async function nlCall(t){
  const txt=document.getElementById('nlText').value;if(!txt.trim())return;
  const el=document.getElementById('nlOut');el.style.display='block';el.textContent='⏳ Generating...';
  const r=await fetch('/api/ai',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({text:txt,type:t})}).then(r=>r.json());
  if(r.error){el.textContent='⚠️ '+r.error}
  else{el.textContent=r.response;if(t==='constraint'){aiSdc=r.response;lg('🤖 SDC generated')}}
}

// ─── RUN ───
async function go(){
  if(!files.length)return;
  document.getElementById('goBtn').disabled=true;
  switchTab('pipeline');
  lg('⬆ Uploading...');
  const fd=new FormData();files.forEach(f=>fd.append('files',f));
  const u=await fetch('/api/upload',{method:'POST',body:fd}).then(r=>r.json());
  lg('✅ '+u.uploaded.join(', '));
  const freq=parseFloat(document.getElementById('freq').value)||100;
  const goal=document.getElementById('goal').value;
  lg('🚀 Starting at '+freq+'MHz ('+goal+')');
  await fetch('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({freq,goal,output:'output',ai_sdc:aiSdc})});
  if(poll)clearInterval(poll);poll=setInterval(pollSt,800);
}

// ─── POLL ───
function pollSt(){
  fetch('/api/status').then(r=>r.json()).then(d=>{
    const sp=document.getElementById('sp');
    sp.className='sp sp-'+d.status;
    const lb={idle:'Idle',running:'Running',complete:'Complete',error:'Error',
      needs_input:'Waiting for You',needs_attention:'Attention'};
    document.getElementById('stxt').textContent=lb[d.status]||d.status;
    upStages(d.progress||[]);
    if(d.progress&&d.progress.length){const m=d.progress[d.progress.length-1].msg;if(m&&m!==lastLog){lg(m);lastLog=m}}
    if(d.result)showM(d.result);
    if(d.output_files&&d.output_files.length)showF(d.output_files);
    if(d.decisions_pending&&d.decisions_pending.length){showDec(d.decisions_pending);switchTab('pipeline')}
    else document.getElementById('decCard').classList.add('hidden');
    if(['complete','needs_attention'].includes(d.status)){clearInterval(poll);document.getElementById('goBtn').disabled=false;switchTab('results')}
    if(d.status==='error'){clearInterval(poll);document.getElementById('goBtn').disabled=false}
  });
}

function upStages(prog){
  const map={foundation:'foundation',healing:'stage1','stage 1':'stage1',verif:'stage2','stage 2':'stage2',
    optim:'stage3','stage 3':'stage3',timing:'timing','stage 4':'stage4',physical:'stage4'};
  const found={};
  prog.forEach(p=>{const m=(p.stage+' '+p.msg).toLowerCase();for(const[k,v]of Object.entries(map))if(m.includes(k))found[v]=p.status});
  document.querySelectorAll('.stage').forEach(el=>{
    const s=el.dataset.s,st=found[s],b=el.querySelector('.badge');
    if(st==='done'){b.className='badge done';b.textContent='DONE'}
    else if(st==='running'){b.className='badge run';b.textContent='RUN'}
    else if(st==='error'){b.className='badge fail';b.textContent='FAIL'}
    else if(st==='warn'){b.className='badge warn';b.textContent='WARN'}
  });
}

function showM(m){
  const items=[['Status',m.success?'✅ Pass':'⚠️ Issues'],['Time',(m.total_time_s||0).toFixed(1)+'s'],['Modules',m.modules],
    ['Fixed',m.s1_errors_fixed],['WNS',(m.timing_wns_ns||m.s4_wns_ns||0).toFixed(2)+'ns'],
    ['Freq',(m.timing_achieved_freq_mhz||m.s4_achieved_freq_mhz||0).toFixed(0)+'MHz'],
    ['Cells',m.timing_num_cells||m.s4_num_cells||'—']];
  document.getElementById('mg').innerHTML=items.filter(([,v])=>v&&v!=='—'&&v!=='0ns'&&v!=='0MHz')
    .map(([l,v])=>`<div class="mc"><div class="ml">${l}</div><div class="mv">${v}</div></div>`).join('');
}

function showF(files){
  const ic={v:'📄',sv:'📄',json:'📊',html:'🌐',sdc:'⏱️',gds:'🏭',def:'📐'};
  document.getElementById('fa').innerHTML=files.map(f=>{
    const sz=f.size>1024?(f.size/1024).toFixed(1)+'KB':f.size+'B';
    return`<div class="fr"><span class="fn">${ic[f.ext]||'📎'} ${f.name}</span><span style="font-size:12px;color:var(--t3)">${sz}</span><button class="dl" onclick="window.open('/api/download/${f.name}')">Download</button></div>`;
  }).join('');
}

function showDec(decs){
  document.getElementById('decCard').classList.remove('hidden');
  document.getElementById('decArea').innerHTML=decs.map(d=>{
    const adv=d.ai_advice?`<div class="ai-adv">${d.ai_advice}</div>`:'';
    const rec=d.recommendation;
    const opts=(d.options||[]).map(o=>{
      const isRec=rec&&rec.choice===o.id;
      return`<button class="dopt${isRec?' rec':''}" onclick="dec('${d.id}','${o.id}')">
        <span class="oid">${o.id}</span> — ${o.label}${isRec?' ⭐ Recommended':''}
        <div style="font-size:11px;color:var(--t3);margin-top:2px">${o.impact||''}</div></button>`;
    }).join('');
    return`<div class="dec"><div class="dm">${d.message}</div>${adv}${opts}</div>`;
  }).join('');
}

function dec(did,ch){
  fetch('/api/decide',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({decision_id:did,choice:ch})}).then(()=>{
    lg('✅ Decision: '+ch);
    document.getElementById('decCard').classList.add('hidden');
  });
}

// ─── AI CHAT ───
function fmtAI(text){
  // Basic markdown: **bold**, `code`, paragraphs
  let h=text.replace(/&/g,'&amp;').replace(/</g,'&lt;');
  h=h.replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>');
  h=h.replace(/`(.+?)`/g,'<code>$1</code>');
  h=h.split(/\n\n+/).map(p=>'<p>'+p.replace(/\n/g,'<br>')+'</p>').join('');
  return h;
}
async function chatSend(){
  const el=document.getElementById('chatIn');
  const txt=el.value.trim();if(!txt)return;el.value='';
  const ca=document.getElementById('chatArea');
  ca.innerHTML+=`<div class="chat-bubble user"><p>${txt}</p></div>`;
  ca.innerHTML+=`<div class="chat-bubble ai" id="aiLoading"><p style="color:var(--t3)">Thinking...</p></div>`;
  ca.scrollTop=ca.scrollHeight;
  const r=await fetch('/api/ai',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({text:txt,type:'chat'})}).then(r=>r.json());
  const ld=document.getElementById('aiLoading');
  if(ld)ld.remove();
  ca.innerHTML+=`<div class="chat-bubble ai">${fmtAI(r.response||r.error||'No response')}</div>`;
  ca.scrollTop=ca.scrollHeight;
}
function chatQ(q){document.getElementById('chatIn').value=q;chatSend()}

function lg(m){const el=document.getElementById('log');el.textContent+='\n'+m;el.scrollTop=el.scrollHeight}
</script>
</body>
</html>"""


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8080)
    a = p.parse_args()
    print(f"\n  ⚡ RTL-Autopilot Dashboard → http://localhost:{a.port}\n")
    s = HTTPServer(("0.0.0.0", a.port), Handler)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        s.shutdown()

if __name__ == "__main__":
    main()
