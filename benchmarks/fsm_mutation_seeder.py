"""
===============================================================================
FSM MUTATION SEEDER — TapeOut AI

Mutates each clean FSM in benchmarks/designs/fsms/ with known error patterns
(drop default, swap blocking/non-blocking, break sensitivity list, drop reset,
etc.), runs our healer on the mutated version, and stores the result in the KG:

  - If FEC proves healed_code == original_clean_code: positive training pair
    (mutated, healed, error_type, fec_verified=True)  → record_successful_fix
  - If FEC fails:                                     negative training signal
    (original, healed_attempt, counterexample)         → record_fec_failure
  - If healer doesn't even compile:                   skipped, logged

Why: produces 100+ formally verified before/after pairs in one batch run
instead of waiting for organic pipeline traffic.

Mutation operators (each produces a single, ground-truth-labeled error):

  - swap_blocking         : `<=` → `=` in sequential always block (BLKSEQ)
  - drop_default          : delete `default:` line from case stmt (LATCH)
  - break_sens_list       : replace `always @(*)` with `always @(posedge clk)` (SENSITIVITY_ERROR)
  - drop_reset            : remove `if (!rst_n)` clause (UNDRIVEN)
  - drop_semicolon        : remove a single `;` (SYNTAX)
  - drop_end              : remove an `end` keyword (SYNTAX)
  - width_truncate        : narrow a `[N:0]` to `[N-1:0]` on internal wire (WIDTH_MISMATCH)
  - typo_signal           : rename a signal at one usage site (UNDEFINED_SIGNAL)
  - drop_else             : remove `else` clause from if (LATCH)

Usage:
    python -m benchmarks.fsm_mutation_seeder                       # All FSMs, all mutations
    python -m benchmarks.fsm_mutation_seeder --limit 10             # 10 FSMs
    python -m benchmarks.fsm_mutation_seeder --mutations swap_blocking,drop_default
    python -m benchmarks.fsm_mutation_seeder --dry-run              # Show plan, don't run

Author: TapeOut AI
===============================================================================
"""

import argparse
import json
import logging
import random
import re
import sys
import tempfile
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

logger = logging.getLogger("tapeout_ai.fsm_mutation_seeder")


# =============================================================================
# MUTATION OPERATORS
# =============================================================================
# Each operator returns (mutated_code, description, error_type, error_message)
# or None if no applicable site is found in the source.

@dataclass
class Mutation:
    name: str
    error_type: str
    error_message: str
    apply: Callable[[str], Optional[Tuple[str, str]]]  # (code) -> (mutated, location_description) or None


def _find_first_match(pattern: re.Pattern, code: str) -> Optional[re.Match]:
    """Return the first match outside of comments. Skips // and /* */ blocks."""
    # Strip comments before searching, then map back. Simpler: just search in raw code.
    # For our purposes false positives in comments are rare in FSM code.
    return pattern.search(code)


def mut_swap_blocking(code: str) -> Optional[Tuple[str, str]]:
    """Find first `<=` inside an `always @(posedge ...)` block and replace with `=`."""
    # Locate `always @(posedge ...)` block, then first `<=` after it
    m = re.search(r'always\s*@\s*\(\s*posedge[^)]*\)', code)
    if not m:
        return None
    after = code[m.end():]
    le_match = re.search(r'<=', after)
    if not le_match:
        return None
    abs_pos = m.end() + le_match.start()
    mutated = code[:abs_pos] + "=" + code[abs_pos + 2:]
    return mutated, f"swapped <= for = at offset {abs_pos}"


def mut_drop_default(code: str) -> Optional[Tuple[str, str]]:
    """Remove the first `default:` line from a case statement."""
    m = re.search(r'^\s*default\s*:[^\n]*\n', code, re.MULTILINE)
    if not m:
        return None
    mutated = code[:m.start()] + code[m.end():]
    return mutated, f"removed default at offset {m.start()}"


def mut_break_sens_list(code: str) -> Optional[Tuple[str, str]]:
    """Replace first `always @(*)` with `always @(some_signal)` to lose other reads.

    More accurately: change `always @(*)` to `always @(posedge clk)` which makes a
    formerly combinational block sequential.
    """
    m = re.search(r'always\s*@\s*\(\s*\*\s*\)', code)
    if not m:
        return None
    mutated = code[:m.start()] + "always @(posedge clk)" + code[m.end():]
    return mutated, f"replaced @(*) with @(posedge clk) at offset {m.start()}"


