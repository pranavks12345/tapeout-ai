#!/usr/bin/env python3
"""Validate a runs/<task_name>/ artifact bundle.

Usage:
    python scripts/validate_task_artifacts.py runs/<task_name>

Exit codes:
    0  PASS  (all required files present, structurally valid, key sections found)
    1  FAIL  (at least one required check failed)
    2  USAGE error

This script is deliberately *not* a content judge. It checks structure:
required files, parseable JSON, presence of mandatory section markers in
RESULTS.md. Content quality is a human / review concern.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

# Import the realism validator. It lives next to this file under scripts/.
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))
try:
    import validate_test_realism as _realism  # type: ignore
except Exception:  # pragma: no cover — only fires if the file is missing
    _realism = None  # type: ignore

REQUIRED_FILES = [
    "RESULTS.md",
    "results/results.json",
    "prompts/next_prompt.md",
]
REQUIRED_DIRS = ["artifacts", "logs", "results", "prompts"]

# any one of these patterns found in artifacts/** satisfies the claim-boundaries
# requirement. We accept the canonical `claim_boundaries.md` and a few common
# variants spotted in existing runs.
CLAIM_BOUNDARY_GLOBS = [
    "claim_boundaries.md",
    "*claim_boundary*.md",
    "*claim_boundaries*.md",
]

# RESULTS.md must contain at least one match from each of these groups.
RESULTS_REQUIRED_SECTIONS = {
    "readiness_verdict": [
        re.compile(r"\bproduct[- ]ready(ness)?\b", re.IGNORECASE),
        re.compile(r"\breadiness verdict\b", re.IGNORECASE),
        re.compile(r"\bnot product[- ]ready\b", re.IGNORECASE),
    ],
    "commands_or_tests": [
        re.compile(r"^##+\s*commands run", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^##+\s*tests run", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^##+\s*test cases", re.IGNORECASE | re.MULTILINE),
    ],
    "limitations_or_boundaries": [
        re.compile(r"\bclaim boundaries?\b", re.IGNORECASE),
        re.compile(r"\bremaining risks?\b", re.IGNORECASE),
        re.compile(r"\bwhat (does )?not work\b", re.IGNORECASE),
        re.compile(r"\blimitations?\b", re.IGNORECASE),
    ],
    "next_recommended_task_or_prompt": [
        re.compile(r"\bnext recommended (task|test|prompt)\b", re.IGNORECASE),
        re.compile(r"next_prompt\.md", re.IGNORECASE),
        re.compile(r"^##+\s*next prompt", re.IGNORECASE | re.MULTILINE),
    ],
}


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str = ""

    def line(self) -> str:
        mark = "PASS" if self.ok else "FAIL"
        if self.detail:
            return f"  [{mark}] {self.name} — {self.detail}"
        return f"  [{mark}] {self.name}"


def _find_claim_boundary(run_dir: Path) -> Path | None:
    artifacts = run_dir / "artifacts"
    if not artifacts.exists():
        return None
    candidates: list[Path] = []
    for pattern in CLAIM_BOUNDARY_GLOBS:
        candidates.extend(artifacts.rglob(pattern))
    # also accept it living one level up (some legacy audits)
    for pattern in CLAIM_BOUNDARY_GLOBS:
        candidates.extend(run_dir.glob(pattern))
    candidates = [c for c in candidates if c.is_file()]
    return candidates[0] if candidates else None


def _check_results_md_sections(results_md: Path) -> list[CheckResult]:
    text = results_md.read_text(errors="replace")
    out: list[CheckResult] = []
    for label, patterns in RESULTS_REQUIRED_SECTIONS.items():
        matched = any(p.search(text) for p in patterns)
        out.append(
            CheckResult(
                name=f"RESULTS.md contains {label}",
                ok=matched,
                detail="" if matched else "no matching section found",
            )
        )
    return out


def _check_results_json(results_json: Path) -> CheckResult:
    try:
        payload = json.loads(results_json.read_text())
    except FileNotFoundError:
        return CheckResult(
            "results/results.json parses as JSON", False, "file missing"
        )
    except json.JSONDecodeError as exc:
        return CheckResult(
            "results/results.json parses as JSON", False, f"JSON error: {exc}"
        )
    if not isinstance(payload, dict):
        return CheckResult(
            "results/results.json parses as JSON",
            False,
            f"top-level type is {type(payload).__name__}, expected object",
        )
    return CheckResult("results/results.json parses as JSON", True)


def _check_no_empty_log_dir(run_dir: Path) -> CheckResult:
    logs = run_dir / "logs"
    if not logs.exists():
        return CheckResult("logs/ exists", False, "missing")
    return CheckResult("logs/ exists", True)


def _check_test_realism(run_dir: Path) -> list[CheckResult]:
    """Run the realism validator (if importable) and translate its
    findings into structural CheckResults.

    The translation rules:
      - realism FAIL  → structural FAIL (this gates validate_task_artifacts).
      - realism WARN  → structural PASS with a "(WARN)" detail line so
                        a reviewer notices without breaking older runs.
      - realism PASS  → structural PASS.
      - realism module missing → emit a single WARN-style PASS line
                        (we never block on a tooling-import failure).
    """
    if _realism is None:
        return [
            CheckResult(
                "test realism validator importable",
                True,
                "validate_test_realism.py not importable — skipping (WARN)",
            )
        ]
    try:
        report = _realism.validate(run_dir)
    except Exception as exc:  # pragma: no cover
        return [
            CheckResult(
                "test realism validator ran",
                False,
                f"validator crashed: {exc}",
            )
        ]
    out: list[CheckResult] = []
    if report.status == "FAIL":
        for f in report.findings:
            if f.level == "FAIL":
                out.append(
                    CheckResult(
                        f"realism gate {f.code}",
                        False,
                        f.message,
                    )
                )
        if not out:
            out.append(
                CheckResult("realism gate", False, "validator reported FAIL with no findings detail")
            )
    elif report.status == "WARN":
        for f in report.findings:
            if f.level == "WARN":
                out.append(
                    CheckResult(
                        f"realism gate {f.code} (WARN)",
                        True,
                        f.message,
                    )
                )
        if not out:
            out.append(
                CheckResult("realism gate", True, "validator reported WARN with no findings detail")
            )
    else:
        out.append(
            CheckResult("realism gate", True, "PASS")
        )
    return out


def validate(run_dir: Path) -> tuple[bool, list[CheckResult]]:
    results: list[CheckResult] = []

    if not run_dir.exists() or not run_dir.is_dir():
        return False, [CheckResult(f"run directory exists: {run_dir}", False, "missing")]
    results.append(CheckResult(f"run directory exists: {run_dir}", True))

    for rel in REQUIRED_DIRS:
        p = run_dir / rel
        results.append(
            CheckResult(f"{rel}/ exists", p.exists() and p.is_dir(), "" if p.exists() else "missing")
        )

    for rel in REQUIRED_FILES:
        p = run_dir / rel
        results.append(
            CheckResult(f"{rel} exists", p.exists() and p.is_file(), "" if p.exists() else "missing")
        )

    results.append(_check_results_json(run_dir / "results" / "results.json"))

    results_md = run_dir / "RESULTS.md"
    if results_md.exists():
        results.extend(_check_results_md_sections(results_md))
    else:
        results.append(CheckResult("RESULTS.md exists", False, "missing"))

    cb = _find_claim_boundary(run_dir)
    results.append(
        CheckResult(
            "claim_boundaries.md present under artifacts/",
            cb is not None,
            "" if cb else "no claim_boundaries-like file found under artifacts/",
        )
    )

    # Realism gate. FAIL findings propagate as structural FAILs; WARN
    # findings surface as PASS rows with explanatory detail so older runs
    # without a realism summary still pass overall.
    results.extend(_check_test_realism(run_dir))

    ok = all(r.ok for r in results)
    return ok, results


def _print_results(run_dir: Path, ok: bool, results: Iterable[CheckResult]) -> None:
    print(f"Validating: {run_dir}")
    for r in results:
        print(r.line())
    print()
    if ok:
        print("STATUS: PASS")
    else:
        failed = [r for r in results if not r.ok]
        print(f"STATUS: FAIL ({len(failed)} check(s) failed)")
        print("Suggested fixes:")
        for r in failed:
            if "exists" in r.name and "missing" in r.detail:
                print(f"  - create or restore {r.name.split()[0]}")
            elif "parses as JSON" in r.name:
                print(f"  - repair JSON: {r.detail}")
            elif r.name.startswith("RESULTS.md contains"):
                print(
                    f"  - edit RESULTS.md to include the missing section: {r.name}"
                )
            else:
                print(f"  - {r.name}: {r.detail or 'see check'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", help="path to runs/<task_name>")
    args = parser.parse_args()
    run_dir = Path(args.run_dir).resolve()
    ok, results = validate(run_dir)
    _print_results(run_dir, ok, results)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
