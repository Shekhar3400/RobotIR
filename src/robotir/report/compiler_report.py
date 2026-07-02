"""
RobotIR Compiler Report and Research Mode — Version 3.

Generates a structured compilation report suitable for:
  - Human inspection (text)
  - CI/CD integration (JSON)
  - IEEE research publications (LaTeX-ready statistics)

The report aggregates the outputs of every pipeline stage.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class CompilerReport:
    """
    Full compilation report, aggregating all pipeline stage outputs.

    Populated incrementally by the Compiler as each stage completes.
    """
    # Program info
    program_name: str = ""
    source_file: str = ""
    robotir_version: str = ""
    entry_point: str = ""

    # Pipeline timing
    start_time: float = field(default_factory=time.time)
    end_time: float = 0.0

    # Counts
    skill_count: int = 0
    node_count: int = 0
    parameter_count: int = 0

    # Stage results
    validation_errors: int = 0
    validation_warnings: int = 0
    analysis_errors: int = 0
    analysis_warnings: int = 0
    safety_errors: int = 0
    safety_warnings: int = 0

    # Optimization
    optimizer_passes: list[str] = field(default_factory=list)
    optimizer_changes: dict[str, int] = field(default_factory=dict)
    total_optimizer_changes: int = 0

    # Capability inference
    inferred_capabilities: list[str] = field(default_factory=list)

    # Compilation output
    backend: str = ""
    robot_id: str = ""
    generated_lines: int = 0
    generated_chars: int = 0
    compilation_warnings: int = 0
    success: bool = False

    # Graph statistics
    dead_skills: list[str] = field(default_factory=list)
    call_depth: int = 0

    @property
    def elapsed_ms(self) -> float:
        """Total compilation time in milliseconds."""
        if self.end_time > 0:
            return (self.end_time - self.start_time) * 1000
        return (time.time() - self.start_time) * 1000

    def finish(self) -> None:
        """Record the end time."""
        self.end_time = time.time()


class ReportRenderer:
    """
    Renders a CompilerReport in multiple formats.

    Usage::

        renderer = ReportRenderer(report)
        print(renderer.text())
        print(renderer.json())
        print(renderer.research_summary())
    """

    def __init__(self, report: CompilerReport) -> None:
        self._r = report

    def text(self) -> str:
        """Human-readable compilation report."""
        r = self._r
        status = "SUCCESS" if r.success else "FAILED"
        lines = [
            "=" * 60,
            f"RobotIR Compiler Report  [{status}]",
            "=" * 60,
            f"Program    : {r.program_name or 'unnamed'}",
            f"Source     : {r.source_file or '<string>'}",
            f"RobotIR    : v{r.robotir_version}",
            f"Entry      : {r.entry_point or '-'}",
            f"Backend    : {r.backend}  →  Robot: {r.robot_id}",
            f"Time       : {r.elapsed_ms:.1f} ms",
            "",
            "── IR Statistics ──────────────────────────────",
            f"  Skills        : {r.skill_count}",
            f"  Nodes         : {r.node_count}",
            f"  Parameters    : {r.parameter_count}",
            f"  Dead skills   : {len(r.dead_skills)} {r.dead_skills or ''}",
            "",
            "── Diagnostics ────────────────────────────────",
            f"  Validation    : {r.validation_errors} error(s), {r.validation_warnings} warning(s)",
            f"  Static Anal.  : {r.analysis_errors} error(s), {r.analysis_warnings} warning(s)",
            f"  Safety        : {r.safety_errors} error(s), {r.safety_warnings} warning(s)",
            "",
            "── Optimization ───────────────────────────────",
        ]
        for pass_name in r.optimizer_passes:
            changes = r.optimizer_changes.get(pass_name, 0)
            lines.append(f"  {pass_name:<35} {changes:>4} change(s)")
        lines += [
            f"  Total changes : {r.total_optimizer_changes}",
            "",
            "── Capability Inference ───────────────────────",
        ]
        if r.inferred_capabilities:
            for cap in r.inferred_capabilities:
                lines.append(f"  + {cap}")
        else:
            lines.append("  (none)")
        lines += [
            "",
            "── Output ─────────────────────────────────────",
            f"  Generated lines : {r.generated_lines}",
            f"  Generated chars : {r.generated_chars}",
            f"  Warnings        : {r.compilation_warnings}",
            "=" * 60,
        ]
        return "\n".join(lines)

    def json(self) -> str:
        """Machine-readable JSON report."""
        r = self._r
        data: dict[str, Any] = {
            "program": r.program_name,
            "source_file": r.source_file,
            "robotir_version": r.robotir_version,
            "entry_point": r.entry_point,
            "backend": r.backend,
            "robot_id": r.robot_id,
            "success": r.success,
            "elapsed_ms": round(r.elapsed_ms, 3),
            "ir": {
                "skill_count": r.skill_count,
                "node_count": r.node_count,
                "parameter_count": r.parameter_count,
                "dead_skills": r.dead_skills,
            },
            "diagnostics": {
                "validation": {"errors": r.validation_errors, "warnings": r.validation_warnings},
                "analysis": {"errors": r.analysis_errors, "warnings": r.analysis_warnings},
                "safety": {"errors": r.safety_errors, "warnings": r.safety_warnings},
            },
            "optimization": {
                "passes": r.optimizer_passes,
                "changes": r.optimizer_changes,
                "total_changes": r.total_optimizer_changes,
            },
            "capabilities": r.inferred_capabilities,
            "output": {
                "generated_lines": r.generated_lines,
                "generated_chars": r.generated_chars,
                "warnings": r.compilation_warnings,
            },
        }
        return json.dumps(data, indent=2)

    def research_summary(self) -> str:
        """
        Compact summary suitable for inclusion in IEEE papers.

        Provides key metrics in a structured format.
        """
        r = self._r
        total_diag = (
            r.validation_errors + r.validation_warnings
            + r.analysis_errors + r.analysis_warnings
            + r.safety_errors + r.safety_warnings
        )
        lines = [
            "RobotIR Research Summary",
            "-" * 40,
            f"Program skills        : {r.skill_count}",
            f"IR nodes              : {r.node_count}",
            f"Inferred capabilities : {len(r.inferred_capabilities)}",
            f"Optimizer passes      : {len(r.optimizer_passes)}",
            f"Optimizer changes     : {r.total_optimizer_changes}",
            f"Total diagnostics     : {total_diag}",
            f"  Errors              : {r.validation_errors + r.analysis_errors + r.safety_errors}",
            f"  Warnings            : {r.validation_warnings + r.analysis_warnings + r.safety_warnings}",
            f"Generated lines       : {r.generated_lines}",
            f"Compile time (ms)     : {r.elapsed_ms:.2f}",
            f"Backend               : {r.backend}",
            f"Status                : {'PASS' if r.success else 'FAIL'}",
            "-" * 40,
        ]
        return "\n".join(lines)
