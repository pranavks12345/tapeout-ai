"""
═══════════════════════════════════════════════════════════════════════════════
PROJECT MANAGER - File Handling & Workspace Management
Manages user uploads, file organization, and project lifecycle
═══════════════════════════════════════════════════════════════════════════════

Author: RTL-Autopilot Team
Date: January 29, 2026
Version: 1.0
"""

import os
import shutil
import json
from pathlib import Path
from typing import List, Dict, Optional, Union
from datetime import datetime

from core.project_context import Project, ProjectRequirements, create_simple_project, create_multi_file_project

class ProjectManager:
    """
    Manages project files, workspace, and lifecycle
    
    Responsibilities:
    - Load user files into workspace
    - Manage project directories
    - Save/load project state
    - Handle checkpoints
    - Clean up temporary files
    """
    
    def __init__(self, workspace_root: Path = None):
        """
        Initialize Project Manager
        
        Args:
            workspace_root: Root directory for all projects
                           Default: ~/.rtl_autopilot/workspace
        """
        if workspace_root is None:
            workspace_root = Path.home() / '.rtl_autopilot' / 'workspace'
        
        self.workspace_root = Path(workspace_root)
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        
        # Subdirectories
        self.projects_dir = self.workspace_root / 'projects'
        self.temp_dir = self.workspace_root / 'temp'
        self.archives_dir = self.workspace_root / 'archives'
        
        # Create structure
        self.projects_dir.mkdir(exist_ok=True)
        self.temp_dir.mkdir(exist_ok=True)
        self.archives_dir.mkdir(exist_ok=True)
    
    def create_project_from_files(self, files: List[Union[str, Path]], 
                                  name: str = None,
                                  requirements: ProjectRequirements = None) -> Project:
        """
        Create new project from user files
        
        Args:
            files: List of Verilog file paths
            name: Project name (auto-generated if None)
            requirements: Project requirements
        
        Returns:
            Project object with files copied to workspace
        """
        
        # Convert to Path objects
        files = [Path(f) for f in files]
        
        # Validate all files exist
        for f in files:
            if not f.exists():
                raise FileNotFoundError(f"File not found: {f}")
            if not f.suffix in ['.v', '.sv']:
                raise ValueError(f"Not a Verilog file: {f}")
        
        # Generate project name if not provided
        if name is None:
            if len(files) == 1:
                name = files[0].stem
            else:
                name = f"project_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # Create project directory
        project_dir = self.projects_dir / name
        if project_dir.exists():
            # Append timestamp if exists
            name = f"{name}_{datetime.now().strftime('%H%M%S')}"
            project_dir = self.projects_dir / name
        
        project_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        source_dir = project_dir / 'source'
        output_dir = project_dir / 'output'
        checkpoint_dir = project_dir / 'checkpoints'
        reports_dir = project_dir / 'reports'
        
        source_dir.mkdir(exist_ok=True)
        output_dir.mkdir(exist_ok=True)
        checkpoint_dir.mkdir(exist_ok=True)
        reports_dir.mkdir(exist_ok=True)
        
        # Copy files to workspace
        copied_files = []
        for f in files:
            dest = source_dir / f.name
            shutil.copy2(f, dest)
            copied_files.append(dest)
        
        # Create project
        if len(files) == 1:
            project = create_simple_project(
                copied_files[0],
                spec=requirements.specification if requirements else None,
                target_freq_mhz=requirements.constraints.target_freq_mhz if requirements else None
            )
        else:
            project = create_multi_file_project(
                copied_files,
                name=name,
                requirements=requirements
            )
        
        # Set workspace paths
        project.name = name
        project.workspace_dir = project_dir
        project.output_dir = output_dir
        project.checkpoint_dir = checkpoint_dir
        project.created_at = datetime.now().isoformat()
        project.last_modified = datetime.now().isoformat()
        
        # Save project metadata
        self._save_project_metadata(project)
        
        return project
    
    def create_project_from_code(self, verilog_code: str, name: str = None,
                                spec: str = None, target_freq_mhz: float = None) -> Project:
        """
        Create project from code string (backward compatible)
        
        Args:
            verilog_code: Verilog code as string
            name: Project name
            spec: User specification
            target_freq_mhz: Target frequency
        
        Returns:
            Project object
        """
        
        # Generate name if not provided
        if name is None:
            name = f"inline_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # Create project directory
        project_dir = self.projects_dir / name
        project_dir.mkdir(parents=True, exist_ok=True)
        
        source_dir = project_dir / 'source'
        source_dir.mkdir(exist_ok=True)
        
        # Write code to file
        source_file = source_dir / 'design.v'
        with open(source_file, 'w') as f:
            f.write(verilog_code)
        
        # Create simple project
        project = create_simple_project(source_file, spec, target_freq_mhz)
        project.name = name
        project.workspace_dir = project_dir
        project.output_dir = project_dir / 'output'
        project.checkpoint_dir = project_dir / 'checkpoints'
        project.created_at = datetime.now().isoformat()
        
        # Create subdirs
        project.output_dir.mkdir(exist_ok=True)
        project.checkpoint_dir.mkdir(exist_ok=True)
        
        # Save metadata
        self._save_project_metadata(project)
        
        return project
    
    def load_project(self, name: str) -> Project:
        """
        Load existing project from workspace
        
        Args:
            name: Project name
        
        Returns:
            Project object
        """
        project_dir = self.projects_dir / name
        
        if not project_dir.exists():
            raise FileNotFoundError(f"Project not found: {name}")
        
        # Load metadata
        metadata_file = project_dir / 'project.json'
        if not metadata_file.exists():
            raise FileNotFoundError(f"Project metadata not found: {metadata_file}")
        
        with open(metadata_file, 'r') as f:
            data = json.load(f)
        
        project = Project.from_dict(data)
        project.workspace_dir = project_dir
        project.output_dir = project_dir / 'output'
        project.checkpoint_dir = project_dir / 'checkpoints'
        
        return project
    
    def save_project(self, project: Project):
        """Save project metadata and state"""
        project.last_modified = datetime.now().isoformat()
        self._save_project_metadata(project)
    
    def _save_project_metadata(self, project: Project):
        """Save project metadata to JSON"""
        if not project.workspace_dir:
            return
        
        metadata_file = project.workspace_dir / 'project.json'
        with open(metadata_file, 'w') as f:
            json.dump(project.to_dict(), f, indent=2)
    
    def list_projects(self) -> List[str]:
        """List all projects in workspace"""
        if not self.projects_dir.exists():
            return []
        
        projects = []
        for item in self.projects_dir.iterdir():
            if item.is_dir() and (item / 'project.json').exists():
                projects.append(item.name)
        
        return sorted(projects)
    
    def delete_project(self, name: str):
        """Delete project from workspace"""
        project_dir = self.projects_dir / name
        
        if not project_dir.exists():
            raise FileNotFoundError(f"Project not found: {name}")
        
        # Archive before deleting
        archive_path = self.archives_dir / f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        shutil.move(str(project_dir), str(archive_path))
    
    def save_checkpoint(self, project: Project, iteration: int, state: Dict):
        """
        Save iteration checkpoint
        
        Args:
            project: Project object
            iteration: Iteration number
            state: State to save (code, results, etc.)
        """
        if not project.checkpoint_dir:
            return
        
        checkpoint_file = project.checkpoint_dir / f"checkpoint_iter_{iteration}.json"
        
        with open(checkpoint_file, 'w') as f:
            json.dump(state, f, indent=2)
    
    def load_checkpoint(self, project: Project, iteration: int) -> Optional[Dict]:
        """Load iteration checkpoint"""
        if not project.checkpoint_dir:
            return None
        
        checkpoint_file = project.checkpoint_dir / f"checkpoint_iter_{iteration}.json"
        
        if not checkpoint_file.exists():
            return None
        
        with open(checkpoint_file, 'r') as f:
            return json.load(f)
    
    def save_output(self, project: Project, filename: str, content: str):
        """
        Save output file
        
        Args:
            project: Project object
            filename: Output filename
            content: File content
        """
        if not project.output_dir:
            return
        
        output_file = project.output_dir / filename
        with open(output_file, 'w') as f:
            f.write(content)
    
    def get_output_path(self, project: Project, filename: str) -> Path:
        """Get path to output file"""
        return project.output_dir / filename
    
    def cleanup_temp_files(self):
        """Clean up temporary files"""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)
            self.temp_dir.mkdir()
    
    def get_project_info(self, name: str) -> Dict:
        """Get project summary information"""
        try:
            project = self.load_project(name)
            return {
                'name': project.name,
                'description': project.description,
                'files': len(project.files),
                'created_at': project.created_at,
                'last_modified': project.last_modified,
                'has_analysis': bool(project.design_analysis),
                'workspace_dir': str(project.workspace_dir)
            }
        except Exception as e:
            return {
                'name': name,
                'error': str(e)
            }


# Example usage and testing
if __name__ == "__main__":
    # Initialize manager
    manager = ProjectManager()
    
    print("📁 RTL-Autopilot Project Manager Test")
    print(f"   Workspace: {manager.workspace_root}")
    print()
    
    # Test: Create project from code string
    verilog_code = """
module counter(
    input clk,
    input rst,
    output reg [7:0] count
);
    always @(posedge clk or posedge rst) begin
        if (rst)
            count <= 0;
        else
            count <= count + 1;
    end
endmodule
"""
    
    print("Creating project from code...")
    project = manager.create_project_from_code(
        verilog_code,
        name="test_counter",
        spec="8-bit counter with reset"
    )
    
    print(f"✅ Project created: {project.name}")
    print(f"   Workspace: {project.workspace_dir}")
    print(f"   Files: {project.files}")
    print()
    
    # List projects
    print("Projects in workspace:")
    for proj_name in manager.list_projects():
        info = manager.get_project_info(proj_name)
        print(f"  • {info['name']} ({info.get('files', 0)} files)")
    
    print("\n✅ Project Manager Test Complete!")
