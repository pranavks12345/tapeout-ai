"""
===============================================================================
KNOWLEDGE GRAPH AUTO-UPDATER — TapeOut AI

Automatically writes successful healing results back to the Neo4j knowledge
graph. After every successful fix that passes validation (and optionally FEC),
the (buggy_code, fixed_code, error_type, strategy, confidence) tuple is
persisted so the KG learns from real pipeline runs.

Integration points:
  - Called from Stage 1 healer after validation passes
  - Called from Stage 3 optimizer after FEC passes
  - Called from Stage 4 PD healer after layout fix succeeds

Data flow:
  Pipeline run → Fix succeeds → auto_updater.record_fix() → Neo4j

Features:
  - Deduplication: same error pattern won't be written twice
  - Confidence tracking: records which strategy succeeded
  - Success rate: increments counters on existing patterns if seen before
  - Non-blocking: failures to write are logged but don't break the pipeline
  - Batched mode: can buffer writes and flush periodically

Node types written:
  - PipelineFix: raw fix record with full before/after code
  - ErrorPattern: promoted to ErrorPattern if confidence >= threshold

Usage:
    from kg.auto_updater import KGAutoUpdater

    updater = KGAutoUpdater()
    updater.record_fix(
        original_code=buggy_code,
        fixed_code=healed_code,
        error_type="BLKSEQ",
        error_message="Blocking assignment in sequential block",
        fix_strategy="kg_pattern",
        tool="iverilog",
        confidence=0.95,
        fec_verified=True,
    )
    updater.close()

Author: TapeOut AI
===============================================================================
"""

import hashlib
import logging
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger("tapeout_ai.kg.auto_updater")


# =============================================================================
# DATA MODEL
# =============================================================================

@dataclass
class FixRecord:
    """A single fix record to be written to the KG."""
    original_code: str
    fixed_code: str
    error_type: str
    error_message: str
    fix_strategy: str
    tool: str
    confidence: float
    fec_verified: bool = False
    stage: str = "stage1"
    module_name: str = ""
    file_path: str = ""
    iteration: int = 0
    reasoning: str = ""
    timestamp: str = ""
    hash: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()
        if not self.hash:
            # Hash on error content, not fix — so we can track multiple fixes for same bug
            self.hash = hashlib.md5(
                f"{self.error_type}:{self.error_message}:{self.original_code[:500]}".encode()
            ).hexdigest()[:12]


@dataclass
class FECFailureRecord:
    """
    A formal-equivalence-check failure: an attempted fix or optimization
    that the FEC proved changes design behavior. These are stored as
    negative training signal — the healer should learn to avoid them.
    """
    original_code: str          # The known-good design (gold)
    attempted_code: str         # The fix/optimization that broke equivalence (gate)
    transformation: str         # What was attempted: "healing", "power_opt", "area_opt"
    error_type: str             # Original error type (if from healing) or opt technique
    error_message: str          # Original error or opt description
    counterexample: str         # Stringified counterexample from FEC
    yosys_log_excerpt: str      # First 2KB of Yosys log for debugging
    iteration: int              # Which healing/opt iteration produced this
    stage: str                  # "stage1" / "stage3"
    module_name: str = ""
    file_path: str = ""
    fec_method: str = ""        # "equiv_flow" / "miter_sat"
    fec_runtime_s: float = 0.0
    timestamp: str = ""
    hash: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.utcnow().isoformat()
        if not self.hash:
            self.hash = hashlib.md5(
                f"FEC_FAIL:{self.transformation}:{self.error_type}:"
                f"{self.original_code[:300]}:{self.attempted_code[:300]}".encode()
            ).hexdigest()[:12]


# =============================================================================
# AUTO-UPDATER
# =============================================================================

