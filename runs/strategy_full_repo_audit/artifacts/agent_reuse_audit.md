# Agent / Orchestrator Reuse Audit

## Question

The repo carries ~10 kLoC of agent + orchestrator code from the pre-pivot
RTL-Autopilot pipeline (Stage 1 healing, Stage 2 verification, Stage 3
optimization, Stage 4 physical design, timing). None of it is wired into
the FEC engine. What stays, what goes, and what should be revisited later?

## Inventory

| Component | LOC (approx) | Role | Wired into FEC? |
|---|---:|---|---|
| `agents/stage1_healing/` (healer / designer / reasoner / verifier + "ultimate" variants) | ~3 500 | LLM-driven Verilog bug fixer | No |
| `agents/stage2_verification/` (cdc / coverage / simulation / testbench / verilator_coverage) | ~2 000 | LLM + tool drivers for verification | No |
| `agents/stage3_optimization/` (area / power / synthesis / ast / tech_library) | ~2 500 | LLM + Yosys optimization driver | No |
| `agents/stage4_physical/` (drc / lvs / openroad_client / physical_healer / physical_reasoner + pd_knowledge_graph subdir) | ~3 000 | OpenROAD / Magic / OpenLane drivers | No |
| `agents/timing/timing_agent.py` | ~800 | OpenSTA via Docker | No |
| `agents/support/` | 0 | Empty `__init__.py` | n/a |
| `orchestrator/pipeline_orchestrator.py` | 1259 | Foundation → Stage 1–4 master orchestrator | No |
| `orchestrator/interactive_controller.py` | 559 | Human-in-the-loop wizard | No |
| `foundation/foundation_orchestrator.py` | 667 | Builds design DB / FSM extraction | Calls `foundation/sv_converter.py` from the *pipeline* side, not the FEC side |
| `foundation/project_bundle.py`, `query_interface.py`, `design_database.py`, `design_enricher.py`, `design_metrics.py`, `fsm_extractor.py`, `sdc_parser.py`, `vcd_parser.py`, `tool_integration.py`, `constraint_validator.py` | ~3 000 | Design discovery + metrics + constraints + parsers | No |

Total agent/orchestrator surface: ~17 kLoC. **None of it is on the wedge
critical path.** The FEC engine has zero dependencies on `agents/` or
`orchestrator/` (verified by `grep -n '^from\|^import' shared/formal_equivalence.py`).

## Classification

| Component | Classification | Why |
|---|---|---|
| `agents/stage1_healing/` | **DEFER_AND_DOWNSIZE** | Has reusable prompt patterns for Phase 6 AI repair. Pick one healer prompt + one verifier prompt, adapt them to consume a FEC counterexample, and discard the rest. |
| `agents/stage2_verification/simulation_agent.py` | **DEFER** | Could become a CEX-replay agent for the eval harness (Phase 5). Today it talks to Stage 2; not the wedge. |
| `agents/stage2_verification/testbench_agent.py` | **DEFER** | Could generate one-cycle testbenches for CEX replay. Same logic as above. |
| `agents/stage2_verification/{cdc,coverage,verilator_coverage}.py` | **DEFER** | Not wedge-relevant. Coverage / CDC are pipeline concerns. |
| `agents/stage3_optimization/` | **DEFER** | The wedge is "prove what AI ships". Optimization is downstream. |
| `agents/stage4_physical/` | **DELETE_LATER** | CLAUDE.md §4 hard rule: no Stage 4 / physical design. Dead weight for TapeOut. |
| `agents/timing/` | **DELETE_LATER** | OpenSTA-based timing closure. Not a wedge surface. |
| `agents/support/` | **DELETE_LATER** | Empty placeholder. |
| `orchestrator/pipeline_orchestrator.py` | **DEFER** | Couples Stages 1–4 and Foundation. Useful as a historical reference for multi-stage glue when Phase 6 AI repair lands. |
| `orchestrator/interactive_controller.py` | **DEFER** | Human-in-the-loop wizard is the wrong UX for a PR-native check. |
| `foundation/foundation_orchestrator.py` + design_* + project_bundle.py + query_interface.py + parsers | **DEFER** | `project_bundle.py`'s multi-file discovery shape is a useful template for the GitHub Action's "which modules changed?" logic, but we should rewrite a 100-line discovery module rather than import the 743-line bundle. |
| `foundation/sv_converter.py` + `dialect_detector.py` | **KEEP_NOW** | Already inside the FEC blast radius (imported by `shared/formal_equivalence.py:_preelaborate_sv`). Not legacy. |

## Useful vs dangerous

