"""
===============================================================================
OPEN-SOURCE REPOSITORY MINER — TapeOut AI

Mines real-world Verilog bug fixes from open-source GitHub repositories.
Zero LLM API calls — uses iverilog/verilator as the classifier.

Pipeline:
  1. Clone high-value Verilog repos (shallow + sparse checkout for speed)
  2. Walk git log for commits matching fix/bug keywords
  3. Extract before/after Verilog diffs from each commit
  4. Run iverilog + verilator on the "before" code to classify the error
  5. Write (before, after, error_type, error_message) into Neo4j

Repo selection criteria:
  - Pure Verilog/SystemVerilog (not Chisel/SpinalHDL/HLS generators)
  - Active maintenance with real bug-fix commits
  - Clean commit messages that describe what was fixed

Usage:
    python -m kg.opensource_miner                    # Mine and seed KG
    python -m kg.opensource_miner --dry-run           # Preview without writing
    python -m kg.opensource_miner --repos picorv32    # Mine specific repos
    python -m kg.opensource_miner --max-commits 50    # Limit commits per repo
    python -m kg.opensource_miner --list-repos        # Show repo list

Author: TapeOut AI
===============================================================================
"""

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Set

logger = logging.getLogger("tapeout_ai.kg.miner")


# =============================================================================
# CONFIGURATION
# =============================================================================

# Repos ranked by quality of Verilog bug-fix commits
# Each entry: (owner/repo, description, primary language)
MINING_REPOS = [
    # Tier 1: Small, clean Verilog with excellent commit history
    ("YosysHQ/picorv32", "RISC-V CPU core — compact, clean Verilog", "verilog"),
    ("olofk/serv", "Award-winning bit-serial RISC-V — tiny and clean", "verilog"),
    ("ZipCPU/zipcpu", "Zip CPU with formal verification — great commit msgs", "verilog"),
    ("ZipCPU/wbuart32", "UART core — small, well-documented fixes", "verilog"),
    ("ZipCPU/sdspi", "SD card SPI controller — real peripheral bugs", "verilog"),
    ("darklife/darkriscv", "Ultra-small RISC-V — simple and educational", "verilog"),

    # Tier 2: Medium complexity, real-world RTL
    ("alexforencich/verilog-ethernet", "10G/25G Ethernet — production quality", "verilog"),
    ("alexforencich/verilog-axi", "AXI4 interconnect — bus protocol bugs", "verilog"),
    ("alexforencich/verilog-wishbone", "Wishbone bus — peripheral interface bugs", "verilog"),
    ("alexforencich/verilog-pcie", "PCIe core — complex protocol RTL", "verilog"),
    ("ultraembedded/biriscv", "Dual-issue RISC-V — pipeline bugs", "verilog"),
    ("ultraembedded/riscv", "Simple RISC-V implementation", "verilog"),

    # Tier 3: Large production RTL with diverse bug types
    ("lowRISC/ibex", "Production RISC-V core from Google/lowRISC", "systemverilog"),
    ("lowRISC/opentitan", "Root of trust SoC — huge, diverse bugs", "systemverilog"),
    ("chipsalliance/Cores-VeeR-EL2", "Western Digital RISC-V core", "systemverilog"),
    ("cliffordwolf/picosoc", "PicoSoC — simple SoC wrapper", "verilog"),
    ("tomverbeure/pdm", "PDM audio core — DSP RTL bugs", "verilog"),

    # Tier 4: Tool/infra repos with Verilog test fixtures
    ("YosysHQ/yosys", "Yosys synthesis — test fixture bugs", "verilog"),
    ("steveicarus/iverilog", "Icarus Verilog — parser/test bugs", "verilog"),
]

# Git log keywords that indicate bug-fix commits
FIX_KEYWORDS = [
    "fix", "bug", "typo", "correct", "repair", "patch",
    "latch", "blocking", "width", "mismatch", "driver",
    "sensitivity", "reset", "clock", "timing", "port",
    "missing", "remove", "unused", "undeclared", "duplicate",
    "syntax", "semicolon", "overflow", "truncat", "sign",
    "assign", "wire", "reg", "module", "instantiat",
]

# Regex for git log --grep (OR of all keywords)
FIX_GREP_PATTERN = "|".join(FIX_KEYWORDS)

