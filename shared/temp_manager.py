"""
═══════════════════════════════════════════════════════════════════════════════
SHARED TEMP MANAGER — TapeOut AI

Context manager for temporary file lifecycle management.
Fixes the temp file leak problem found in every stage.

Problem: 15+ places in the codebase create temp files with delete=False
and never clean them up. Over multiple runs, /tmp fills up.

Solution: Every agent uses TempFileManager in a with block.
On exit (normal or exception), all tracked files/dirs are cleaned.

Usage:
    from shared.temp_manager import TempFileManager

    with TempFileManager(prefix="stage2") as tmp:
        # Create temp files — automatically tracked
        vcd_path = tmp.create_file(suffix=".vcd", content=vcd_data)
        work_dir = tmp.create_dir()
        
        # Use them normally
        run_simulation(str(vcd_path))
        
    # ← All temp files/dirs cleaned up here, even on exception

    # Or use as a long-lived manager with explicit cleanup:
    tmp = TempFileManager(prefix="pipeline")
    try:
        path = tmp.create_file(suffix=".v", content=code)
        ...
    finally:
        tmp.cleanup()

Author: TapeOut AI Team
═══════════════════════════════════════════════════════════════════════════════
"""

import os
import shutil
import tempfile
import logging
from pathlib import Path
from typing import List, Optional, Union

logger = logging.getLogger("tapeout_ai.temp")


class TempFileManager:
    """
    Manages temporary files and directories with guaranteed cleanup.
    
    Tracks every temp file and directory created through its methods.
    Cleans all of them on __exit__ or explicit cleanup() call.
    """
    
    def __init__(self, prefix: str = "tapeout_ai_", base_dir: Optional[str] = None):
        """
        Args:
            prefix: Prefix for temp files/dirs (helps identify in /tmp)
            base_dir: Optional base directory (uses system temp if None)
        """
        self.prefix = prefix
        self.base_dir = base_dir
        self._files: List[Path] = []
        self._dirs: List[Path] = []
        self._cleaned = False
    
    def __enter__(self) -> 'TempFileManager':
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.cleanup()
    
    def create_file(
        self,
        suffix: str = "",
        content: str = "",
        filename: Optional[str] = None,
    ) -> Path:
        """
        Create a temporary file and track it for cleanup.
        
        Args:
            suffix: File extension (e.g., ".v", ".vcd", ".json")
            content: Optional content to write immediately
            filename: Optional specific filename (created in a temp dir)
        
        Returns:
            Path to the created file
        """
        if filename:
            # Create in a managed temp directory
            work_dir = self._get_or_create_work_dir()
            filepath = work_dir / filename
        else:
            fd, tmppath = tempfile.mkstemp(
                suffix=suffix,
                prefix=self.prefix,
                dir=self.base_dir,
            )
            os.close(fd)
            filepath = Path(tmppath)
            self._files.append(filepath)
        
        if content:
            filepath.write_text(content)
        
        return filepath
    
    def create_dir(self, suffix: str = "") -> Path:
        """
        Create a temporary directory and track it for cleanup.
        
        Returns:
            Path to the created directory
        """
        tmpdir = tempfile.mkdtemp(
            prefix=self.prefix,
            suffix=suffix,
            dir=self.base_dir,
        )
        dirpath = Path(tmpdir)
        self._dirs.append(dirpath)
        return dirpath
    
    def track_file(self, path: Union[str, Path]) -> Path:
        """
        Track an externally-created file for cleanup.
        
        Use when you need to track a file created by a third-party tool.
        """
        filepath = Path(path)
        self._files.append(filepath)
        return filepath
    
    def track_dir(self, path: Union[str, Path]) -> Path:
        """
        Track an externally-created directory for cleanup.
        """
        dirpath = Path(path)
        self._dirs.append(dirpath)
        return dirpath
    
    def cleanup(self) -> None:
        """
        Remove all tracked temp files and directories.
        
        Safe to call multiple times. Logs warnings on failures but never raises.
        """
        if self._cleaned:
            return
        
        self._cleaned = True
        
        # Clean files first
        for filepath in self._files:
            try:
                if filepath.exists():
                    filepath.unlink()
            except Exception as e:
                logger.debug(f"Could not remove temp file {filepath}: {e}")
        
        # Clean directories (in reverse order — nested dirs first)
        for dirpath in reversed(self._dirs):
            try:
                if dirpath.exists():
                    shutil.rmtree(dirpath, ignore_errors=True)
            except Exception as e:
                logger.debug(f"Could not remove temp dir {dirpath}: {e}")
        
        count = len(self._files) + len(self._dirs)
        if count > 0:
            logger.debug(f"Cleaned {len(self._files)} temp files, {len(self._dirs)} temp dirs")
        
        self._files.clear()
        self._dirs.clear()
    
    def _get_or_create_work_dir(self) -> Path:
        """Get or create a work directory for named files."""
        if not self._dirs:
            return self.create_dir()
        return self._dirs[0]
    
    @property
    def file_count(self) -> int:
        """Number of tracked files."""
        return len(self._files)
    
    @property
    def dir_count(self) -> int:
        """Number of tracked directories."""
        return len(self._dirs)
    
    def __repr__(self) -> str:
        return (
            f"TempFileManager(prefix='{self.prefix}', "
            f"files={len(self._files)}, dirs={len(self._dirs)}, "
            f"cleaned={self._cleaned})"
        )
