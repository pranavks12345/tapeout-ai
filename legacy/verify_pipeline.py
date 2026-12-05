#!/usr/bin/env python3
"""
TapeOut AI — Pipeline Verification Script
Run from project root: python3 verify_pipeline.py

Checks everything needed for the pipeline to run:
  - Python imports
  - Shared modules (config, constraints, validation)
  - Agent imports across all stages
  - Neo4j / Knowledge Graph connectivity
  - Docker / EDA tools (Yosys, iverilog, Verilator, OpenSTA, OpenROAD, Magic)
  - API key configuration
  - File structure
  - Cross-module references
"""

import sys
import os
import importlib
import subprocess
import shutil
from pathlib import Path

# Lives in legacy/; checks are written relative to the repo root.
_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))
os.chdir(_REPO_ROOT)

PASS = "\033[92m✅\033[0m"
FAIL = "\033[91m❌\033[0m"
WARN = "\033[93m⚠️\033[0m"
SKIP = "\033[90m⏭\033[0m"

results = {"pass": 0, "fail": 0, "warn": 0, "skip": 0}

def check(name, condition, critical=True, detail=""):
    if condition:
        print(f"  {PASS} {name}")
        results["pass"] += 1
    elif critical:
        print(f"  {FAIL} {name}" + (f" — {detail}" if detail else ""))
        results["fail"] += 1
    else:
        print(f"  {WARN} {name}" + (f" — {detail}" if detail else ""))
        results["warn"] += 1

def skip(name, reason=""):
    print(f"  {SKIP} {name}" + (f" — {reason}" if reason else ""))
    results["skip"] += 1

def try_import(module_path, critical=True):
    try:
        importlib.import_module(module_path)
        return True
    except ImportError as e:
        return False
    except Exception as e:
        return False

def cmd_exists(cmd):
    return shutil.which(cmd) is not None

def cmd_runs(cmd_list, timeout=10):
    try:
        r = subprocess.run(cmd_list, capture_output=True, timeout=timeout)
        return r.returncode == 0
    except Exception:
        return False


print()
print("═" * 60)
print("  TapeOut AI — Pipeline Verification")
print("═" * 60)
print()

# ─────────────────────────────────────────────────────────────
print("1. PROJECT STRUCTURE")
print("─" * 40)

root = Path(".")
expected_dirs = [
    "shared",
    "orchestrator",
    "agents/stage1_healing",
    "agents/stage2_verification",
    "agents/stage3_optimization",
    "agents/stage4_physical",
    "agents/timing",
]
for d in expected_dirs:
    check(f"Directory: {d}", (root / d).is_dir(), detail="mkdir -p " + d)

expected_files = {
    "shared/config.py": True,
    "shared/constraints.py": True,
    "shared/context_injection.py": False,
    "shared/validation.py": False,
    "orchestrator/pipeline_orchestrator.py": True,
    "orchestrator/interactive_controller.py": False,
    "agents/stage1_healing/stage1_orchestrator.py": True,
    "agents/stage1_healing/ultimate_designer_agent.py": True,
    "agents/stage1_healing/ultimate_verifier_agent.py": True,
    "agents/stage1_healing/ultimate_reasoner_agent.py": True,
    "agents/stage1_healing/ultimate_healer_agent.py": True,
    "agents/stage2_verification/stage2_orchestrator.py": True,
    "agents/stage2_verification/testbench_agent.py": True,
    "agents/stage2_verification/simulation_agent.py": True,
    "agents/stage2_verification/coverage_agent.py": True,
    "agents/stage2_verification/cdc_agent.py": True,
    "agents/stage2_verification/verilator_coverage.py": False,
    "agents/stage2_verification/utils.py": False,
    "agents/stage3_optimization/stage3_orchestrator.py": True,
    "agents/stage3_optimization/power_optimizer.py": True,
    "agents/stage3_optimization/area_optimizer.py": True,
    "agents/stage4_physical/stage4_orchestrator.py": True,
    "agents/stage4_physical/physical_reasoner_agent.py": True,
    "agents/stage4_physical/physical_healer_agent.py": True,
    "agents/stage4_physical/openroad_client.py": True,
    "agents/stage4_physical/drc_agent.py": True,
    "agents/stage4_physical/lvs_agent.py": True,
    "agents/timing/timing_agent.py": True,
    "agents/timing/__init__.py": False,
    "dashboard.py": True,
    "dashboard_preview.html": False,
}
for fpath, critical in expected_files.items():
    check(f"File: {fpath}", (root / fpath).is_file(), critical=critical, detail="MISSING")

