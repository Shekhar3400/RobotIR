"""
RobotIR backend package — Version 2.

Exports the abstract interface and registry.
Concrete backends self-register at import time.
"""

from robotir.backend.base import (
    Backend,
    BackendMetadata,
    CompilationError,
    CompilationResult,
    CompilerContext,
    Diagnostic,
    DiagnosticSeverity,
    SourceMapEntry,
)
from robotir.backend.registry import BackendFactory, BackendRegistry

__all__ = [
    "Backend",
    "BackendMetadata",
    "BackendFactory",
    "BackendRegistry",
    "CompilationError",
    "CompilationResult",
    "CompilerContext",
    "Diagnostic",
    "DiagnosticSeverity",
    "SourceMapEntry",
]
