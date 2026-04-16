<h1 align="center"><strong>TapeOut AI</strong></h1>
<h3 align="center">AI-Native Chip Design Automation &nbsp;|&nbsp; RTL to GDSII, Autonomously</h3>

<p align="center"><em>From broken Verilog to taped-out silicon — formally verified at every step.</em></p>

---

## The Problem

Chip design is one of the last engineering disciplines where automation remains fragmented and manual. A single RTL design today passes through **dozens of disconnected tools**, each requiring deep domain expertise:

- **Debugging** Verilog syntax and semantic errors (hours per design)
- **Writing testbenches** from scratch and chasing coverage gaps (days)
- **Power and area optimization** through manual trial-and-error (weeks)
- **Timing closure** via iterative netlist editing (weeks to months)
- **Physical design** — placement, routing, DRC/LVS iteration (months)

There is no unified, intelligent system that reasons across these stages. Errors cascade. Optimizations break correctness. Teams of 10+ engineers spend months on work that could be automated — if the tools were connected by something that understands the design.

---

## What TapeOut AI Does

TapeOut AI is the **first AI-native, end-to-end chip design automation platform**. It takes raw Verilog, user constraints, and optimization goals — and autonomously drives the design through healing, verification, optimization, timing closure, and physical implementation.

Every transformation is **formally verified**. Every decision is **knowledge-graph-informed**. Every stage has **interactive checkpoints** where the designer stays in control.

### The Pipeline

```
    RTL Code + Constraints
            |
   [Stage 0: Foundation]      Unified design database — AST, timing, power,
            |                  clock domains, FSMs — single source of truth
            v
   [Stage 1: Healing]         Multi-strategy AI healing loop — fixes syntax,
            |                  semantic, and structural errors automatically
            v
   [Stage 2: Verification]    CDC analysis, testbench generation, simulation,
            |                  iterative coverage targeting (85%+ default)
            v
   [Stage 3: Optimization]    Power reduction (clock gating, operand isolation,
            |                  multi-Vt) + area optimization — every change
            |                  proven correct via Formal Equivalence Checking
            v
   [Timing Analysis]          Static timing with OpenSTA — WNS, TNS,
            |                  critical path analysis, frequency verification
            v
   [Stage 4: Physical Design] Full P&R via OpenROAD — synthesis, floorplan,
            |                  placement, CTS, routing, DRC, LVS, GDSII
            v
      Verified GDSII
```

---

## Technical Architecture

### Foundation Layer — One Database to Rule Them All

Before any AI agent runs, TapeOut AI builds a **unified design database** by fusing multiple analysis passes:

| Parser | What It Extracts |
|--------|-----------------|
| **Pyverilog AST** | Module hierarchy, ports, signals, always blocks, FSMs |
| **SDC Constraints** | Target frequency, clock definitions, I/O delays |
| **VCD Waveforms** | Switching activity, toggle rates, power profiles |
| **Yosys Synthesis** | Gate counts, cell mapping, critical paths |
| **Verilator Lint** | Warnings, CDC crossings, unused signals |

Every downstream agent queries a **single UnifiedDatabase interface** — no fragmented context, no lost information between stages.

### Stage 1: AI-Powered RTL Healing

A **multi-agent healing loop** that diagnoses and fixes Verilog errors:

| Agent | Role |
|-------|------|
| **Designer** | Understands original design intent from code structure |
| **Verifier** | Runs iverilog, Verilator, and Yosys to detect all errors |
| **Reasoner** | Root-cause analysis — maps errors to specific signals and lines |
| **Healer** | Generates fixes using 5 escalating strategies |

**Healing strategies** (adaptive, not sequential):

1. **Direct** — Apply the reasoner's precise fix steps
2. **KG Pattern** — Use proven fix patterns from the knowledge graph
3. **Targeted** — Focus on the specific error line and signal
4. **Rewrite** — Refactor the affected block while preserving interfaces
5. **Last Resort** — Full module rewrite maintaining port compatibility

A **rule-based fixer** handles 60-70% of common errors (missing semicolons, blocking assignments, undeclared signals) without any API call. The AI is only invoked for complex cases.

### Stage 2: Automated Verification

- **Clock Domain Crossing (CDC):** Detects unsynchronized crossings, auto-generates 2-FF synchronizers
- **Testbench Generation:** Creates targeted test scenarios from design structure and constraints
- **Simulation:** Runs tests via iverilog with pass/fail assertion checking
- **Coverage Iteration:** Measures coverage with Verilator, identifies gaps, generates targeted tests (up to 3 iterations to hit 85%+ coverage)

### Stage 3: Optimization with Formal Proof

Five power optimization techniques, each with measurable impact:

| Technique | Typical Savings | Scope |
|-----------|----------------|-------|
| Clock Gating | 20-40% | Sequential power |
| Operand Isolation | 10-20% | Combinational power |
| FSM Re-encoding | 5-15% | State machine power |
| Glitch Reduction | 5-10% | Dynamic power |
| Multi-Vt Assignment | 20-30% | Leakage power |

**The hard gate:** Every optimization must pass **Formal Equivalence Checking (FEC)** before acceptance. TapeOut AI runs two independent Yosys-based provers:

1. **Equiv Flow** — structural matching + SAT-based equivalence + k-induction
2. **Miter + SAT** — builds a miter circuit and proves output difference is always zero

Both methods must agree the design is functionally equivalent. If either fails, the optimization is **reverted automatically**. No approximations. No hope-based validation.

### Stage 4: Physical Design (RTL to GDSII)

