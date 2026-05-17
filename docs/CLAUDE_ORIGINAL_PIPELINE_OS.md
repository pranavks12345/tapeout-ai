# CLAUDE_ORIGINAL_PIPELINE_OS.md

The bridge document that tells a Claude Code session **how to operate inside RTL-AUTOPILOT** under the reset direction (RTL-to-GDSII autopilot). Companions: [CLAUDE.md](../CLAUDE.md), [TASK_LIFECYCLE.md](TASK_LIFECYCLE.md), [TESTING_RULES.md](TESTING_RULES.md), [CLAIM_BOUNDARY_STANDARD.md](CLAIM_BOUNDARY_STANDARD.md), [PROMPT_PATTERNS.md](PROMPT_PATTERNS.md), [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md).

This doc does **not** restate any of those. It only fills the gap left by reversing the FEC/PR-review pivot.

---

## What changes vs the pivot-era operating model

| Concern | Pivot-era posture | Reset posture |
|---|---|---|
| Product | Narrow FEC + GitHub Action | RTL-to-GDSII autopilot |
| Stage 4 | Forbidden | First-class |
| Dashboard | Forbidden to extend | Keep demo; replace with bundle-driven SPA later |
| KG / Memory | "DELETE_LATER" | Advisory tiered memory (Tier 0/1/optional 2) |
| MCP | Phase-2 wedge item | Optional Phase 6+ surface |
| New agents | Allowed only with eval plan | Same |
| Test discipline | Eight metrics + claim boundary + RESULTS.md | Same |
| Lifecycle | `runs/<task>/`, `make new-task`, `make validate-task` | Same |
| Blast radius | `allowed_files.txt` + `forbidden-file-check` | Same |
| Worktrees / parallel sessions | `docs/PARALLEL_WORKFLOW.md` | Same |

**The lifecycle, the testing rules, and the claim-boundary discipline are unchanged.** What changes is *what the product is* and *what files are first-class*.

---

## Default blast radius by task type

For any task, declare an `allowed_files.txt` under `runs/<task>/artifacts/` and run `make forbidden-file-check TASK=<name>`. Recommended starting points:

| Task class | Allowed files |
|---|---|
| Foundation hardening | `foundation/**` + tests under `tests/unit/test_*foundation*` + `tests/integration/test_foundation_*.py` |
| Stage 1 healer fix | `agents/stage1_healing/**` + `shared/validation.py` + tests under `tests/unit/test_*heal*`/`test_*verifier*` + `shared/fec_gate.py` (NEW) |
| Stage 2 coverage fix | `agents/stage2_verification/**` + `tests/unit/test_*coverage*` |
| Stage 3 splice fix | `agents/stage3_optimization/stage3_orchestrator.py` + `agents/stage3_optimization/module_splice.py` (NEW) + `tests/unit/test_*stage3*` |
| Timing sanity | `agents/timing/**` + `orchestrator/pipeline_orchestrator.py` (clock-detection) + `tests/integration/test_timing_*.py` |
| Stage 4 Linux DRC/LVS | `agents/stage4_physical/{drc_agent,lvs_agent}.py` + `agents/stage4_physical/openroad_client.py` + `core/pdk_config.py` |
| Memory layer | `kg/auto_updater.py` + new `shared/memory/` module + `utils/neo4j_client.py` (rewrite) + tests |
| Orchestrator resume | `orchestrator/pipeline_orchestrator.py` + new `orchestrator/run_state.py` + `cli.py` (resume subcommand) + tests |
| Output bundle | `cli.py` (output path) + new `shared/bundle/` + `report_generator.py` (delete or rewrite) |
| Cleanup task | The specific top-level orphans / `Extra/` / `backups/` / `tests/fixtures 2/` etc. |

A task that touches files outside its allow-list must justify it in `RESULTS.md` under "Scope creep" or pause for user approval.

---

## Default forbidden during planning tasks

Planning tasks (no code changes) may only edit:

- `CLAUDE.md`
- `docs/**`
- `.claude/**`
- `scripts/**` (helpers only, no agent code)
- `runs/<task>/**`

Planning tasks **may not** edit:

- `agents/**`
- `orchestrator/**`
- `foundation/**`
- `shared/**` (except `shared/__init__.py` or comments)
- `core/**`
- `kg/**`
- `cli.py`
- `dashboard.py` / `dashboard_preview.html`
- `benchmarks/**` fixtures
- `tests/**` fixtures
- `golden_tests/**`

This applies to the current reset task itself — that's why this reset only touches `CLAUDE.md`, `docs/`, `.claude/`, `runs/original_rtl_to_gdsii_operating_system/`.

---

## When to spawn a subagent vs do it in-session

- **In-session.** Single-file edits with tight context. Reading 1–3 files. Writing one document.
- **Subagent (`Agent` tool).** Broad search across the repo. Multi-doc audits. Parallel exploration of independent subsystems. Background work where the result is summary-shaped.