# Error classification regex patterns (maps tool output to error_type)
ERROR_CLASSIFIERS = {
    # Verilator warnings
    r"%Warning-BLKSEQ": "BLKSEQ",
    r"%Warning-LATCH": "LATCH",
    r"%Warning-WIDTH": "WIDTH_MISMATCH",
    r"%Warning-UNDRIVEN": "UNDRIVEN",
    r"%Warning-UNUSED": "UNUSED",
    r"%Warning-COMBDLY": "SENSITIVITY_ERROR",
    r"%Warning-MULTIDRIVEN": "MULTI_DRIVER",
    r"%Warning-IMPLICIT": "LINT",
    r"%Warning-CASEX": "LINT",
    r"%Warning-CASEINCOMPLETE": "LINT",
    r"%Warning-CASEOVERLAP": "LINT",
    r"%Warning-PINCONNECTEMPTY": "PORT_ERROR",
    r"%Warning-CDCRSTLOGIC": "TIMING_ERROR",
    r"%Warning-ASYNCRST": "TIMING_ERROR",

    # iverilog errors
    r"syntax error": "SYNTAX",
    r"[Uu]nable to bind": "UNDEFINED_SIGNAL",
    r"not a valid l-value": "TYPE_ERROR",
    r"[Uu]nknown module type": "MODULE_ERROR",
    r"port.*not found": "PORT_ERROR",
    r"[Ww]rong number of ports": "PORT_ERROR",
    r"[Dd]uplicate": "DUPLICATE",
    r"[Rr]edeclaration": "DUPLICATE",
    r"[Aa]lready.*declared": "DUPLICATE",
    r"[Mm]ultiple.*driver": "MULTI_DRIVER",
    r"[Mm]issing.*semicolon": "SYNTAX",
}


# =============================================================================
# DATA MODEL
# =============================================================================

@dataclass
class MinedFix:
    """A single mined fix from a git commit."""
    repo: str
    commit_hash: str
    commit_message: str
    file_path: str
    before_code: str
    after_code: str
    error_type: str
    error_message: str
    tool_output: str
    classified_by: str           # "iverilog", "verilator", "keyword", "diff_analysis"
    confidence: float
    timestamp: str
    author: str
    url: str
    hash: str = ""

    def __post_init__(self):
        if not self.hash:
            self.hash = hashlib.md5(
                f"{self.repo}:{self.commit_hash}:{self.file_path}".encode()
            ).hexdigest()[:12]


# =============================================================================
# GIT OPERATIONS
# =============================================================================

class RepoMiner:
    """Mines a single git repository for Verilog bug fixes."""

    def __init__(self, repo: str, clone_dir: str, max_commits: int = 200):
        self.repo = repo
        self.repo_name = repo.split("/")[-1]
        self.clone_dir = Path(clone_dir) / self.repo_name
        self.max_commits = max_commits
        self.stats = {"commits_scanned": 0, "files_extracted": 0, "fixes_found": 0}

    def clone(self) -> bool:
        """Shallow clone the repo (depth=1 for file list, then unshallow for log)."""
        if self.clone_dir.exists():
            logger.info(f"Repo already cloned: {self.clone_dir}")
            return True

        self.clone_dir.parent.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(
                ["git", "clone", "--filter=blob:none",
                 f"https://github.com/{self.repo}.git",
                 str(self.clone_dir)],
                capture_output=True, text=True, timeout=120,
                check=True,
            )
            return True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            logger.error(f"Failed to clone {self.repo}: {e}")
            return False

    def find_fix_commits(self) -> List[Dict]:
        """Find commits whose messages match fix keywords."""
        try:
            # Use --grep with extended regex to match any fix keyword
            result = subprocess.run(
                ["git", "log", "--all", "--oneline",
                 f"--grep={FIX_GREP_PATTERN}", "-E", "-i",
                 f"-n{self.max_commits}",
                 "--diff-filter=M",      # Only modified files (not added/deleted)
                 "--format=%H|%an|%aI|%s"],
                capture_output=True, text=True, timeout=60,
                cwd=str(self.clone_dir),
            )

            commits = []
            for line in result.stdout.strip().split("\n"):
                if not line or "|" not in line:
                    continue
                parts = line.split("|", 3)
                if len(parts) < 4:
                    continue
                commits.append({
                    "hash": parts[0],
                    "author": parts[1],
                    "date": parts[2],
                    "message": parts[3],
                })

            self.stats["commits_scanned"] = len(commits)
            return commits

        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            logger.error(f"Failed to search commits in {self.repo}: {e}")
            return []

    def extract_verilog_diffs(self, commit_hash: str) -> List[Dict]:
        """Extract before/after Verilog file content from a commit."""
        diffs = []
        try:
            # List files modified in this commit
            result = subprocess.run(
                ["git", "diff-tree", "--no-commit-id", "-r", "--name-only",
                 "--diff-filter=M", commit_hash],
                capture_output=True, text=True, timeout=30,
                cwd=str(self.clone_dir),
            )

            for file_path in result.stdout.strip().split("\n"):
                file_path = file_path.strip()
                if not file_path:
                    continue

                # Only process Verilog files
                if not file_path.endswith(('.v', '.sv', '.vh', '.svh')):
                    continue

                # Skip test files, testbenches, simulation-only files
                lower = file_path.lower()
                if any(skip in lower for skip in ['_tb.', '_test.', 'testbench',
                                                   'sim/', 'test/', 'tb/',
                                                   'verify/', 'formal/']):
                    continue

                # Get before content (parent commit)
                before = self._get_file_at_commit(f"{commit_hash}~1", file_path)
                after = self._get_file_at_commit(commit_hash, file_path)

                if before and after and before != after:
                    # Sanity: both should be real Verilog (have module keyword)
                    if "module" in before and "module" in after:
                        diffs.append({
                            "file_path": file_path,
                            "before": before,
                            "after": after,
                        })
                        self.stats["files_extracted"] += 1

        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            logger.debug(f"Failed to extract diffs for {commit_hash}: {e}")

        return diffs

    def _get_file_at_commit(self, commit_ref: str, file_path: str) -> Optional[str]:
        """Get file content at a specific commit."""
        try:
            result = subprocess.run(
                ["git", "show", f"{commit_ref}:{file_path}"],
                capture_output=True, text=True, timeout=10,
                cwd=str(self.clone_dir),
            )
            if result.returncode == 0:
                content = result.stdout
                # Sanity check: not too large (>50KB likely auto-generated)
                if len(content) > 50000:
                    return None
                return content
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
        return None

    def cleanup(self):
        """Remove cloned repo to save disk space."""
        if self.clone_dir.exists():
            shutil.rmtree(self.clone_dir, ignore_errors=True)


