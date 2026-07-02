"""
RobotIR Benchmark Framework — Version 4.

Measures per-stage and end-to-end compilation performance:
  - Parse time
  - Validation time
  - Static analysis time
  - Safety verification time
  - Optimization time
  - Backend generation time
  - Total compile time
  - Peak memory delta (via tracemalloc)
  - Output size (lines / chars)
  - Optimization effectiveness (changes / input nodes)

All timings are in milliseconds.
Memory is in kilobytes.
"""

from __future__ import annotations

import time
import tracemalloc
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from robotir.capability.profile import RobotProfile
from robotir.compiler import Compiler, CompilerOptions


# ---------------------------------------------------------------------------
# Single benchmark result
# ---------------------------------------------------------------------------


@dataclass
class StageTiming:
    """Timing for one pipeline stage."""
    name: str
    elapsed_ms: float
    changes: int = 0

    def __str__(self) -> str:
        return f"{self.name:<35} {self.elapsed_ms:>8.3f} ms"


@dataclass
class BenchmarkResult:
    """
    Complete benchmark result for a single program compilation.

    Attributes:
        name:            Program name / label.
        source_file:     Path to the .robotir.yaml file.
        backend:         Backend used.
        robot_id:        Target robot.
        success:         Whether compilation succeeded.
        stage_timings:   Per-stage timing breakdown.
        total_ms:        End-to-end wall-clock time.
        peak_memory_kb:  Peak memory increase during compilation (KB).
        input_skills:    Number of skills in the source program.
        input_nodes:     Number of IR nodes in the source program.
        output_lines:    Lines of generated code.
        output_chars:    Characters of generated code.
        optimizer_changes: Total optimizer transformations applied.
        error_message:   Non-empty if compilation failed.
    """
    name: str
    source_file: str
    backend: str
    robot_id: str
    success: bool
    stage_timings: list[StageTiming] = field(default_factory=list)
    total_ms: float = 0.0
    peak_memory_kb: float = 0.0
    input_skills: int = 0
    input_nodes: int = 0
    output_lines: int = 0
    output_chars: int = 0
    optimizer_changes: int = 0
    error_message: str = ""

    @property
    def parse_ms(self) -> float:
        return self._stage("parse")

    @property
    def validate_ms(self) -> float:
        return self._stage("validate")

    @property
    def analysis_ms(self) -> float:
        return self._stage("analysis")

    @property
    def safety_ms(self) -> float:
        return self._stage("safety")

    @property
    def optimize_ms(self) -> float:
        return self._stage("optimize")

    @property
    def codegen_ms(self) -> float:
        return self._stage("codegen")

    @property
    def optimization_ratio(self) -> float:
        """Changes per input node — higher = more aggressive optimization."""
        if self.input_nodes == 0:
            return 0.0
        return self.optimizer_changes / self.input_nodes

    def _stage(self, name: str) -> float:
        for t in self.stage_timings:
            if name in t.name.lower():
                return t.elapsed_ms
        return 0.0

    def format(self) -> str:
        status = "PASS" if self.success else "FAIL"
        lines = [
            f"Benchmark: {self.name}  [{status}]",
            f"  File    : {self.source_file}",
            f"  Backend : {self.backend} -> {self.robot_id}",
            f"  Input   : {self.input_skills} skill(s), {self.input_nodes} node(s)",
            f"  Output  : {self.output_lines} line(s), {self.output_chars} char(s)",
            f"  Memory  : {self.peak_memory_kb:.1f} KB peak",
            f"  Total   : {self.total_ms:.3f} ms",
            "",
            "  Stage timings:",
        ]
        for t in self.stage_timings:
            lines.append(f"    {t}")
        if self.optimizer_changes:
            lines.append(f"  Optimizer: {self.optimizer_changes} change(s) "
                         f"({self.optimization_ratio:.3f} per node)")
        if not self.success:
            lines.append(f"  Error: {self.error_message}")
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.format()


# ---------------------------------------------------------------------------
# Benchmark suite
# ---------------------------------------------------------------------------