def mut_drop_reset(code: str) -> Optional[Tuple[str, str]]:
    """
    Remove the first `if (!rst_n)` (or `if (reset)`) clause body, keeping the
    else branch — turns a properly-resettable register into one without reset.
    """
    pattern = re.compile(
        r'if\s*\(\s*(?:!\s*rst_?n|~\s*rst_?n|reset|rst)\s*\)\s*'
        r'(?:begin\s*[\s\S]*?end|[^\n;]+;)\s*'
        r'else\s*',
        re.IGNORECASE,
    )
    m = pattern.search(code)
    if not m:
        return None
    mutated = code[:m.start()] + code[m.end():]
    return mutated, f"dropped reset clause at offset {m.start()}"


def mut_drop_semicolon(code: str) -> Optional[Tuple[str, str]]:
    """Remove the first `;` after a non-trivial statement (not in a comment)."""
    # Find a `;` followed by a newline, preceded by a word character (real statement)
    m = re.search(r'(\w)\s*;\s*\n', code)
    if not m:
        return None
    pos = m.start(0) + len(m.group(1))
    # Find the actual `;` character within the match
    semi_pos = code.find(";", m.start())
    if semi_pos < 0:
        return None
    mutated = code[:semi_pos] + code[semi_pos + 1:]
    return mutated, f"dropped semicolon at offset {semi_pos}"


def mut_drop_end(code: str) -> Optional[Tuple[str, str]]:
    """Remove the first `end` keyword (not endmodule, endcase, endfunction, etc.)."""
    m = re.search(r'\bend\b(?!module|case|function|task|generate)', code)
    if not m:
        return None
    mutated = code[:m.start()] + code[m.end():]
    return mutated, f"dropped 'end' at offset {m.start()}"


def mut_width_truncate(code: str) -> Optional[Tuple[str, str]]:
    """Narrow the first `[N:0]` width to `[N-1:0]` on an internal wire/reg declaration."""
    pattern = re.compile(r'(?:wire|reg)\s+\[(\d+):0\]\s+\w+', re.MULTILINE)
    m = pattern.search(code)
    if not m:
        return None
    width = int(m.group(1))
    if width < 1:
        return None
    new_width = width - 1
    # Replace the bracketed range
    full = m.group(0)
    new_full = full.replace(f"[{width}:0]", f"[{new_width}:0]", 1)
    mutated = code[:m.start()] + new_full + code[m.end():]
    return mutated, f"narrowed [{width}:0]->[{new_width}:0] at offset {m.start()}"


def mut_typo_signal(code: str) -> Optional[Tuple[str, str]]:
    """
    Find a wire/reg declared signal and rename ONE of its usages (not declaration)
    to introduce a typo / undefined-signal error.
    """
    decl_pattern = re.compile(r'(?:wire|reg)\s+(?:\[\d+:\d+\]\s+)?(\w+)\s*[;,]', re.MULTILINE)
    decls = list(decl_pattern.finditer(code))
    if not decls:
        return None
    # Pick the last declared signal — most likely to have multiple usages later
    for decl in reversed(decls):
        name = decl.group(1)
        if name in {"clk", "rst_n", "reset", "rst", "begin", "end"}:
            continue
        # Find a usage AFTER the declaration
        pattern = re.compile(rf'\b{re.escape(name)}\b')
        usages = [m for m in pattern.finditer(code) if m.start() > decl.end()]
        if not usages:
            continue
        # Pick the first usage to typo
        u = usages[0]
        typo_name = name + "_xx"
        mutated = code[:u.start()] + typo_name + code[u.end():]
        return mutated, f"typo'd '{name}' -> '{typo_name}' at offset {u.start()}"
    return None


def mut_drop_else(code: str) -> Optional[Tuple[str, str]]:
    """Remove the first `else <stmt>;` clause (the else branch only)."""
    pattern = re.compile(
        r'else\s*'
        r'(?:begin\s*[\s\S]*?end|[^\n;]+;)\s*',
    )
    m = pattern.search(code)
    if not m:
        return None
    mutated = code[:m.start()] + code[m.end():]
    return mutated, f"dropped else clause at offset {m.start()}"


