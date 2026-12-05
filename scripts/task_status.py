#!/usr/bin/env python3
"""Lightweight terminal dashboard for a single runs/<task_name>/ bundle.

Usage:
    python scripts/task_status.py runs/<task_name>

Summarizes:
- readiness verdict (parsed from RESULTS.md)
- key metrics from results.json (if present and parseable)
- artifact validation status (delegates to validate_task_artifacts.py logic)
- bundle existence + size
- changed files count
- next prompt path
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

try:
    from validate_task_artifacts import validate  # type: ignore
except Exception as exc:  # pragma: no cover
    validate = None  # type: ignore
    _import_err = exc


READINESS_PATTERNS = [
    re.compile(r"\b(not product[- ]ready)\b", re.IGNORECASE),
    re.compile(r"\b(product[- ]ready)\b", re.IGNORECASE),
    re.compile(r"^##+\s*product[- ]readiness verdict\s*$\n+(?P<body>[^\n]+)", re.IGNORECASE | re.MULTILINE),
]


def _readiness_verdict(results_md: Path) -> str:
    if not results_md.exists():
        return "unknown (no RESULTS.md)"
    text = results_md.read_text(errors="replace")
    m = re.search(
        r"##+\s*product[- ]readiness verdict\s*\n+([^\n]+)",
        text,
        re.IGNORECASE,
    )
    if m:
        line = m.group(1).strip().strip("*").strip()
        if line:
            return line
    # fallback: first occurrence of either phrase
    if re.search(r"\bnot product[- ]ready\b", text, re.IGNORECASE):
        return "not product-ready"
    if re.search(r"\bproduct[- ]ready\b", text, re.IGNORECASE):
        return "product-ready"
    return "unknown"


def _metrics_summary(results_json: Path) -> tuple[str, dict]:
    if not results_json.exists():
        return "missing", {}
    try:
        payload = json.loads(results_json.read_text())
    except json.JSONDecodeError as exc:
        return f"parse-error: {exc}", {}
    if not isinstance(payload, dict):
        return "non-object", {}
    metrics = payload.get("metrics") or {}
    return "ok", metrics if isinstance(metrics, dict) else {}


def _bundle_info(task_name: str) -> tuple[bool, int]:
    # bundles/ is canonical; the repo root is where pre-2026-12 bundles lived.
    for p in (REPO_ROOT / "bundles" / f"{task_name}_bundle.zip",
              REPO_ROOT / f"{task_name}_bundle.zip"):
        if p.exists():
            return True, p.stat().st_size
    return False, 0


def _changed_files_count(run_dir: Path) -> int | None:
    cf = run_dir / "artifacts" / "changed_files.txt"
    if not cf.exists():
        return None
    return sum(1 for ln in cf.read_text().splitlines() if ln.strip())


def _human_bytes(n: int) -> str:
    units = ["B", "KiB", "MiB", "GiB"]
    f = float(n)
    for u in units:
        if f < 1024 or u == units[-1]:
            return f"{f:.2f} {u}"
        f /= 1024
    return f"{n} B"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", help="path to runs/<task_name>")
    args = parser.parse_args()
    run_dir = Path(args.run_dir).resolve()

    if not run_dir.exists():
        print(f"ERROR: run dir not found: {run_dir}", file=sys.stderr)
        return 2

    task_name = run_dir.name
    verdict = _readiness_verdict(run_dir / "RESULTS.md")
    metrics_state, metrics = _metrics_summary(run_dir / "results" / "results.json")
    have_bundle, bundle_size = _bundle_info(task_name)
    changed_count = _changed_files_count(run_dir)
    next_prompt = run_dir / "prompts" / "next_prompt.md"

    if validate is not None:
        ok, results = validate(run_dir)
        passed = sum(1 for r in results if r.ok)
        total = len(results)
        validation_line = f"{passed}/{total} checks pass  [{'PASS' if ok else 'FAIL'}]"
    else:
        validation_line = "skipped (validator import failed)"

    print(f"task: {task_name}")
    print(f"  readiness verdict : {verdict}")
    print(f"  validation        : {validation_line}")
    print(f"  results.json      : {metrics_state}")
    if metrics:
        keys = [
            "false_equivalent_rate",
            "false_not_equivalent_rate",
            "undetermined_rate",
            "cex_extraction_success_rate",
            "timeout_rate",
            "mean_runtime_s",
            "p95_runtime_s",
            "repair_success_rate",
        ]
        for k in keys:
            if k in metrics:
                print(f"      {k:<32s} : {metrics[k]}")
    print(
        f"  bundle            : "
        f"{'present' if have_bundle else 'absent'}"
        + (f" ({_human_bytes(bundle_size)})" if have_bundle else "")
    )
    print(
        f"  changed files     : "
        f"{changed_count if changed_count is not None else 'not extracted (artifacts/changed_files.txt missing)'}"
    )
    print(
        f"  next prompt       : "
        f"{next_prompt.relative_to(REPO_ROOT) if next_prompt.exists() else 'missing'}"
    )

    return 0 if (validate is None or ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
