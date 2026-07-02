"""
RobotIR Research Report Generator — Version 4.

Generates Markdown reports suitable for IEEE papers and open-source releases:
  - Compiler Report
  - Benchmark Report
  - Optimization Report
  - Capability Report
  - Safety Report

All output is Markdown for maximum portability.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from robotir.benchmark.runner import BenchmarkSuite
from robotir.compiler import CompilerResult
from robotir.metrics.collector import CompilerMetrics


def _now() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")


class ResearchReportGenerator:
    """
    Generates research-grade Markdown reports from compiler outputs.

    Usage::

        gen = ResearchReportGenerator()
        print(gen.compiler_report(compiler_result))
        print(gen.benchmark_report(suite))
        print(gen.optimization_report(compiler_result))
        gen.save_all(compiler_result, suite, output_dir="reports/")
    """

    # ------------------------------------------------------------------
    # Compiler report
    # ------------------------------------------------------------------

    def compiler_report(self, result: CompilerResult) -> str:
        r = result.report
        if r is None:
            return "# Compiler Report\n\nNo report data available."

        lines = [
            f"# RobotIR Compiler Report",
            f"",
            f"**Generated:** {_now()}  ",
            f"**Status:** {'PASS' if r.success else 'FAIL'}  ",
            f"**Program:** {r.program_name}  ",
            f"**Backend:** {r.backend} → `{r.robot_id}`  ",
            f"",
            "## Summary",
            "",
            "| Metric | Value |",
            "|--------|-------|",
            f"| Skills | {r.skill_count} |",
            f"| IR Nodes | {r.node_count} |",
            f"| Parameters | {r.parameter_count} |",
            f"| Generated Lines | {r.generated_lines} |",
            f"| Compile Time | {r.elapsed_ms:.2f} ms |",
            f"| Peak Memory | (see benchmark) |",
            "",
            "## Diagnostics",
            "",
            "| Stage | Errors | Warnings |",
            "|-------|--------|----------|",
            f"| Validation | {r.validation_errors} | {r.validation_warnings} |",
            f"| Static Analysis | {r.analysis_errors} | {r.analysis_warnings} |",
            f"| Safety | {r.safety_errors} | {r.safety_warnings} |",
            "",
            "## Optimization",
            "",
            "| Pass | Changes |",
            "|------|---------|",
        ]
        for pass_name in r.optimizer_passes:
            changes = r.optimizer_changes.get(pass_name, 0)
            lines.append(f"| `{pass_name}` | {changes} |")
        lines += [
            f"| **Total** | **{r.total_optimizer_changes}** |",
            "",
            "## Inferred Capabilities",
            "",
        ]
        if r.inferred_capabilities:
            for cap in r.inferred_capabilities:
                lines.append(f"- `{cap}`")
        else:
            lines.append("_(none inferred)_")

        if r.dead_skills:
            lines += [
                "",
                "## Dead Skills (removed by optimizer)",
                "",
            ]
            for ds in r.dead_skills:
                lines.append(f"- `{ds}`")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Benchmark report
    # ------------------------------------------------------------------

    def benchmark_report(self, suite: BenchmarkSuite) -> str:
        lines = [
            f"# RobotIR Benchmark Report",
            f"",
            f"**Generated:** {_now()}  ",
            f"**Suite:** {suite.name}  ",
            f"**Programs:** {len(suite.results)}  ",
            f"",
            f"## Summary",
            "",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Pass rate | {suite.pass_rate:.1f}% |",
            f"| Average compile time | {suite.avg_total_ms():.3f} ms |",
            f"| Minimum compile time | {suite.min_total_ms():.3f} ms |",
            f"| Maximum compile time | {suite.max_total_ms():.3f} ms |",
            f"| Total IR nodes | {suite.total_input_nodes()} |",
            f"| Total generated lines | {suite.total_output_lines()} |",
            f"| Average memory (KB) | {suite.avg_memory_kb():.1f} |",
            "",
            "## Results",
            "",
            suite.to_markdown(),
        ]
        if suite.failed:
            lines += [
                "",
                "## Failures",
                "",
            ]
            for r in suite.failed:
                lines.append(f"- **{r.name}**: {r.error_message}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Optimization report
    # ------------------------------------------------------------------

    def optimization_report(self, result: CompilerResult) -> str:
        r = result.report
        if r is None or not result.optimisation:
            return "# Optimization Report\n\nNo optimization data."

        opt = result.optimisation
        lines = [
            "# RobotIR Optimization Report",
            "",
            f"**Generated:** {_now()}  ",
            f"**Program:** {r.program_name}  ",
            "",
            "## Pass Statistics",
            "",
            "| Pass | Changes | Description |",
            "|------|---------|-------------|",
        ]

        descriptions = {
            "dead-skill-elimination": "Remove unreachable skills",
            "constant-folding": "Evaluate compile-time constants",
            "dead-motion-elimination": "Remove duplicate consecutive motions",
            "duplicate-wait-removal": "Remove identical adjacent waits",
            "motion-merge": "Group blended linear moves",
            "comment-removal": "Strip comment nodes (release mode)",
        }

        for stat in opt.stats:
            desc = descriptions.get(stat.pass_name, "")
            lines.append(f"| `{stat.pass_name}` | {stat.changes_made} | {desc} |")

        lines += [
            f"| **Total** | **{opt.total_changes}** | |",
            "",
            f"**Input skills:** {r.skill_count}  ",
            f"**Input nodes:** {r.node_count}  ",
            f"**Optimization ratio:** "
            f"{opt.total_changes / max(r.node_count, 1):.4f} changes/node",
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Capability report
    # ------------------------------------------------------------------

    def capability_report(self, result: CompilerResult) -> str:
        r = result.report
        lines = [
            "# RobotIR Capability Report",
            "",
            f"**Generated:** {_now()}  ",
            f"**Program:** {r.program_name if r else 'unknown'}  ",
            "",
            "## Inferred Capabilities",
            "",
            "| Capability | Inferred |",
            "|------------|---------|",
        ]
        if result.inference:
            for cap in sorted(result.inference.required, key=lambda c: c.name):
                lines.append(f"| `{cap.name}` | Yes |")
        lines += [
            "",
            "## Profile Compatibility",
            "",
        ]
        if result.capability:
            if result.capability.is_compatible:
                lines.append("All required capabilities are supported by the target robot.")
            else:
                lines.append("**Incompatibilities found:**")
                for item in result.capability.incompatibilities:
                    lines.append(f"- {item}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Safety report
    # ------------------------------------------------------------------

    def safety_report(self, result: CompilerResult) -> str:
        lines = [
            "# RobotIR Safety Report",
            "",
            f"**Generated:** {_now()}  ",
            "",
        ]
        if result.safety:
            sr = result.safety
            status = "SAFE" if sr.is_safe else "UNSAFE"
            lines += [
                f"**Status:** {status}  ",
                f"**Errors:** {sr.error_count}  ",
                f"**Warnings:** {sr.warning_count}  ",
                "",
                "## Findings",
                "",
            ]
            if sr.engine.all_diagnostics:
                for d in sr.engine.all_diagnostics:
                    lines.append(f"- `{d.code.value}` **{d.severity.value}**: {d.message}")
                    if d.suggestion:
                        lines.append(f"  > *{d.suggestion}*")
            else:
                lines.append("No safety issues found.")
        else:
            lines.append("Safety verification was not run.")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Save all reports
    # ------------------------------------------------------------------

    def save_all(
        self,
        result: CompilerResult,
        suite: BenchmarkSuite | None = None,
        output_dir: str | Path = "reports",
    ) -> list[Path]:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        saved: list[Path] = []

        def _save(name: str, content: str) -> Path:
            p = output_dir / name
            p.write_text(content, encoding="utf-8")
            saved.append(p)
            return p

        _save("compiler_report.md", self.compiler_report(result))
        _save("optimization_report.md", self.optimization_report(result))
        _save("capability_report.md", self.capability_report(result))
        _save("safety_report.md", self.safety_report(result))

        if suite:
            _save("benchmark_report.md", self.benchmark_report(suite))

        return saved
