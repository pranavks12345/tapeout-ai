"""
═══════════════════════════════════════════════════════════════════════════════
INTERACTIVE PIPELINE CONTROLLER — TapeOut AI

The brain between the user and the pipeline. Manages:
  1. Pre-pipeline wizard (upload → testbench? → constraints? → context? → go)
  2. Stage-by-stage execution with FULL results + human approval
  3. Mid-pipeline user input: classify → route → act
  4. Retry logic: re-run any stage with updated context
  5. Smart answers: questions answered from results, constraints update pipeline

This is NOT the pipeline orchestrator. This WRAPS it and adds the human loop.
═══════════════════════════════════════════════════════════════════════════════
"""

import time
import logging
import threading
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass, field

from shared.config import get_ai_client, AI_MODEL, AI_TOKENS_ANALYSIS, extract_json_from_response
from shared.constraints import ConstraintManager, classify_input_via_api

logger = logging.getLogger("tapeout.interactive")


# ═══════════════════════════════════════════════════════════════════════════════
# DATA TYPES
# ═══════════════════════════════════════════════════════════════════════════════

class PipelinePhase(Enum):
    SETUP = "setup"             # Wizard: collecting files + config
    RUNNING = "running"         # A stage is executing
    AWAITING_REVIEW = "review"  # Stage done, waiting for user approval
    AWAITING_INPUT = "input"    # Asking user for something specific
    COMPLETE = "complete"       # All done
    ERROR = "error"             # Unrecoverable failure


class StageID(Enum):
    FOUNDATION = "foundation"
    HEALING = "stage1"
    VERIFICATION = "stage2"
    OPTIMIZATION = "stage3"
    TIMING = "timing"
    PHYSICAL = "stage4"


STAGE_ORDER = [
    StageID.FOUNDATION, StageID.HEALING, StageID.VERIFICATION,
    StageID.OPTIMIZATION, StageID.TIMING, StageID.PHYSICAL,
]

STAGE_NAMES = {
    StageID.FOUNDATION: "Foundation Analysis",
    StageID.HEALING: "RTL Healing",
    StageID.VERIFICATION: "Verification",
    StageID.OPTIMIZATION: "Power & Area Optimization",
    StageID.TIMING: "Static Timing Analysis",
    StageID.PHYSICAL: "Physical Design & GDS",
}


@dataclass
class FileUpload:
    path: Path
    filename: str
    category: str       # "rtl", "testbench", "sdc", "vcd", "lib", "other"
    size_bytes: int = 0


@dataclass
class StageReport:
    """Rich summary of what a stage did — shown to user for approval."""
    stage: StageID
    status: str                 # "success", "warning", "error"
    summary: str                # One-line summary
    details: List[str]          # Detailed bullet points
    metrics: Dict[str, Any] = field(default_factory=dict)
    output_files: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    raw_result: Any = None      # The actual stage result object
    duration_s: float = 0.0


@dataclass
class UserAction:
    """What the user decided at a checkpoint."""
    action: str             # "approve", "retry", "skip", "modify", "ask"
    message: str = ""       # User's text input (for modify/ask)
    files: List[Path] = field(default_factory=list)  # New files provided


@dataclass
class ControllerState:
    phase: PipelinePhase = PipelinePhase.SETUP
    current_stage: Optional[StageID] = None
    completed_stages: List[StageID] = field(default_factory=list)
    skipped_stages: List[StageID] = field(default_factory=list)
    stage_reports: Dict[str, StageReport] = field(default_factory=dict)
    files: List[FileUpload] = field(default_factory=list)
    config: Dict[str, Any] = field(default_factory=dict)
    user_context: str = ""
    pipeline_result: Any = None
    errors: List[str] = field(default_factory=list)
    # Pre-pipeline wizard state
    wizard_step: int = 0        # 0=upload, 1=testbench, 2=constraints, 3=context, 4=ready


# ═══════════════════════════════════════════════════════════════════════════════
# CONTROLLER
# ═══════════════════════════════════════════════════════════════════════════════

