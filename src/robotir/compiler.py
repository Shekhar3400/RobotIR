"""
RobotIR Compiler — Version 3.

Full pipeline:
    YAML source
        → Parser
        → Validator
        → Static Analyzer       (v3)
        → Safety Verifier       (v3)
        → Capability Inference  (v3)
        → Optimization Pipeline
        → Backend Selection
        → Code Generation
        → Compiler Report       (v3)
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from robotir.analysis.analyzer import AnalysisResult, StaticAnalyzer
from robotir.backend.base import CompilationResult, CompilerContext
from robotir.backend.registry import BackendFactory, BackendRegistry
from robotir.capability.checker import CapabilityChecker, CapabilityResult
from robotir.capability.profile import RobotProfile
from robotir.graph.call_graph import CallGraph
from robotir.inference.engine import CapabilityInferenceEngine, InferenceResult
from robotir.ir.nodes import IfNode, IRNode, LoopNode
from robotir.ir.program import Program
from robotir.optimizer.pipeline import OptimizationPipeline, PipelineResult
from robotir.parser.yaml_parser import YAMLParser
from robotir.report.compiler_report import CompilerReport, ReportRenderer
from robotir.safety.verifier import SafetyResult, SafetyVerifier
from robotir.validator.validator import ValidationResult, Validator


def _count_nodes(nodes: tuple[IRNode, ...]) -> int:
    count = 0
    for node in nodes:
        count += 1
        if isinstance(node, IfNode):
            count += _count_nodes(node.then_body) + _count_nodes(node.else_body)
        elif isinstance(node, LoopNode):
            count += _count_nodes(node.body)
    return count


# ---------------------------------------------------------------------------
# Compiler options
# ---------------------------------------------------------------------------


@dataclass
class CompilerOptions:
    """
    Options controlling the v3 compilation pipeline.
    """
    backend: str = "urscript"
    profile: RobotProfile | None = None
    optimize: bool = True
    validate: bool = True
    check_capabilities: bool = True
    analyze: bool = True               # v3: static analysis
    verify_safety: bool = True         # v3: safety verification
    infer_capabilities: bool = True    # v3: capability inference
    generate_report: bool = True       # v3: compiler report
    release_mode: bool = False         # v3: strip comments
    backend_options: dict[str, Any] = field(default_factory=dict)
    stop_on_validation_error: bool = True
    stop_on_capability_error: bool = True
    stop_on_analysis_error: bool = True
    stop_on_safety_error: bool = True


# ---------------------------------------------------------------------------
# Compiler result
# ---------------------------------------------------------------------------


@dataclass
class CompilerResult:
    """Full result of a Compiler.compile_program() call — all stage outputs."""
    program: Program | None = None
    validation: ValidationResult | None = None
    capability: CapabilityResult | None = None
    analysis: AnalysisResult | None = None
    safety: SafetyResult | None = None
    inference: InferenceResult | None = None
    optimisation: PipelineResult | None = None
    compilation: CompilationResult | None = None
    report: CompilerReport | None = None
    success: bool = False
    error_message: str = ""

    @property
    def source_code(self) -> str:
        return self.compilation.source_code if self.compilation else ""

    def render_report(self) -> str:
        if self.report:
            return ReportRenderer(self.report).text()
        return "No report generated."

    def research_summary(self) -> str:
        if self.report:
            return ReportRenderer(self.report).research_summary()
        return ""

    def report_json(self) -> str:
        if self.report:
            return ReportRenderer(self.report).json()
        return "{}"


# ---------------------------------------------------------------------------
# Compiler
# ---------------------------------------------------------------------------


class Compiler:
    """
    Orchestrates the full RobotIR v3 compilation pipeline.

    Stateless between calls — safe to reuse.
    """

    def __init__(self) -> None:
        self._parser = YAMLParser()
        self._validator = Validator()
        self._capability_checker = CapabilityChecker()
        self._analyzer = StaticAnalyzer()
        self._safety_verifier = SafetyVerifier()
        self._inference_engine = CapabilityInferenceEngine()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def compile_file(self, path: str | Path, options: CompilerOptions) -> CompilerResult:
        try:
            program = self._parser.parse_file(path)
        except Exception as exc:
            return CompilerResult(error_message=f"Parse error: {exc}")
        result = self._run_pipeline(program, options)
        if result.report:
            result.report.source_file = str(path)
        return result

    def compile_string(
        self, yaml_text: str, options: CompilerOptions, source_file: str = "<string>"
    ) -> CompilerResult:
        try:
            program = self._parser.parse_string(yaml_text, source_file=source_file)
        except Exception as exc:
            return CompilerResult(error_message=f"Parse error: {exc}")
        return self._run_pipeline(program, options)

    def compile_program(self, program: Program, options: CompilerOptions) -> CompilerResult:
        return self._run_pipeline(program, options)

    # ------------------------------------------------------------------
    # Pipeline
    # ------------------------------------------------------------------

    def _run_pipeline(self, program: Program, options: CompilerOptions) -> CompilerResult:
        result = CompilerResult(program=program)
        rpt = CompilerReport(start_time=time.time())
        rpt.program_name = program.metadata.name
        rpt.robotir_version = program.robotir_version
        entry = program.entry_skill
        rpt.entry_point = entry.name if entry else ""
        rpt.skill_count = len(program.skills)
        rpt.node_count = sum(_count_nodes(s.body) for s in program.skills.values())
        rpt.parameter_count = sum(len(s.parameters) for s in program.skills.values())

        # Stage 1: Validation
        if options.validate:
            val = self._validator.validate(program)
            result.validation = val
            rpt.validation_errors = val.error_count
            rpt.validation_warnings = val.warning_count
            if not val.is_valid and options.stop_on_validation_error:
                result.error_message = str(val)
                rpt.finish()
                result.report = rpt
                return result

        # Stage 2: Static Analysis (v3)
        if options.analyze:
            analysis = self._analyzer.analyze(program)
            result.analysis = analysis
            rpt.analysis_errors = analysis.error_count
            rpt.analysis_warnings = analysis.warning_count
            if not analysis.is_clean and options.stop_on_analysis_error:
                result.error_message = str(analysis)
                rpt.finish()
                result.report = rpt
                return result

        # Stage 3: Safety Verification (v3)
        if options.verify_safety and options.profile is not None:
            safety = self._safety_verifier.verify(program, options.profile)
            result.safety = safety
            rpt.safety_errors = safety.error_count
            rpt.safety_warnings = safety.warning_count
            if not safety.is_safe and options.stop_on_safety_error:
                result.error_message = str(safety)
                rpt.finish()
                result.report = rpt
                return result

        # Stage 4: Capability Inference (v3)
        if options.infer_capabilities:
            inference = self._inference_engine.infer(program)
            result.inference = inference
            rpt.inferred_capabilities = [c.name for c in sorted(
                inference.required, key=lambda c: c.name
            )]

        # Stage 5: Capability check (profile-based)
        if options.check_capabilities and options.profile is not None:
            cap = self._capability_checker.check(program, options.profile)
            result.capability = cap
            if not cap.is_compatible and options.stop_on_capability_error:
                result.error_message = str(cap)
                rpt.finish()
                result.report = rpt
                return result

        # Stage 6: Optimization
        if options.optimize:
            pipeline = OptimizationPipeline.default()
            if options.release_mode:
                from robotir.optimizer.passes.comment_removal import CommentRemovalPass
                pipeline._passes.append(CommentRemovalPass())
            opt_result = pipeline.run(program)
            result.optimisation = opt_result
            program = opt_result.program
            rpt.optimizer_passes = [s.pass_name for s in opt_result.stats]
            rpt.optimizer_changes = {s.pass_name: s.changes_made for s in opt_result.stats}
            rpt.total_optimizer_changes = opt_result.total_changes

        # Stage 7: Call graph (for dead skill reporting)
        cg = CallGraph.build(program)
        rpt.dead_skills = cg.dead_skills()

        # Stage 8: Backend
        if options.profile is None:
            result.error_message = "CompilerOptions.profile must be set."
            rpt.finish()
            result.report = rpt
            return result

        backend = BackendFactory.create(options.backend, options.backend_options)
        if backend is None:
            result.error_message = (
                f"Backend '{options.backend}' not found. "
                f"Available: {BackendRegistry.names()}"
            )
            rpt.finish()
            result.report = rpt
            return result

        ctx = CompilerContext(options=options.backend_options)
        compilation = backend.compile_with_context(program, options.profile, ctx)
        result.compilation = compilation
        result.success = not ctx.has_errors and bool(compilation.source_code)
        rpt.backend = options.backend
        rpt.robot_id = options.profile.robot_id
        rpt.generated_lines = compilation.source_code.count("\n")
        rpt.generated_chars = len(compilation.source_code)
        rpt.compilation_warnings = len(ctx.warnings)
        rpt.success = result.success

        if not result.success and not result.error_message:
            result.error_message = "; ".join(str(d) for d in ctx.errors)

        rpt.finish()
        result.report = rpt
        return result