# =============================================================================
# ERROR CLASSIFIER — Uses iverilog/verilator instead of Claude
# =============================================================================

class LinterClassifier:
    """Classify Verilog errors using iverilog and verilator output."""

    def __init__(self):
        self.has_iverilog = shutil.which("iverilog") is not None
        self.has_verilator = shutil.which("verilator") is not None

        if not self.has_iverilog and not self.has_verilator:
            logger.warning("Neither iverilog nor verilator found — "
                           "falling back to keyword-based classification")

    def classify(self, before_code: str, after_code: str,
                 commit_message: str) -> Tuple[str, str, str, float]:
        """
        Classify an error from before/after code.

        Returns: (error_type, error_message, tool_output, confidence)

        Strategy:
          1. Run iverilog on 'before' code — if it reports errors, classify
          2. Run verilator --lint-only on 'before' — catches warnings too
          3. Analyze the diff for known patterns (keyword-based fallback)
          4. Analyze commit message for error type hints
        """
        error_type = "UNKNOWN"
        error_message = ""
        tool_output = ""
        confidence = 0.0
        classified_by = "none"

        # Strategy 1: iverilog
        if self.has_iverilog:
            iv_type, iv_msg, iv_out = self._run_iverilog(before_code)
            if iv_type != "UNKNOWN":
                return iv_type, iv_msg, iv_out, 0.95

        # Strategy 2: verilator lint
        if self.has_verilator:
            vl_type, vl_msg, vl_out = self._run_verilator(before_code)
            if vl_type != "UNKNOWN":
                return vl_type, vl_msg, vl_out, 0.90

        # Strategy 3: Diff analysis
        diff_type, diff_msg = self._analyze_diff(before_code, after_code)
        if diff_type != "UNKNOWN":
            return diff_type, diff_msg, "classified_by_diff_analysis", 0.75

        # Strategy 4: Commit message analysis
        msg_type, msg_msg = self._analyze_commit_message(commit_message)
        if msg_type != "UNKNOWN":
            return msg_type, msg_msg, "classified_by_commit_message", 0.60

        return "UNKNOWN", "Unclassified change", "", 0.30

    def _run_iverilog(self, code: str) -> Tuple[str, str, str]:
        """Run iverilog and classify from its output."""
        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.v', delete=False, prefix='mine_iv_'
        ) as f:
            f.write(code)
            f.flush()
            try:
                result = subprocess.run(
                    ["iverilog", "-g2005", "-o", "/dev/null", f.name],
                    capture_output=True, text=True, timeout=10,
                )
                output = result.stderr or ""
                if result.returncode != 0 and output.strip():
                    error_type, error_msg = self._classify_output(output)
                    # Clean up temp paths
                    clean_output = output.replace(f.name, "<file>")[:500]
                    return error_type, error_msg, clean_output
            except (subprocess.TimeoutExpired, FileNotFoundError):
                pass
            finally:
                os.unlink(f.name)
        return "UNKNOWN", "", ""

    def _run_verilator(self, code: str) -> Tuple[str, str, str]:
        """Run verilator --lint-only and classify from its output."""
        with tempfile.NamedTemporaryFile(
            mode='w', suffix='.v', delete=False, prefix='mine_vl_'
        ) as f:
            f.write(code)
            f.flush()
            try:
                result = subprocess.run(
                    ["verilator", "--lint-only", "-Wall",
                     "--quiet-exit", f.name],
                    capture_output=True, text=True, timeout=10,
                )
                output = result.stderr or ""
                if output.strip():
                    error_type, error_msg = self._classify_output(output)
                    clean_output = output.replace(f.name, "<file>")[:500]
                    if error_type != "UNKNOWN":
                        return error_type, error_msg, clean_output
            except (subprocess.TimeoutExpired, FileNotFoundError):
                pass
            finally:
                os.unlink(f.name)
        return "UNKNOWN", "", ""

    def _classify_output(self, output: str) -> Tuple[str, str]:
        """Match tool output against known error patterns."""
        for pattern, error_type in ERROR_CLASSIFIERS.items():
            match = re.search(pattern, output, re.IGNORECASE)
            if match:
                # Extract the most relevant error line
                for line in output.split("\n"):
                    if re.search(pattern, line, re.IGNORECASE):
                        # Clean up the line
                        msg = re.sub(r'^\s*%\w+-\w+:\s*', '', line)
                        msg = re.sub(r'<file>:\d+:\s*', '', msg)
                        return error_type, msg.strip()[:200]
                return error_type, match.group(0)
        return "UNKNOWN", ""

    def _analyze_diff(self, before: str, after: str) -> Tuple[str, str]:
        """Classify by analyzing what changed between before and after."""

        # Blocking → non-blocking
        before_blocking = len(re.findall(r'(?<=posedge|negedge).*?[^<]=(?!=)', before))
        after_nba = len(re.findall(r'<=', after))
        if re.search(r'always\s*@\s*\(posedge', before):
            b_eq = len(re.findall(r'(?<![<>!=])=(?!=)', before))
            a_le = len(re.findall(r'<=', after))
            b_le = len(re.findall(r'<=', before))
            if a_le > b_le and b_eq > len(re.findall(r'(?<![<>!=])=(?!=)', after)):
                return "BLKSEQ", "Changed blocking (=) to non-blocking (<=) in sequential block"

        # Added default case
        if 'default' not in before and 'default' in after:
            if 'case' in before:
                return "LATCH", "Added missing default case to prevent latch inference"

        # Added else branch
        before_ifs = len(re.findall(r'\bif\b', before))
        before_elses = len(re.findall(r'\belse\b', before))
        after_elses = len(re.findall(r'\belse\b', after))
        if before_ifs > before_elses and after_elses > before_elses:
            return "LATCH", "Added missing else branch to prevent latch inference"

        # Wire/reg type change
        if re.search(r'\boutput\s+wire\b', before) and re.search(r'\boutput\s+reg\b', after):
            return "TYPE_ERROR", "Changed output wire to output reg for procedural assignment"
        if re.search(r'\boutput\s+reg\b', before) and re.search(r'\boutput\s+wire\b', after):
            return "TYPE_ERROR", "Changed output reg to output wire for continuous assignment"

        # Added signal declaration
        before_decls = set(re.findall(r'(?:wire|reg)\s+(?:\[[\d:]+\]\s+)?(\w+)', before))
        after_decls = set(re.findall(r'(?:wire|reg)\s+(?:\[[\d:]+\]\s+)?(\w+)', after))
        new_decls = after_decls - before_decls
        if new_decls:
            return "UNDEFINED_SIGNAL", f"Added missing signal declaration(s): {', '.join(list(new_decls)[:3])}"

        # Width changes (bit-select additions)
        if re.search(r'\[\d+:\d+\]', after) and not re.search(r'\[\d+:\d+\]', before):
            return "WIDTH_MISMATCH", "Added explicit bit-select to fix width mismatch"

        # Sensitivity list change
        if re.search(r'always\s*@\s*\(', before) and re.search(r'always\s*@\s*\(\*\)', after):
            if not re.search(r'always\s*@\s*\(\*\)', before):
                return "SENSITIVITY_ERROR", "Changed explicit sensitivity list to always @(*)"

        # Reset synchronizer added
        if 'meta' in after and 'meta' not in before:
            if 'posedge clk' in after:
                return "TIMING_ERROR", "Added synchronizer flip-flop for clock domain crossing"

        return "UNKNOWN", ""

    def _analyze_commit_message(self, message: str) -> Tuple[str, str]:
        """Last resort: classify from commit message keywords."""
        msg_lower = message.lower()

        keyword_map = {
            "blocking": ("BLKSEQ", "Fix blocking assignment issue"),
            "non-blocking": ("BLKSEQ", "Fix non-blocking assignment issue"),
            "latch": ("LATCH", "Fix latch inference"),
            "default case": ("LATCH", "Add missing default case"),
            "width": ("WIDTH_MISMATCH", "Fix width mismatch"),
            "truncat": ("WIDTH_MISMATCH", "Fix truncation issue"),
            "undeclared": ("UNDEFINED_SIGNAL", "Fix undeclared signal"),
            "undefined": ("UNDEFINED_SIGNAL", "Fix undefined signal reference"),
            "undriven": ("UNDRIVEN", "Fix undriven signal"),
            "unused": ("UNUSED", "Remove unused signal"),
            "port": ("PORT_ERROR", "Fix port connection issue"),
            "wire": ("TYPE_ERROR", "Fix wire/reg type issue"),
            "reg ": ("TYPE_ERROR", "Fix wire/reg type issue"),
            "syntax": ("SYNTAX", "Fix syntax error"),
            "semicolon": ("SYNTAX", "Fix missing semicolon"),
            "clock": ("TIMING_ERROR", "Fix clock/timing issue"),
            "reset": ("TIMING_ERROR", "Fix reset handling"),
            "cdc": ("TIMING_ERROR", "Fix clock domain crossing"),
            "synchroni": ("TIMING_ERROR", "Fix synchronization issue"),
            "sensitivity": ("SENSITIVITY_ERROR", "Fix sensitivity list"),
            "duplicate": ("DUPLICATE", "Fix duplicate declaration"),
            "driver": ("MULTI_DRIVER", "Fix multiple driver issue"),
            "multi": ("MULTI_DRIVER", "Fix multiple driver issue"),
            "instantiat": ("MODULE_ERROR", "Fix module instantiation"),
            "parameter": ("MODULE_ERROR", "Fix parameter mismatch"),
            "overflow": ("WIDTH_MISMATCH", "Fix arithmetic overflow"),
        }

        for keyword, (error_type, error_msg) in keyword_map.items():
            if keyword in msg_lower:
                return error_type, f"{error_msg}: {message[:100]}"

        return "UNKNOWN", ""


