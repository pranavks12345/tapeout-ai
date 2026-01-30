# main.py
"""
RTL-Autopilot - Main Entry Point
"""

from pathlib import Path
from core import ProjectManager, PerfectOrchestrator, ProjectRequirements, Constraints

def main():
    # Example: Single file
    manager = ProjectManager()
    
    # Create project from file
    project = manager.create_project_from_code(
        verilog_code=open('test.v').read(),
        name="my_design",
        spec="8-bit counter",
        target_freq_mhz=100
    )
    
    # Run orchestrator
    orchestrator = PerfectOrchestrator()
    result = orchestrator.run_project(project)
    
    print(f"Result: {result['success']}")

if __name__ == "__main__":
    main()