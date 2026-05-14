# Public-Tooling Research Plan

Internet access was **not** used during this audit. This is the prioritized
research list with exact queries and the decision each query informs. Each
query is meant to be runnable as a single Claude Code WebFetch / WebSearch
in a follow-up planning session, not as part of any product implementation.

The hard rule: **research informs the plan; it does not produce unsupported
claims.** Anything we copy into a README has to come back through a
benchmark with a checked-in `results.json` first.

---

## Tier 1 — directly informs the next 30 days

### Q1. sv2v current behavior + maintenance state

- Queries: "sv2v 0.0.14 release notes", "sv2v supported SystemVerilog
  constructs site:github.com", "sv2v limitations classes interfaces
  package import"
- Decision: do we pin sv2v 0.0.13 or upgrade in B3E? What constructs that
  are *currently refused on every frontend* (classes, foreach, streaming,
  unresolved include) does the latest sv2v handle? This directly informs
  the deny-list update in `foundation/dialect_detector.py`.

### Q2. yosys-slang plugin status

- Queries: "yosys-slang plugin install", "yosys-slang vs sv2v
  systemverilog support comparison", "yosys-slang IEEE 1800-2017 coverage"
- Decision: should we add yosys-slang as a third frontend channel in
  Phase 1? B3 audit listed it as "no plugin in `/opt/homebrew/share/
  yosys/plugins/`" — does the current state warrant promoting it to a
  supported frontend, gated behind its own audit?

### Q3. Yosys equiv_induct improvements

- Queries: "Yosys 0.62 release notes equiv_induct", "yosys k-induction
  depth heuristics", "yosys memory_bram equivalence checking"
- Decision: does the latest Yosys (≥ 0.62) introduce primitives that close
  the `picorv32_regs__B` memory-rename refactor without weakening the B9
  contract? If yes, this is a smaller fix than a full B7 (memory
  abstraction) rewrite.

### Q4. GitHub Actions packaging conventions for EDA tools

- Queries: "github action marketplace yosys", "github action verilator
  installation", "github action self-contained docker image",
  "actions/setup-* hardware verification"
- Decision: should the Action install Yosys + sv2v at runtime, or ship a
  Docker image? Trade-off: 90 s install (transparent, but slow on cold
  cache) vs Docker pull (90 s on cold cache, but harder for the user to
  inspect). The
  [github-native-distribution skill](../../../.claude/skills/github-native-distribution/SKILL.md)
  says every speed bump halves the funnel — this query decides which 90 s
  we pay.

### Q5. PR comment / check-run idempotency patterns

- Queries: "github action update pr comment idempotent", "github action
  delete previous comment", "github check_runs api annotations"
- Decision: does the Action use PR comments or check_runs (or both)? The
  [formal-review skill](../../../.claude/skills/formal-review/SKILL.md)
  template assumes one summary comment per PR; we need the canonical
  pattern for "replace the prior comment on each push".

---

## Tier 2 — informs Phase 4 and 5

### Q6. Counterexample / waveform interchange formats

- Queries: "VCD vs FST waveform format diff size", "Yosys SAT
  counterexample to VCD conversion", "iverilog vcd output deterministic"
- Decision: how should the Action expose counterexamples? A VCD on the
  artifact tab is the obvious answer; can we generate it deterministically
  from a Yosys SAT trace, or do we need an iverilog re-simulation step?

### Q7. cocotb as the CEX-replay harness

- Queries: "cocotb deterministic seed", "cocotb minimal hello-world flow",
  "cocotb vs iverilog vvp for cex replay"
- Decision: do we use `iverilog + vvp` (already in the B9 audit) or cocotb
  for the CEX replay step in the eval harness (T3)? cocotb adds Python
  packaging; iverilog is closer to the existing tooling.

### Q8. Surelog/UHDM evaluation

- Queries: "Surelog SystemVerilog 1800-2017 coverage 2025", "UHDM Yosys
  integration status", "Surelog vs sv2v vs yosys-slang benchmark"
- Decision: do we add Surelog/UHDM as a fourth frontend? Likely no for
  Phase 2; this query is the gate for revisiting in Phase 4+.

### Q9. Verific availability for OSS

- Queries: "Verific Yosys plugin licensing", "Verific community edition
  status"
- Decision: is Verific available under any license that an OSS GitHub
  Action could rely on? Highly likely no — but worth confirming before
  publicly declaring "sv2v + yosys-slang exhaust the OSS frontier".

### Q10. OpenROAD / OpenLane interop expectations

- Queries: "openroad openlane workflow github actions integration",
  "openroad pre-pnr equivalence check stage"
- Decision: do we want a future "TapeOut + OpenLane" integration? Likely
  out of scope until 90+ days; this query closes the loop on whether
  it's even a coherent goal.

---

## Tier 3 — competitive intelligence (informs positioning, not roadmap)

### Q11. Other AI-EDA startups' verification claims

- Queries: "ai hardware verification startup formal", "RTL diff
  verification AI 2026", "github action formal equivalence rtl"
- Decision: confirm or update [competitive_positioning.md](competitive_positioning.md).
  Is anyone else shipping a GitHub Action wedge? If yes, exact differentiation.

### Q12. Commercial FEC published soundness claims

- Queries: "Synopsys Formality soundness false equivalence", "Cadence
  Conformal published benchmarks", "vendor FEC false-safe rate"
- Decision: confirm the "no vendor publishes a false-safe rate" framing
  before using it externally. If a vendor does, we benchmark against them
  in Phase 5+.

---

## Tier 4 — opportunistic, low priority

- Q13. RISC-V Steel / VexRiscv / picorv32 active fork health (for the
  demo target choice).
- Q14. lowRISC OpenTitan prim_assert.sv interface stability (informs B3E
  cohort).
- Q15. Active Yosys forks (e.g. CXXrtl-related branches) that change
  equiv_* primitives.

---

## How this list will be used

1. A single planning Claude Code session, in a separate worktree
   (`plan/tooling-research`), runs T1 queries Q1–Q5 in parallel, captures
   the results to `runs/tooling_research/results/`.
2. Each answer updates a decision in this file (`Decision: <answer>`),
   *with* the URL fetched and the date.
3. No public README claim is updated until the corresponding Tier 1
   decision is made.
4. Tier 2/3/4 are run only on demand, not on a schedule.

## Anti-patterns to refuse

- Fetching a public benchmark number and quoting it in a README. (Per
  CLAUDE.md §4 hard rule.)
- "According to the docs sv2v supports X" — only matters if we have a
  passing FEC integration test on X.
- "We can claim Y because competitor Z does." — Z's claims are not
  evidence about TapeOut.
