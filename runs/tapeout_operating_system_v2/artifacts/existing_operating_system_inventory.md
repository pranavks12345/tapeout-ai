# Existing operating system — inventory before this task

Snapshot of the TapeOut AI repo's operating-system surface as it existed
at SHA `497bce5` (the SHA at the start of the tapeout_operating_system_v2
task). This is the input audit that drove the rest of the work in this
run.

---

## 1. What already exists

### Founder-level strategy and discipline (strong)

- **CLAUDE.md** (the operating manual). Source of truth for:
  - company thesis ("we prove what AI ships")
  - hard rules (false EQUIVALENT is fatal; UNDETERMINED is acceptable)
  - current priority order (FEC soundness → B4 → B6 → B3 → OSS check
    flow → CLI → review surface → eval harness → AI repair → property
    verification → workflow memory)
  - "every major task must output" five-section report format
  - critical testing rules summary
- **docs/TESTING_RULES.md** — the eight-item required-evidence list
  for any major implementation task. Includes the RESULTS.md template
  and the anti-patterns Claude Code must refuse.
- **docs/EXECUTION_ROADMAP.md** — Phase 0 through Phase 8 plan with
  exit criteria per phase.
- **docs/PARALLEL_WORKFLOW.md** — when multiple Claude sessions may
  run in parallel and which files are off-limits to parallel edits.
- **docs/DEFERRED_WORK.md** — explicit non-goals (dashboard, KG-first,
  MCP, autonomous tapeout, hosted SaaS, auth, billing, etc.).
- **docs/STARTUP_STRATEGY.md** + **docs/ARCHITECTURE_ROADMAP.md** —
  audit outputs of `runs/strategy_full_repo_audit/`. Define the wedge
  and the layered architecture.
- **docs/KG_RAG_REUSE_DECISION.md** + **docs/AGENT_REUSE_DECISION.md**
  — binding decisions on what to retire from the pre-pivot scaffolding.

### Skills (well-defined)

Under `.claude/skills/`:

- **fec-soundness/** — diagnose / fix the FEC engine; B9 contract;
  blast radius rules.
- **eval-harness/** — eight required metrics; JSON schema; what
  counts as a real result.
- **formal-review/** — PR review surface; verdict formats;
  counterexample formats.
- **github-native-distribution/** — install UX; bottom-up adoption;
  why no hosted SaaS yet.

### Commands (pre-existing — three)

Under `.claude/commands/`:

- **b9-diagnose.md** — FEC soundness diagnosis workflow.
- **fec-fix.md** — minimal-fix workflow after a diagnosis.
- **build-check-flow.md** — planning-only design of the OSS check
  flow.

### Per-run hygiene

Existing runs (e.g. `runs/strategy_full_repo_audit/`,
`runs/b3e_deeper_sv_benchmark/`, `runs/b9_*`) follow a consistent
shape:

- `RESULTS.md` at the top
- `results/results.json`
- `artifacts/` (csv, md, claim_boundaries)
- `logs/`
- `prompts/next_prompt.md`

`b3e_deeper_sv_benchmark` is the cleanest exemplar: a `cohort.py`,
`run_eval.py`, deterministic logs, eight-metric results.json.

---

## 2. What is good (do not change)

- **The B9 contract.** Encoded in `shared/formal_equivalence.py`;
  restated across CLAUDE.md, TESTING_RULES.md, EXECUTION_ROADMAP.md,
  the fec-soundness skill, and the b9-diagnose / fec-fix commands.
  Repeating it across surfaces is correct — it is the contract no
  future session can quietly weaken.
- **The blast-radius rule.** "FEC tasks edit `shared/formal_equivalence.py`
  + `tests/unit/test_formal_equivalence.py` only" is enforced by the
  fec-soundness skill and the b9-diagnose / fec-fix commands.
- **The eight-metric JSON schema.** Defined once, in the eval-harness
  skill, and reused by every benchmark task.
- **The RESULTS.md template.** Defined once in TESTING_RULES.md §4.
- **The five-section task report** (files changed / commands run /
  tests run / blockers / next prompt). Defined in CLAUDE.md §4.
- **The DEFERRED_WORK.md list.** It is short, it cites why, and it
  blocks scope creep.

---

## 3. What is duplicated

- The B9 restatement appears in five places (CLAUDE.md, TESTING_RULES.md,
  EXECUTION_ROADMAP.md, fec-soundness/SKILL.md, b9-diagnose.md). This
  is intentional. Do not collapse it.
- The eight-metric list appears in TESTING_RULES.md §3 and
  eval-harness/SKILL.md. eval-harness is the source of truth;
  TESTING_RULES.md should keep its summary but never *override* the
  schema.
- The "claim boundaries" concept is present in TESTING_RULES.md §2,
  every prior `runs/*/artifacts/claim_boundaries.md`, and in
  `claim_boundaries.md` files under most run dirs. There was no single
  *standard* doc telling future sessions how to write one — this
  task adds [docs/CLAIM_BOUNDARY_STANDARD.md](../../../docs/CLAIM_BOUNDARY_STANDARD.md).
- "Per-task lifecycle" was implicit across CLAUDE.md §4 + TESTING_RULES.md §4 +
  the fec-fix command. No single doc enumerated the 18 steps until
  [docs/TASK_LIFECYCLE.md](../../../docs/TASK_LIFECYCLE.md).

---

## 4. What is missing (the gap this task fills)

Before this task, every gap below was prompt-discipline only — none
was enforced by a script or surfaced by a slash command.

### Missing automation

- **No `scripts/` directory at all.** Every step of the lifecycle was
  hand-typed every time.
- No artifact validator (`validate_task_artifacts.py`).
- No bundle packager (`package_task_artifacts.py`) — bundles were
  built with ad-hoc `zip -r` commands.
- No skeleton generator (`create_task_skeleton.py`).
- No changed-files extractor.
- No forbidden-file checker.
- No worktree bootstrapper.
- No terminal dashboard (`task_status.py`).

### Missing documents

- No `TASK_LIFECYCLE.md` (the 18-step canonical lifecycle).
- No `PROMPT_PATTERNS.md` (per-task-type prompt templates).
- No `CLAIM_BOUNDARY_STANDARD.md` (how to write a `claim_boundaries.md`).
- No `WORKTREE_PLAYBOOK.md` (operational companion to PARALLEL_WORKFLOW.md).
- No `HOOKS_PLAN.md` (which hooks to add later vs now).
- No `SCALING_OPERATING_MODEL.md` (Stages 1 → 5).
- No `CONTRIBUTOR_OPERATING_MODEL.md` (forward-looking, activates at Stage 4).
- No `OSS_RELEASE_GATES.md` (Tier 1 → 5 release gates).
- No `CLAUDE_WORKFLOW_AUTOMATION.md` (what's automated vs prompt-only).

### Missing commands (slash commands)

- No `/new-task`, `/validate-task`, `/package-task`, `/task-status`,
  `/soundness-review`, `/claim-boundary-check`, `/next-prompt`,
  `/forbidden-file-check`, `/bundle-review`.

### Missing Makefile

- No `Makefile`. Every script invocation was a full path.

---

## 5. What should not be changed (forbidden in this task)

- **`shared/formal_equivalence.py`** and any FEC engine behavior.
- **`foundation/sv_converter.py` / `foundation/dialect_detector.py`**
  and any SV frontend behavior.
- **CLI / GitHub Action implementations** — neither exist yet; this
  task does not create them.
- **AI repair / KG / RAG / agent / dashboard code** — deferred per
  DEFERRED_WORK.md.
- **Benchmark fixtures** — out of scope.
- **CLAUDE.md** — keep it as-is. The new docs reference it; they do
  not replace it.
- **TESTING_RULES.md, EXECUTION_ROADMAP.md, DEFERRED_WORK.md,
  PARALLEL_WORKFLOW.md** — these are the source of truth. Reference
  them; do not rewrite them.

---

## 6. What needs *enforcement* instead of more docs

These rules already exist in CLAUDE.md or TESTING_RULES.md but lack
enforcement. This task adds scripts that mechanize them:

| Rule | Source | Enforcement added by this task |
|---|---|---|
| Every task lives under `runs/<task>/` with a standard layout | TESTING_RULES.md §4 | `scripts/create_task_skeleton.py` |
| Every task ends with a `RESULTS.md` containing the readiness verdict | TESTING_RULES.md §4 | `scripts/validate_task_artifacts.py` (FAIL on missing verdict) |
| Every task ends with a parseable `results/results.json` | eval-harness skill | `scripts/validate_task_artifacts.py` (FAIL on parse error) |
| Every task ends with a `claim_boundaries.md` | TESTING_RULES.md §2 | `scripts/validate_task_artifacts.py` (FAIL on missing) |
| Every task ends with a `prompts/next_prompt.md` | CLAUDE.md §4 | `scripts/validate_task_artifacts.py` (FAIL on missing) |
| Bundles are the handoff unit | CLAUDE.md §4 + new TASK_LIFECYCLE.md | `scripts/package_task_artifacts.py` + canonical `<task>_bundle.zip` filename |
| Task changes stay inside a declared blast radius | fec-soundness skill | `scripts/check_forbidden_files.py` against `allowed_files.txt` |

Each script is exit-coded so the rule it encodes is testable by a
human, by CI, or by a future hook ([docs/HOOKS_PLAN.md](../../../docs/HOOKS_PLAN.md)).

---

## 7. What this inventory does **not** address (out of scope)

- The actual FEC engine surface (`shared/formal_equivalence.py`) and
  any change to it.
- The actual SystemVerilog frontend (`foundation/sv_converter.py`).
- New benchmark cohorts.
- Implementation of any GitHub Action, CLI, AI repair, KG, or
  dashboard.
- Strategy changes (the strategy was last set in
  `runs/strategy_full_repo_audit/`).

Each of these has its own task type in
[docs/PROMPT_PATTERNS.md](../../../docs/PROMPT_PATTERNS.md). This
inventory describes the *operating system*, not the product.

---

## 8. Reference

- [docs/CLAUDE_WORKFLOW_AUTOMATION.md](../../../docs/CLAUDE_WORKFLOW_AUTOMATION.md)
  for the full automation inventory after this task lands.
- [artifacts/script_inventory.csv](script_inventory.csv) for the
  per-script summary.
- [artifacts/command_inventory.csv](command_inventory.csv) for the
  per-command summary.
- [artifacts/doc_inventory.csv](doc_inventory.csv) for the per-doc
  summary.
- [artifacts/automation_inventory.csv](automation_inventory.csv) for
  the rolled-up "what is enforced now vs prompt-only" matrix.