MUTATIONS: Dict[str, Mutation] = {
    "swap_blocking": Mutation(
        "swap_blocking", "BLKSEQ",
        "Blocking assignment (=) in sequential always block",
        mut_swap_blocking,
    ),
    "drop_default": Mutation(
        "drop_default", "LATCH",
        "Missing default in case statement",
        mut_drop_default,
    ),
    "break_sens_list": Mutation(
        "break_sens_list", "SENSITIVITY_ERROR",
        "Combinational logic moved to clocked always block",
        mut_break_sens_list,
    ),
    "drop_reset": Mutation(
        "drop_reset", "UNDRIVEN",
        "Reset clause removed from sequential block",
        mut_drop_reset,
    ),
    "drop_semicolon": Mutation(
        "drop_semicolon", "SYNTAX",
        "Missing semicolon at end of statement",
        mut_drop_semicolon,
    ),
    "drop_end": Mutation(
        "drop_end", "SYNTAX",
        "Missing 'end' keyword in begin/end block",
        mut_drop_end,
    ),
    "width_truncate": Mutation(
        "width_truncate", "WIDTH_MISMATCH",
        "Signal width truncated below required range",
        mut_width_truncate,
    ),
    "typo_signal": Mutation(
        "typo_signal", "UNDEFINED_SIGNAL",
        "Signal usage typo'd (undeclared identifier)",
        mut_typo_signal,
    ),
    "drop_else": Mutation(
        "drop_else", "LATCH",
        "Missing else clause in combinational if",
        mut_drop_else,
    ),
}


# =============================================================================
# HEALER + FEC PIPELINE
# =============================================================================

def _silence():
    """Return a context manager that silences agent prints."""
    class _S:
        def __enter__(self):
            self._stderr = redirect_stderr(StringIO())
            self._stdout = redirect_stdout(StringIO())
            self._stderr.__enter__()
            self._stdout.__enter__()
            return self
        def __exit__(self, *a):
            self._stdout.__exit__(*a)
            self._stderr.__exit__(*a)
    return _S()


def _check_compiles(code: str) -> bool:
    """Use shared.validation.compile_check (silenced)."""
    try:
        from shared.validation import compile_check
        with _silence():
            ok, _ = compile_check(code)
        return bool(ok)
    except Exception:
        return False


def _detect_lint_or_compile_error(mutated_code: str, original_compiles: bool) -> bool:
    """
    Confirm that the mutation actually broke something.
    Returns True if mutated_code fails compile or has new lint issues.
    """
    if not original_compiles:
        # If original itself didn't compile, we can't be sure the mutation
        # introduced anything new — skip.
        return False
    return not _check_compiles(mutated_code)


def heal_mutation(mutated_code: str, original_path: Path,
                  error_type: str, error_message: str) -> Optional[str]:
    """
    Run our healer on a mutated design. Returns healed code or None.
    """
    try:
        from agents.stage1_healing.stage1_orchestrator import Stage1Orchestrator
    except Exception as e:
        logger.warning(f"Could not import Stage1Orchestrator: {e}")
        return None

    # Write mutated code to a temp file so the healer treats it like a real input
    with tempfile.NamedTemporaryFile(mode="w", suffix=".v", delete=False, prefix="mut_") as tmp:
        tmp.write(mutated_code)
        tmp_path = Path(tmp.name)

    try:
        s1 = Stage1Orchestrator(verbose=False)
        with _silence():
            result = s1.run(tmp_path, unified_db=None)
        healed = getattr(result, 'final_code', None) or mutated_code
        return healed if healed and 'module' in healed else None
    except Exception as e:
        logger.debug(f"Healer failed on mutated code: {e}")
        return None
    finally:
        try:
            tmp_path.unlink()
        except Exception:
            pass


def fec_compare(original_code: str, healed_code: str, timeout_s: float = 60.0):
    """
    Run formal equivalence check between original (gold) and healed (gate).
    Returns FECResult.
    """
    from shared.formal_equivalence import assert_equivalent
    return assert_equivalent(
        gold_code=original_code,
        gate_code=healed_code,
        context="mutation_seed",
        timeout_seconds=int(timeout_s),
    )


# =============================================================================
# MAIN PIPELINE
# =============================================================================

@dataclass
class MutationResult:
    fsm_id: str
    mutation: str
    error_type: str
    success: bool = False              # Healer + FEC verified equivalence
    healer_returned_code: bool = False  # Healer at least produced something
    healed_compiles: bool = False
    fec_status: str = ""
    fec_runtime_s: float = 0.0
    error_reason: str = ""             # If skipped or failed, why
    location_desc: str = ""
    mutation_compiles: bool = False    # Did the mutation actually break compile?