# =============================================================================
# DIFF EXTRACTION — Smart chunking for large files
# =============================================================================

def extract_relevant_chunk(before_code: str, after_code: str,
                           context_lines: int = 30) -> Tuple[str, str]:
    """
    For large files, extract only the relevant changed region
    with surrounding context. Returns (before_chunk, after_chunk).

    For small files (<100 lines), returns the full content.
    """
    before_lines = before_code.split("\n")
    after_lines = after_code.split("\n")

    # Small files: return everything
    if len(before_lines) < 100 and len(after_lines) < 100:
        return before_code, after_code

    # Find changed line ranges
    changed_lines = set()
    min_len = min(len(before_lines), len(after_lines))
    for i in range(min_len):
        if before_lines[i] != after_lines[i]:
            changed_lines.add(i)

    # Lines only in one version
    if len(before_lines) != len(after_lines):
        for i in range(min_len, max(len(before_lines), len(after_lines))):
            changed_lines.add(i)

    if not changed_lines:
        return before_code, after_code

    # Extract chunk with context
    first_change = min(changed_lines)
    last_change = max(changed_lines)

    start = max(0, first_change - context_lines)
    end_before = min(len(before_lines), last_change + context_lines + 1)
    end_after = min(len(after_lines), last_change + context_lines + 1)

    # Try to include the module declaration and endmodule
    # Find module line
    for i, line in enumerate(before_lines):
        if re.match(r'\s*module\s+', line):
            start = min(start, i)
            break

    before_chunk = "\n".join(before_lines[start:end_before])
    after_chunk = "\n".join(after_lines[start:end_after])

    return before_chunk, after_chunk


