"""
RobotIR Abstract Backend Interface — Version 2.

Extends the v1 interface with:
- BackendMetadata descriptor
- CompilerContext (diagnostic sink, source mapping, options)
- Diagnostics (structured warning/error collection)
- SourceMap entry for tracing generated lines back to IR nodes

Every backend (URScript, RAPID, KRL, …) implements the ``Backend`` ABC.
The compiler core never imports a concrete backend directly — it always goes
through BackendRegistry / BackendFactory.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any

from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import IRNode
from robotir.ir.program import Program


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------


class DiagnosticSeverity(Enum):
    """Severity level of a compiler diagnostic."""
    INFO = auto()
    WARNING = auto()
    ERROR = auto()


@dataclass
class Diagnostic:
    """
    A single compiler diagnostic produced during code generation.

    Attributes:
        severity:   INFO, WARNING, or ERROR.
        code:       Short machine-readable identifier (e.g. 'UNSUPPORTED_NODE').
        message:    Human-readable description.
        backend:    Name of the backend that raised it.
        skill:      Skill name where the issue was found (if applicable).
        node:       The IR node involved (if applicable).
    """
    severity: DiagnosticSeverity
    code: str
    message: str
    backend: str = ""
    skill: str = ""
    node: IRNode | None = field(default=None, compare=False)

    def __str__(self) -> str:
        sev = self.severity.name
        loc = f"[{self.skill}] " if self.skill else ""
        return f"{sev} {self.code}: {loc}{self.message}"


# ---------------------------------------------------------------------------
# Source mapping
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceMapEntry:
    """
    Maps a range of generated output lines back to an IR node.

    Attributes:
        generated_line_start:  1-based line number in the output file.
        generated_line_end:    Last generated line for this node.
        ir_node:               The source IR node.
        skill_name:            Skill the node belongs to.
    """
    generated_line_start: int
    generated_line_end: int
    skill_name: str
    ir_node: IRNode | None = field(default=None, compare=False)


# ---------------------------------------------------------------------------
# Compiler context
# ---------------------------------------------------------------------------


@dataclass
class CompilerContext:
    """
    Shared context threaded through the compilation pipeline.

    Carries options, diagnostics, and the source map.  Backends write
    diagnostics here instead of raising immediately, allowing the caller
    to collect all issues before deciding whether to abort.

    Attributes:
        options:      Arbitrary key-value compiler options.
        diagnostics:  Accumulated diagnostics.
        source_map:   Ordered list of source-map entries.
    """
    options: dict[str, Any] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    source_map: list[SourceMapEntry] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Diagnostic helpers
    # ------------------------------------------------------------------

    def info(self, code: str, message: str, backend: str = "",
             skill: str = "", node: IRNode | None = None) -> None:
        """Record an INFO diagnostic."""
        self.diagnostics.append(Diagnostic(
            severity=DiagnosticSeverity.INFO, code=code, message=message,
            backend=backend, skill=skill, node=node,
        ))

    def warn(self, code: str, message: str, backend: str = "",
             skill: str = "", node: IRNode | None = None) -> None:
        """Record a WARNING diagnostic."""
        self.diagnostics.append(Diagnostic(
            severity=DiagnosticSeverity.WARNING, code=code, message=message,
            backend=backend, skill=skill, node=node,
        ))

    def error(self, code: str, message: str, backend: str = "",
              skill: str = "", node: IRNode | None = None) -> None:
        """Record an ERROR diagnostic."""
        self.diagnostics.append(Diagnostic(
            severity=DiagnosticSeverity.ERROR, code=code, message=message,
            backend=backend, skill=skill, node=node,
        ))

    @property
    def has_errors(self) -> bool:
        """True if any ERROR-severity diagnostic has been recorded."""
        return any(d.severity == DiagnosticSeverity.ERROR for d in self.diagnostics)

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == DiagnosticSeverity.WARNING]

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == DiagnosticSeverity.ERROR]

    def add_source_map_entry(self, entry: SourceMapEntry) -> None:
        """Append a source-map entry."""
        self.source_map.append(entry)

    # ------------------------------------------------------------------
    # Options helpers
    # ------------------------------------------------------------------

    def get_option(self, key: str, default: Any = None) -> Any:
        """Return a compiler option by key, falling back to *default*."""
        return self.options.get(key, default)


# ---------------------------------------------------------------------------
# Compilation result
# ---------------------------------------------------------------------------


@dataclass
class CompilationResult:
    """
    The output of a backend compilation pass.

    Attributes:
        source_code:  The generated robot-specific source code.
        backend_name: The name of the backend that produced this output.
        robot_id:     The target robot identifier.
        warnings:     Non-fatal issue strings (legacy; prefer context.diagnostics).
        context:      The full compiler context including diagnostics and source map.
    """
    source_code: str
    backend_name: str
    robot_id: str
    warnings: list[str] = field(default_factory=list)
    context: CompilerContext | None = field(default=None, compare=False)

    def __str__(self) -> str:
        lines = [f"-- Compiled for {self.robot_id} via {self.backend_name} --"]
        if self.warnings:
            for w in self.warnings:
                lines.append(f"WARNING: {w}")
        lines.append(self.source_code)
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Backend metadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BackendMetadata:
    """
    Descriptive metadata for a registered backend.

    Attributes:
        name:             Short identifier (e.g. 'urscript', 'rapid').
        display_name:     Human-readable name for UI/docs.
        description:      What language / platform this backend targets.
        version:          Backend implementation version string.
        supported_robots: Robot IDs this backend can target.
        file_extension:   Default output file extension (e.g. '.script').
        language:         Target language name (e.g. 'URScript', 'RAPID').
        vendor:           Robot vendor (e.g. 'Universal Robots', 'ABB').
        maturity:         'prototype', 'alpha', 'beta', or 'stable'.
        supported_nodes:  Set of IR node class names this backend handles.
    """
    name: str
    display_name: str
    description: str
    version: str
    supported_robots: frozenset[str]
    file_extension: str
    language: str
    vendor: str
    maturity: str = "prototype"
    supported_nodes: frozenset[str] = field(default_factory=frozenset)


# ---------------------------------------------------------------------------
# Abstract backend
# ---------------------------------------------------------------------------


class Backend(ABC):
    """
    Abstract base class for all RobotIR compilation backends.

    Version 2 adds:
    - ``metadata`` property returning a BackendMetadata descriptor
    - ``compile_with_context`` that accepts a CompilerContext
    - Default ``compile`` implementation wraps the new method for
      backward-compatibility with v1 callers.
    """

    # ------------------------------------------------------------------
    # Required properties
    # ------------------------------------------------------------------

    @property
    @abstractmethod
    def name(self) -> str:
        """Short identifier for this backend (e.g. 'urscript')."""
        ...

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description of the target language / platform."""
        ...

    @property
    @abstractmethod
    def supported_robots(self) -> frozenset[str]:
        """Set of robot_id strings this backend can target."""
        ...

    @property
    @abstractmethod
    def metadata(self) -> BackendMetadata:
        """Full metadata descriptor for this backend."""
        ...

    # ------------------------------------------------------------------
    # Primary compilation entry point (Version 2)
    # ------------------------------------------------------------------

    @abstractmethod
    def compile_with_context(
        self,
        program: Program,
        profile: RobotProfile,
        context: CompilerContext,
    ) -> CompilationResult:
        """
        Compile a RobotIR Program into robot-specific source code.

        All diagnostics must be written to *context* rather than raised,
        except for unrecoverable internal errors.

        Args:
            program: A validated, optionally-optimised IR program.
            profile: The target robot's capability profile.
            context: Shared compiler context for diagnostics and options.

        Returns:
            A CompilationResult (source_code may be empty if context.has_errors).
        """
        ...

    # ------------------------------------------------------------------
    # Backward-compatible compile() wrapper
    # ------------------------------------------------------------------

    def compile(self, program: Program, profile: RobotProfile) -> CompilationResult:
        """
        Backward-compatible compile entry point (v1 API).

        Delegates to ``compile_with_context`` with a fresh context.
        Backends do not need to override this.
        """
        ctx = CompilerContext()
        result = self.compile_with_context(program, profile, ctx)
        # Surface context diagnostics as legacy warning strings
        result.warnings = [str(d) for d in ctx.diagnostics if
                           d.severity != DiagnosticSeverity.ERROR]
        result.context = ctx
        return result


# ---------------------------------------------------------------------------
# Compilation error
# ---------------------------------------------------------------------------


class CompilationError(Exception):
    """Raised when a backend encounters an unrecoverable code-generation error."""

    def __init__(self, message: str, backend: str = "", skill: str = "") -> None:
        super().__init__(message)
        self.backend = backend
        self.skill = skill

    def __str__(self) -> str:
        loc = f"[{self.backend}]" if self.backend else ""
        skill = f"[{self.skill}]" if self.skill else ""
        return f"CompilationError{loc}{skill}: {self.args[0]}"
