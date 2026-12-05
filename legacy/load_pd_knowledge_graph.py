"""
PD Knowledge Graph — Production Data Loader
Loads comprehensive data into the physical design knowledge graph.
Run: python3 load_pd_knowledge_graph.py
"""
import os, sys, json
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root
from pd_kg_data import SKY130_CELLS, ERROR_PATTERNS, FIX_PATTERNS, ERROR_FIX_RELS
from pd_kg_data import DESIGN_PROFILES, CRITICAL_PATH_PATTERNS, SKY130_RULES
from agents.stage4_physical.pd_knowledge_graph.pd_knowledge_graph import PhysicalDesignKnowledgeGraph

def load_all(kg, verbose=True):
    if verbose:
        print("\n══════════════════════════════════════════════")
        print("  PD Knowledge Graph — Production Data Loader")
        print("══════════════════════════════════════════════\n")
    kg.create_schema()
    with kg.driver.session(database=kg.database) as s:
        for stage in ['synthesis','floorplan','placement','cts','routing','timing','gdsii']:
            s.run("MERGE (st:Stage {name: $name})", name=stage)

    # Cells
    if verbose: print(f"  Loading {len(SKY130_CELLS)} Sky130 cells...")
    with kg.driver.session(database=kg.database) as s:
        for cell in SKY130_CELLS:
            s.run("""MERGE (c:Cell {name: $name})
                SET c.function=$fn, c.area_um2=$area, c.delay_ns=$delay,
                    c.cap_pf=$cap, c.leakage_nw=$leak, c.drive=$drive,
                    c.technology='sky130_fd_sc_hd', c.process_nm=130""",
                name=cell["name"], fn=cell["fn"], area=cell["area"],
                delay=cell["delay"], cap=cell["cap"], leak=cell["leak"], drive=cell["drive"])
    if verbose: print(f"    done")

    # Error patterns
    if verbose: print(f"  Loading {len(ERROR_PATTERNS)} error patterns...")
    with kg.driver.session(database=kg.database) as s:
        for ep in ERROR_PATTERNS:
            s.run("""MERGE (e:ErrorPattern {pattern_id: $id})
                SET e.error_type=$type, e.subtype=$sub, e.description=$desc,
                    e.stage=$stage, e.severity=$sev,
                    e.typical_wns_min=$wmin, e.typical_wns_max=$wmax,
                    e.keywords=$kw, e.occurrence_count=COALESCE(e.occurrence_count,0)""",
                id=ep["id"], type=ep["type"], sub=ep["sub"], desc=ep["desc"],
                stage=ep["stage"], sev=ep["sev"],
                wmin=ep.get("wns_min"), wmax=ep.get("wns_max"), kw=ep.get("keywords",[]))
            s.run("""MATCH (e:ErrorPattern {pattern_id:$id}) MATCH (st:Stage {name:$stage})
                MERGE (e)-[:OCCURS_IN]->(st)""", id=ep["id"], stage=ep["stage"])
    if verbose: print(f"    done")

    # Fix patterns
    if verbose: print(f"  Loading {len(FIX_PATTERNS)} fix patterns...")
    with kg.driver.session(database=kg.database) as s:
        for fp in FIX_PATTERNS:
            s.run("""MERGE (f:FixPattern {pattern_id: $id})
                SET f.fix_type=$type, f.fix_level=$level, f.description=$desc,
                    f.requires_restart_from=$restart,
                    f.latency_impact_cycles=$latency,
                    f.area_impact_percent=$area_pct,
                    f.frequency_impact_percent=$freq_pct,
                    f.example_before=$before, f.example_after=$after,
                    f.total_attempts=COALESCE(f.total_attempts,0),
                    f.successful_attempts=COALESCE(f.successful_attempts,0),
                    f.success_rate=COALESCE(f.success_rate,0.5)""",
                id=fp["id"], type=fp["type"], level=fp["level"], desc=fp["desc"],
                restart=fp["restart"], latency=fp["latency"],
                area_pct=fp["area_pct"], freq_pct=fp["freq_pct"],
                before=fp.get("before"), after=fp.get("after"))
    if verbose: print(f"    done")

    # Relationships
    if verbose: print(f"  Loading {len(ERROR_FIX_RELS)} error-fix relationships...")
    with kg.driver.session(database=kg.database) as s:
        for err_id, fix_id, conf in ERROR_FIX_RELS:
            s.run("""MATCH (e:ErrorPattern {pattern_id:$err_id})
                MATCH (f:FixPattern {pattern_id:$fix_id})
                MERGE (e)-[r:FIXED_BY]->(f)
                SET r.confidence=$conf, r.attempts=COALESCE(r.attempts,0),
                    r.successes=COALESCE(r.successes,0)""",
                err_id=err_id, fix_id=fix_id, conf=conf)
    if verbose: print(f"    done")

    # Design profiles
    if verbose: print(f"  Loading {len(DESIGN_PROFILES)} design profiles...")
    with kg.driver.session(database=kg.database) as s:
        for dp in DESIGN_PROFILES:
            s.run("""MERGE (d:DesignProfile {name: $name})
                SET d.cells_min=$cmin, d.cells_max=$cmax, d.die_size_um=$die,
                    d.util_target=$util, d.typ_wns_100mhz=$wns,
                    d.typ_power_mw=$pwr, d.description=$desc""",
                name=dp["name"], cmin=dp["cells_min"], cmax=dp["cells_max"],
                die=dp["die_um"], util=dp["util_target"],
                wns=dp["typ_wns_100mhz"], pwr=dp["typ_power_mw"], desc=dp["desc"])
    if verbose: print(f"    done")

    # Critical path patterns
    if verbose: print(f"  Loading {len(CRITICAL_PATH_PATTERNS)} critical path patterns...")
    with kg.driver.session(database=kg.database) as s:
        for cp in CRITICAL_PATH_PATTERNS:
            s.run("""MERGE (p:CriticalPathPattern {name: $name})
                SET p.typical_cells=$cells, p.typical_depth=$depth,
                    p.typical_delay_ns=$delay, p.issue=$issue, p.best_fix=$fix""",
                name=cp["name"], cells=cp["cells"], depth=cp["typ_depth"],
                delay=cp["typ_delay_ns"], issue=cp["issue"], fix=cp["best_fix"])
            s.run("""MATCH (p:CriticalPathPattern {name:$name})
                MATCH (f:FixPattern {pattern_id:$fix})
                MERGE (p)-[:BEST_FIXED_BY]->(f)""", name=cp["name"], fix=cp["best_fix"])
            for cname in cp["cells"]:
                s.run("""MATCH (p:CriticalPathPattern {name:$pname})
                    MATCH (c:Cell {name:$cname})
                    MERGE (p)-[:CONTAINS_CELL]->(c)""", pname=cp["name"], cname=cname)
    if verbose: print(f"    done")

    # Technology rules
    if verbose: print(f"  Loading Sky130 technology rules...")
    with kg.driver.session(database=kg.database) as s:
        s.run("""MERGE (t:Technology {name: 'sky130'})
            SET t.process_nm=130, t.vdd_v=$vdd, t.site_width=$sw, t.site_height=$sh,
                t.metal_layers=$ml, t.min_spacing=$spacing, t.min_width=$width,
                t.antenna_ratio=$antenna, t.max_density=$maxd, t.min_density=$mind""",
            vdd=SKY130_RULES["vdd"], sw=SKY130_RULES["site_width_um"],
            sh=SKY130_RULES["site_height_um"], ml=SKY130_RULES["metal_layers"],
            spacing=json.dumps(SKY130_RULES["min_spacing"]),
            width=json.dumps(SKY130_RULES["min_width"]),
            antenna=json.dumps(SKY130_RULES["antenna_ratio"]),
            maxd=json.dumps(SKY130_RULES["max_density_pct"]),
            mind=json.dumps(SKY130_RULES["min_density_pct"]))
    if verbose: print(f"    done")

    # Summary
    stats = kg.get_statistics()
    total_nodes = (stats['error_patterns'] + stats['fix_patterns'] +
                   len(SKY130_CELLS) + len(DESIGN_PROFILES) +
                   len(CRITICAL_PATH_PATTERNS) + 1)
    if verbose:
        print(f"\n  ══════════════════════════════════════════════")
        print(f"  LOAD COMPLETE")
        print(f"     Error patterns:  {stats['error_patterns']}")
        print(f"     Fix patterns:    {stats['fix_patterns']}")
        print(f"     Relationships:   {stats['relationships']}")
        print(f"     Cells:           {len(SKY130_CELLS)}")
        print(f"     Design profiles: {len(DESIGN_PROFILES)}")
        print(f"     Path patterns:   {len(CRITICAL_PATH_PATTERNS)}")
        print(f"     Total nodes:     ~{total_nodes}")
        print(f"  ══════════════════════════════════════════════\n")
    return stats


if __name__ == "__main__":
    uri = os.environ.get("PD_NEO4J_URI")
    user = os.environ.get("PD_NEO4J_USERNAME")
    pwd = os.environ.get("PD_NEO4J_PASSWORD")
    if not all([uri, user, pwd]):
        print("Set PD_NEO4J_URI, PD_NEO4J_USERNAME, PD_NEO4J_PASSWORD")
        sys.exit(1)
    kg = PhysicalDesignKnowledgeGraph(uri, user, pwd)
    try:
        load_all(kg)
    finally:
        kg.close()
