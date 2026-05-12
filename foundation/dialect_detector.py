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
from typing import List, Set, Tuple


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
    """Remove `// ...` line comments. Keeps block comments (rare false positives)."""
    return re.sub(r'//[^\n]*', '', text)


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
