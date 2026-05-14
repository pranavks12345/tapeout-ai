"""
===============================================================================
HDL DIALECT DETECTOR — TapeOut AI

Classifies RTL source as Verilog-2001/2005 vs SystemVerilog (IEEE 1800)
based on which language features the source actually uses, not on file
extension. This drives parser routing and downstream tool selection.

Key principle: classification is content-based. A `.v` file using `logic`,
`typedef enum`, `'0`, `$bits`, etc. is SystemVerilog regardless of extension.
A `.sv` file using only Verilog-2001 constructs is treated as Verilog-2001.

References:
  - IEEE 1364-2005 (Verilog)
  - IEEE 1800-2017 (SystemVerilog)
"""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
import re
from typing import List, Optional, Set, Tuple


class HDLDialect(Enum):
    """Classified HDL dialect of an RTL source."""
    VERILOG_2001 = "verilog-2001"
    SYSTEMVERILOG = "systemverilog"
    UNKNOWN = "unknown"


# SystemVerilog-only features. Each entry: (feature_name, regex).
# Patterns match the feature in source code, not in comments — but we only
# strip line comments before matching to keep this simple. Block comments
# rarely contain SV keywords in practice.
#
# These are the features that distinguish SV from V2001 — i.e., V2001 parsers
# will fail or silently drop a file that uses any of them.
_SV_FEATURE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    # Type system additions (the biggest dialect divider)
    ("logic_type",     re.compile(r'\b(?:input|output|inout|var|wire|reg)?\s*\blogic\b|^\s*logic\s+', re.MULTILINE)),
    ("typedef",        re.compile(r'\btypedef\b')),
    ("enum_type",      re.compile(r'\benum\b\s*(?:logic|bit|int|integer|\[)')),
    ("struct_type",    re.compile(r'\bstruct\b\s*(?:packed|\{)')),
    ("union_type",     re.compile(r'\bunion\b\s*(?:packed|\{)')),
    ("interface",      re.compile(r'\binterface\b\s+\w+')),
    ("modport",        re.compile(r'\bmodport\b')),
    ("package",        re.compile(r'\bpackage\b\s+\w+\s*;')),

    # Always block specializations
    ("always_ff",      re.compile(r'\balways_ff\b')),
    ("always_comb",    re.compile(r'\balways_comb\b')),
    ("always_latch",   re.compile(r'\balways_latch\b')),

    # Bit-width literals: '0, '1, 'x, '{...}, '{ default: 0 }
    ("apostrophe_lit", re.compile(r"(?<![\w'])'\s*(?:[01xXzZ]|\{)")),

    # SV system functions
    ("dollar_bits",    re.compile(r'\$bits\s*\(')),
    ("dollar_clog2",   re.compile(r'\$clog2\s*\(')),
    ("dollar_size",    re.compile(r'\$size\s*\(')),

    # Assertions
    ("assert_property",re.compile(r'\bassert\s+property\b')),
    ("assume_property",re.compile(r'\bassume\s+property\b')),
    ("cover_property", re.compile(r'\bcover\s+property\b')),

    # Increment/decrement
    ("inc_dec_op",     re.compile(r'(?<![+\-=])(\+\+|--)(?![+\-=])')),

    # Procedural concurrent assertions / properties
    ("property_block", re.compile(r'\bproperty\s+\w+\s*[;\(]')),

    # SV case styles
    ("unique_case",    re.compile(r'\bunique\s+case\b|\bunique\s+if\b')),
    ("priority_case",  re.compile(r'\bpriority\s+case\b|\bpriority\s+if\b')),

    # Class / OOP
    ("class_decl",     re.compile(r'\bclass\s+\w+(?:\s+extends\s+\w+)?\s*;')),

    # Type-level operators
    ("foreach_loop",   re.compile(r'\bforeach\b')),
    ("inside_op",      re.compile(r'\binside\s*\{')),

    # Streaming / packed concatenation
    ("streaming_op",   re.compile(r'\{<<|>>\s*\{')),
]