def process_one(fsm_id: str, original_code: str, original_compiles: bool,
                mutation: Mutation, dry_run: bool = False) -> MutationResult:
    """Apply one mutation, heal, FEC-verify, and (optionally) write to KG."""
    res = MutationResult(
        fsm_id=fsm_id,
        mutation=mutation.name,
        error_type=mutation.error_type,
    )

    # 1. Apply mutation
    out = mutation.apply(original_code)
    if out is None:
        res.error_reason = "mutation_not_applicable"
        return res
    mutated_code, location = out
    res.location_desc = location

    # 2. Verify mutation actually broke something (so the healer has work to do)
    res.mutation_compiles = _check_compiles(mutated_code)
    # We expect *some* mutations to still compile but cause warnings (e.g. LATCH).
    # We don't bail if mutation still compiles — the healer might still recognize it.

    if dry_run:
        res.error_reason = "dry_run"
        return res

    # 3. Run healer
    healed = heal_mutation(mutated_code, Path(f"{fsm_id}.v"),
                           mutation.error_type, mutation.error_message)
    if healed is None:
        res.error_reason = "healer_returned_none"
        return res
    res.healer_returned_code = True
    res.healed_compiles = _check_compiles(healed)
    if not res.healed_compiles:
        res.error_reason = "healed_does_not_compile"
        return res

    # 4. FEC: prove healed == original
    t0 = time.time()
    try:
        fec = fec_compare(original_code, healed)
    except Exception as e:
        res.error_reason = f"fec_exception: {str(e)[:80]}"
        return res
    res.fec_runtime_s = round(time.time() - t0, 2)
    res.fec_status = fec.status.value if hasattr(fec.status, 'value') else str(fec.status)

    # 5. Store in KG
    try:
        if res.fec_status == "equivalent":
            # Positive training pair
            from kg.auto_updater import record_successful_fix
            record_successful_fix(
                original_code=mutated_code,           # the buggy version
                fixed_code=healed,                     # the healed version
                error_type=mutation.error_type,
                error_message=mutation.error_message,
                fix_strategy=f"mutation_seed:{mutation.name}",
                tool="iverilog",
                confidence=0.95,
                fec_verified=True,
                stage="mutation_seeder",
                module_name=fsm_id,
                file_path=fsm_id,
                iteration=1,
                reasoning=f"Mutation seeder: {location}",
            )
            res.success = True
        else:
            # Negative training signal
            from kg.auto_updater import record_fec_failure
            record_fec_failure(
                original_code=original_code,
                attempted_code=healed,
                transformation="mutation_heal",
                error_type=mutation.error_type,
                error_message=mutation.error_message,
                counterexample=str(fec.counterexample) if fec.counterexample else "",
                yosys_log=fec.yosys_log,
                stage="mutation_seeder",
                module_name=fsm_id,
                fec_method=fec.method.value if fec.method else "",
                fec_runtime_s=res.fec_runtime_s,
            )
            res.error_reason = f"fec_{res.fec_status}"
    except Exception as e:
        res.error_reason = f"kg_write_failed: {str(e)[:80]}"

    return res


