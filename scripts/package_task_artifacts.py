#!/usr/bin/env python3
"""Package a runs/<task_name>/ directory into bundles/<task_name>_bundle.zip.

Usage:
    python scripts/package_task_artifacts.py runs/<task_name>

Optionally includes:
  - docs listed in runs/<task_name>/artifacts/doc_index.txt
  - changed source files listed in runs/<task_name>/artifacts/changed_files.txt

Prints (one per line, in order):
  - absolute bundle path
  - file count
  - zip size (bytes, human-readable)
  - SHA256 hash
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _human_bytes(n: int) -> str:
    units = ["B", "KiB", "MiB", "GiB"]
    f = float(n)
    for u in units:
        if f < 1024 or u == units[-1]:
            return f"{f:.2f} {u}"
        f /= 1024
    return f"{n} B"


def _sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_index(path: Path) -> list[Path]:
    if not path.exists():
        return []
    out: list[Path] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = (REPO_ROOT / line).resolve()
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            out.extend(q for q in p.rglob("*") if q.is_file())
        else:
            print(f"  WARN: skipping missing path: {line}", file=sys.stderr)
    return out


def _add_to_zip(
    z: zipfile.ZipFile, root: Path, file_paths: list[Path], seen: set[str]
) -> int:
    """Add file_paths to z, with arcnames relative to REPO_ROOT.

    `seen` is the shared deduplication set across multiple calls so the same
    arcname is never written twice (which would emit a zipfile UserWarning).
    Returns the count of files actually added on this call.
    """
    count = 0
    for fp in file_paths:
        if not fp.is_file():
            continue
        try:
            arc = str(fp.resolve().relative_to(REPO_ROOT))
        except ValueError:
            arc = fp.name
        if arc in seen:
            continue
        seen.add(arc)
        z.write(fp, arcname=arc)
        count += 1
    return count


def package(run_dir: Path) -> int:
    if not run_dir.exists() or not run_dir.is_dir():
        print(f"ERROR: run dir not found: {run_dir}", file=sys.stderr)
        return 2

    task_name = run_dir.name
    bundles_dir = REPO_ROOT / "bundles"
    bundles_dir.mkdir(exist_ok=True)
    bundle_path = (bundles_dir / f"{task_name}_bundle.zip").resolve()

    run_files = [p for p in run_dir.rglob("*") if p.is_file()]
    extra_docs = _read_index(run_dir / "artifacts" / "doc_index.txt")
    extra_changed = _read_index(run_dir / "artifacts" / "changed_files.txt")

    if bundle_path.exists():
        bundle_path.unlink()

    with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        seen: set[str] = set()
        total = 0
        total += _add_to_zip(z, REPO_ROOT, run_files, seen)
        total += _add_to_zip(z, REPO_ROOT, extra_docs, seen)
        total += _add_to_zip(z, REPO_ROOT, extra_changed, seen)

    size = bundle_path.stat().st_size
    sha = _sha256_of(bundle_path)

    print(str(bundle_path))
    print(f"files: {total}")
    print(f"size:  {size} ({_human_bytes(size)})")
    print(f"sha256: {sha}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", help="path to runs/<task_name>")
    args = parser.parse_args()
    run_dir = Path(args.run_dir).resolve()
    return package(run_dir)


if __name__ == "__main__":
    raise SystemExit(main())
