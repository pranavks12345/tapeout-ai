# Next prompt

Housekeeping is done; resume the roadmap where `linux_signoff_preflight_pack` left it.

```
Task: linux_sign_off_validation

On a Linux host (or cloud VM) with Docker, Magic and netgen installed,
run scripts/linux_signoff_preflight.sh until it reports READY, then re-run
runs/end_to_end_real_corpus_validation/scripts/run_corpus.py with Stage 4
enabled (no stub) on the 10 synth-clean modules it identified.

Goal: replace "drc_clean inferred" with real Magic DRC + netgen LVS
verdicts, and report broad_product_ready honestly.

Read first: CLAUDE.md, docs/LINUX_SIGNOFF_SETUP.md,
runs/linux_signoff_preflight_pack/prompts/next_prompt.md (full spec),
runs/stage4_typed_contract_migration/RESULTS.md.

Allowed files: runs/linux_sign_off_validation/**, tests/integration/test_linux_signoff*.py
Forbidden: shared/formal_equivalence.py, shared/types.py, agents/** (report bugs, don't fix).
Output: the standard runs/<task>/ bundle with tool_availability.json recorded first.
```

Small follow-ups this task surfaced (each its own task):

1. **Rotate secrets** (user action): Neo4j Aura password, Anthropic API key, StackOverflow key.
2. `legacy_test_repair`: rewrite `tests/unit/test_cdc.py`, `test_simulation.py`, `test_testbench.py` as real pytest tests against `agents.stage2_verification.*`, then drop them from `pytest.ini`.
3. `requirements_pin`: `requirements.txt` has floor-only versions; pin them and add a CI workflow that runs `pytest tests/unit`.
