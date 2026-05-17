#!/usr/bin/env python3
"""Validate the test realism summary for a runs/<task_name>/ bundle.

Usage:
    python scripts/validate_test_realism.py runs/<task_name>

Exit codes:
    0  PASS or WARN (warnings only; the task is structurally acceptable)
    1  FAIL  (at least one realism rule from docs/TEST_REALISM_STANDARD.md is violated)
    2  USAGE error

Reads:
    runs/<task>/artifacts/test_realism_summary.json   (the machine-readable summary)
    runs/<task>/RESULTS.md                            (to cross-check product-ready language)

This is a deliberately small, heuristic check. It does not replace human
review; it catches the specific failure mode where Claude marks a task
"product-ready" while leaning entirely on toy / synthetic / happy-path
tests.

Anchored in docs/TEST_REALISM_STANDARD.md and docs/TESTING_RULES.md.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# Surfaces where R2 (negatives) applies. Behavior-changing systems.
BEHAVIOR_CHANGING_SURFACES = {
    "fec", "fv", "sim", "repair", "optimization", "synthesis",
    "verification", "physical", "cli", "gha", "healer", "agent",
}

# Surfaces where R3 (mutations) applies. Proof / FEC / repair surfaces.
PROOF_LIKE_SURFACES = {"fec", "fv", "repair"}

# Task kinds that are exempt from F-class checks.
EXEMPT_TASK_KINDS = {"docs", "audit", "planning"}

# Required category keys in test_counts_by_category.
REQUIRED_CATEGORY_KEYS = {
    "toy_unit", "synthetic", "real_inspired", "real_subset", "real",
    "negative", "mutation", "regression", "artifact_inspection",
    "reproducibility",
}

# Regex bank for detecting product-ready language in RESULTS.md.
#
# The standard RESULTS.md template (TESTING_RULES.md §4) puts the verdict
# under a "Product-readiness verdict" heading, then a bold line that is
# either `**product-ready** — ...` or `**not product-ready** — ...`. We
# need to recognize both forms (and a few bullet variants from older
# templates).
PRODUCT_READY_AFFIRMATIVE_PATTERNS = [
    # standalone bold "**product-ready**" at line start (most common)
    re.compile(r"^\s*\*\*product[- ]ready\*\*", re.IGNORECASE | re.MULTILINE),
    # "product-ready: true" / "product_ready = true"
    re.compile(r"\bproduct[- ]ready\s*[:=]\s*true\b", re.IGNORECASE),
    # bullet: "- **product-ready**"
    re.compile(r"^\s*-\s*\*\*?product[- ]ready\*?\*?\b", re.IGNORECASE | re.MULTILINE),
    # "Product-readiness verdict" on its own header, no leading "not"
    # within the next ~200 chars (handled in code via the heading walk).
]
PRODUCT_READY_NEGATIVE_PATTERNS = [
    re.compile(r"\bnot product[- ]ready\b", re.IGNORECASE),
    re.compile(r"\bproduct[- ]ready\s*[:=]\s*false\b", re.IGNORECASE),
]


@dataclass
class Finding:
    """One PASS/WARN/FAIL row."""
    level: str  # "PASS" | "WARN" | "FAIL"
    code: str   # e.g. "F1", "W2"
    message: str

    def line(self) -> str:
        return f"  [{self.level}] {self.code}: {self.message}"


@dataclass
class Report:
    run_dir: Path
    summary_path: Path | None
    results_md_path: Path | None
    findings: list[Finding] = field(default_factory=list)

    @property
    def has_fail(self) -> bool:
        return any(f.level == "FAIL" for f in self.findings)

    @property
    def has_warn(self) -> bool:
        return any(f.level == "WARN" for f in self.findings)

    @property
    def status(self) -> str:
        if self.has_fail:
            return "FAIL"
        if self.has_warn:
            return "WARN"
        return "PASS"

    def add(self, level: str, code: str, message: str) -> None:
        self.findings.append(Finding(level=level, code=code, message=message))


def _resolve_paths(run_dir: Path) -> tuple[Path | None, Path | None]:
    summary = run_dir / "artifacts" / "test_realism_summary.json"
    results = run_dir / "RESULTS.md"
    return (summary if summary.exists() else None,
            results if results.exists() else None)


def _detect_product_ready_in_results_md(text: str) -> bool:
    """Return True if RESULTS.md asserts product-ready / product_ready = true.

    The standard template puts the verdict under a "Product-readiness
    verdict" heading, then a bold line that is either
    `**product-ready**` or `**not product-ready**`. We resolve the
    verdict by:

      1. Finding the LAST "product-readiness verdict" heading (the
         authoritative one).
      2. Scanning the ~300-char window after it for "not product-ready"
         (negative wins inside that window).
      3. Falling back to standalone affirmative / negative patterns
         when no verdict heading exists.
    """
    # 1. Anchor on the last verdict heading if present.
    heading_starts = [m.start() for m in re.finditer(
        r"product[- ]readiness verdict", text, re.IGNORECASE,
    )]
    if heading_starts:
        last = heading_starts[-1]
        window = text[last:last + 300].lower()
        # Negative inside the window wins.
        if re.search(r"\bnot\s+product[- ]ready\b", window):
            return False
        # Affirmative inside the window — any bold or plain mention.
        if re.search(r"\bproduct[- ]ready\b", window):
            return True
        # Window had a heading but no verdict text — fall through.

    # 2. No verdict heading or empty verdict window — fall back to
    #    document-level patterns. Negative wins if present.
    if any(p.search(text) for p in PRODUCT_READY_NEGATIVE_PATTERNS):
        return False
    return any(p.search(text) for p in PRODUCT_READY_AFFIRMATIVE_PATTERNS)


def _load_summary(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        payload = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        return None, f"summary JSON is malformed: {exc}"
    if not isinstance(payload, dict):
        return None, f"summary JSON top-level type is {type(payload).__name__}, expected object"
    return payload, None


def _int_or_zero(payload: dict[str, Any], key: str) -> int:
    v = payload.get(key, 0)
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _category_counts(payload: dict[str, Any]) -> dict[str, int]:
    raw = payload.get("test_counts_by_category", {}) or {}
    if not isinstance(raw, dict):
        return {k: 0 for k in REQUIRED_CATEGORY_KEYS}
    out = {}
    for k in REQUIRED_CATEGORY_KEYS:
        v = raw.get(k, 0)
        try:
            out[k] = int(v)
        except (TypeError, ValueError):
            out[k] = 0
    return out


def validate(run_dir: Path) -> Report:
    summary_path, results_md_path = _resolve_paths(run_dir)
    report = Report(run_dir=run_dir, summary_path=summary_path,
                    results_md_path=results_md_path)

    # ------------------------------------------------------------------
    # First, cross-check between RESULTS.md and the summary's existence.
    # ------------------------------------------------------------------
    results_text = ""
    results_md_claims_product_ready = False
    if results_md_path is not None:
        results_text = results_md_path.read_text(errors="replace")
        results_md_claims_product_ready = _detect_product_ready_in_results_md(results_text)

    if summary_path is None:
        # Summary missing entirely.
        if results_md_claims_product_ready:
            report.add(
                "FAIL", "F5",
                "RESULTS.md claims product-ready but "
                "artifacts/test_realism_summary.json is missing — required.",
            )
        else:
            report.add(
                "WARN", "W2",
                "artifacts/test_realism_summary.json is missing. "
                "Run scripts/create_task_skeleton.py to scaffold one, "
                "or create it per docs/TEST_REALISM_SUMMARY_TEMPLATE.md.",
            )
        # Without a summary we cannot apply the rest of the rules — stop.
        return report

    payload, load_err = _load_summary(summary_path)
    if payload is None:
        report.add("FAIL", "F5", load_err or "summary unreadable")
        return report

    # ------------------------------------------------------------------
    # Pull fields. Be tolerant: a missing field is treated as zero / false.
    # ------------------------------------------------------------------
    counts = _category_counts(payload)

    real_count = counts["real"]
    real_subset_count = counts["real_subset"]
    synthetic_count = counts["synthetic"]
    toy_unit_count = counts["toy_unit"]
    negative_count = counts["negative"]
    mutation_count = counts["mutation"]
    regression_count = counts["regression"]
    artifact_inspection_count = counts["artifact_inspection"]
    reproducibility_runs = max(
        _int_or_zero(payload, "reproducibility_runs"),
        counts["reproducibility"],
    )

    # Some callers also carry the totals at the top level as convenience.
    # Prefer the top-level if it is non-zero (the session may have set it
    # to something different from the per-category sum on purpose).
    real_or_real_subset_count = max(
        _int_or_zero(payload, "real_or_real_subset_count"),
        real_count + real_subset_count,
    )

    behavior_changing = bool(payload.get("behavior_changing_surface", False))
    proof_like = bool(payload.get("proof_or_fec_surface", False))
    surface = str(payload.get("surface", "") or "").lower().strip()
    task_kind = str(payload.get("task_kind", "implementation") or "").lower().strip()
    real_fixtures_impossible = bool(payload.get("real_fixtures_impossible", False))
    real_fixtures_impossible_reason = str(payload.get("real_fixtures_impossible_reason", "") or "")
    product_ready_claimed = bool(payload.get("product_ready_claimed", False))

    # If the summary says product_ready_claimed = true but RESULTS.md says
    # "not product-ready", that is a self-inconsistency. We surface it but
    # use the OR of the two so the gate stays conservative.
    if product_ready_claimed and results_md_path is not None and not results_md_claims_product_ready:
        report.add(
            "WARN", "W5",
            "summary says product_ready_claimed = true but RESULTS.md does not "
            "use product-ready language; reconcile the two.",
        )
    if (not product_ready_claimed) and results_md_claims_product_ready:
        report.add(
            "WARN", "W6",
            "RESULTS.md uses product-ready language but summary says "
            "product_ready_claimed = false; reconcile the two. Treating as "
            "claimed for the strict gate.",
        )
        # Be conservative: if RESULTS.md says product-ready, gate as if claimed.
        product_ready_claimed = True

    # Infer behavior_changing if the session forgot to set it.
    if surface in BEHAVIOR_CHANGING_SURFACES:
        behavior_changing = True
    if surface in PROOF_LIKE_SURFACES:
        proof_like = True

    # Task kind exemption.
    exempt = task_kind in EXEMPT_TASK_KINDS

    # ------------------------------------------------------------------
    # Apply rules. Each rule is a single Finding.
    # ------------------------------------------------------------------

    if exempt:
        report.add(
            "PASS", "EXEMPT",
            f"task_kind = {task_kind!r} — F-class realism checks waived per "
            "docs/TEST_REALISM_STANDARD.md §6 worked-example D.",
        )

    # F1 — product-ready needs real / real_subset (unless impossible).
    if product_ready_claimed and not exempt:
        if real_or_real_subset_count == 0 and not real_fixtures_impossible:
            report.add(
                "FAIL", "F1",
                "product_ready_claimed = true but real_or_real_subset_count = 0 "
                "and real_fixtures_impossible = false (Rule R1). Add at least one "
                "real or real_subset test, or set real_fixtures_impossible = true "
                "with an explicit reason and downgrade the readiness claim.",
            )
        if real_fixtures_impossible and not real_fixtures_impossible_reason.strip():
            report.add(
                "FAIL", "F1a",
                "real_fixtures_impossible = true but real_fixtures_impossible_reason "
                "is empty. Reasons are required when claiming impossibility.",
            )

    # F2 — product-ready on behavior-changing surface needs negatives.
    if product_ready_claimed and behavior_changing and not exempt:
        if negative_count == 0:
            report.add(
                "FAIL", "F2",
                f"product_ready_claimed = true on a behavior-changing surface "
                f"({surface or 'inferred'}) but negative_count = 0 (Rule R2). "
                "Add at least one negative case that the system must fail closed on.",
            )

    # F3 — product-ready on proof / FEC / FV / repair needs mutations.
    if product_ready_claimed and proof_like and not exempt:
        if mutation_count == 0:
            report.add(
                "FAIL", "F3",
                f"product_ready_claimed = true on a proof/FEC/FV/repair surface "
                f"({surface or 'inferred'}) but mutation_count = 0 (Rule R3). "
                "Add at least one behavior-changing mutation that the engine must "
                "NOT call EQUIVALENT.",
            )

    # F4 — product-ready requires claim_boundaries artifact.
    if product_ready_claimed and not exempt:
        cb = run_dir / "artifacts" / "claim_boundaries.md"
        cb_alt = list((run_dir / "artifacts").glob("*claim_boundar*.md")) if (run_dir / "artifacts").exists() else []
        if not cb.exists() and not cb_alt:
            report.add(
                "FAIL", "F4",
                "product_ready_claimed = true but no claim_boundaries.md found "
                "under artifacts/ (TESTING_RULES.md §2).",
            )

    # W1 — synthetic dominates real on a product-ready claim.
    if product_ready_claimed and not exempt:
        if synthetic_count > real_or_real_subset_count and synthetic_count > 0:
            report.add(
                "WARN", "W1",
                f"synthetic_count ({synthetic_count}) > real_or_real_subset_count "
                f"({real_or_real_subset_count}) on a product-ready claim. "
                "Synthetic cases cannot dominate readiness (Rule R4). Acknowledge "
                "this in notes or strengthen the real-fixture coverage.",
            )

    # W3 — reproducibility not measured on a product-ready claim.
    if product_ready_claimed and not exempt and reproducibility_runs < 1:
        report.add(
            "WARN", "W3",
            "product_ready_claimed = true but reproducibility_runs = 0 (Rule R5). "
            "Run the harness at least twice and diff results.json.",
        )

    # W4 — artifact-producing surface but no artifact_inspection.
    artifact_producing = surface in {
        "fec", "fv", "sim", "repair", "optimization", "synthesis",
        "verification", "physical", "gha", "cli",
    }
    if product_ready_claimed and not exempt and artifact_producing and artifact_inspection_count == 0:
        report.add(
            "WARN", "W4",
            f"product_ready_claimed = true on an artifact-producing surface "
            f"({surface or 'inferred'}) but artifact_inspection_count = 0 (Rule R8). "
            "Open at least one log / proof / counterexample / netlist and assert "
            "its content.",
        )

    # If we are here with no FAIL findings, the task structurally passes.
    if not report.has_fail and not report.has_warn:
        report.add(
            "PASS", "OK",
            f"realism gate passed (counts: real/subset={real_or_real_subset_count}, "
            f"mutation={mutation_count}, negative={negative_count}, "
            f"regression={regression_count}, artifact_inspection={artifact_inspection_count}, "
            f"reproducibility_runs={reproducibility_runs}).",
        )

    return report


def _print_report(report: Report) -> None:
    print(f"Realism validation: {report.run_dir}")
    print(f"  summary: {report.summary_path}")
    print(f"  RESULTS.md: {report.results_md_path}")
    print()
    if not report.findings:
        print("  (no findings)")
    for f in report.findings:
        print(f.line())
    print()
    print(f"STATUS: {report.status}")
    if report.status == "FAIL":
        print("Fix the FAIL items above, then re-run.")
    elif report.status == "WARN":
        print("WARN items are advisory; document them in summary.notes.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", help="path to runs/<task_name>")
    parser.add_argument(
        "--json", action="store_true",
        help="emit findings as JSON (one object), not human-readable.",
    )
    args = parser.parse_args()
    run_dir = Path(args.run_dir).resolve()
    if not run_dir.exists() or not run_dir.is_dir():
        print(f"ERROR: run dir not found: {run_dir}", file=sys.stderr)
        return 2

    report = validate(run_dir)

    if args.json:
        payload = {
            "run_dir": str(run_dir),
            "summary_path": str(report.summary_path) if report.summary_path else None,
            "results_md_path": str(report.results_md_path) if report.results_md_path else None,
            "status": report.status,
            "findings": [
                {"level": f.level, "code": f.code, "message": f.message}
                for f in report.findings
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        _print_report(report)

    return 1 if report.has_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
