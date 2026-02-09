"""
RTL-Autopilot HTML Report Generator

Generates a beautiful, self-contained HTML report from pipeline results.
"""

import json
import time
from pathlib import Path
from typing import Any


def generate_report(result, output_path: str):
    """Generate HTML report from PipelineResult."""
    m = result.get_metrics()
    
    # Collect all data
    stages = []
    
    # Foundation
    if result.foundation_ok:
        stages.append({
            "name": "Foundation",
            "icon": "🏗️",
            "status": "pass",
            "metrics": [
                ("Modules", len(result.modules_found)),
                ("Signals", result.signals_found),
                ("Clocks", result.clocks_found),
            ]
        })
    
    # Stage 1
    if result.stage1:
        fixed = result.stage1.total_errors_fixed
        remaining = result.stage1.remaining_errors
        stages.append({
            "name": "RTL Healing",
            "icon": "🔧",
            "status": "pass" if remaining == 0 else "warn",
            "metrics": [
                ("Errors Fixed", fixed),
                ("Remaining", remaining),
            ]
        })
    
    # Stage 2
    if result.stage2:
        s2_metrics = []
        if result.stage2.cdc:
            s2_metrics.append(("CDC Violations", result.stage2.cdc.violations_found))
            s2_metrics.append(("CDC Fixed", result.stage2.cdc.fixes_applied))
        if result.stage2.coverage and result.stage2.coverage.coverage_data:
            cd = result.stage2.coverage.coverage_data
            s2_metrics.append(("Coverage", f"{cd.overall:.1f}%"))
        if result.stage2.testbench_code:
            s2_metrics.append(("Testbench", "Generated"))
        stages.append({
            "name": "Verification",
            "icon": "✅",
            "status": "pass",
            "metrics": s2_metrics
        })
    
    # Stage 3
    if result.stage3:
        s3_metrics = []
        if result.stage3.power:
            p = result.stage3.power
            if p.reduction_percent:
                s3_metrics.append(("Power Reduction", f"{p.reduction_percent:.1f}%"))
            if p.original_power:
                s3_metrics.append(("Power Before", f"{p.original_power.total_mw:.4f} mW"))
            if p.optimized_power:
                s3_metrics.append(("Power After", f"{p.optimized_power.total_mw:.4f} mW"))
        if result.stage3.area:
            a = result.stage3.area
            if a.reduction_percent:
                s3_metrics.append(("Area Reduction", f"{a.reduction_percent:.1f}%"))
        if result.stage3.synth_before:
            s3_metrics.append(("Synth Cells", result.stage3.synth_before.total_cells))
        stages.append({
            "name": "Optimization",
            "icon": "⚡",
            "status": "pass" if result.stage3.compile_ok else "fail",
            "metrics": s3_metrics
        })
    
    # Timing
    if result.timing:
        stages.append({
            "name": "Timing Analysis",
            "icon": "⏱️",
            "status": "pass" if result.timing.timing_passed else "fail",
            "metrics": [
                ("WNS", f"{result.timing.wns_ns:.2f} ns"),
                ("Frequency", f"{result.timing.achieved_freq_mhz:.0f} MHz"),
                ("Cells", result.timing.num_cells),
                ("Clock", result.timing.clock_name or "N/A"),
            ]
        })
    
    # Stage 4
    if result.stage4:
        s4_metrics = [
            ("Synthesis", "✅" if result.stage4.synthesis_passed else "❌"),
            ("Timing", "✅" if result.stage4.timing_passed else "❌"),
            ("WNS", f"{result.stage4.wns_ns:.2f} ns"),
            ("Cells", result.stage4.num_cells),
            ("Freq Achieved", f"{result.stage4.achieved_freq_mhz:.0f} MHz"),
        ]
        if result.stage4.placement_passed:
            s4_metrics.append(("Placement", "✅"))
        if result.stage4.routing_passed:
            s4_metrics.append(("Routing", "✅"))
        if result.stage4.drc_clean:
            s4_metrics.append(("DRC", "✅ Clean"))
        if result.stage4.lvs_match:
            s4_metrics.append(("LVS", "✅ Match"))
        if result.stage4.gds_file:
            s4_metrics.append(("GDS", "✅ Generated"))
        if result.stage4.healing_iterations > 0:
            s4_metrics.append(("Healing Rounds", result.stage4.healing_iterations))
        stages.append({
            "name": "Physical Design",
            "icon": "🏭",
            "status": "pass" if result.stage4.success else "warn",
            "metrics": s4_metrics
        })
    
    # Output files
    output_dir = Path(output_path).parent
    output_files = []
    if output_dir.exists():
        for f in sorted(output_dir.iterdir()):
            if f.is_file() and f.name != "report.html":
                output_files.append({
                    "name": f.name,
                    "size": f"{f.stat().st_size / 1024:.1f}KB" if f.stat().st_size > 1024 
                            else f"{f.stat().st_size}B"
                })
    
    # Generate HTML
    html = _render_html(
        design_name=result.input_path.stem if result.input_path else "design",
        success=result.success,
        total_time=result.total_time_seconds,
        stages=stages,
        metrics=m,
        output_files=output_files,
        warnings=result.warnings,
        errors=result.errors,
        user_decisions=(result.stage4.user_decisions_needed 
                       if result.stage4 and result.stage4.user_decisions_needed else []),
    )
    
    Path(output_path).write_text(html)