@dataclass
class BenchmarkSuite:
    """
    A named collection of benchmark results.
    """
    name: str
    results: list[BenchmarkResult] = field(default_factory=list)

    def add(self, result: BenchmarkResult) -> None:
        self.results.append(result)

    # ------------------------------------------------------------------
    # Aggregates
    # ------------------------------------------------------------------

    @property
    def passed(self) -> list[BenchmarkResult]:
        return [r for r in self.results if r.success]

    @property
    def failed(self) -> list[BenchmarkResult]:
        return [r for r in self.results if not r.success]

    @property
    def pass_rate(self) -> float:
        if not self.results:
            return 0.0
        return len(self.passed) / len(self.results) * 100.0

    def avg_total_ms(self) -> float:
        if not self.passed:
            return 0.0
        return sum(r.total_ms for r in self.passed) / len(self.passed)

    def max_total_ms(self) -> float:
        if not self.passed:
            return 0.0
        return max(r.total_ms for r in self.passed)

    def min_total_ms(self) -> float:
        if not self.passed:
            return 0.0
        return min(r.total_ms for r in self.passed)

    def total_input_nodes(self) -> int:
        return sum(r.input_nodes for r in self.results)

    def total_output_lines(self) -> int:
        return sum(r.output_lines for r in self.passed)

    def avg_memory_kb(self) -> float:
        if not self.passed:
            return 0.0
        return sum(r.peak_memory_kb for r in self.passed) / len(self.passed)

    def format_summary(self) -> str:
        lines = [
            "=" * 64,
            f"Benchmark Suite: {self.name}",
            "=" * 64,
            f"  Programs  : {len(self.results)}",
            f"  Passed    : {len(self.passed)}  ({self.pass_rate:.1f}%)",
            f"  Failed    : {len(self.failed)}",
            "",
            "  Timing (passed programs):",
            f"    Average : {self.avg_total_ms():.3f} ms",
            f"    Minimum : {self.min_total_ms():.3f} ms",
            f"    Maximum : {self.max_total_ms():.3f} ms",
            "",
            f"  Total IR nodes  : {self.total_input_nodes()}",
            f"  Total gen lines : {self.total_output_lines()}",
            f"  Avg memory (KB) : {self.avg_memory_kb():.1f}",
            "=" * 64,
        ]
        if self.failed:
            lines.append("\n  Failed programs:")
            for r in self.failed:
                lines.append(f"    - {r.name}: {r.error_message}")
        return "\n".join(lines)

    def format_table(self) -> str:
        """Compact tabular view of all results."""
        header = f"{'Name':<35} {'ms':>8} {'nodes':>6} {'lines':>6} {'mem KB':>7} {'status':>6}"
        sep = "-" * len(header)
        rows = [header, sep]
        for r in self.results:
            status = "PASS" if r.success else "FAIL"
            rows.append(
                f"{r.name:<35} {r.total_ms:>8.3f} {r.input_nodes:>6} "
                f"{r.output_lines:>6} {r.peak_memory_kb:>7.1f} {status:>6}"
            )
        return "\n".join(rows)

    def to_markdown(self) -> str:
        """Markdown table for IEEE paper / README."""
        lines = [
            f"## Benchmark Results: {self.name}",
            "",
            f"**{len(self.results)} programs** | "
            f"**{self.pass_rate:.0f}% pass rate** | "
            f"**avg {self.avg_total_ms():.2f} ms**",
            "",
            "| Program | Nodes | Lines | Time (ms) | Memory (KB) | Status |",
            "|---------|-------|-------|-----------|-------------|--------|",
        ]
        for r in self.results:
            status = "✓" if r.success else "✗"
            lines.append(
                f"| {r.name} | {r.input_nodes} | {r.output_lines} | "
                f"{r.total_ms:.2f} | {r.peak_memory_kb:.1f} | {status} |"
            )
        lines += [
            "",
            f"**Summary**: avg {self.avg_total_ms():.2f} ms, "
            f"min {self.min_total_ms():.2f} ms, "
            f"max {self.max_total_ms():.2f} ms",
        ]
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Benchmark runner
# ---------------------------------------------------------------------------