class KGAutoUpdater:
    """
    Non-blocking auto-updater that writes successful fixes to Neo4j.

    Thread-safe: can be used from async/threaded pipeline stages.
    Fail-safe: write failures are logged but never raise.
    """

    # Minimum confidence to promote a fix to an ErrorPattern node
    PROMOTION_THRESHOLD = 0.70

    # Minimum before/after code length to be worth storing
    MIN_CODE_LENGTH = 30

    # Max code size to store (prevent bloating KG with huge files)
    MAX_CODE_LENGTH = 15000

    def __init__(self, enabled: bool = True, batch_size: int = 1):
        """
        Args:
            enabled: Set False to disable KG writes (e.g., in tests)
            batch_size: Buffer this many records before flushing
                        (1 = immediate write, >1 = batched)
        """
        self.enabled = enabled
        self.batch_size = batch_size
        self._buffer: List[FixRecord] = []
        self._lock = threading.Lock()
        self._driver = None
        self._stats = {
            "recorded": 0,
            "promoted": 0,
            "deduplicated": 0,
            "failed": 0,
            "skipped": 0,
        }

    def _get_driver(self):
        """Lazy-initialize Neo4j driver (only on first write)."""
        if self._driver is None:
            try:
                from dotenv import load_dotenv
                load_dotenv()
                from neo4j import GraphDatabase
                self._driver = GraphDatabase.driver(
                    os.environ.get('NEO4J_URI',
                                   'neo4j+s://e2321ce5.databases.neo4j.io'),
                    auth=(os.environ.get('NEO4J_USER', 'neo4j'),
                          os.environ.get('NEO4J_PASSWORD')),
                )
            except Exception as e:
                logger.warning(f"KG auto-updater: could not connect to Neo4j: {e}")
                self.enabled = False
        return self._driver

    def close(self):
        """Flush buffer and close connection."""
        self.flush()
        if self._driver:
            try:
                self._driver.close()
            except Exception:
                pass
            self._driver = None

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    def record_fix(
        self,
        original_code: str,
        fixed_code: str,
        error_type: str,
        error_message: str,
        fix_strategy: str = "unknown",
        tool: str = "iverilog",
        confidence: float = 0.8,
        fec_verified: bool = False,
        stage: str = "stage1",
        module_name: str = "",
        file_path: str = "",
        iteration: int = 0,
        reasoning: str = "",
    ) -> bool:
        """
        Record a successful fix to the KG.

        Called by the healing agent after a fix passes validation.
        Thread-safe and non-blocking — failures are logged, not raised.

        Args:
            original_code: The buggy Verilog before the fix
            fixed_code: The corrected Verilog after the fix
            error_type: Classified error type (BLKSEQ, LATCH, etc.)
            error_message: The error message from iverilog/verilator
            fix_strategy: Which strategy succeeded (direct, kg_pattern, etc.)
            tool: Which tool reported the error (iverilog, verilator, yosys)
            confidence: Confidence level of the fix (0.0-1.0)
            fec_verified: Whether the fix passed Formal Equivalence Checking
            stage: Pipeline stage (stage1, stage3, stage4)
            module_name: Name of the Verilog module
            file_path: Path to the Verilog file
            iteration: Which healing iteration succeeded
            reasoning: The AI's reasoning for the fix

        Returns:
            True if the record was accepted (may still be buffered)
        """
        if not self.enabled:
            return False

        # Validate inputs
        if not original_code or not fixed_code:
            self._stats["skipped"] += 1
            return False

        if len(original_code.strip()) < self.MIN_CODE_LENGTH:
            self._stats["skipped"] += 1
            return False

        if original_code.strip() == fixed_code.strip():
            self._stats["skipped"] += 1
            return False

        record = FixRecord(
            original_code=original_code[:self.MAX_CODE_LENGTH],
            fixed_code=fixed_code[:self.MAX_CODE_LENGTH],
            error_type=error_type or "UNKNOWN",
            error_message=(error_message or "")[:500],
            fix_strategy=fix_strategy,
            tool=tool,
            confidence=confidence,
            fec_verified=fec_verified,
            stage=stage,
            module_name=module_name,
            file_path=file_path,
            iteration=iteration,
            reasoning=(reasoning or "")[:1000],
        )

        with self._lock:
            self._buffer.append(record)
            if len(self._buffer) >= self.batch_size:
                self._flush_locked()

        return True

    def record_fec_failure(
        self,
        original_code: str,
        attempted_code: str,
        transformation: str,
        error_type: str = "UNKNOWN",
        error_message: str = "",
        counterexample: str = "",
        yosys_log: str = "",
        iteration: int = 0,
        stage: str = "stage1",
        module_name: str = "",
        file_path: str = "",
        fec_method: str = "",
        fec_runtime_s: float = 0.0,
    ) -> bool:
        """
        Record a formal-equivalence failure to the KG as negative training signal.

        Called when FEC proves an attempted fix or optimization changed
        design behavior. The (original, attempted, counterexample) tuple
        becomes a labeled failure case that the reasoner can use to avoid
        the same mistake on similar designs.

        Args:
            original_code: The known-good design (gold side of FEC)
            attempted_code: The fix/optimization that broke equivalence (gate)
            transformation: "healing" / "power_opt" / "area_opt"
            error_type: Error type being healed, or optimization technique
            error_message: Original error description
            counterexample: Stringified counterexample from FECResult.counterexample
            yosys_log: Yosys output (truncated to 2KB)
            iteration: Which iteration produced this
            stage: Pipeline stage that triggered FEC
            fec_method: "equiv_flow" or "miter_sat"
            fec_runtime_s: How long FEC took

        Returns:
            True if record was accepted
        """
        if not self.enabled:
            return False

        if not original_code or not attempted_code:
            self._stats.setdefault("fec_failures_skipped", 0)
            self._stats["fec_failures_skipped"] += 1
            return False

        if original_code.strip() == attempted_code.strip():
            return False

        record = FECFailureRecord(
            original_code=original_code[:self.MAX_CODE_LENGTH],
            attempted_code=attempted_code[:self.MAX_CODE_LENGTH],
            transformation=transformation,
            error_type=error_type or "UNKNOWN",
            error_message=(error_message or "")[:500],
            counterexample=(counterexample or "")[:2000],
            yosys_log_excerpt=(yosys_log or "")[:2000],
            iteration=iteration,
            stage=stage,
            module_name=module_name,
            file_path=file_path,
            fec_method=fec_method,
            fec_runtime_s=fec_runtime_s,
        )

        # Failures are written immediately (don't go through batch buffer)
        driver = self._get_driver()
        if not driver:
            self._stats.setdefault("fec_failures_failed", 0)
            self._stats["fec_failures_failed"] += 1
            return False

        try:
            with driver.session() as session:
                self._write_fec_failure(session, record)
            self._stats.setdefault("fec_failures_recorded", 0)
            self._stats["fec_failures_recorded"] += 1
            return True
        except Exception as e:
            logger.warning(f"KG FEC failure write failed: {e}")
            self._stats.setdefault("fec_failures_failed", 0)
            self._stats["fec_failures_failed"] += 1
            return False

    def _write_fec_failure(self, session, record: FECFailureRecord):
        """Write a single FEC failure record to Neo4j."""
        session.run(
            """
            MERGE (ff:FECFailure {hash: $hash})
            ON CREATE SET
                ff.original_code     = $original_code,
                ff.attempted_code    = $attempted_code,
                ff.transformation    = $transformation,
                ff.error_type        = $error_type,
                ff.error_message     = $error_message,
                ff.counterexample    = $counterexample,
                ff.yosys_log_excerpt = $yosys_log_excerpt,
                ff.iteration         = $iteration,
                ff.stage             = $stage,
                ff.module_name       = $module_name,
                ff.file_path         = $file_path,
                ff.fec_method        = $fec_method,
                ff.fec_runtime_s     = $fec_runtime_s,
                ff.occurrence_count  = 1,
                ff.created_at        = datetime(),
                ff.source            = 'pipeline_fec_failure'
            ON MATCH SET
                ff.occurrence_count  = ff.occurrence_count + 1,
                ff.last_seen_at      = datetime()
            """,
            hash=record.hash,
            original_code=record.original_code,
            attempted_code=record.attempted_code,
            transformation=record.transformation,
            error_type=record.error_type,
            error_message=record.error_message,
            counterexample=record.counterexample,
            yosys_log_excerpt=record.yosys_log_excerpt,
            iteration=record.iteration,
            stage=record.stage,
            module_name=record.module_name,
            file_path=record.file_path,
            fec_method=record.fec_method,
            fec_runtime_s=record.fec_runtime_s,
        )

        # Link to ErrorType hub if not unknown
        if record.error_type and record.error_type != "UNKNOWN":
            session.run(
                """
                MATCH (ff:FECFailure {hash: $hash})
                WHERE NOT (ff)-[:FAILED_ON_TYPE]->()
                MERGE (et:ErrorType {name: $error_type})
                ON CREATE SET et.created_at = datetime()
                CREATE (ff)-[:FAILED_ON_TYPE]->(et)
                """,
                hash=record.hash, error_type=record.error_type,
            )

        # Link to Source hub
        session.run(
            """
            MERGE (s:Source {name: 'pipeline_fec_failure'})
            ON CREATE SET s.type = 'automated', s.created_at = datetime()
            WITH s
            MATCH (ff:FECFailure {hash: $hash})
            WHERE NOT (ff)-[:FROM_SOURCE]->()
            CREATE (ff)-[:FROM_SOURCE]->(s)
            """,
            hash=record.hash,
        )

    def flush(self):
        """Flush any buffered records to Neo4j."""
        with self._lock:
            self._flush_locked()

    def get_stats(self) -> Dict:
        """Return current stats."""
        return dict(self._stats)

    # =========================================================================
    # INTERNAL
    # =========================================================================

    def _flush_locked(self):
        """Flush buffer — must be called with self._lock held."""
        if not self._buffer:
            return

        records = list(self._buffer)
        self._buffer.clear()

        driver = self._get_driver()
        if not driver:
            self._stats["failed"] += len(records)
            return

        try:
            with driver.session() as session:
                for record in records:
                    self._write_record(session, record)
        except Exception as e:
            logger.warning(f"KG auto-updater flush failed: {e}")
            self._stats["failed"] += len(records)

    def _write_record(self, session, record: FixRecord):
        """Write a single fix record to Neo4j."""
        try:
            # 1. Write PipelineFix node (always — raw audit trail)
            result = session.run("""
                MERGE (pf:PipelineFix {hash: $hash})
                ON CREATE SET
                    pf.original_code   = $original_code,
                    pf.fixed_code      = $fixed_code,
                    pf.error_type      = $error_type,
                    pf.error_message   = $error_message,
                    pf.fix_strategy    = $fix_strategy,
                    pf.tool            = $tool,
                    pf.confidence      = $confidence,
                    pf.fec_verified    = $fec_verified,
                    pf.stage           = $stage,
                    pf.module_name     = $module_name,
                    pf.file_path       = $file_path,
                    pf.iteration       = $iteration,
                    pf.reasoning       = $reasoning,
                    pf.success_count   = 1,
                    pf.created_at      = datetime(),
                    pf.source          = 'pipeline_auto'
                ON MATCH SET
                    pf.success_count   = pf.success_count + 1,
                    pf.confidence      = CASE WHEN $confidence > pf.confidence
                                              THEN $confidence
                                              ELSE pf.confidence END,
                    pf.fec_verified    = CASE WHEN $fec_verified
                                              THEN true
                                              ELSE pf.fec_verified END,
                    pf.last_seen_at    = datetime()
                RETURN
                    CASE WHEN pf.success_count = 1 THEN 'created'
                         ELSE 'incremented'
                    END AS action,
                    pf.success_count AS count
            """,
                hash=record.hash,
                original_code=record.original_code,
                fixed_code=record.fixed_code,
                error_type=record.error_type,
                error_message=record.error_message,
                fix_strategy=record.fix_strategy,
                tool=record.tool,
                confidence=record.confidence,
                fec_verified=record.fec_verified,
                stage=record.stage,
                module_name=record.module_name,
                file_path=record.file_path,
                iteration=record.iteration,
                reasoning=record.reasoning,
            )

            r = result.single()
            action = r["action"] if r else "unknown"
            count = r["count"] if r else 0

            if action == "incremented":
                self._stats["deduplicated"] += 1
            else:
                self._stats["recorded"] += 1

            # 2. Promote to ErrorPattern if high confidence
            if (record.confidence >= self.PROMOTION_THRESHOLD
                    and record.error_type != "UNKNOWN"):
                self._promote_to_pattern(session, record)

            # 3. Link to existing hub nodes
            self._link_fix_node(session, record)

            logger.debug(
                f"KG auto-update: {action} {record.error_type} fix "
                f"(strategy={record.fix_strategy}, conf={record.confidence:.2f}, "
                f"fec={record.fec_verified})"
            )

        except Exception as e:
            self._stats["failed"] += 1
            logger.debug(f"KG auto-update write failed: {e}")

    def _promote_to_pattern(self, session, record: FixRecord):
        """
        Promote a pipeline fix to a full ErrorPattern node.
        This makes the fix discoverable by the healer's KG queries.
        """
        error_id = f"PIPELINE_{record.hash.upper()}"

        # Build description from strategy + reasoning
        desc = f"Auto-learned from pipeline ({record.stage}): {record.fix_strategy}"
        if record.reasoning:
            desc += f" — {record.reasoning[:200]}"

        try:
            session.run("""
                MERGE (e:ErrorPattern {error_id: $error_id})
                ON CREATE SET
                    e.error_type         = $error_type,
                    e.tool               = $tool,
                    e.error_regex        = '',
                    e.error_message      = $error_message,
                    e.description        = $description,
                    e.fix_description    = $description,
                    e.fix_example_before = $before_code,
                    e.fix_example_after  = $after_code,
                    e.source             = 'pipeline_auto',
                    e.confidence         = $confidence,
                    e.frequency          = 1,
                    e.tags               = [$error_type, 'auto_learned', $stage, $strategy],
                    e.severity           = 'error',
                    e.category           = 'pipeline_learned',
                    e.hash               = $hash,
                    e.fec_verified       = $fec_verified,
                    e.fix_strategy       = $strategy,
                    e.pipeline_stage     = $stage,
                    e.classification_pass = -1,
                    e.fix_generation_pass = -1,
                    e.created_at         = datetime(),
                    e.seeder_version     = 'auto_v1'
                ON MATCH SET
                    e.frequency          = e.frequency + 1,
                    e.confidence         = CASE WHEN $confidence > e.confidence
                                                THEN $confidence
                                                ELSE e.confidence END,
                    e.fec_verified       = CASE WHEN $fec_verified
                                                THEN true
                                                ELSE e.fec_verified END,
                    e.updated_at         = datetime()
            """,
                error_id=error_id,
                error_type=record.error_type,
                tool=record.tool,
                error_message=record.error_message,
                description=desc[:500],
                before_code=record.original_code,
                after_code=record.fixed_code,
                confidence=record.confidence,
                fec_verified=record.fec_verified,
                strategy=record.fix_strategy,
                stage=record.stage,
                hash=record.hash,
            )
            self._stats["promoted"] += 1
        except Exception as e:
            logger.debug(f"KG auto-update promotion failed: {e}")

    def _link_fix_node(self, session, record: FixRecord):
        """Link PipelineFix node to existing hub nodes."""
        try:
            # Link to ErrorType hub
            session.run("""
                MATCH (pf:PipelineFix {hash: $hash})
                WHERE NOT (pf)-[:FIXES_TYPE]->()
                MERGE (et:ErrorType {name: $error_type})
                ON CREATE SET et.created_at = datetime()
                CREATE (pf)-[:FIXES_TYPE]->(et)
            """, hash=record.hash, error_type=record.error_type)

            # Link promoted ErrorPattern to ErrorType
            error_id = f"PIPELINE_{record.hash.upper()}"
            session.run("""
                MATCH (e:ErrorPattern {error_id: $error_id})
                WHERE NOT (e)-[:IS_TYPE]->()
                MATCH (et:ErrorType {name: $error_type})
                CREATE (e)-[:IS_TYPE]->(et)
            """, error_id=error_id, error_type=record.error_type)

            # Link to Source hub
            session.run("""
                MERGE (s:Source {name: 'pipeline_auto'})
                ON CREATE SET s.type = 'automated', s.created_at = datetime()
                WITH s
                MATCH (pf:PipelineFix {hash: $hash})
                WHERE NOT (pf)-[:FROM_SOURCE]->()
                CREATE (pf)-[:FROM_SOURCE]->(s)
            """, hash=record.hash)

            # Link to reference seed patterns (if same error type exists)
            session.run("""
                MATCH (e:ErrorPattern {error_id: $error_id})
                WHERE NOT (e)-[:REFERENCE_PATTERN]->()
                MATCH (seed:ErrorPattern)
                WHERE seed.source = 'deterministic_seed'
                  AND seed.error_type = $error_type
                WITH e, seed LIMIT 3
                CREATE (e)-[:REFERENCE_PATTERN]->(seed)
            """, error_id=error_id, error_type=record.error_type)

        except Exception as e:
            logger.debug(f"KG auto-update linking failed: {e}")


