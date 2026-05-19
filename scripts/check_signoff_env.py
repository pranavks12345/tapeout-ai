#!/usr/bin/env python3
"""scripts/check_signoff_env.py — environment probe for Stage 4 signoff.

Reads the actual code-level expectations from
`agents/stage4_physical/*` and `core/pdk_config.py` and verifies the
host environment can run real Magic DRC + netgen LVS + OpenROAD
PnR on the Sky130 PDK.

Key finding (informs the verdict):

  - `DRCAgent` runs Magic INSIDE Docker (image: efabless/openlane:latest).
  - `LVSAgent` runs netgen INSIDE Docker (same image).
  - `OpenROADClient` runs Yosys + OpenROAD INSIDE Docker.
  - Host therefore needs: Docker + the image pulled + the PDK on disk
    + (recommended) `PDK_ROOT` env var pointing at the PDK parent dir.
    Native Magic / netgen on the host are NOT required by the
    pipeline.

The macOS caveat is performance, not capability: Docker on macOS
arm64 emulates x86 and OpenROAD synth+PnR can take 10+ minutes per
tiny module. Linux x86_64 is the recommended host for broad
signoff runs.

Usage:
    python scripts/check_signoff_env.py
    python scripts/check_signoff_env.py --out path/to/tool_availability.json
    python scripts/check_signoff_env.py --probe-image    # also peek inside the Docker image

Output:
    runs/linux_signoff_preflight_pack/artifacts/tool_availability.json
    (or the --out path)

Exit codes:
    0  PASS    — host can run real signoff (Linux x86_64 preferred).
    2  PARTIAL — Docker-only path works but performance is degraded
                 (macOS) OR the PDK is reachable but liberty/tech/
                 netgen-setup files are missing.
    1  FAIL    — Docker missing OR image missing OR PDK missing.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional


# Default path for the canonical tool_availability.json dump.
_DEFAULT_OUT = (
    Path(__file__).resolve().parent.parent
    / "runs" / "linux_signoff_preflight_pack" / "artifacts"
    / "tool_availability.json"
)


def _have(cmd: str) -> bool:
    """True if `cmd` is on the host PATH."""
    return shutil.which(cmd) is not None


def _which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)


def _docker_image_pulled(image: str) -> Optional[bool]:
    if not _have("docker"):
        return None
    try:
        r = subprocess.run(["docker", "images", "-q", image],
                          capture_output=True, text=True, timeout=15)
        return bool(r.stdout.strip())
    except Exception:
        return None


def _docker_inspect_tools(image: str, tools: list,
                          timeout: float = 30.0) -> Dict[str, Any]:
    """Best-effort probe of which signoff tools exist INSIDE the
    Docker image. Returns {} on timeout or failure — the host
    verdict does not depend on this; it's diagnostic only."""
    if not _docker_image_pulled(image):
        return {"_probed": False, "_reason": "image not pulled"}
    cmd_script = "; ".join(
        f'command -v {t} >/dev/null 2>&1 && echo "{t}: yes" '
        f'|| echo "{t}: no"' for t in tools
    )
    try:
        r = subprocess.run(
            ["docker", "run", "--rm", "--entrypoint", "sh",
             image, "-c", cmd_script],
            capture_output=True, text=True, timeout=timeout,
        )
        out: Dict[str, Any] = {"_probed": True}
        for line in (r.stdout or "").splitlines():
            if ":" in line:
                tool, val = line.split(":", 1)
                out[tool.strip()] = (val.strip() == "yes")
        return out
    except subprocess.TimeoutExpired:
        return {
            "_probed": False,
            "_reason": (
                f"docker run timed out after {timeout}s "
                "(common on macOS arm64 emulating x86 image)"
            ),
        }
    except Exception as e:
        return {"_probed": False, "_reason": f"{type(e).__name__}: {e}"}