# =============================================================================
# NEO4J WRITER
# =============================================================================

class KGWriter:
    """Writes mined fixes into the Neo4j knowledge graph."""

    def __init__(self):
        from dotenv import load_dotenv
        load_dotenv()

        from neo4j import GraphDatabase
        self.driver = GraphDatabase.driver(
            os.environ.get('NEO4J_URI', 'neo4j+s://e2321ce5.databases.neo4j.io'),
            auth=(os.environ.get('NEO4J_USER', 'neo4j'),
                  os.environ.get('NEO4J_PASSWORD')),
        )

    def close(self):
        self.driver.close()

    def write_fixes(self, fixes: List[MinedFix], dry_run: bool = False) -> Dict:
        """Write mined fixes as GitHubFix nodes + ErrorPattern nodes."""
        stats = {"github_fixes": 0, "error_patterns": 0, "skipped": 0, "errors": 0}

        if dry_run:
            by_type = {}
            for f in fixes:
                by_type.setdefault(f.error_type, []).append(f)
            print(f"\n[DRY RUN] Would write {len(fixes)} mined fixes:")
            for t, fs in sorted(by_type.items()):
                repos = set(f.repo for f in fs)
                print(f"  {t:<25} {len(fs):>4} fixes from {len(repos)} repos")
            return stats

        with self.driver.session() as session:
            for fix in fixes:
                try:
                    # 1. Write as GitHubFix node (raw commit data)
                    session.run("""
                        MERGE (f:GitHubFix {hash: $hash})
                        ON CREATE SET
                            f.repo            = $repo,
                            f.commit_hash     = $commit_hash,
                            f.commit_message  = $commit_message,
                            f.file_path       = $file_path,
                            f.before_code     = $before_code,
                            f.after_code      = $after_code,
                            f.error_type      = $error_type,
                            f.fix_description = $commit_message,
                            f.url             = $url,
                            f.classified_by   = $classified_by,
                            f.confidence      = $confidence,
                            f.source          = 'opensource_miner',
                            f.created_at      = datetime()
                        ON MATCH SET
                            f.error_type      = $error_type,
                            f.classified_by   = $classified_by,
                            f.confidence      = $confidence,
                            f.updated_at      = datetime()
                    """,
                        hash=fix.hash,
                        repo=fix.repo,
                        commit_hash=fix.commit_hash,
                        commit_message=fix.commit_message[:500],
                        file_path=fix.file_path,
                        before_code=fix.before_code[:10000],
                        after_code=fix.after_code[:10000],
                        error_type=fix.error_type,
                        url=fix.url,
                        classified_by=fix.classified_by,
                        confidence=fix.confidence,
                    )
                    stats["github_fixes"] += 1

                    # 2. Also create an ErrorPattern node with full before/after
                    #    (only for high-confidence classifications)
                    if fix.confidence >= 0.70 and fix.error_type != "UNKNOWN":
                        error_id = f"MINED_{fix.hash.upper()}"
                        session.run("""
                            MERGE (e:ErrorPattern {error_id: $error_id})
                            ON CREATE SET
                                e.error_type         = $error_type,
                                e.tool               = $classified_by,
                                e.error_regex        = '',
                                e.error_message      = $error_message,
                                e.description        = $commit_message,
                                e.fix_description    = $commit_message,
                                e.fix_example_before = $before_code,
                                e.fix_example_after  = $after_code,
                                e.source             = 'opensource_miner',
                                e.confidence         = $confidence,
                                e.frequency          = 100,
                                e.tags               = [$error_type, 'mined', $repo_short],
                                e.severity           = 'error',
                                e.category           = 'real_world',
                                e.hash               = $hash,
                                e.mined_from_repo    = $repo,
                                e.mined_from_commit  = $commit_hash,
                                e.classification_pass = -1,
                                e.fix_generation_pass = -1,
                                e.created_at         = datetime()
                            ON MATCH SET
                                e.confidence         = $confidence,
                                e.updated_at         = datetime()
                        """,
                            error_id=error_id,
                            error_type=fix.error_type,
                            classified_by=fix.classified_by,
                            error_message=fix.error_message[:500],
                            commit_message=fix.commit_message[:500],
                            before_code=fix.before_code[:10000],
                            after_code=fix.after_code[:10000],
                            confidence=fix.confidence,
                            repo_short=fix.repo.split("/")[-1],
                            repo=fix.repo,
                            commit_hash=fix.commit_hash,
                            hash=fix.hash,
                        )
                        stats["error_patterns"] += 1

                except Exception as e:
                    stats["errors"] += 1
                    logger.error(f"Failed to write {fix.hash}: {e}")

            # Link to hub nodes
            self._link_to_hubs(session)

        return stats

    def _link_to_hubs(self, session):
        """Link mined patterns to existing hub nodes."""

        # Link to ErrorType hubs (create if needed)
        session.run("""
            MATCH (e:ErrorPattern)
            WHERE e.source = 'opensource_miner'
              AND NOT (e)-[:IS_TYPE]->()
            WITH DISTINCT e.error_type AS type_name
            MERGE (et:ErrorType {name: type_name})
            ON CREATE SET et.created_at = datetime()
        """)
        session.run("""
            MATCH (e:ErrorPattern)
            WHERE e.source = 'opensource_miner'
              AND NOT (e)-[:IS_TYPE]->()
            MATCH (et:ErrorType {name: e.error_type})
            CREATE (e)-[:IS_TYPE]->(et)
        """)

        # Link GitHubFix nodes to ErrorType
        session.run("""
            MATCH (f:GitHubFix)
            WHERE f.source = 'opensource_miner'
              AND f.error_type <> 'UNKNOWN'
              AND NOT (f)-[:FIXES_TYPE]->()
            MATCH (et:ErrorType {name: f.error_type})
            CREATE (f)-[:FIXES_TYPE]->(et)
        """)

        # Link to Source hub
        session.run("""
            MERGE (s:Source {name: 'opensource_miner'})
            ON CREATE SET s.type = 'automated', s.created_at = datetime()
        """)
        session.run("""
            MATCH (e:ErrorPattern)
            WHERE e.source = 'opensource_miner'
              AND NOT (e)-[:FROM_SOURCE]->()
            MATCH (s:Source {name: 'opensource_miner'})
            CREATE (e)-[:FROM_SOURCE]->(s)
        """)

        # Link mined patterns to gold-standard seed patterns
        session.run("""
            MATCH (mined:ErrorPattern)
            WHERE mined.source = 'opensource_miner'
              AND NOT (mined)-[:REFERENCE_PATTERN]->()
            MATCH (seed:ErrorPattern)
            WHERE seed.source = 'deterministic_seed'
              AND seed.error_type = mined.error_type
            WITH mined, seed LIMIT 5000
            CREATE (mined)-[:REFERENCE_PATTERN]->(seed)
        """)