class BenchmarkRunner:
    """
    Measures compilation performance for RobotIR programs.

    Usage::

        runner = BenchmarkRunner(profile=ur5e_profile, backend="urscript")
        result = runner.run_file("examples/pick_and_place.robotir.yaml")
        print(result)

        suite = runner.run_directory("benchmarks/programs/", label="v4-suite")
        print(suite.format_summary())
    """

    def __init__(
        self,
        profile: RobotProfile,
        backend: str = "urscript",
        warmup_runs: int = 1,
        measure_runs: int = 3,
    ) -> None:
        self._profile = profile
        self._backend = backend
        self._warmup = warmup_runs
        self._measure = measure_runs

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run_file(self, path: str | Path, label: str | None = None) -> BenchmarkResult:
        """Benchmark a single .robotir.yaml file."""
        path = Path(path)
        name = label or path.stem.replace(".robotir", "")
        return self._benchmark(str(path), name)

    def run_yaml(self, yaml: str, name: str) -> BenchmarkResult:
        """Benchmark a YAML string directly."""
        return self._benchmark_string(yaml, name)

    def run_directory(
        self, directory: str | Path, label: str = "benchmark-suite"
    ) -> BenchmarkSuite:
        """Benchmark all .robotir.yaml files in a directory."""
        directory = Path(directory)
        suite = BenchmarkSuite(name=label)
        for yaml_file in sorted(directory.glob("**/*.robotir.yaml")):
            result = self.run_file(yaml_file)
            suite.add(result)
        return suite

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _benchmark(self, path: str, name: str) -> BenchmarkResult:
        try:
            text = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            return BenchmarkResult(
                name=name, source_file=path, backend=self._backend,
                robot_id=self._profile.robot_id, success=False,
                error_message=str(exc),
            )
        return self._benchmark_string(text, name, source_file=path)

    def _benchmark_string(
        self, yaml: str, name: str, source_file: str = "<string>"
    ) -> BenchmarkResult:
        # Warmup
        for _ in range(self._warmup):
            self._compile_timed(yaml)

        # Measure (average over runs)
        timings_list: list[dict[str, float]] = []
        last_result: Any = None
        peak_kb = 0.0

        for _ in range(self._measure):
            tracemalloc.start()
            t_start = time.perf_counter()
            r, timings = self._compile_timed(yaml)
            t_total = (time.perf_counter() - t_start) * 1000
            _, mem_peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            timings["total"] = t_total
            timings_list.append(timings)
            peak_kb = max(peak_kb, mem_peak / 1024)
            last_result = r

        # Average timings
        avg: dict[str, float] = {}
        for key in timings_list[0]:
            avg[key] = sum(t[key] for t in timings_list) / len(timings_list)

        stage_timings = [
            StageTiming("parse", avg.get("parse", 0)),
            StageTiming("validate", avg.get("validate", 0)),
            StageTiming("analysis", avg.get("analysis", 0)),
            StageTiming("safety", avg.get("safety", 0)),
            StageTiming("optimize", avg.get("optimize", 0)),
            StageTiming("codegen", avg.get("codegen", 0)),
        ]

        r = last_result
        return BenchmarkResult(
            name=name,
            source_file=source_file,
            backend=self._backend,
            robot_id=self._profile.robot_id,
            success=r.success if r else False,
            stage_timings=stage_timings,
            total_ms=avg.get("total", 0),
            peak_memory_kb=peak_kb,
            input_skills=r.report.skill_count if r and r.report else 0,
            input_nodes=r.report.node_count if r and r.report else 0,
            output_lines=r.report.generated_lines if r and r.report else 0,
            output_chars=r.report.generated_chars if r and r.report else 0,
            optimizer_changes=r.report.total_optimizer_changes if r and r.report else 0,
            error_message=r.error_message if r else "unknown error",
        )

    def _compile_timed(self, yaml: str) -> tuple[Any, dict[str, float]]:
        """Run a single timed compilation, returning (result, stage_timings_ms)."""
        from robotir.analysis.analyzer import StaticAnalyzer
        from robotir.backend.registry import BackendFactory
        from robotir.backend.base import CompilerContext
        from robotir.capability.checker import CapabilityChecker
        from robotir.optimizer.pipeline import OptimizationPipeline
        from robotir.parser.yaml_parser import YAMLParser
        from robotir.safety.verifier import SafetyVerifier
        from robotir.validator.validator import Validator

        t: dict[str, float] = {}
        parser = YAMLParser()

        # Parse
        t0 = time.perf_counter()
        try:
            program = parser.parse_string(yaml)
        except Exception as exc:
            from robotir.compiler import CompilerResult
            return CompilerResult(error_message=str(exc)), t
        t["parse"] = (time.perf_counter() - t0) * 1000

        # Validate
        t0 = time.perf_counter()
        Validator().validate(program)
        t["validate"] = (time.perf_counter() - t0) * 1000

        # Analysis
        t0 = time.perf_counter()
        StaticAnalyzer().analyze(program)
        t["analysis"] = (time.perf_counter() - t0) * 1000

        # Safety
        t0 = time.perf_counter()
        SafetyVerifier().verify(program, self._profile)
        t["safety"] = (time.perf_counter() - t0) * 1000

        # Optimize
        t0 = time.perf_counter()
        opt = OptimizationPipeline.default()
        opt_result = opt.run(program)
        program = opt_result.program
        t["optimize"] = (time.perf_counter() - t0) * 1000

        # Codegen
        backend = BackendFactory.create(self._backend)
        t0 = time.perf_counter()
        if backend:
            ctx = CompilerContext()
            backend.compile_with_context(program, self._profile, ctx)
        t["codegen"] = (time.perf_counter() - t0) * 1000

        # Return via full compiler for report
        from robotir.compiler import Compiler, CompilerOptions
        opts = CompilerOptions(
            backend=self._backend, profile=self._profile,
            analyze=True, verify_safety=True, infer_capabilities=True,
            generate_report=True,
        )
        result = Compiler().compile_string(yaml, opts)
        return result, t