# ─── B3B / B3C: unsafe-construct deny-list ────────────────────────────────────
# Constructs whose elaboration is either unsupported or *silently lossy* under
# at least one frontend. A match in _HARD_UNSAFE_SV_FEATURE_PATTERNS MUST always
# cause `formal_equivalence_check` to return ERROR — these are non-synthesizable
# or semantically risky regardless of frontend (the shape of false-EQUIVALENT
# failures in the B3 audit, R11/R13).
#
# Constructs in _SV2V_REQUIRED_FEATURE_PATTERNS are refused on the yosys-native
# `-sv` path (yosys silently flattens or fails to parse them — R02/R03) but are
# safe to elaborate via sv2v, which lowers them deterministically. The
# `_preelaborate_sv` step in shared/formal_equivalence.py routes these through
# the sv2v frontend when it is available, and refuses otherwise.
_HARD_UNSAFE_SV_FEATURE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    # R13 — non-synthesizable; silent ignore on one side is a false-EQUIVALENT
    # vector. sv2v itself does not produce synthesizable RTL for these.
    ("class_decl",     re.compile(r'\bclass\s+\w+(?:\s+extends\s+\w+)?\s*;')),
    ("foreach_loop",   re.compile(r'\bforeach\b')),

    # Streaming/packed concat — encoding choice may drift between frontends
    # and sv2v versions; refuse rather than risk semantic drift.
    ("streaming_op",   re.compile(r'\{<<|>>\s*\{')),
]

_SV2V_REQUIRED_FEATURE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    # R02 — interfaces silently flatten to empty `bus_if` with disconnected
    # `.data`/`.valid` wires under Yosys-native -sv. sv2v lowers them to
    # plain ports in a deterministic way.
    ("interface_decl", re.compile(r'\binterface\s+\w+')),
    ("modport_decl",   re.compile(r'\bmodport\b')),

    # R03 — Yosys-native cannot parse packages. sv2v inlines them as
    # localparams / typedefs deterministically.
    ("package_decl",   re.compile(r'\bpackage\s+\w+\s*;')),
    ("package_import", re.compile(r'\bimport\s+\w+\s*::')),
]


def hard_unsafe_sv_features(text: str) -> Set[str]:
    """B3C — Return the set of SystemVerilog constructs in `text` that are
    refused on EVERY frontend (yosys-native AND sv2v).

    These are the always-refuse cases. A non-empty return value must cause
    `formal_equivalence_check` to return ERROR — they are non-synthesizable
    or carry semantic drift across frontends.
    """
    if not text:
        return set()
    cleaned = _strip_line_comments(text)
    found = set()
    for name, pat in _HARD_UNSAFE_SV_FEATURE_PATTERNS:
        if pat.search(cleaned):
            found.add(name)
    return found


def sv2v_required_features(text: str) -> Set[str]:
    """B3C — Return the set of SystemVerilog constructs in `text` that are
    only safe to elaborate via sv2v (NOT via yosys-native `-sv`).

    `_preelaborate_sv` uses this to refuse a run when the chosen frontend is
    `yosys_sv` (or `auto` with sv2v unavailable) but the input uses one of
    these constructs. When the chosen frontend is `sv2v`, these constructs
    are allowed through.
    """
    if not text:
        return set()
    cleaned = _strip_line_comments(text)
    found = set()
    for name, pat in _SV2V_REQUIRED_FEATURE_PATTERNS:
        if pat.search(cleaned):
            found.add(name)
    return found


def unsafe_sv_features(text: str) -> Set[str]:
    """
    Return the set of SystemVerilog constructs in `text` that are NOT in the
    B3B yosys-native safe subset. Union of `hard_unsafe_sv_features` and
    `sv2v_required_features`. Kept for backward compat with B3B callers and
    for reporting on the yosys-native path.

    See docs/B3_SYSTEMVERILOG_AUDIT.md §8 for the rationale on each
    deny-listed construct.
    """
    return hard_unsafe_sv_features(text) | sv2v_required_features(text)


_INCLUDE_RE = re.compile(r"`\s*include\s+\"([^\"]+)\"")


def unresolved_includes(text: str, include_dirs: Optional[List[str]] = None) -> List[str]:
    """
    Return the list of ``include "..."` paths in `text` that cannot be
    resolved against `include_dirs` (or the current working directory if
    `include_dirs` is None). Used by the FEC engine to refuse runs with
    missing includes rather than silently letting them strip parameters
    or assertions (R10 in the B3 audit).
    """
    if not text:
        return []
    cleaned = _strip_line_comments(text)
    candidates = _INCLUDE_RE.findall(cleaned)
    if not candidates:
        return []
    search_paths = [Path(p) for p in (include_dirs or [])]
    search_paths.append(Path.cwd())
    unresolved = []
    for inc in candidates:
        inc_path = Path(inc)
        if inc_path.is_absolute() and inc_path.exists():
            continue
        if any((sp / inc).exists() for sp in search_paths):
            continue
        unresolved.append(inc)
    return unresolved