# =============================================================================
# MAIN MINING ORCHESTRATOR
# =============================================================================

class OpenSourceMiner:
    """Orchestrates mining across multiple repositories."""

    def __init__(self, clone_dir: str = "/tmp/tapeout_ai_mining",
                 max_commits: int = 200, repos: Optional[List[str]] = None):
        self.clone_dir = clone_dir
        self.max_commits = max_commits
        self.classifier = LinterClassifier()

        if repos:
            seen = set()
            self.repos = []
            for r in repos:
                # Check if it's a full owner/repo path
                if "/" in r and r not in seen:
                    self.repos.append((r, "", "verilog"))
                    seen.add(r)
                # Also check short names against MINING_REPOS
                for full, desc, lang in MINING_REPOS:
                    short = full.split("/")[-1]
                    if (short == r or full == r) and full not in seen:
                        self.repos.append((full, desc, lang))
                        seen.add(full)
        else:
            self.repos = MINING_REPOS

        self.all_fixes: List[MinedFix] = []
        self.stats = {
            "repos_mined": 0,
            "commits_scanned": 0,
            "files_extracted": 0,
            "fixes_classified": 0,
            "unknown_skipped": 0,
        }

    def mine_all(self) -> List[MinedFix]:
        """Mine all configured repositories."""
        print(f"\nMining {len(self.repos)} repositories...")
        print(f"Clone directory: {self.clone_dir}")
        print(f"Max commits per repo: {self.max_commits}")
        print()

        for repo, desc, lang in self.repos:
            print(f"--- {repo} ---")
            if desc:
                print(f"    {desc}")

            fixes = self._mine_repo(repo)
            self.all_fixes.extend(fixes)
            self.stats["repos_mined"] += 1

            classified = len([f for f in fixes if f.error_type != "UNKNOWN"])
            print(f"    Fixes found: {len(fixes)} ({classified} classified)")
            print()

        return self.all_fixes

    def _mine_repo(self, repo: str) -> List[MinedFix]:
        """Mine a single repository."""
        miner = RepoMiner(repo, self.clone_dir, self.max_commits)

        # Step 1: Clone
        print(f"    Cloning...")
        if not miner.clone():
            print(f"    SKIP: clone failed")
            return []

        # Step 2: Find fix commits
        print(f"    Searching for fix commits...")
        commits = miner.find_fix_commits()
        self.stats["commits_scanned"] += len(commits)
        print(f"    Found {len(commits)} candidate commits")

        # Step 3: Extract and classify
        fixes = []
        for commit in commits:
            diffs = miner.extract_verilog_diffs(commit["hash"])
            self.stats["files_extracted"] += len(diffs)

            for diff in diffs:
                # Extract relevant chunk for large files
                before_chunk, after_chunk = extract_relevant_chunk(
                    diff["before"], diff["after"]
                )

                # Classify the error
                error_type, error_msg, tool_output, confidence = \
                    self.classifier.classify(
                        before_chunk, after_chunk, commit["message"]
                    )

                if error_type == "UNKNOWN":
                    self.stats["unknown_skipped"] += 1
                    continue

                self.stats["fixes_classified"] += 1

                # Determine classification method
                if "iverilog" in tool_output or tool_output.startswith("<file>"):
                    classified_by = "iverilog"
                elif "%Warning" in tool_output or "%Error" in tool_output:
                    classified_by = "verilator"
                elif "diff_analysis" in tool_output:
                    classified_by = "diff_analysis"
                elif "commit_message" in tool_output:
                    classified_by = "commit_message"
                else:
                    classified_by = "linter"

                fix = MinedFix(
                    repo=repo,
                    commit_hash=commit["hash"],
                    commit_message=commit["message"],
                    file_path=diff["file_path"],
                    before_code=before_chunk,
                    after_code=after_chunk,
                    error_type=error_type,
                    error_message=error_msg,
                    tool_output=tool_output[:500],
                    classified_by=classified_by,
                    confidence=confidence,
                    timestamp=commit["date"],
                    author=commit["author"],
                    url=f"https://github.com/{repo}/commit/{commit['hash']}",
                )
                fixes.append(fix)

        # Cleanup
        miner.cleanup()
        return fixes

    def print_summary(self):
        """Print mining summary."""
        print("\n" + "=" * 70)
        print("MINING SUMMARY")
        print("=" * 70)
        print(f"  Repos mined:        {self.stats['repos_mined']}")
        print(f"  Commits scanned:    {self.stats['commits_scanned']}")
        print(f"  Files extracted:    {self.stats['files_extracted']}")
        print(f"  Fixes classified:   {self.stats['fixes_classified']}")
        print(f"  Unknown (skipped):  {self.stats['unknown_skipped']}")

        # Breakdown by type
        by_type: Dict[str, int] = {}
        by_repo: Dict[str, int] = {}
        by_method: Dict[str, int] = {}
        for f in self.all_fixes:
            by_type[f.error_type] = by_type.get(f.error_type, 0) + 1
            by_repo[f.repo] = by_repo.get(f.repo, 0) + 1
            by_method[f.classified_by] = by_method.get(f.classified_by, 0) + 1

        print(f"\n  By error type:")
        for t, c in sorted(by_type.items(), key=lambda x: -x[1]):
            print(f"    {t:<25} {c:>4}")

        print(f"\n  By classification method:")
        for m, c in sorted(by_method.items(), key=lambda x: -x[1]):
            print(f"    {m:<25} {c:>4}")

        print(f"\n  By repository:")
        for r, c in sorted(by_repo.items(), key=lambda x: -x[1])[:10]:
            print(f"    {r:<40} {c:>4}")