# ─────────────────────────────────────────────────────────────
print()
print("2. PYTHON IMPORTS — shared modules")
print("─" * 40)

sys.path.insert(0, str(root))

shared_imports = [
    ("shared.config", True),
    ("shared.constraints", True),
]
for mod, crit in shared_imports:
    ok = try_import(mod, crit)
    check(f"import {mod}", ok, critical=crit, detail="ImportError")

# Check shared.config has what we need
try:
    from shared.config import get_ai_client, AI_MODEL, AI_TOKENS_ANALYSIS
    check("shared.config → get_ai_client", callable(get_ai_client))
    check("shared.config → AI_MODEL", isinstance(AI_MODEL, str) and len(AI_MODEL) > 5, detail=f"got: {AI_MODEL!r}")
except ImportError:
    check("shared.config core exports", False, detail="can't import get_ai_client/AI_MODEL")
except Exception as e:
    check("shared.config core exports", False, detail=str(e))

# Check context_injection
try:
    from shared.context_injection import safe_call_with_context, build_prompt_context
    check("shared.context_injection → safe_call_with_context", callable(safe_call_with_context))
except ImportError:
    check("shared.context_injection", False, critical=False, detail="not critical, pipeline has inline fallback")

# Check constraints
try:
    from shared.constraints import ConstraintManager
    cm = ConstraintManager()
    check("shared.constraints → ConstraintManager", True)
except ImportError:
    check("shared.constraints → ConstraintManager", False, detail="ImportError")
except Exception as e:
    check("shared.constraints → ConstraintManager", False, detail=str(e))

# ─────────────────────────────────────────────────────────────
print()
print("3. PYTHON IMPORTS — Stage 1 (Healing)")
print("─" * 40)

s1_modules = [
    "agents.stage1_healing.stage1_orchestrator",
    "agents.stage1_healing.ultimate_designer_agent",
    "agents.stage1_healing.ultimate_verifier_agent",
    "agents.stage1_healing.ultimate_reasoner_agent",
    "agents.stage1_healing.ultimate_healer_agent",
]
for mod in s1_modules:
    ok = try_import(mod)
    check(f"import {mod.split('.')[-1]}", ok, detail="ImportError — check __init__.py and internal imports")

# ─────────────────────────────────────────────────────────────
print()
print("4. PYTHON IMPORTS — Stage 2 (Verification)")
print("─" * 40)

s2_modules = [
    "agents.stage2_verification.stage2_orchestrator",
    "agents.stage2_verification.testbench_agent",
    "agents.stage2_verification.simulation_agent",
    "agents.stage2_verification.coverage_agent",
    "agents.stage2_verification.cdc_agent",
]
for mod in s2_modules:
    ok = try_import(mod)
    check(f"import {mod.split('.')[-1]}", ok, detail="ImportError — check internal imports")

# ─────────────────────────────────────────────────────────────
print()
print("5. PYTHON IMPORTS — Stage 3 (Optimization)")
print("─" * 40)

s3_modules = [
    "agents.stage3_optimization.stage3_orchestrator",
    "agents.stage3_optimization.power_optimizer",
    "agents.stage3_optimization.area_optimizer",
]
for mod in s3_modules:
    ok = try_import(mod)
    check(f"import {mod.split('.')[-1]}", ok, detail="ImportError")

# ─────────────────────────────────────────────────────────────
print()
print("6. PYTHON IMPORTS — Stage 4 (Physical) + Timing")
print("─" * 40)

s4_modules = [
    "agents.stage4_physical.stage4_orchestrator",
    "agents.stage4_physical.physical_reasoner_agent",
    "agents.stage4_physical.physical_healer_agent",
    "agents.stage4_physical.openroad_client",
    "agents.stage4_physical.drc_agent",
    "agents.stage4_physical.lvs_agent",
    "agents.timing.timing_agent",
]
for mod in s4_modules:
    ok = try_import(mod)
    check(f"import {mod.split('.')[-1]}", ok, detail="ImportError")

# ─────────────────────────────────────────────────────────────
print()
print("7. PYTHON IMPORTS — Orchestrator")
print("─" * 40)

ok = try_import("orchestrator.pipeline_orchestrator")
check("import pipeline_orchestrator", ok, detail="ImportError")

# ─────────────────────────────────────────────────────────────
print()
print("8. PYTHON DEPENDENCIES")
print("─" * 40)

deps = [
    ("pyverilog", True, "pip install pyverilog"),
    ("anthropic", True, "pip install anthropic"),
    ("neo4j", True, "pip install neo4j"),
    ("jinja2", False, "pip install jinja2"),
    ("yaml", False, "pip install pyyaml"),
]
for mod, crit, fix in deps:
    ok = try_import(mod)
    check(f"import {mod}", ok, critical=crit, detail=fix)

