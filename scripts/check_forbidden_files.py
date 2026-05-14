#!/usr/bin/env python3
"""Check that the set of changed files is inside an allow-list.

Usage:
    python scripts/check_forbidden_files.py \
        --allowed runs/<task>/artifacts/allowed_files.txt \
        --changed runs/<task>/artifacts/changed_files.txt

allow-list format:
  - one path per line
  - blank lines and lines starting with `#` are ignored
  - exact paths are matched verbatim
  - a trailing `/*` matches any file *directly* in that directory
  - a trailing `/**` matches any file recursively under that directory

Exit codes:
    0  PASS  every changed file is matched by an allowed pattern
    1  FAIL  at least one changed file violates the allow-list
    2  USAGE error
"""
from __future__ import annotations

import argparse
import fnmatch
import sys
from pathlib import Path


def _load_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    out: list[str] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        out.append(line)
    return out


def _matches(pattern: str, file_path: str) -> bool:
    # exact path
    if pattern == file_path:
        return True
    # directory glob: dir/*  (one level)
    if pattern.endswith("/*"):
        prefix = pattern[:-2]
        # file directly under that directory, no further slash
        if file_path.startswith(prefix + "/"):
            rest = file_path[len(prefix) + 1 :]
            return "/" not in rest
        return False
    # directory glob: dir/**  (recursive)
    if pattern.endswith("/**"):
        prefix = pattern[:-3]
        return file_path.startswith(prefix + "/")
    # fnmatch fallback for explicit glob-style patterns (eg "docs/*.md")
    if any(ch in pattern for ch in "*?["):
        return fnmatch.fnmatchcase(file_path, pattern)
    return False


def check(allowed: list[str], changed: list[str]) -> tuple[bool, list[tuple[str, str]]]:
    """Return (ok, [(file, reason)]). reason is "" if matched, else explanation."""
    rows: list[tuple[str, str]] = []
    ok = True
    for f in changed:
        if not f:
            continue
        matched_by: str | None = None
        for pat in allowed:
            if _matches(pat, f):
                matched_by = pat
                break
        if matched_by is None:
            ok = False
            rows.append((f, "no allowed pattern matched"))
        else:
            rows.append((f, f"matched by `{matched_by}`"))
    return ok, rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allowed", required=True, help="allowed_files.txt")
    parser.add_argument("--changed", required=True, help="changed_files.txt")
    args = parser.parse_args()

    allowed_path = Path(args.allowed)
    changed_path = Path(args.changed)

    if not allowed_path.exists():
        print(f"ERROR: allowed file not found: {allowed_path}", file=sys.stderr)
        return 2
    if not changed_path.exists():
        print(f"ERROR: changed file not found: {changed_path}", file=sys.stderr)
        return 2

    allowed = _load_lines(allowed_path)
    changed = _load_lines(changed_path)

    if not allowed:
        print(f"ERROR: allow-list is empty: {allowed_path}", file=sys.stderr)
        return 2

    ok, rows = check(allowed, changed)

    print(f"Allowed patterns: {len(allowed)}  Changed files: {len(changed)}")
    if not changed:
        print("STATUS: PASS (no changed files)")
        return 0

    violators = [(f, why) for (f, why) in rows if why == "no allowed pattern matched"]
    matched = [(f, why) for (f, why) in rows if why != "no allowed pattern matched"]

    if matched:
        print("Matched:")
        for f, why in matched:
            print(f"  ok    {f}    [{why}]")
    if violators:
        print("Violations:")
        for f, _ in violators:
            print(f"  FAIL  {f}")

    if ok:
        print("STATUS: PASS")
        return 0
    print(f"STATUS: FAIL ({len(violators)} file(s) outside allow-list)")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
