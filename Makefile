# TapeOut AI — task lifecycle helpers.
#
# See docs/TASK_LIFECYCLE.md and docs/CLAUDE_WORKFLOW_AUTOMATION.md
# for the full picture. This Makefile is a thin wrapper around
# scripts/ — it does not add new behavior.

PYTHON ?= python3
SCRIPTS_DIR := scripts
RUNS_DIR := runs

.PHONY: help new-task validate-task package-task changed-files task-status \
        bootstrap-worktree forbidden-file-check

help:  ## show this help message
	@echo "TapeOut AI — task lifecycle helpers"
	@echo
	@echo "Usage:"
	@echo "  make new-task TASK=<name>            create runs/<name>/ skeleton"
	@echo "  make validate-task TASK=<name>       structural validation of runs/<name>"
	@echo "  make package-task TASK=<name>        produce bundles/<name>_bundle.zip"
	@echo "  make changed-files TASK=<name>       write changed_files.txt (base=main)"
	@echo "  make forbidden-file-check TASK=<name>"
	@echo "                                       check changed vs allowed file lists"
	@echo "  make task-status TASK=<name>         terminal dashboard for one run"
	@echo "  make bootstrap-worktree BRANCH=<b> DIR=<d>"
	@echo "                                       create a git worktree on a new branch"
	@echo
	@echo "Environment overrides:"
	@echo "  PYTHON=<py>     (default: python3)"
	@echo "  BASE=<branch>   (default: main)  for changed-files"
	@echo "  FORCE=1         allow new-task to overwrite an existing run dir"

new-task:
	@if [ -z "$(TASK)" ]; then echo "ERROR: TASK is required (e.g. make new-task TASK=my_task)" >&2; exit 2; fi
	$(PYTHON) $(SCRIPTS_DIR)/create_task_skeleton.py $(TASK) $(if $(FORCE),--force,)

validate-task:
	@if [ -z "$(TASK)" ]; then echo "ERROR: TASK is required (e.g. make validate-task TASK=my_task)" >&2; exit 2; fi
	$(PYTHON) $(SCRIPTS_DIR)/validate_task_artifacts.py $(RUNS_DIR)/$(TASK)

package-task:
	@if [ -z "$(TASK)" ]; then echo "ERROR: TASK is required (e.g. make package-task TASK=my_task)" >&2; exit 2; fi
	$(PYTHON) $(SCRIPTS_DIR)/package_task_artifacts.py $(RUNS_DIR)/$(TASK)

changed-files:
	@if [ -z "$(TASK)" ]; then echo "ERROR: TASK is required (e.g. make changed-files TASK=my_task)" >&2; exit 2; fi
	@mkdir -p $(RUNS_DIR)/$(TASK)/artifacts
	$(PYTHON) $(SCRIPTS_DIR)/extract_changed_files.py \
	    --base $(if $(BASE),$(BASE),main) \
	    --output $(RUNS_DIR)/$(TASK)/artifacts/changed_files.txt

forbidden-file-check:
	@if [ -z "$(TASK)" ]; then echo "ERROR: TASK is required (e.g. make forbidden-file-check TASK=my_task)" >&2; exit 2; fi
	$(PYTHON) $(SCRIPTS_DIR)/check_forbidden_files.py \
	    --allowed $(RUNS_DIR)/$(TASK)/artifacts/allowed_files.txt \
	    --changed $(RUNS_DIR)/$(TASK)/artifacts/changed_files.txt

task-status:
	@if [ -z "$(TASK)" ]; then echo "ERROR: TASK is required (e.g. make task-status TASK=my_task)" >&2; exit 2; fi
	$(PYTHON) $(SCRIPTS_DIR)/task_status.py $(RUNS_DIR)/$(TASK)

bootstrap-worktree:
	@if [ -z "$(BRANCH)" ] || [ -z "$(DIR)" ]; then \
		echo "ERROR: BRANCH and DIR are required (e.g. make bootstrap-worktree BRANCH=fec/my-fix DIR=../rtl-autopilot-fec)" >&2; \
		exit 2; \
	fi
	./$(SCRIPTS_DIR)/bootstrap_worktree.sh $(BRANCH) $(DIR)
