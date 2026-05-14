# Scaling summary — where TapeOut is now and what unlocks next

A one-page condensation of [docs/SCALING_OPERATING_MODEL.md](../../../docs/SCALING_OPERATING_MODEL.md)
and [docs/OSS_RELEASE_GATES.md](../../../docs/OSS_RELEASE_GATES.md).

---

## Today

**Stage:** 1 → 2 (solo founder + Claude CLI; moving to reproducible
local tasks with hardened scripts).

**Release tier:** 1 (internal prototype).

**Soundness state:** `false_equivalent_rate = 0.0` on the FSM,
picorv32, B3D, and B3E cohorts. The B9 contract is encoded in
`shared/formal_equivalence.py` and not violated.

**What this task changes:**

- Stage 2 was previously documented (TESTING_RULES, EXECUTION_ROADMAP)
  but not *enforced*. This task adds the scripts (`validate_task_artifacts.py`,
  `package_task_artifacts.py`, `create_task_skeleton.py`,
  `check_forbidden_files.py`, `extract_changed_files.py`,
  `task_status.py`, `bootstrap_worktree.sh`) and the Make + slash
  command surface that make Stage 2 the default mode of operation.

---

## Next unlock — Stage 3 (public OSS alpha)

Cannot move until **all** are true:

- [ ] Strict wall-clock budget enforced (T1 from roadmap)
- [ ] Eval-harness MVP (T3) emits combined `results.json`
- [ ] CI gate in this repo: `false_equivalent_rate > 0` → CI fail
- [ ] GitHub Action implementation matching the install YAML
- [ ] CLI `tapeoutai check` byte-identical with Action
- [ ] Public README + claim boundaries + supported SV list
- [ ] Demo: three picorv32 PRs (EQUIVALENT / NOT_EQUIVALENT /
      UNDETERMINED)
- [ ] CONTRIBUTOR_OPERATING_MODEL.md + CONTRIBUTING.md (this task
      added the former; CONTRIBUTING.md still TBD)

See [docs/OSS_RELEASE_GATES.md §"Tier 3"](../../../docs/OSS_RELEASE_GATES.md) for the
full checklist.

---

## Subsequent unlock — Stage 4 (external contributors)

After Stage 3 has been stable for at least 4 weeks:

- versioned action.yml (`@v1` stable tag)
- at least 3 external OSS repos with the Action green on main
- at least 1 reported false EQUIVALENT, reproduced, fixed, regression-
  tested, and re-released
- eval-harness CI gate on every PR
- per-release reproducible bundle attached to GitHub releases

---

## Far horizon — Stage 5 (hosted / enterprise)

Contract-driven only. We do not pre-build.

When a contract is signed contingent on Stage 5, a separate workspace
hosts the closed-source surface; the OSS repo stays OSS.

---

## What scales now vs what does not

**Now scales (after this task):**

- per-task lifecycle is reproducible end-to-end
- bundles are self-contained and hashable
- structural validation is one command
- prompt patterns let a new session start cold
- new contributors (when admitted) have a fixed checklist

**Does not scale yet:**

- soundness review is a human read of `RESULTS.md` — no automated
  soundness rate over external repos
- claim boundaries are human-judged — `/claim-boundary-check` is
  helpful but not authoritative
- benchmark cohort growth is manual fixture-by-fixture (a corpus crawler
  is Phase 1+ work, not here)
- one FEC code-editor at a time — `shared/formal_equivalence.py` is a
  single mutation lock by policy

**Should stay manual for now:**

- founder owns strategy docs and the OSS release decision
- first three contributor PRs are human-reviewed line by line
- public-facing copy is published by the founder, citing checked-in
  `results.json`
- coordination-file edits (CLAUDE.md, EXECUTION_ROADMAP.md,
  DEFERRED_WORK.md, etc.) are serial
