"""
RobotIR Compiler Explorer — Version 4.

The ``CompilerExplainer`` traces every pipeline stage and produces a
structured, human-readable walkthrough of how a RobotIR program is
compiled.  Inspired by Compiler Explorer (godbolt.org).

Output sections:
  1. Source — the original YAML
  2. AST — the parsed IR tree
  3. Diagnostics — validator + analyzer + safety findings
  4. Optimization — before/after with diff summary
  5. Backend — the generated code with annotations
  6. Metrics — node counts, complexity, capabilities
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from robotir.capability.profile import RobotProfile
from robotir.compiler import Compiler, CompilerOptions
from robotir.metrics.collector import CompilerMetrics, MetricsCollector
from robotir.visualizer.renderer import ProgramVisualizer


@dataclass
class ExplainResult:
    """
    Structured output of a compiler explanation run.
    """
    source_yaml: str = ""
    ast_tree: str = ""
    diagnostics_text: str = ""
    optimization_summary: str = ""
    generated_code: str = ""
    metrics_text: str = ""
    call_graph_mermaid: str = ""
    pipeline_mermaid: str = ""
    success: bool = False
    error_message: str = ""

    def format(self) -> str:
        """Render a full compiler-explorer-style report."""
        divider = "=" * 64
        sections = [
            (divider, ""),
            ("SOURCE (RobotIR YAML)", self.source_yaml),
            ("AST (Intermediate Representation)", self.ast_tree),
            ("DIAGNOSTICS", self.diagnostics_text or "  No issues found."),
            ("OPTIMIZATION", self.optimization_summary or "  No changes."),
            ("GENERATED CODE", self.generated_code),
            ("METRICS", self.metrics_text),
            ("CALL GRAPH (Mermaid)", self.call_graph_mermaid),
        ]
        lines = []
        for title, content in sections:
            if title == divider:
                lines.append(divider)
                continue
            lines.append(f"\n-- {title} {'-' * max(0, 60 - len(title))}")
            lines.append(content)
        lines.append(divider)
        return "\n".join(lines)

    def to_markdown(self) -> str:
        """Render as a Markdown document."""
        parts = [
            "# RobotIR Compiler Explorer",
            "",
            "## Source (RobotIR YAML)",
            "```yaml",
            self.source_yaml.strip(),
            "```",
            "",
            "## Parsed IR (AST)",
            "```",
            self.ast_tree.strip(),
            "```",
            "",
            "## Diagnostics",
            "```",
            self.diagnostics_text or "No issues found.",
            "```",
            "",
            "## Optimization",
            "```",
            self.optimization_summary or "No changes.",
            "```",
            "",
            "## Generated Code",
            "```",
            self.generated_code.strip(),
            "```",
            "",
            "## Compiler Metrics",
            self.metrics_text,
            "",
            "## Call Graph",
            "```mermaid",
            self.call_graph_mermaid,
            "```",
            "",
            "## Compiler Pipeline",
            "```mermaid",
            self.pipeline_mermaid,
            "```",
        ]
        return "\n".join(parts)


class CompilerExplainer:
    """
    Runs the full RobotIR pipeline and captures each stage for display.

    Usage::

        explainer = CompilerExplainer(profile=ur5e_profile, backend="urscript")
        result = explainer.explain_file("pick_and_place.robotir.yaml")
        print(result.format())
        # or: result.to_markdown()
    """

    def __init__(self, profile: RobotProfile, backend: str = "urscript") -> None:
        self._profile = profile
        self._backend = backend

    def explain_file(self, path: str | Path) -> ExplainResult:
        """Explain a .robotir.yaml file."""
        source = Path(path).read_text(encoding="utf-8")
        return self.explain_string(source, source_file=str(path))

    def explain_string(
        self, yaml: str, source_file: str = "<string>"
    ) -> ExplainResult:
        """Explain a YAML string."""
        result = ExplainResult(source_yaml=yaml)

        # Run full compiler
        opts = CompilerOptions(
            backend=self._backend,
            profile=self._profile,
            analyze=True,
            verify_safety=True,
            infer_capabilities=True,
            generate_report=True,
        )
        compiler_result = Compiler().compile_string(yaml, opts,
                                                    source_file=source_file)

        result.success = compiler_result.success
        result.error_message = compiler_result.error_message
        result.generated_code = compiler_result.source_code

        # AST tree
        if compiler_result.program:
            viz = ProgramVisualizer(compiler_result.program)
            result.ast_tree = viz.ast_tree()
            result.call_graph_mermaid = viz.call_graph_mermaid()
            result.pipeline_mermaid = viz.pipeline_mermaid()

            # Metrics
            metrics = MetricsCollector().collect(compiler_result.program)
            result.metrics_text = metrics.format_text()

        # Diagnostics
        diag_lines: list[str] = []
        if compiler_result.validation:
            for e in compiler_result.validation.errors:
                diag_lines.append(str(e))
        if compiler_result.analysis:
            for d in compiler_result.analysis.engine.all_diagnostics:
                diag_lines.append(str(d))
        if compiler_result.safety:
            for d in compiler_result.safety.engine.all_diagnostics:
                diag_lines.append(str(d))
        result.diagnostics_text = "\n".join(diag_lines)

        # Optimization summary
        if compiler_result.optimisation:
            opt = compiler_result.optimisation
            lines = [str(opt)]
            if compiler_result.report:
                for pass_name, changes in compiler_result.report.optimizer_changes.items():
                    lines.append(f"  {pass_name}: {changes} change(s)")
            result.optimization_summary = "\n".join(lines)

        return result
