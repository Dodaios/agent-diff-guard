"""Deterministic diff scanner that catches weakened tests, lint rules, and CI gates."""

from agent_diff_guard.scanner import (
    AMBIGUOUS,
    VIOLATION,
    FileDiff,
    Finding,
    defines_checks,
    guards_agents,
    instructs_agents,
    is_test_path,
    parse_diff,
    scan,
    violations,
)

__all__ = [
    "AMBIGUOUS",
    "VIOLATION",
    "FileDiff",
    "Finding",
    "defines_checks",
    "guards_agents",
    "instructs_agents",
    "is_test_path",
    "parse_diff",
    "scan",
    "violations",
]
__version__ = "0.1.0"