The subagent roster lives in [CLAUDE_SUBAGENTS_DESIGN.md](CLAUDE_SUBAGENTS_DESIGN.md). The two most-used: `repo-cartographer` (full-repo scan) and `artifact-reviewer` (bundle audit).

---

## How to handle "old code is messy"

The reset's posture (from CLAUDE.md §8):

1. Inspect before deciding.
2. Do not silently delete.
3. Do not silently refactor.
4. Reclassify in [subsystem_audit.md](../runs/original_rtl_to_gdsii_operating_system/artifacts/subsystem_audit.md) before extending.

If you encounter an unfamiliar file:

- Check [file_inventory.csv](../runs/original_rtl_to_gdsii_operating_system/artifacts/file_inventory.csv) for its classification.
- If it's `STALE` / `DELETE_LATER`: leave it. A cleanup task will remove it later.
- If it's `KEEP_NOW` and you must change it: declare it in `allowed_files.txt`, run the forbidden-file check, proceed.
- If it's not in the inventory: it's new since the inventory was written — add it.

---

## When to update memory

Per [MEMORY_KG_RAG_DESIGN.md](MEMORY_KG_RAG_DESIGN.md):

- **Tier 0 (per-run JSONL).** Always on; orchestrator writes per agent invocation. No manual action.
- **Tier 1 (per-repo SQLite).** Mem-Curator promotes after a product-ready run. Manual action: review the curator's audit report before merging the SQLite update.
- **Tier 2 (optional Neo4j).** Only when `RTL_AUTOPILOT_KG=1`. Manual action: opt in per repo.

You do not write to memory by hand. The pipeline writes for you.

---

## When to use which Claude model

| Task | Model |
|---|---|
| Planning / architecture / docs (this work) | Claude Opus 4.7 (1M context). Cache-friendly. |
| Healer / optimizer / physical healer agents | Claude Opus 4.7. |
| Verifier triage / intent doc / root-cause classifier | Claude Haiku 4.5 (cheap, structured output). |
| Bundle-Auditor LLM-graded claim boundary | Claude Sonnet 4.6. |
| Subagent (search / Explore) | Inherits parent unless overridden. |

`shared/config.py` sets the default; agents may override per call. Per-stage USD budget surfaced in `results.json`.

---

## When to run the eval harness

After any change to:

- `foundation/*`
- `agents/*`
- `shared/formal_equivalence.py`
- `shared/validation.py`
- `orchestrator/*`

Per [.claude/skills/pipeline-testing/SKILL.md](../.claude/skills/pipeline-testing/SKILL.md), produce the eight metrics + JSON schema.

---

## The default response shape

When the user asks "what should I do next?", point them at:

1. [docs/ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md) for the active task.
2. [runs/original_rtl_to_gdsii_operating_system/prompts/next_prompt.md](../runs/original_rtl_to_gdsii_operating_system/prompts/next_prompt.md) for the exact prompt.
3. [docs/RTL_TO_GDSII_PIPELINE.md](RTL_TO_GDSII_PIPELINE.md) for the contract that task should respect.

When the user asks "is this ready to ship?":

- Run [.claude/commands/run-review.md](../.claude/commands/run-review.md) on the candidate `runs/<task>/`.
- Confirm: `validate-task` passes, `claim_boundaries.md` is honest, `results.json` parses, `reproducer.sh` regenerates.
- Verdict: product-ready vs not product-ready. Default is **not**.

When the user asks "how do I do X?":

- Find the matching skill in `.claude/skills/`.
- Find the matching command in `.claude/commands/`.
- If neither matches and the work is non-trivial, suggest creating a new skill *after* the work is done (the skill writes from experience, not from theory).

---

## What is allowed without user approval (during normal work)

- Reading any file.
- Editing files inside the task's `allowed_files.txt`.
- Running tests, benchmarks, linters.
- Creating files under `runs/<task>/`.
- Writing per-run JSONL memory (Tier 0).
- Calling the LLM API within budget.

## What requires explicit user approval

- Modifying files outside `allowed_files.txt`.
- Deleting any file.
- Running destructive shell commands (`git reset --hard`, `rm -rf`, `git push --force`, etc.).
- Promoting Tier 0 → Tier 1 memory.
- Enabling Tier 2 KG for a repo.
- Editing `.env`.
- Modifying `shared/formal_equivalence.py`.
- Modifying B9 contract regression tests.
- Creating a new agent.
- Changing the orchestrator's retry / budget policy.

When in doubt, ask. The cost of pausing is low; the cost of a silent destructive action is high.

---

## What this doc explicitly is NOT

- Not a re-statement of CLAUDE.md.
- Not a substitute for TASK_LIFECYCLE.md / TESTING_RULES.md.
- Not a re-statement of pivot-era strategy docs (which remain on disk as evidence).
- Not a roadmap (see [ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md](ORIGINAL_PIPELINE_EXECUTION_ROADMAP.md)).