# =============================================================================
# SINGLETON FOR PIPELINE USE
# =============================================================================

_global_updater: Optional[KGAutoUpdater] = None
_global_lock = threading.Lock()


def get_auto_updater(enabled: bool = True) -> KGAutoUpdater:
    """Get or create the global KGAutoUpdater singleton."""
    global _global_updater
    with _global_lock:
        if _global_updater is None:
            _global_updater = KGAutoUpdater(enabled=enabled)
        return _global_updater


def record_successful_fix(
    original_code: str,
    fixed_code: str,
    error_type: str,
    error_message: str,
    fix_strategy: str = "unknown",
    tool: str = "iverilog",
    confidence: float = 0.8,
    fec_verified: bool = False,
    stage: str = "stage1",
    module_name: str = "",
    file_path: str = "",
    iteration: int = 0,
    reasoning: str = "",
) -> bool:
    """
    Convenience function — records a fix using the global singleton.

    This is the ONE function that pipeline stages should call after
    a successful fix. It's non-blocking and fail-safe.

    Example:
        from kg.auto_updater import record_successful_fix

        if healing_result.success:
            record_successful_fix(
                original_code=original,
                fixed_code=healing_result.healed_code,
                error_type="BLKSEQ",
                error_message="Blocking assignment in sequential block",
                fix_strategy=healing_result.healing_strategy.value,
                confidence=healing_result.confidence,
            )
    """
    try:
        updater = get_auto_updater()
        return updater.record_fix(
            original_code=original_code,
            fixed_code=fixed_code,
            error_type=error_type,
            error_message=error_message,
            fix_strategy=fix_strategy,
            tool=tool,
            confidence=confidence,
            fec_verified=fec_verified,
            stage=stage,
            module_name=module_name,
            file_path=file_path,
            iteration=iteration,
            reasoning=reasoning,
        )
    except Exception as e:
        logger.debug(f"record_successful_fix failed: {e}")
        return False