| Idea | Useful for | Dangerous because |
|---|---|---|
| Agent-per-stage architecture (`stage1_orchestrator.py`, `stage2_orchestrator.py`, …) | Reference for separation of concerns | Tempts new "let's add an agent for X" thinking — exactly the scope creep CLAUDE.md §4 forbids |
| LLM-as-judge ("ultimate_verifier_agent") | Nothing — we have a real proof engine | If revived, would directly contradict the proof-first wedge |
| Stage 4 physical design pipeline | Nothing | Pure dead weight; out of scope |
| Pipeline orchestrator | Reference for multi-step glue | Couples to legacy DB and Neo4j; do not import |
| Foundation design DB | Multi-file project discovery patterns | 3 kLoC pulled in for a 100-LOC need |
| stage1_healing prompt patterns | **Phase 6 AI repair** — one healer prompt + one verifier prompt + a CEX-replay format | If reused at scale, drags Neo4j / KG / Stage-1 coupling in |
| stage2_verification testbench/simulation agents | **Phase 5 CEX-replay** — one slim agent that takes a CEX and runs iverilog | Same |

## What to do **now** (in 30 days)

- Touch nothing in `agents/` or `orchestrator/`. The CLAUDE.md §6 rule
  ("do not refactor pre-pivot scaffolding as a side effect of other work")
  is binding.
- Document in this file (done) what is reusable and what isn't, so future
  Claude Code sessions don't re-discover the same answer.

## What to do **next** (in 60–90 days)

- After Phase 2 (GitHub Action GA) ships, do one cleanup PR that:
  - Retires `agents/stage4_physical/` and `agents/timing/` outright (with
    a commit message that cites CLAUDE.md §4).
  - Retires `pd_kg_data.py`, `load_pd_knowledge_graph.py`, `test_neo4j.py`,
    `utils/neo4j_client.py`.
  - Retires `kg/{deterministic_seeder.py, knowledge_scraper.py, neo4j_loader.py}`.
  - Removes `data/knowledge/`, `golden_tests/`, `test_suite/`,
    `test_output/`, `outputs/`, `output/`, `backups/`, `Extra/`,
    `parser.out`, `parsetab.py`, `dashboard.py`, `dashboard_preview.html`,
    `_762_:` / `_771_:` / `_812_:` / `_816_:`, and the empty `README.md`.
- The cleanup PR is one explicit, reviewable artifact, not a side effect of
  other work.

## What to do **long-term** (Phase 6)

- Build *exactly one* AI repair agent. Its scope:
  - Input: `(gold_text, gate_text, FECResult with counterexample)`
  - Output: a proposed patch over `gate_text`
  - Verification: re-run `formal_equivalence_check(gold, gate_with_patch)`
  - Bounded retries: ≤3 attempts; on failure, surface `UNDETERMINED`-with-
    repair-attempted, never EQUIVALENT.
- Reuse from `agents/stage1_healing/`: the prompt template and the
  verifier-loop shape. *Discard* the rest of stage1 (the LLM-as-judge
  pieces, the Stage-1 orchestrator, the Neo4j writeback).
- Reuse from `agents/stage2_verification/simulation_agent.py` and
  `testbench_agent.py`: the iverilog/Verilator subprocess plumbing.
  Rewrite as a slim 100–200 LoC CEX-replay module under `shared/`.
- Do **not** revive `pipeline_orchestrator.py`. The repair loop is a
  ≤200-LoC inner loop, not a multi-stage pipeline.

## What we are NOT building (ever)

- A multi-agent orchestration platform.
- "Stage 5" anything.
- A second proof engine "for redundancy" (the proof engine is one piece
  of code; multiple half-trusted engines means more false-EQUIVALENT
  attack surface, not less).
- An interactive wizard. The PR comment is the UX.

## Final answer

- **Useful for AI repair later:** one healer prompt + one verifier prompt
  from `agents/stage1_healing/`; subprocess plumbing from
  `agents/stage2_verification/{simulation,testbench}_agent.py`. Total
  salvage: ~200 LoC after rewrite.
- **Useful for benchmark automation:** nothing not already covered by the
  per-task `runs/<name>/run_eval.py` pattern.
- **Useful for workflow memory:** nothing from `agents/` or
  `orchestrator/`; the relevant ideas live in `kg/auto_updater.py` and
  `kg/opensource_miner.py` (see `kg_rag_reuse_audit.md`).
- **Stale / demo-only:** `agents/stage4_physical/`, `agents/timing/`,
  `agents/support/`, `orchestrator/interactive_controller.py`,
  `dashboard.py`.
- **Dangerous scope creep:** `agents/stage3_optimization/` (would tempt us
  toward "let TapeOut optimize" framing), `agents/stage2_verification/`
  (would tempt us toward "TapeOut runs simulation as a verdict source").
- **Do not touch** anything in `agents/` or `orchestrator/` until Phase 6
  is actually staffed.