def _find_pdk_root() -> Optional[Path]:
    """Mirror `core/pdk_config.PDKConfig.find_pdk_root`. PDK_ROOT
    env var takes precedence; then standard locations."""
    candidates: list = []
    env_root = os.environ.get("PDK_ROOT")
    if env_root:
        candidates.append(Path(env_root))
    candidates.extend([
        Path.home() / ".volare",
        Path.home() / "pdk",
        Path.home() / "rtl-autopilot" / "pdk",
        Path("/opt/pdk"),
    ])
    for root in candidates:
        try:
            if (root / "sky130A").exists():
                return root
        except OSError:
            continue
    return None


def probe(image: str = "efabless/openlane:latest",
          probe_image: bool = False) -> Dict[str, Any]:
    """Return the canonical tool-availability dict."""
    is_linux = platform.system() == "Linux"
    is_macos = platform.system() == "Darwin"
    arch = platform.machine()

    pdk_root = _find_pdk_root()
    sky130 = (pdk_root / "sky130A") if pdk_root else None
    liberty = (sky130 / "libs.ref/sky130_fd_sc_hd/lib/"
                        "sky130_fd_sc_hd__tt_025C_1v80.lib"
               ) if sky130 else None
    magic_tech = (sky130 / "libs.tech/magic/sky130A.tech") if sky130 else None
    magic_rc = (sky130 / "libs.tech/magic/sky130A.magicrc") if sky130 else None
    netgen_setup = (sky130 / "libs.tech/netgen/sky130A_setup.tcl"
                    ) if sky130 else None
    lef_file = (sky130 / "libs.ref/sky130_fd_sc_hd/lef/"
                         "sky130_fd_sc_hd.lef") if sky130 else None
    tech_lef = (sky130 / "libs.ref/sky130_fd_sc_hd/techlef/"
                         "sky130_fd_sc_hd__nom.tlef") if sky130 else None

    docker_present = _have("docker")
    image_pulled = _docker_image_pulled(image) if docker_present else False

    avail: Dict[str, Any] = {
        "schema_version": 1,
        "host": {
            "os": platform.system(),
            "os_version": platform.platform(),
            "arch": arch,
            "is_linux_x86_64": is_linux and arch in ("x86_64", "amd64"),
            "is_macos": is_macos,
            "python": sys.version.split()[0],
        },
        "host_tools": {
            # `docker` is the only HARD host requirement for Stage 4.
            "docker":     {"present": docker_present,
                           "which":  _which("docker")},
            # The following are useful for orchestrator-internal stages
            # (foundation, Stage 1 FEC, Stage 2 sim) but NOT strictly
            # required for Stage 4 signoff (which runs inside Docker).
            "yosys":      {"present": _have("yosys"),
                           "which":   _which("yosys")},
            "iverilog":   {"present": _have("iverilog"),
                           "which":   _which("iverilog")},
            "verilator":  {"present": _have("verilator"),
                           "which":   _which("verilator")},
            "sv2v":       {"present": _have("sv2v"),
                           "which":   _which("sv2v")},
            # These are inside the Docker image; presence on host is
            # informational only (not required by Stage 4 agents).
            "magic":      {"present": _have("magic"),
                           "which":   _which("magic"),
                           "required_on_host": False,
                           "note": "runs inside efabless/openlane:latest"},
            "netgen":     {"present": _have("netgen"),
                           "which":   _which("netgen"),
                           "required_on_host": False,
                           "note": "runs inside efabless/openlane:latest"},
            "openroad":   {"present": _have("openroad"),
                           "which":   _which("openroad"),
                           "required_on_host": False,
                           "note": "runs inside efabless/openlane:latest"},
            "sta":        {"present": _have("sta"),
                           "which":   _which("sta"),
                           "required_on_host": False,
                           "note": "OpenSTA runs inside the OpenLane image"},
        },
        "docker": {
            "image": image,
            "image_pulled": image_pulled,
            "image_inspection": (
                _docker_inspect_tools(
                    image,
                    ["yosys", "openroad", "magic", "netgen", "klayout",
                     "sv2v", "iverilog", "verilator", "sta"],
                ) if probe_image and image_pulled else {"_probed": False,
                "_reason": "skipped (--probe-image not set or image absent)"}
            ),
        },
        "env_vars": {
            "PDK_ROOT": os.environ.get("PDK_ROOT"),
            "OPENLANE_ROOT": os.environ.get("OPENLANE_ROOT"),
        },
        "pdk_sky130": {
            "pdk_root_detected": str(pdk_root) if pdk_root else None,
            "sky130A_dir_exists": bool(sky130 and sky130.exists()),
            "liberty_file":       str(liberty) if liberty else None,
            "liberty_file_exists": bool(liberty and liberty.exists()),
            "magic_tech_file":    str(magic_tech) if magic_tech else None,
            "magic_tech_file_exists": bool(magic_tech and magic_tech.exists()),
            "magic_rc_file":      str(magic_rc) if magic_rc else None,
            "magic_rc_file_exists":   bool(magic_rc and magic_rc.exists()),
            "netgen_setup_file":  str(netgen_setup) if netgen_setup else None,
            "netgen_setup_file_exists": bool(
                netgen_setup and netgen_setup.exists()),
            "lef_file":           str(lef_file) if lef_file else None,
            "lef_file_exists":    bool(lef_file and lef_file.exists()),
            "tech_lef_file":      str(tech_lef) if tech_lef else None,
            "tech_lef_file_exists": bool(tech_lef and tech_lef.exists()),
        },
    }

    # ── Verdict logic ────────────────────────────────────────────────
    pdk_ok = all([
        avail["pdk_sky130"]["sky130A_dir_exists"],
        avail["pdk_sky130"]["liberty_file_exists"],
        avail["pdk_sky130"]["magic_tech_file_exists"],
        avail["pdk_sky130"]["netgen_setup_file_exists"],
        avail["pdk_sky130"]["lef_file_exists"],
        avail["pdk_sky130"]["tech_lef_file_exists"],
    ])
    docker_ok = docker_present and bool(image_pulled)

    if docker_ok and pdk_ok and avail["host"]["is_linux_x86_64"]:
        verdict = "PASS"
        verdict_reason = (
            "Linux x86_64 host with Docker + OpenLane image + complete "
            "Sky130 PDK. Real signoff (Magic DRC + netgen LVS + "
            "OpenROAD PnR) can run at full speed inside Docker."
        )
    elif docker_ok and pdk_ok and is_macos:
        verdict = "PARTIAL"
        verdict_reason = (
            "macOS host has Docker + OpenLane image + Sky130 PDK, but "
            "Docker emulates x86 on arm64. OpenROAD synth+PnR can "
            "take 10+ min per tiny module; broad signoff on ≥10 "
            "modules is impractical from this host. Use a Linux "
            "x86_64 host for `linux_sign_off_validation`."
        )
    elif docker_ok and pdk_ok:
        verdict = "PARTIAL"
        verdict_reason = (
            f"Unrecognized host ({platform.system()}/{arch}) but "
            "Docker + image + PDK are present. Real signoff may "
            "work; performance unverified."
        )
    elif docker_ok and not pdk_ok:
        verdict = "PARTIAL"
        verdict_reason = (
            "Docker + image present, but Sky130 PDK is missing or "
            "incomplete. Install via `volare enable --pdk sky130 "
            "<commit>` or set PDK_ROOT to a directory containing "
            "sky130A/. See artifacts/required_tools.md."
        )
    elif not docker_present:
        verdict = "FAIL"
        verdict_reason = (
            "Docker not installed on the host. Stage 4 cannot run "
            "Magic / netgen / OpenROAD without Docker. Install "
            "Docker Engine first."
        )
    elif not image_pulled:
        verdict = "FAIL"
        verdict_reason = (
            f"Docker is installed but the OpenLane image '{image}' "
            "is not pulled. Run `docker pull efabless/openlane:latest`."
        )
    else:
        verdict = "FAIL"
        verdict_reason = (
            "Unknown failure state. Inspect the host_tools / docker "
            "/ pdk_sky130 blocks of this report for missing items."
        )

    avail["verdict"] = verdict
    avail["verdict_reason"] = verdict_reason
    # Convenience boolean for downstream scripts.
    avail["broad_signoff_capable"] = (verdict == "PASS")
    avail["any_signoff_capable_on_this_host"] = (verdict in ("PASS", "PARTIAL"))

    return avail


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None,
                        help="path for tool_availability.json")
    parser.add_argument("--image", default="efabless/openlane:latest",
                        help="Docker image to verify (default: "
                        "efabless/openlane:latest)")
    parser.add_argument("--probe-image", action="store_true",
                        help="also probe inside the Docker image "
                        "(slow on macOS arm64; off by default)")
    parser.add_argument("--quiet", action="store_true",
                        help="suppress the human-readable report")
    args = parser.parse_args()

    avail = probe(image=args.image, probe_image=args.probe_image)

    out_path = Path(args.out) if args.out else _DEFAULT_OUT
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(avail, indent=2))

    if not args.quiet:
        print(f"=== SIGNOFF ENVIRONMENT PROBE ===")
        print(f"Host:         {avail['host']['os']} "
              f"{avail['host']['arch']} ({avail['host']['os_version']})")
        print(f"Python:       {avail['host']['python']}")
        print()
        print("--- host tools (Docker is the only HARD requirement) ---")
        for name, info in avail["host_tools"].items():
            mark = "✓" if info["present"] else "✗"
            note = f" — {info.get('note')}" if info.get("note") else ""
            print(f"  [{mark}] {name:<12s} {info.get('which') or '(absent)'}"
                  f"{note}")
        print()
        d = avail["docker"]
        print("--- Docker image ---")
        print(f"  image:        {d['image']}")
        print(f"  pulled:       {d['image_pulled']}")
        if d["image_inspection"].get("_probed"):
            print("  inside-image:")
            for tool, present in d["image_inspection"].items():
                if tool.startswith("_"):
                    continue
                mark = "✓" if present else "✗"
                print(f"    [{mark}] {tool}")
        else:
            print(f"  inside-image: not probed "
                  f"({d['image_inspection'].get('_reason')})")
        print()
        p = avail["pdk_sky130"]
        print("--- Sky130 PDK ---")
        print(f"  PDK_ROOT (env):     {avail['env_vars']['PDK_ROOT']}")
        print(f"  detected root:      {p['pdk_root_detected']}")
        print(f"  sky130A dir:        "
              f"{'✓' if p['sky130A_dir_exists'] else '✗'}")
        print(f"  liberty .lib:       "
              f"{'✓' if p['liberty_file_exists'] else '✗'} "
              f"{p['liberty_file']}")
        print(f"  magic .tech:        "
              f"{'✓' if p['magic_tech_file_exists'] else '✗'} "
              f"{p['magic_tech_file']}")
        print(f"  magic .magicrc:     "
              f"{'✓' if p['magic_rc_file_exists'] else '✗'} "
              f"{p['magic_rc_file']}")
        print(f"  netgen setup .tcl:  "
              f"{'✓' if p['netgen_setup_file_exists'] else '✗'} "
              f"{p['netgen_setup_file']}")
        print(f"  std-cell .lef:      "
              f"{'✓' if p['lef_file_exists'] else '✗'} "
              f"{p['lef_file']}")
        print(f"  tech .tlef:         "
              f"{'✓' if p['tech_lef_file_exists'] else '✗'} "
              f"{p['tech_lef_file']}")
        print()
        print(f"=== VERDICT: {avail['verdict']} ===")
        print(f"  {avail['verdict_reason']}")
        print(f"\nwrote {out_path}")

    exit_codes = {"PASS": 0, "PARTIAL": 2, "FAIL": 1}
    return exit_codes.get(avail["verdict"], 1)


if __name__ == "__main__":
    sys.exit(main())
