#!/usr/bin/env bash
# bootstrap_worktree.sh — create a git worktree on a new branch
# and print the standard onboarding reminders.
#
# Usage:
#   ./scripts/bootstrap_worktree.sh <branch-name> <worktree-dir>
#
# Example:
#   ./scripts/bootstrap_worktree.sh fec/b9-followup-2 ../rtl-autopilot-fec-current

set -euo pipefail

BRANCH="${1:-}"
WT_DIR="${2:-}"

if [[ -z "$BRANCH" || -z "$WT_DIR" ]]; then
  echo "usage: $0 <branch-name> <worktree-dir>" >&2
  exit 2
fi

if [[ -e "$WT_DIR" ]]; then
  echo "ERROR: worktree dir already exists: $WT_DIR" >&2
  exit 2
fi

if ! command -v git >/dev/null 2>&1; then
  echo "ERROR: git not found on PATH" >&2
  exit 2
fi

# Decide the base branch: prefer 'main', fall back to current.
BASE_BRANCH="$(git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's@^origin/@@' || true)"
if [[ -z "$BASE_BRANCH" ]]; then
  if git show-ref --quiet refs/heads/main; then
    BASE_BRANCH="main"
  else
    BASE_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
  fi
fi

echo "creating worktree:"
echo "  branch : $BRANCH (from $BASE_BRANCH)"
echo "  dir    : $WT_DIR"
echo

if git show-ref --quiet "refs/heads/$BRANCH"; then
  git worktree add "$WT_DIR" "$BRANCH"
else
  git worktree add -b "$BRANCH" "$WT_DIR" "$BASE_BRANCH"
fi

echo
echo "worktree ready: $WT_DIR"
echo
cat <<'EOF'
============================================================
TapeOut AI — worktree onboarding reminders
============================================================

Before doing anything else:

  1. cd into the worktree
  2. open a fresh Claude CLI session there (do NOT reuse a session)
  3. read these first (in order):

       CLAUDE.md
       docs/TESTING_RULES.md
       docs/TASK_LIFECYCLE.md
       docs/PARALLEL_WORKFLOW.md
       docs/PROMPT_PATTERNS.md   (pick the template that matches your task)

Worktree discipline (from docs/PARALLEL_WORKFLOW.md):

  - One code-editing FEC session at a time. Planning sessions may run
    in parallel as long as file scopes are disjoint.
  - Never edit shared/formal_equivalence.py in two worktrees at once.
  - Never edit CLAUDE.md / EXECUTION_ROADMAP.md / DEFERRED_WORK.md in
    two worktrees at once — these are coordination files.

Per-task deliverables (from docs/TASK_LIFECYCLE.md):

  - python scripts/create_task_skeleton.py <task_name>
  - fill in runs/<task_name>/RESULTS.md (with the product-readiness verdict)
  - update runs/<task_name>/results/results.json with the required metrics
  - python scripts/validate_task_artifacts.py runs/<task_name>
  - python scripts/package_task_artifacts.py runs/<task_name>
  - write runs/<task_name>/prompts/next_prompt.md

Every session outputs a bundle. No exceptions.

============================================================
EOF