# ─────────────────────────────────────────────────────────────
print()
print("9. API KEYS & ENVIRONMENT")
print("─" * 40)

api_key = os.environ.get("ANTHROPIC_API_KEY", "")
check("ANTHROPIC_API_KEY set", bool(api_key), detail="export ANTHROPIC_API_KEY=sk-ant-...")
if api_key:
    check("ANTHROPIC_API_KEY format", api_key.startswith("sk-ant-"), critical=False, detail=f"starts with: {api_key[:10]}...")

# Try actual API connection
if api_key:
    try:
        from shared.config import get_ai_client
        client = get_ai_client()
        check("Anthropic API client creates", client is not None)
    except Exception as e:
        check("Anthropic API client creates", False, detail=str(e))
else:
    skip("Anthropic API connection test", "no key")

# ─────────────────────────────────────────────────────────────
print()
print("10. NEO4J / KNOWLEDGE GRAPH")
print("─" * 40)

neo4j_uri = os.environ.get("NEO4J_URI", os.environ.get("NEO4J_URL", ""))
neo4j_user = os.environ.get("NEO4J_USER", os.environ.get("NEO4J_USERNAME", ""))
neo4j_pass = os.environ.get("NEO4J_PASSWORD", "")

check("NEO4J_URI set", bool(neo4j_uri), critical=False, detail="export NEO4J_URI=bolt://localhost:7687")
check("NEO4J_USER set", bool(neo4j_user), critical=False, detail="export NEO4J_USER=neo4j")
check("NEO4J_PASSWORD set", bool(neo4j_pass), critical=False, detail="export NEO4J_PASSWORD=...")

if neo4j_uri and neo4j_pass:
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(neo4j_uri, auth=(neo4j_user or "neo4j", neo4j_pass))
        with driver.session() as session:
            r = session.run("RETURN 1 AS n")
            check("Neo4j connection", r.single()["n"] == 1)
        driver.close()
    except Exception as e:
        check("Neo4j connection", False, critical=False, detail=str(e))
else:
    skip("Neo4j connection test", "no credentials — KG features will be disabled")

# Check if KG client module exists
try:
    kg_paths = list(Path(".").rglob("*kg*client*")) + list(Path(".").rglob("*knowledge*graph*"))
    check("Knowledge graph module found", len(kg_paths) > 0, critical=False,
          detail="KG client not found — healing will work without it")
    if kg_paths:
        for p in kg_paths[:3]:
            print(f"       Found: {p}")
except Exception:
    skip("Knowledge graph module scan")

# ─────────────────────────────────────────────────────────────
print()
print("11. EDA TOOLS — Local")
print("─" * 40)

local_tools = [
    ("yosys", True, "brew install yosys / apt install yosys"),
    ("iverilog", True, "brew install icarus-verilog / apt install iverilog"),
    ("verilator", True, "brew install verilator / apt install verilator"),
]
for tool, crit, fix in local_tools:
    found = cmd_exists(tool)
    check(f"{tool} in PATH", found, critical=crit, detail=fix)
    if found:
        try:
            ver = subprocess.run([tool, "--version"], capture_output=True, text=True, timeout=5)
            first_line = (ver.stdout or ver.stderr).strip().split("\n")[0][:60]
            print(f"       Version: {first_line}")
        except Exception:
            pass

# ─────────────────────────────────────────────────────────────
print()
print("12. EDA TOOLS — Docker (OpenROAD, OpenSTA, Magic)")
print("─" * 40)

docker_ok = cmd_exists("docker")
check("docker in PATH", docker_ok, critical=False, detail="needed for Stage 4 physical design")

if docker_ok:
    docker_running = cmd_runs(["docker", "info"])
    check("docker daemon running", docker_running, critical=False, detail="start Docker Desktop")

    if docker_running:
        img_check = subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"],
                                     capture_output=True, text=True, timeout=15)
        images = img_check.stdout.strip().split("\n") if img_check.stdout.strip() else []
        has_openlane = any("openlane" in i or "efabless" in i for i in images)
        check("efabless/openlane Docker image", has_openlane, critical=False,
              detail="docker pull efabless/openlane:latest")
    else:
        skip("Docker image check", "daemon not running")
else:
    skip("Docker checks", "docker not installed")

# ─────────────────────────────────────────────────────────────
print()
print("13. PDK / TECHNOLOGY LIBRARIES")
print("─" * 40)