@dataclass
class DialectReport:
    """Result of dialect detection on an RTL source."""
    dialect: HDLDialect
    sv_features: Set[str] = field(default_factory=set)
    line_count: int = 0
    has_module_decl: bool = False
    file_extension: str = ""

    @property
    def is_systemverilog(self) -> bool:
        return self.dialect == HDLDialect.SYSTEMVERILOG

    @property
    def is_verilog2001(self) -> bool:
        return self.dialect == HDLDialect.VERILOG_2001


def _strip_line_comments(text: str) -> str:
    """Remove `// ...` line comments AND `/* ... */` block comments before
    regex feature matching. Block comments are now stripped because real
    Verilog (e.g. picorv32) carries `--` and `++` inside copyright headers
    and `$display` format strings; without stripping, those matched the
    `inc_dec_op` regex and incorrectly classified the file as SV. (B3B fix.)
    """
    no_block = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
    return re.sub(r'//[^\n]*', '', no_block)


# B3B — only these features trigger SV pre-elaboration in the FEC engine.
# The wider _SV_FEATURE_PATTERNS list above is still used for reporting (it's
# informative about what's in a file), but the *routing decision* uses this
# tighter set. Weak indicators (inc_dec_op, apostrophe_lit, dollar_bits, etc.)
# are too noisy to use as a routing trigger — picorv32.v matches `inc_dec_op`
# from its comment header alone.
STRONG_SV_FEATURES: Set[str] = {
    "logic_type",
    "typedef",
    "enum_type",
    "struct_type",
    "union_type",
    "interface",
    "modport",
    "package",
    "always_ff",
    "always_comb",
    "always_latch",
    "assert_property",
    "assume_property",
    "cover_property",
    "property_block",
    "unique_case",
    "priority_case",
    "class_decl",
    "foreach_loop",
    "streaming_op",
}


def strong_sv_features(text: str) -> Set[str]:
    """Subset of `sv_features_used(text)` restricted to STRONG_SV_FEATURES.
    Used by `shared.formal_equivalence._preelaborate_sv` to decide whether
    to engage the SV conversion path. Empty set → treat as V2001."""
    return sv_features_used(text) & STRONG_SV_FEATURES


def sv_features_used(text: str) -> Set[str]:
    """
    Return the set of SystemVerilog-only feature names found in the source.
    Empty set means the source is plain Verilog-2001/2005.
    """
    if not text:
        return set()
    cleaned = _strip_line_comments(text)
    found = set()
    for name, pat in _SV_FEATURE_PATTERNS:
        if pat.search(cleaned):
            found.add(name)
    return found


def detect_dialect(text: str, file_extension: str = "") -> DialectReport:
    """
    Classify the dialect of an RTL source by content.

    Decision rule:
      - Any SV-only feature found in source → SYSTEMVERILOG
      - Otherwise, if `module` keyword present → VERILOG_2001
      - Otherwise → UNKNOWN (no module declared, e.g., header file)

    File extension is informational only (recorded but does not drive the
    classification).
    """
    features = sv_features_used(text)
    has_module = bool(re.search(r'^\s*module\s+\w+', _strip_line_comments(text), re.MULTILINE))
    line_count = text.count('\n') + 1 if text else 0

    if features:
        dialect = HDLDialect.SYSTEMVERILOG
    elif has_module:
        dialect = HDLDialect.VERILOG_2001
    else:
        dialect = HDLDialect.UNKNOWN

    return DialectReport(
        dialect=dialect,
        sv_features=features,
        line_count=line_count,
        has_module_decl=has_module,
        file_extension=file_extension.lstrip('.'),
    )


def detect_dialect_file(path) -> DialectReport:
    """Detect dialect of a file on disk."""
    p = Path(path)
    try:
        text = p.read_text(errors="ignore")
    except Exception:
        return DialectReport(dialect=HDLDialect.UNKNOWN, file_extension=p.suffix)
    return detect_dialect(text, file_extension=p.suffix)
