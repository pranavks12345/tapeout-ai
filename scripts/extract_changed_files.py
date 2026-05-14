#!/usr/bin/env python3
"""Write the list of files changed vs a base ref to a text file.

Usage:
    python scripts/extract_changed_files.py \
        --base main \
        --output runs/<task>/artifacts/changed_files.txt

Notes:
- Uses `git diff --name-only <base>...HEAD` (three-dot: changes introduced on
  HEAD's side since the merge-base with <base>).
- Falls back to `git status --porcelain` when the base ref does not exist
  (useful for fresh worktrees / detached states).
- Always prints the count to stdout.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def _git(args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(args, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def _from_diff(base: str) -> list[str] | None:
    # check base ref exists
    rc, _, _ = _git(["git", "rev-parse", "--verify", base])
    if rc != 0:
        return None
    rc, out, _ = _git(["git", "diff", "--name-only", f"{base}...HEAD"])
    if rc != 0:
        return None
    return [ln.strip() for ln in out.splitlines() if ln.strip()]


def _from_status() -> list[str]:
    rc, out, _ = _git(["git", "status", "--porcelain"])
    if rc != 0:
        return []
    files: list[str] = []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        # porcelain v1: "XY path" — path is everything from col 3 onward.
        path = line[3:].strip()
        # rename entries: "old -> new" — take the new side
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        # strip surrounding quotes if git quoted special chars
        if path.startswith('"') and path.endswith('"'):
            path = path[1:-1]
        files.append(path)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="main", help="base ref (default: main)")
    parser.add_argument("--output", required=True, help="output text file")
    args = parser.parse_args()

    files = _from_diff(args.base)
    source = f"git diff --name-only {args.base}...HEAD"
    if files is None:
        print(
            f"WARN: base ref `{args.base}` not resolvable; "
            f"falling back to `git status --porcelain`.",
            file=sys.stderr,
        )
        files = _from_status()
        source = "git status --porcelain"

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(files) + ("\n" if files else ""))

    print(f"source: {source}")
    print(f"wrote:  {out}")
    print(f"count:  {len(files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