def record_fec_failure(
    original_code: str,
    attempted_code: str,
    transformation: str,
    error_type: str = "UNKNOWN",
    error_message: str = "",
    counterexample: str = "",
    yosys_log: str = "",
    iteration: int = 0,
    stage: str = "stage1",
    module_name: str = "",
    file_path: str = "",
    fec_method: str = "",
    fec_runtime_s: float = 0.0,
) -> bool:
    """
    Convenience function — records a FEC failure using the global singleton.

    This is the ONE function callers should use to log a FEC failure.
    Every formal failure becomes future training signal in the KG.

    Example:
        from kg.auto_updater import record_fec_failure

        if fec_result.status == FECStatus.NOT_EQUIVALENT:
            record_fec_failure(
                original_code=original,
                attempted_code=optimized,
                transformation="power_opt",
                error_type="fsm_reencoding",
                counterexample=str(fec_result.counterexample),
                yosys_log=fec_result.yosys_log,
                fec_method=fec_result.method.value,
                fec_runtime_s=fec_result.runtime_seconds,
            )
    """
    try:
        updater = get_auto_updater()
        return updater.record_fec_failure(
            original_code=original_code,
            attempted_code=attempted_code,
            transformation=transformation,
            error_type=error_type,
            error_message=error_message,
            counterexample=counterexample,
            yosys_log=yosys_log,
            iteration=iteration,
            stage=stage,
            module_name=module_name,
            file_path=file_path,
            fec_method=fec_method,
            fec_runtime_s=fec_runtime_s,
        )
    except Exception as e:
        logger.debug(f"record_fec_failure failed: {e}")
        return False


def shutdown_auto_updater():
    """Flush and close the global updater. Call at pipeline shutdown."""
    global _global_updater
    with _global_lock:
        if _global_updater:
            _global_updater.close()
            _global_updater = None