# =============================================================================
# CLI ENTRYPOINT
# =============================================================================

def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Mine open-source repos for Verilog bug fixes (zero API calls)"
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview without writing to Neo4j")
    parser.add_argument("--repos", nargs="+",
                        help="Mine specific repos (short name or owner/repo)")
    parser.add_argument("--max-commits", type=int, default=200,
                        help="Max commits to scan per repo (default: 200)")
    parser.add_argument("--clone-dir", default="/tmp/tapeout_ai_mining",
                        help="Directory for git clones (default: /tmp/tapeout_ai_mining)")
    parser.add_argument("--list-repos", action="store_true",
                        help="List available repos and exit")
    parser.add_argument("--export-json", type=str,
                        help="Export mined fixes to JSON file")
    parser.add_argument("--no-write", action="store_true",
                        help="Mine only — don't write to Neo4j")
    parser.add_argument("--keep-clones", action="store_true",
                        help="Don't delete cloned repos after mining")
    args = parser.parse_args()

    print("=" * 70)
    print("OPEN-SOURCE REPOSITORY MINER — TapeOut AI")
    print("Zero LLM API calls — linter-based classification")
    print("=" * 70)

    if args.list_repos:
        print(f"\n{'Repo':<45} {'Language':<15} Description")
        print("-" * 90)
        for repo, desc, lang in MINING_REPOS:
            print(f"  {repo:<43} {lang:<13} {desc}")
        return

    # Mine
    miner = OpenSourceMiner(
        clone_dir=args.clone_dir,
        max_commits=args.max_commits,
        repos=args.repos,
    )
    fixes = miner.mine_all()
    miner.print_summary()

    if not fixes:
        print("\nNo fixes found. Try increasing --max-commits or adding more repos.")
        return

    # Export JSON if requested
    if args.export_json:
        data = [asdict(f) for f in fixes]
        with open(args.export_json, 'w') as f:
            json.dump(data, f, indent=2, default=str)
        print(f"\nExported {len(data)} fixes to {args.export_json}")

    # Write to Neo4j
    if not args.no_write:
        print(f"\nWriting {len(fixes)} fixes to Neo4j...")
        writer = KGWriter()
        try:
            stats = writer.write_fixes(fixes, dry_run=args.dry_run)
            print(f"\nNeo4j write complete:")
            print(f"  GitHubFix nodes:    {stats['github_fixes']}")
            print(f"  ErrorPattern nodes: {stats['error_patterns']}")
            print(f"  Skipped:            {stats['skipped']}")
            print(f"  Errors:             {stats['errors']}")
        finally:
            writer.close()


if __name__ == "__main__":
    main()