sky130_paths = [
    Path(os.environ.get("PDK_ROOT", "")) / "sky130A",
    Path.home() / ".volare" / "sky130A",
    Path("/usr/share/pdk/sky130A"),
    Path("pdk/sky130A"),
]
sky130_found = any(p.exists() for p in sky130_paths)
check("Sky130 PDK", sky130_found, critical=False,
      detail="needed for Stage 4. Set PDK_ROOT or install via volare")
if sky130_found:
    found_path = next(p for p in sky130_paths if p.exists())
    print(f"       Found: {found_path}")

freepdk_found = False
for pattern in Path(".").rglob("*freepdk*"):
    freepdk_found = True
    break
if not freepdk_found:
    for pattern in Path(".").rglob("*FreePDK*"):
        freepdk_found = True
        break
check("FreePDK45 cells", freepdk_found, critical=False,
      detail="needed for Stage 3 optimization. Check tech_library/")

# ─────────────────────────────────────────────────────────────
print()
print("14. __init__.py FILES")
print("─" * 40)

init_dirs = [
    "shared",
    "orchestrator",
    "agents",
    "agents/stage1_healing",
    "agents/stage2_verification",
    "agents/stage3_optimization",
    "agents/stage4_physical",
    "agents/timing",
]
for d in init_dirs:
    dp = root / d
    if dp.is_dir():
        has_init = (dp / "__init__.py").exists()
        check(f"{d}/__init__.py", has_init, critical=True,
              detail=f"touch {d}/__init__.py")
    else:
        skip(f"{d}/__init__.py", "directory missing")

# ─────────────────────────────────────────────────────────────
print()
print("15. CROSS-FILE IMPORT CHAINS")
print("─" * 40)

chains = [
    ("pipeline_orchestrator → stage1_orchestrator",
     "orchestrator.pipeline_orchestrator", "agents.stage1_healing.stage1_orchestrator"),
    ("pipeline_orchestrator → stage2_orchestrator",
     "orchestrator.pipeline_orchestrator", "agents.stage2_verification.stage2_orchestrator"),
    ("pipeline_orchestrator → stage3_orchestrator",
     "orchestrator.pipeline_orchestrator", "agents.stage3_optimization.stage3_orchestrator"),
    ("stage1_orchestrator → healer_agent",
     "agents.stage1_healing.stage1_orchestrator", "agents.stage1_healing.ultimate_healer_agent"),
    ("stage2_orchestrator → testbench_agent",
     "agents.stage2_verification.stage2_orchestrator", "agents.stage2_verification.testbench_agent"),
]
for desc, parent, child in chains:
    parent_file = root / parent.replace(".", "/") / ".."
    # Just check both files exist and have the right import
    p_path = root / (parent.replace(".", "/") + ".py")
    c_path = root / (child.replace(".", "/") + ".py")
    if p_path.exists() and c_path.exists():
        # Check parent references child
        p_text = p_path.read_text()
        child_module = child.split(".")[-1]
        has_ref = child_module in p_text
        check(desc, has_ref, detail=f"{parent} doesn't reference {child_module}")
    else:
        missing = []
        if not p_path.exists(): missing.append(str(p_path))
        if not c_path.exists(): missing.append(str(c_path))
        check(desc, False, detail=f"missing: {', '.join(missing)}")

# ─────────────────────────────────────────────────────────────
print()
print("16. QUICK SANITY — Can we instantiate key classes?")
print("─" * 40)

try:
    from shared.constraints import ConstraintManager
    cm = ConstraintManager()
    cm.add_from_params(target_freq_mhz=200)
    ctx = cm.get_context_for("healing")
    check("ConstraintManager.get_context_for('healing')", isinstance(ctx, str))
except Exception as e:
    check("ConstraintManager instantiation", False, detail=str(e))

try:
    from orchestrator.pipeline_orchestrator import PipelineOrchestrator
    check("PipelineOrchestrator importable", True)
except Exception as e:
    check("PipelineOrchestrator importable", False, detail=str(e))

# ─────────────────────────────────────────────────────────────
print()
print("═" * 60)
p, f, w, s = results["pass"], results["fail"], results["warn"], results["skip"]
total = p + f + w + s
print(f"  RESULTS: {p} passed, {f} failed, {w} warnings, {s} skipped ({total} total)")
print()
if f == 0:
    print(f"  {PASS} Pipeline is ready to run!")
elif f <= 3:
    print(f"  {WARN} Pipeline may run with issues. Fix the failures above.")
else:
    print(f"  {FAIL} Pipeline will not run. Fix {f} failures above.")
print()
print("═" * 60)
print()

sys.exit(1 if f > 0 else 0)