def _render_html(design_name, success, total_time, stages, metrics, 
                 output_files, warnings, errors, user_decisions):
    status_color = "#22c55e" if success else "#ef4444"
    status_text = "PASS" if success else "NEEDS ATTENTION"
    
    stage_cards = ""
    for s in stages:
        bg = {"pass": "#065f46", "warn": "#92400e", "fail": "#991b1b"}.get(s["status"], "#1e293b")
        border = {"pass": "#10b981", "warn": "#f59e0b", "fail": "#ef4444"}.get(s["status"], "#475569")
        
        metrics_html = ""
        for label, value in s["metrics"]:
            metrics_html += f"""
            <div style="display:flex;justify-content:space-between;padding:6px 0;
                        border-bottom:1px solid rgba(255,255,255,0.1)">
                <span style="color:#94a3b8">{label}</span>
                <span style="color:#f1f5f9;font-weight:600">{value}</span>
            </div>"""
        
        stage_cards += f"""
        <div style="background:{bg};border:1px solid {border};border-radius:12px;
                    padding:20px;min-width:280px;flex:1">
            <div style="font-size:24px;margin-bottom:8px">{s['icon']}</div>
            <div style="font-size:18px;font-weight:700;color:#f1f5f9;margin-bottom:12px">
                {s['name']}</div>
            {metrics_html}
        </div>"""
    
    files_html = ""
    for f in output_files:
        ext = f["name"].split(".")[-1] if "." in f["name"] else ""
        icon = {"v": "📄", "json": "📊", "html": "🌐", "sdc": "⏱️", 
                "gds": "🏭", "def": "📐"}.get(ext, "📎")
        files_html += f"""
        <div style="display:flex;justify-content:space-between;align-items:center;
                    padding:10px 16px;background:rgba(255,255,255,0.05);
                    border-radius:8px;margin-bottom:6px">
            <span>{icon} {f['name']}</span>
            <span style="color:#64748b;font-size:13px">{f['size']}</span>
        </div>"""
    
    warnings_html = ""
    if warnings:
        items = "".join(f"<div style='padding:6px 0;color:#fbbf24'>⚠️ {w}</div>" for w in warnings[:10])
        warnings_html = f"""
        <div style="background:#422006;border:1px solid #92400e;border-radius:12px;
                    padding:20px;margin-top:24px">
            <div style="font-size:16px;font-weight:700;color:#fbbf24;margin-bottom:12px">
                Warnings</div>
            {items}
        </div>"""
    
    decisions_html = ""
    if user_decisions:
        items = ""
        for dec in user_decisions:
            opts = "".join(
                f"<div style='padding:8px 12px;background:rgba(255,255,255,0.08);"
                f"border-radius:6px;margin:4px 0;cursor:pointer'>"
                f"<strong>[{o['id']}]</strong> {o['label']}"
                f"<div style='color:#64748b;font-size:12px'>{o.get('impact','')}</div></div>"
                for o in dec.get('options', [])
            )
            items += f"""
            <div style="margin-bottom:16px">
                <div style="color:#f1f5f9;font-weight:600;margin-bottom:8px">
                    {dec['message']}</div>
                {opts}
            </div>"""
        decisions_html = f"""
        <div style="background:#1e1b4b;border:1px solid #6366f1;border-radius:12px;
                    padding:20px;margin-top:24px">
            <div style="font-size:16px;font-weight:700;color:#818cf8;margin-bottom:12px">
                ⚡ Decisions Needed</div>
            {items}
        </div>"""
    
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>RTL-Autopilot Report — {design_name}</title>
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ background:#0f172a; color:#e2e8f0; font-family:-apple-system,BlinkMacSystemFont,
         'Segoe UI',Roboto,sans-serif; padding:40px; min-height:100vh; }}
  a {{ color:#60a5fa; }}
</style>
</head>
<body>
<div style="max-width:1200px;margin:0 auto">
  
  <!-- Header -->
  <div style="text-align:center;margin-bottom:40px">
    <div style="font-size:14px;color:#64748b;letter-spacing:2px;text-transform:uppercase;
                margin-bottom:8px">RTL-AUTOPILOT</div>
    <div style="font-size:36px;font-weight:800;color:#f1f5f9;margin-bottom:8px">
      {design_name}</div>
    <div style="display:inline-block;padding:6px 20px;border-radius:20px;
                background:{status_color};color:white;font-weight:700;font-size:14px">
      {status_text}</div>
    <div style="color:#64748b;margin-top:12px;font-size:14px">
      Completed in {total_time:.1f}s</div>
  </div>

  <!-- Stage Cards -->
  <div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:32px">
    {stage_cards}
  </div>

  <!-- Output Files -->
  <div style="background:#1e293b;border:1px solid #334155;border-radius:12px;
              padding:20px;margin-bottom:24px">
    <div style="font-size:16px;font-weight:700;color:#f1f5f9;margin-bottom:16px">
      📁 Output Files</div>
    {files_html if files_html else '<div style="color:#64748b">No output files generated</div>'}
  </div>

  {warnings_html}
  {decisions_html}

  <!-- Footer -->
  <div style="text-align:center;color:#475569;margin-top:40px;font-size:12px">
    RTL-Autopilot — Level 4 Autonomy for Hardware Design
  </div>
</div>
</body>
</html>"""
