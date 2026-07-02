"""
RobotIR Professional Diagnostics Engine — Version 3.

Inspired by Rust, Clang, and GCC.  Every diagnostic carries:
  - Unique error code (RIR-prefixed)
  - Severity (ERROR / WARNING / INFO / HINT)
  - Skill context
  - Source snippet (file, line, text)
  - Human-readable message
  - Suggestion for the fix
  - Category (analysis, safety, workspace, capability, optimizer)

Error code ranges:
  RIR1xxx  Parser
  RIR2xxx  Validator (existing)
  RIR3xxx  Safety Verifier
  RIR4xxx  Static Analyzer
  RIR5xxx  Workspace Analyzer
  RIR6xxx  Capability Inference
  RIR7xxx  Optimizer
  RIR9xxx  Internal
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Iterator


class DiagnosticSeverity(Enum):
    """Severity level."""
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"
    HINT = "HINT"


class DiagnosticCode(Enum):
    """
    Catalogue of all RobotIR diagnostic codes.

    Naming: <category>_<short_description>
    Value:  "RIR<number>"
    """
    # ---- Safety (RIR3xxx) ----
    SAFETY_PAYLOAD_EXCEEDED        = "RIR3001"
    SAFETY_SPEED_EXCEEDED          = "RIR3002"
    SAFETY_ACCEL_EXCEEDED          = "RIR3003"
    SAFETY_WORKSPACE_EXCEEDED      = "RIR3004"
    SAFETY_MISSING_ESTOP           = "RIR3005"
    SAFETY_UNSAFE_DIGITAL_OUTPUT   = "RIR3006"
    SAFETY_UNSAFE_MOTION_ORDER     = "RIR3007"
    SAFETY_MOVEL_AFTER_RELEASE     = "RIR3008"
    SAFETY_INVALID_FORCE           = "RIR3009"
    SAFETY_UNSAFE_TOOL             = "RIR3010"

    # ---- Static Analysis (RIR4xxx) ----
    ANALYSIS_UNDEFINED_VARIABLE    = "RIR4001"
    ANALYSIS_DUPLICATE_VARIABLE    = "RIR4002"
    ANALYSIS_UNUSED_VARIABLE       = "RIR4003"
    ANALYSIS_DEAD_SKILL            = "RIR4004"
    ANALYSIS_UNREACHABLE_CODE      = "RIR4005"
    ANALYSIS_INFINITE_RECURSION    = "RIR4006"
    ANALYSIS_CIRCULAR_DEPENDENCY   = "RIR4007"
    ANALYSIS_MISSING_PARAM         = "RIR4008"
    ANALYSIS_INVALID_POSE_REF      = "RIR4009"
    ANALYSIS_INVALID_CAPABILITY    = "RIR4010"
    ANALYSIS_DUPLICATE_CAPABILITY  = "RIR4011"
    ANALYSIS_INVALID_GRAPH         = "RIR4012"

    # ---- Workspace (RIR5xxx) ----
    WORKSPACE_TARGET_UNREACHABLE   = "RIR5001"
    WORKSPACE_JOINT_LIMIT          = "RIR5002"
    WORKSPACE_PAYLOAD_VIOLATION    = "RIR5003"
    WORKSPACE_OUTSIDE_ENVELOPE     = "RIR5004"

    # ---- Capability Inference (RIR6xxx) ----
    CAPABILITY_INFERRED            = "RIR6001"
    CAPABILITY_MISSING             = "RIR6002"
    CAPABILITY_MISMATCH            = "RIR6003"

    # ---- Optimizer (RIR7xxx) ----
    OPTIMIZER_DEAD_SKILL           = "RIR7001"
    OPTIMIZER_UNUSED_VARIABLE      = "RIR7002"
    OPTIMIZER_CONSTANT_FOLDED      = "RIR7003"
    OPTIMIZER_SKILL_INLINED        = "RIR7004"
    OPTIMIZER_REDUNDANT_MOTION     = "RIR7005"
    OPTIMIZER_DUPLICATE_WAIT       = "RIR7006"


@dataclass(frozen=True)
class SourceSnippet:
    """
    A reference into the RobotIR source that caused the diagnostic.

    Attributes:
        file:         Source file path.
        line:         1-based line number.
        skill:        Skill name.
        text:         The source text excerpt (e.g. YAML line).
        caret_col:    Column to place the caret (0-based, optional).
    """
    file: str = "<unknown>"
    line: int = 0
    skill: str = ""
    text: str = ""
    caret_col: int = 0

    def format(self) -> str:
        """Render the snippet as a source-listing string."""
        loc = f"{self.file}:{self.line}" if self.line else self.file
        if self.skill:
            loc += f" (skill '{self.skill}')"
        lines = [f"  --> {loc}"]
        if self.text:
            lines.append(f"   | {self.text}")
            if self.caret_col >= 0:
                lines.append(f"   | {' ' * self.caret_col}^")
        return "\n".join(lines)


@dataclass
class Diagnostic:
    """
    A single compiler diagnostic.

    Attributes:
        code:        Structured error code (e.g. RIR3001).
        severity:    ERROR / WARNING / INFO / HINT.
        message:     Primary human-readable message.
        snippet:     Source location context.
        suggestion:  How to fix it.
        notes:       Additional context lines.
    """
    code: DiagnosticCode
    severity: DiagnosticSeverity
    message: str
    snippet: SourceSnippet = field(default_factory=SourceSnippet)
    suggestion: str = ""
    notes: list[str] = field(default_factory=list)

    def format(self, color: bool = False) -> str:
        """
        Render a complete Rust-style diagnostic block.

        Example output:
            ERROR RIR3001: Payload exceeded
              --> pick_and_place.robotir.yaml:12 (skill 'pick_part')
               | payload: 8.0
               | ^
            note: Robot UR5e maximum payload is 5.0 kg
            help: Reduce the payload or choose a robot with higher capacity.
        """
        sev = self.severity.value
        code = self.code.value
        lines = [f"{sev} {code}: {self.message}"]
        if self.snippet.file or self.snippet.skill:
            lines.append(self.snippet.format())
        for note in self.notes:
            lines.append(f"  note: {note}")
        if self.suggestion:
            lines.append(f"  help: {self.suggestion}")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.format()

    @property
    def is_error(self) -> bool:
        return self.severity == DiagnosticSeverity.ERROR

    @property
    def is_warning(self) -> bool:
        return self.severity == DiagnosticSeverity.WARNING


class DiagnosticEngine:
    """
    Collects diagnostics and provides query/report utilities.

    Used as a shared sink — analysis passes push diagnostics here,
    callers query ``has_errors`` to decide whether to abort.
    """

    def __init__(self) -> None:
        self._diagnostics: list[Diagnostic] = []

    # ------------------------------------------------------------------
    # Emission helpers
    # ------------------------------------------------------------------

    def emit(self, diagnostic: Diagnostic) -> None:
        """Append a diagnostic."""
        self._diagnostics.append(diagnostic)

    def error(
        self,
        code: DiagnosticCode,
        message: str,
        snippet: SourceSnippet | None = None,
        suggestion: str = "",
        notes: list[str] | None = None,
    ) -> None:
        self.emit(Diagnostic(
            code=code,
            severity=DiagnosticSeverity.ERROR,
            message=message,
            snippet=snippet or SourceSnippet(),
            suggestion=suggestion,
            notes=notes or [],
        ))

    def warning(
        self,
        code: DiagnosticCode,
        message: str,
        snippet: SourceSnippet | None = None,
        suggestion: str = "",
        notes: list[str] | None = None,
    ) -> None:
        self.emit(Diagnostic(
            code=code,
            severity=DiagnosticSeverity.WARNING,
            message=message,
            snippet=snippet or SourceSnippet(),
            suggestion=suggestion,
            notes=notes or [],
        ))

    def info(
        self,
        code: DiagnosticCode,
        message: str,
        snippet: SourceSnippet | None = None,
        suggestion: str = "",
        notes: list[str] | None = None,
    ) -> None:
        self.emit(Diagnostic(
            code=code,
            severity=DiagnosticSeverity.INFO,
            message=message,
            snippet=snippet or SourceSnippet(),
            suggestion=suggestion,
            notes=notes or [],
        ))

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    @property
    def has_errors(self) -> bool:
        return any(d.is_error for d in self._diagnostics)

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self._diagnostics if d.is_error]

    @property
    def warnings(self) -> list[Diagnostic]:
        return [d for d in self._diagnostics if d.is_warning]

    @property
    def all_diagnostics(self) -> list[Diagnostic]:
        return list(self._diagnostics)

    def by_code(self, code: DiagnosticCode) -> list[Diagnostic]:
        return [d for d in self._diagnostics if d.code == code]

    def by_skill(self, skill: str) -> list[Diagnostic]:
        return [d for d in self._diagnostics if d.snippet.skill == skill]

    # ------------------------------------------------------------------
    # Reporting
    # ------------------------------------------------------------------

    def format_all(self, color: bool = False) -> str:
        """Render all diagnostics as a single string."""
        if not self._diagnostics:
            return "No diagnostics."
        return "\n\n".join(d.format(color) for d in self._diagnostics)

    def summary(self) -> str:
        e = len(self.errors)
        w = len(self.warnings)
        return f"{e} error(s), {w} warning(s)"

    def __iter__(self) -> Iterator[Diagnostic]:
        return iter(self._diagnostics)

    def __len__(self) -> int:
        return len(self._diagnostics)