Full **OpenROAD-based** physical implementation with autonomous healing:

```
Synthesis (Yosys) → Timing (OpenSTA) → Floorplan → Placement →
Clock Tree Synthesis → Routing → DRC (Magic) → LVS (Magic) → GDSII
```

If timing or DRC violations occur, a **physical design healing loop** kicks in: the Physical Reasoner analyzes the failure, the Physical Healer generates fixes (constraint adjustments, cell sizing, routing fixes), and the flow re-runs — up to 3 iterations.

**PDK-agnostic architecture** with 5 open-source PDKs configured via a centralized abstraction layer — switching PDK is a single parameter:

| PDK | Node | Description |
|-----|------|-------------|
| **Sky130** | 130nm | SkyWater — primary, fully tested |
| **GF180MCU** | 180nm | GlobalFoundries — real foundry PDK |
| **ASAP7** | 7nm | Arizona State — academic benchmark standard |
| **IHP SG13G2** | 130nm | IHP SiGe BiCMOS — RF/mixed-signal |
| **FreePDK45** | 45nm | NanGate — widely used in research |

---

## The Knowledge Graph

TapeOut AI maintains a **Neo4j-backed knowledge graph** that makes the system smarter over time — without additional API calls.

### Three Sources of Knowledge

| Source | Method | API Calls |
|--------|--------|-----------|
| **Deterministic Seed** | 40 gold-standard before/after Verilog patterns covering 15 error types, hardcoded from IEEE standards and industry guidelines | Zero |
| **Open-Source Mining** | Automated git-history mining from 19 curated repos (picorv32, ibex, zipcpu, verilog-axi, etc.) — classified by running iverilog/verilator on the pre-fix code | Zero |
| **Pipeline Auto-Learning** | Every successful fix is written back to the KG with full before/after code, strategy, confidence, and FEC verification status | Zero |

### Current KG State

| Node Type | Count |
|-----------|-------|
| Error Patterns | 3,965 |
| GitHub Fix Patterns | 2,163 |
| Stack Overflow Q&A | 987 |
| Design Patterns | 10 |
| Pipeline Fixes | Growing with each run |
| **Total Nodes** | **7,309** |
| **Total Relationships** | **33,712** |

96% of error patterns include full before/after Verilog code examples.

The healer queries the KG **before** calling the AI. If a high-confidence pattern match exists, it applies the fix directly — reducing API dependency over time as the KG grows.

---

## Tech Stack

| Layer | Technologies |
|-------|-------------|
| **Core** | Python 3.14, Verilog-2005 |
| **AI** | Anthropic Claude API (Sonnet) |
| **Formal Verification** | Yosys (equiv + miter+SAT), iverilog, Verilator |
| **Physical Design** | OpenROAD, OpenSTA, Magic, 5 open-source PDKs |
| **Knowledge Graph** | Neo4j Aura (cloud) |
| **Parsing** | Pyverilog (AST), custom SDC/VCD parsers |
| **Interface** | Web dashboard with real-time streaming, CLI |
| **Optimization** | SciPy, cvxpy (constraint solving), NetworkX |

---

## What Makes TapeOut AI Different

| Capability | Traditional EDA | TapeOut AI |
|-----------|----------------|----------|
| Error fixing | Manual debug cycles | AI healing loop with 5 strategies + rule-based fallback |
| Optimization validation | Simulation-based (incomplete) | Formal equivalence proof (complete) |
| Cross-stage context | Lost between tools | Unified database — every agent sees everything |
| Learning from runs | None | KG auto-updater — system gets smarter |
| CDC handling | Separate tool, manual fixes | Integrated detection + auto-synchronizer insertion |
| Coverage closure | Manual test writing | Automated gap-targeted test generation |
| Timing closure | Weeks of manual iteration | Autonomous healing loop with OpenSTA feedback |
| User interaction | CLI flags + config files | Interactive dashboard with decision gates |

---

## Current Status

| Component | Status |
|-----------|--------|
| Foundation (Unified DB) | Production-ready |
| Stage 1: RTL Healing | Production-ready — AI + rule-based fallback |
| Stage 2: Verification | Production-ready — CDC, testbench, coverage |
| Stage 3: Optimization | Production-ready — per-module targeted transforms, FEC hard-gated |
| Timing Analysis | Production-ready — OpenSTA via Docker |
| Stage 4: Physical Design | Beta — OpenROAD P&R functional, 5 PDKs configured |
| Knowledge Graph | Active — 7,309 nodes, 33,712 relationships, 3 auto-population methods |
| Dashboard | Functional — real-time pipeline control |
| Formal Equivalence Checker | Production-ready — 84/84 tests passing |

---

## Roadmap

**Near-term (Q2 2026):**
- Benchmark suite on standard designs (picorv32, ibex, CVA6) with published QoR metrics
- Complete Stage 4 physical design healing loop edge cases
- Public beta release with documentation

**Mid-term (Q3-Q4 2026):**
- Multi-design batch processing and CI integration
- KG web interface for browsing patterns and fix success rates
- Integration with commercial EDA tools (Synopsys, Cadence) via standard interfaces
- Alignment with ICCAD RDF (Reference Design Flow) benchmark methodology

**Long-term:**
- Full SystemVerilog / UVM support
- FPGA flow (Vivado/Quartus integration)
- Multi-clock-domain optimization
- Machine learning models trained on KG data for instant pattern matching (no API)
- Enterprise deployment with team collaboration features

---

<p align="center">
<strong>TapeOut AI</strong><br>
<em>tapeoutai@gmail.com</em><br>
</p>