class InteractivePipelineController:
    """
    Manages the entire human-in-the-loop pipeline flow.
    
    The dashboard calls this controller for everything:
      - controller.upload_files(files) → classify and store
      - controller.wizard_next(user_input) → advance wizard
      - controller.start_pipeline() → begin execution
      - controller.handle_user_input(text) → mid-pipeline routing
      - controller.handle_stage_decision(action) → approve/retry/skip
      - controller.get_state() → current state for UI rendering
    """

    def __init__(self, emit_fn: Optional[Callable] = None):
        """
        Args:
            emit_fn: callback(event_type, data) for pushing updates to UI.
                     event_type: "log", "stage_update", "checkpoint", "question", "complete"
        """
        self.state = ControllerState()
        self.cm = ConstraintManager()
        self.emit = emit_fn or (lambda t, d: None)
        self._pipeline_thread = None
        self._pending_decision = threading.Event()
        self._user_decision: Optional[UserAction] = None
        self._lock = threading.Lock()
        self.ai_client = get_ai_client()

    # ═══════════════════════════════════════════════════════════════════
    # PRE-PIPELINE WIZARD
    # ═══════════════════════════════════════════════════════════════════

    def upload_files(self, files: List[Dict]) -> Dict:
        """
        Classify uploaded files and return categorization.
        files: [{"path": Path, "filename": str, "size": int}, ...]
        """
        categorized = {"rtl": [], "testbench": [], "sdc": [], "vcd": [], "lib": [], "other": []}

        for f in files:
            path = Path(f["path"])
            name = f.get("filename", path.name).lower()
            size = f.get("size", 0)

            # Smart classification
            if name.endswith(('.sdc', '.xdc')):
                cat = "sdc"
            elif name.endswith('.upf'):
                cat = "sdc"  # power constraints go with timing
            elif name.endswith('.vcd'):
                cat = "vcd"
            elif name.endswith(('.lib', '.lef')):
                cat = "lib"
            elif any(kw in name for kw in ('_tb', 'testbench', '_test', 'tb_', 'test_')):
                cat = "testbench"
            elif name.endswith(('.v', '.sv', '.vh')):
                cat = "rtl"
            else:
                cat = "other"

            upload = FileUpload(path=path, filename=f.get("filename", path.name),
                                category=cat, size_bytes=size)
            self.state.files.append(upload)
            categorized[cat].append(upload.filename)

        # Advance wizard if RTL files detected
        if categorized["rtl"] and self.state.wizard_step == 0:
            self.state.wizard_step = 1

        return {
            "categorized": {k: v for k, v in categorized.items() if v},
            "total": len(files),
            "wizard_step": self.state.wizard_step,
            "next_prompt": self._wizard_prompt(),
        }

    def wizard_respond(self, response: str, files: Optional[List[Dict]] = None) -> Dict:
        """
        Handle user response at current wizard step.
        Returns next prompt or ready-to-go signal.
        """
        step = self.state.wizard_step

        if step == 1:  # Testbench step
            resp_l = response.lower().strip()
            if resp_l in ('skip', 'no', 'none', "don't have one", "generate one"):
                self.state.wizard_step = 2
            elif files:
                self.upload_files(files)
                self.state.wizard_step = 2
            elif resp_l:
                # User typed something — might be a file path or just "skip"
                self.state.wizard_step = 2

        elif step == 2:  # Constraints step
            resp_l = response.lower().strip()
            if resp_l in ('skip', 'no', 'none'):
                self.state.wizard_step = 3
            elif files:
                self.upload_files(files)
                self.state.wizard_step = 3
            else:
                # Treat as NLP constraint
                if response.strip():
                    self.cm.add_from_text(response)
                self.state.wizard_step = 3

        elif step == 3:  # Additional context step
            if response.strip():
                self.state.user_context = response.strip()
                self.cm.add_from_text(response)
            self.state.wizard_step = 4

        elif step == 4:  # Ready — user confirms config
            self.state.wizard_step = 5  # Go

        return {
            "wizard_step": self.state.wizard_step,
            "prompt": self._wizard_prompt(),
            "ready": self.state.wizard_step >= 5,
            "config_summary": self._config_summary(),
        }

    def _wizard_prompt(self) -> Dict:
        """Return the current wizard step's prompt."""
        prompts = {
            0: {"title": "Upload your RTL design",
                "message": "Drop your Verilog (.v) files to get started.",
                "type": "upload", "required": True},
            1: {"title": "Do you have a testbench?",
                "message": "If you have a testbench, we'll run it before and after healing "
                           "to verify correctness. If not, we'll generate one.",
                "type": "choice",
                "options": ["Upload testbench", "Skip — generate one for me"],
                "required": False},
            2: {"title": "Any timing or design constraints?",
                "message": "Provide SDC files or describe constraints in plain English.\n"
                           "Examples: '200MHz clock', 'active-low reset', '10ns input delay'",
                "type": "text_or_upload",
                "placeholder": "e.g. 200MHz target, prioritize power over area...",
                "required": False},
            3: {"title": "Anything else the AI should know?",
                "message": "Design intent, known issues, areas to focus on, things to skip...",
                "type": "text",
                "placeholder": "e.g. 'The FSM in state FAULT should trigger error_out', "
                               "'Skip physical design', 'Focus on edge case testing'...",
                "required": False},
            4: {"title": "Ready to run",
                "message": "Review your configuration and start the pipeline.",
                "type": "confirm",
                "summary": self._config_summary()},
        }
        return prompts.get(self.state.wizard_step, {"title": "Ready", "type": "confirm"})

    def _config_summary(self) -> Dict:
        rtl = [f.filename for f in self.state.files if f.category == "rtl"]
        tb = [f.filename for f in self.state.files if f.category == "testbench"]
        sdc = [f.filename for f in self.state.files if f.category == "sdc"]
        return {
            "rtl_files": rtl,
            "testbench_files": tb,
            "constraint_files": sdc,
            "has_testbench": len(tb) > 0,
            "user_context": self.state.user_context[:200] if self.state.user_context else "",
            "constraints_summary": self.cm.summary or "None specified",
            "freq_mhz": self.cm.constraints.timing.target_freq_mhz,
            "priority": self.cm.constraints.optimization.priority.value,
        }

    # ═══════════════════════════════════════════════════════════════════
    # PIPELINE EXECUTION
    # ═══════════════════════════════════════════════════════════════════

    def start_pipeline(self, config: Optional[Dict] = None) -> bool:
        """Start the pipeline in a background thread."""
        if self.state.phase == PipelinePhase.RUNNING:
            return False

        if config:
            self.state.config = config
            if "freq" in config:
                self.cm.add_from_params(target_freq_mhz=float(config["freq"]))
            if "goal" in config:
                goals = {"power": (True, False), "area": (False, True),
                          "balanced": (True, True), "speed": (False, False)}
                pw, ar = goals.get(config["goal"], (True, True))
                self.cm.constraints.optimization.optimize_power = pw
                self.cm.constraints.optimization.optimize_area = ar
            if config.get("constraints"):
                self.cm.add_from_text(config["constraints"])

        self.state.phase = PipelinePhase.RUNNING
        self._pipeline_thread = threading.Thread(target=self._run_pipeline, daemon=True)
        self._pipeline_thread.start()
        return True

    def _run_pipeline(self):
        """Execute the pipeline with human gates after every stage."""
        try:
            from orchestrator.pipeline_orchestrator import PipelineOrchestrator

            rtl_files = [f.path for f in self.state.files if f.category == "rtl"]
            tb_files = [f.path for f in self.state.files if f.category == "testbench"]
            sdc_files = [f.path for f in self.state.files if f.category == "sdc"]
            vcd_files = [f.path for f in self.state.files if f.category == "vcd"]

            if not rtl_files:
                self._emit_error("No RTL files uploaded")
                return

            # Determine input path
            input_path = rtl_files[0] if len(rtl_files) == 1 else rtl_files[0].parent

            freq = self.cm.constraints.timing.target_freq_mhz
            orch = PipelineOrchestrator(
                target_freq_mhz=freq,
                optimize_power=self.cm.constraints.optimization.optimize_power,
                optimize_area=self.cm.constraints.optimization.optimize_area,
                target_coverage=self.cm.constraints.verification.min_coverage,
                verbose=True,
                user_callback=self._stage_gate,
                sdc_files=sdc_files,
                vcd_files=vcd_files,
                user_constraints=self.state.user_context,
            )

            result = orch.run(input_path)
            self.state.pipeline_result = result

            self.state.phase = PipelinePhase.COMPLETE
            self.emit("complete", {
                "success": result.success if hasattr(result, 'success') else True,
                "duration_s": result.duration_s if hasattr(result, 'duration_s') else 0,
            })

        except Exception as e:
            logger.exception("Pipeline failed")
            self._emit_error(str(e))

    def _stage_gate(self, decision: Dict) -> str:
        """
        Called by pipeline orchestrator at every checkpoint.
        Pauses execution, presents to user, waits for response.
        """
        stage_name = decision.get("stage", "unknown")
        self.state.phase = PipelinePhase.AWAITING_REVIEW
        self.state.current_stage = stage_name

        # Emit checkpoint to UI
        self.emit("checkpoint", decision)

        # Wait for user decision
        self._pending_decision.clear()
        self._user_decision = None
        self._pending_decision.wait()  # Blocks until user responds

        action = self._user_decision
        if action is None:
            return "continue"

        # Handle the decision
        if action.action == "approve":
            return "continue"
        elif action.action == "retry":
            # Update constraints with user feedback if provided
            if action.message:
                self.cm.add_from_text(action.message)
                self.state.user_context += f"\n{action.message}"
            return "retry"
        elif action.action == "skip":
            return "skip"
        elif action.action == "modify":
            # User provided new constraints/context
            if action.message:
                self.cm.add_from_text(action.message)
                self.state.user_context += f"\n{action.message}"
            return "retry"  # Retry with new context
        else:
            return "continue"

    # ═══════════════════════════════════════════════════════════════════
    # MID-PIPELINE USER INPUT
    # ═══════════════════════════════════════════════════════════════════

    def handle_user_input(self, text: str, files: Optional[List[Dict]] = None) -> Dict:
        """
        Handle ANY user input at ANY point in the pipeline.
        Classifies the input, routes it appropriately, returns response.
        """
        # Handle file uploads
        if files:
            result = self.upload_files(files)
            return {"type": "file_upload", "data": result}

        if not text or not text.strip():
            return {"type": "empty"}

        # If we're in wizard mode, advance wizard
        if self.state.phase == PipelinePhase.SETUP:
            return {"type": "wizard", "data": self.wizard_respond(text)}

        # If we're waiting for a stage review decision
        if self.state.phase == PipelinePhase.AWAITING_REVIEW:
            return self._handle_review_input(text)

        # Classify the input via API
        classification = classify_input_via_api(text)
        action = classification.get("action", "question")

        if action == "question":
            # Answer from current results
            answer = self._answer_question(text)
            return {"type": "answer", "text": answer}

        elif action == "constraint":
            # Add to constraints, inform user
            self.cm.add_from_text(text)
            self.state.user_context += f"\n{text}"
            affects = classification.get("affects_stages", [])
            return {
                "type": "constraint_added",
                "text": f"Constraint noted. This affects: {', '.join(affects) or 'all stages'}.",
                "requires_rerun": classification.get("requires_rerun", False),
                "rerun_from": classification.get("rerun_from"),
            }

        elif action == "override":
            # Handle overrides like "skip physical", "restart from stage 2"
            return self._handle_override(text, classification)

        elif action == "file_update":
            return {"type": "needs_file", "text": "Please upload the file using the file upload area."}

        return {"type": "acknowledged", "text": "Got it. I'll apply this going forward."}

    def _handle_review_input(self, text: str) -> Dict:
        """Handle user input while waiting for stage review decision."""
        text_l = text.lower().strip()

        # Direct approval keywords
        if text_l in ('approve', 'yes', 'ok', 'continue', 'next', 'looks good', 'lgtm', 'go'):
            self.submit_decision(UserAction(action="approve"))
            return {"type": "decision", "action": "approve"}

        # Retry keywords
        if text_l.startswith(('retry', 'redo', 'again', 'rerun', 're-run')):
            msg = text[len(text_l.split()[0]):].strip() if len(text_l.split()) > 1 else ""
            self.submit_decision(UserAction(action="retry", message=msg))
            return {"type": "decision", "action": "retry"}

        # Skip keywords
        if text_l.startswith(('skip', 'stop', 'done', 'finish')):
            self.submit_decision(UserAction(action="skip"))
            return {"type": "decision", "action": "skip"}

        # Anything else — treat as modification feedback
        self.submit_decision(UserAction(action="modify", message=text))
        return {"type": "decision", "action": "modify",
                "text": f"Noted: '{text[:80]}'. Retrying with this feedback."}

    def submit_decision(self, action: UserAction):
        """Submit a user decision (from UI button click or text input)."""
        with self._lock:
            self._user_decision = action
            self._pending_decision.set()

    def _handle_override(self, text: str, classification: Dict) -> Dict:
        """Handle override commands like skip, restart."""
        text_l = text.lower()
        if 'skip' in text_l and 'physical' in text_l:
            self.state.skipped_stages.append(StageID.PHYSICAL)
            return {"type": "override", "text": "Physical design will be skipped."}
        if 'skip' in text_l and 'timing' in text_l:
            self.state.skipped_stages.append(StageID.TIMING)
            return {"type": "override", "text": "Timing analysis will be skipped."}
        if 'restart' in text_l or 'start over' in text_l:
            return {"type": "override", "text": "To restart, please refresh and re-upload your files."}
        return {"type": "override", "text": "Override applied."}

    def _answer_question(self, question: str) -> str:
        """Answer a question using current pipeline results + AI."""
        if not self.ai_client:
            return "AI client not available. Check your API key."

        # Build context from all stage results
        context_parts = []
        for sid in STAGE_ORDER:
            report = self.state.stage_reports.get(sid.value)
            if report:
                context_parts.append(
                    f"[{STAGE_NAMES[sid]}] {report.status}: {report.summary}\n"
                    f"  Details: {'; '.join(report.details[:5])}")
                if report.metrics:
                    context_parts.append(f"  Metrics: {report.metrics}")

        context = "\n".join(context_parts) or "Pipeline has not started yet."

        try:
            resp = self.ai_client.messages.create(
                model=AI_MODEL, max_tokens=AI_TOKENS_ANALYSIS,
                messages=[{"role": "user", "content":
                    f"You are TapeOut AI, a chip design assistant. Answer this question "
                    f"based on the current pipeline results.\n\n"
                    f"PIPELINE STATE:\n{context}\n\n"
                    f"USER QUESTION: {question}\n\n"
                    f"Answer concisely and specifically based on the results above. "
                    f"If you don't have enough info, say what's missing."}])
            return resp.content[0].text
        except Exception as e:
            return f"Error generating answer: {e}"

    # ═══════════════════════════════════════════════════════════════════
    # STATE FOR UI
    # ═══════════════════════════════════════════════════════════════════

    def get_state(self) -> Dict:
        """Return full state for UI rendering."""
        return {
            "phase": self.state.phase.value,
            "wizard_step": self.state.wizard_step,
            "wizard_prompt": self._wizard_prompt() if self.state.phase == PipelinePhase.SETUP else None,
            "current_stage": self.state.current_stage,
            "completed_stages": [s.value for s in self.state.completed_stages],
            "skipped_stages": [s.value for s in self.state.skipped_stages],
            "stage_reports": {
                k: {"status": v.status, "summary": v.summary,
                     "details": v.details, "metrics": v.metrics,
                     "warnings": v.warnings, "errors": v.errors,
                     "output_files": v.output_files, "duration_s": v.duration_s}
                for k, v in self.state.stage_reports.items()
            },
            "files": [{"filename": f.filename, "category": f.category,
                        "size": f.size_bytes} for f in self.state.files],
            "config": self._config_summary(),
            "has_errors": bool(self.state.errors),
            "errors": self.state.errors,
        }

    def _emit_error(self, msg: str):
        self.state.errors.append(msg)
        self.state.phase = PipelinePhase.ERROR
        self.emit("error", {"message": msg})