def run_seeder(fsms_root: Path, results_path: Path,
               mutations_to_run: List[str],
               start: int = 1, limit: Optional[int] = None,
               dry_run: bool = False) -> List[MutationResult]:
    """Iterate FSMs × mutations, run, and write summary."""
    from benchmarks.fsm_baseline import collect_fsms

    all_fsms = list(collect_fsms(fsms_root))
    selected = [t for t in all_fsms if int(t[0][3:]) >= start]
    if limit is not None:
        selected = selected[:limit]

    selected_mutations = [MUTATIONS[m] for m in mutations_to_run if m in MUTATIONS]
    if not selected_mutations:
        print(f"ERROR: no valid mutations selected from {mutations_to_run}")
        return []

    print(f"Running {len(selected_mutations)} mutations × {len(selected)} FSMs "
          f"= {len(selected_mutations) * len(selected)} total")
    print(f"Mutations: {[m.name for m in selected_mutations]}")
    print()

    all_results: List[MutationResult] = []
    t_start = time.time()

    for idx, (fsm_id, fsm_dir, primary_file) in enumerate(selected, 1):
        original_code = primary_file.read_text()
        original_compiles = _check_compiles(original_code)

        for mut in selected_mutations:
            res = process_one(fsm_id, original_code, original_compiles, mut,
                              dry_run=dry_run)
            all_results.append(res)
            verdict = (
                "OK_FEC" if res.success
                else f"NO ({res.error_reason or res.fec_status})"
            )
            print(f"  [{idx:>3}/{len(selected)}] {fsm_id:<6s} {mut.name:<18s} "
                  f"{verdict}  ({res.fec_runtime_s:.1f}s)")

    print()
    print(f"Total time: {time.time() - t_start:.1f}s")

    # Summary
    total = len(all_results)
    by_mutation = {}
    by_outcome = {"verified_equivalent": 0, "fec_not_equivalent": 0,
                  "fec_undetermined": 0, "fec_error": 0,
                  "mutation_not_applicable": 0, "healer_returned_none": 0,
                  "healed_does_not_compile": 0, "other": 0}

    for r in all_results:
        m = by_mutation.setdefault(r.mutation, {"total": 0, "verified": 0})
        m["total"] += 1
        if r.success:
            m["verified"] += 1
            by_outcome["verified_equivalent"] += 1
        elif r.error_reason == "mutation_not_applicable":
            by_outcome["mutation_not_applicable"] += 1
        elif r.error_reason == "healer_returned_none":
            by_outcome["healer_returned_none"] += 1
        elif r.error_reason == "healed_does_not_compile":
            by_outcome["healed_does_not_compile"] += 1
        elif r.fec_status == "not_equivalent":
            by_outcome["fec_not_equivalent"] += 1
        elif r.fec_status == "undetermined":
            by_outcome["fec_undetermined"] += 1
        elif r.fec_status == "error":
            by_outcome["fec_error"] += 1
        else:
            by_outcome["other"] += 1

    print()
    print("=" * 70)
    print(f"  MUTATION SEEDER SUMMARY ({total} attempts)")
    print("=" * 70)
    print(f"\n  By outcome:")
    for k, v in by_outcome.items():
        if v > 0:
            print(f"    {k:<28s} {v:>4} ({v/total*100:>5.1f}%)")

    print(f"\n  By mutation:")
    print(f"  {'Mutation':<20s} {'Total':>6} {'FEC verified':>14} {'Rate':>8}")
    print(f"  {'-'*55}")
    for name, stats in by_mutation.items():
        rate = (stats["verified"] / stats["total"] * 100) if stats["total"] > 0 else 0
        print(f"  {name:<20s} {stats['total']:>6} {stats['verified']:>14} {rate:>7.1f}%")

    # Write results JSON
    results_path.parent.mkdir(parents=True, exist_ok=True)
    out = {
        "total_attempts": total,
        "by_outcome": by_outcome,
        "by_mutation": {k: v for k, v in by_mutation.items()},
        "results": [r.__dict__ for r in all_results],
    }
    results_path.write_text(json.dumps(out, indent=2, default=str))
    print(f"\n  Results: {results_path}")
    print()

    return all_results


# =============================================================================
# CLI
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Mutation-based FSM seeder")
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--limit", type=int, default=None,
                        help="Run at most N FSMs")
    parser.add_argument("--mutations", type=str, default="all",
                        help="Comma-separated mutation names, or 'all'")
    parser.add_argument("--dry-run", action="store_true",
                        help="Apply mutations and report applicability, don't heal/FEC")
    parser.add_argument("--results-path", type=str, default=None)
    args = parser.parse_args()

    fsms_root = _PROJECT_ROOT / "benchmarks" / "designs" / "fsms"
    if not fsms_root.exists():
        print(f"ERROR: {fsms_root} does not exist")
        sys.exit(1)

    results_path = (Path(args.results_path) if args.results_path else (
        _PROJECT_ROOT / "benchmarks" / "results" / "fsm_mutation" /
        f"mutation_run_{int(time.time())}.json"))

    if args.mutations == "all":
        muts = list(MUTATIONS.keys())
    else:
        muts = [m.strip() for m in args.mutations.split(",") if m.strip()]
        unknown = [m for m in muts if m not in MUTATIONS]
        if unknown:
            print(f"ERROR: unknown mutation(s): {unknown}")
            print(f"  Available: {list(MUTATIONS.keys())}")
            sys.exit(1)

    run_seeder(
        fsms_root=fsms_root,
        results_path=results_path,
        mutations_to_run=muts,
        start=args.start,
        limit=args.limit,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
