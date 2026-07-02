"""Tests for the RobotIR Research Report Generator — Version 4."""
from __future__ import annotations
import json
from pathlib import Path
import pytest
import robotir.backend.ur.backend  # noqa: F401
from robotir.benchmark.runner import BenchmarkResult, BenchmarkSuite
from robotir.capability.profile import RobotProfile
from robotir.compiler import Compiler, CompilerOptions
from robotir.report.research_report import ResearchReportGenerator

_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"
_YAML = """\
robotir_version: "0.1"
metadata:
  name: ResearchTest
  author: Pytest
skills:
  - name: main
    entry: true
    body:
      - type: MoveJ
        target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        speed: 0.4
        acceleration: 0.4
      - type: SetDO
        channel: 0
        value: true
"""

@pytest.fixture()
def ur5e() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")

@pytest.fixture()
def result(ur5e):
    opts = CompilerOptions(backend="urscript", profile=ur5e,
                           analyze=True, verify_safety=True,
                           infer_capabilities=True, generate_report=True)
    return Compiler().compile_string(_YAML, opts)

@pytest.fixture()
def gen() -> ResearchReportGenerator:
    return ResearchReportGenerator()

@pytest.fixture()
def suite() -> BenchmarkSuite:
    s = BenchmarkSuite(name="test-suite")
    s.add(BenchmarkResult("a", "a.yaml", "urscript", "ur5e", True,
                          total_ms=4.5, input_nodes=5, output_lines=15))
    s.add(BenchmarkResult("b", "b.yaml", "urscript", "ur5e", True,
                          total_ms=3.2, input_nodes=3, output_lines=10))
    return s

class TestCompilerReport:
    def test_returns_markdown(self, gen, result) -> None:
        md = gen.compiler_report(result)
        assert "#" in md

    def test_contains_program_name(self, gen, result) -> None:
        md = gen.compiler_report(result)
        assert "ResearchTest" in md

    def test_contains_backend(self, gen, result) -> None:
        md = gen.compiler_report(result)
        assert "urscript" in md

    def test_contains_skill_count(self, gen, result) -> None:
        md = gen.compiler_report(result)
        assert "1" in md

    def test_contains_pass_fail(self, gen, result) -> None:
        md = gen.compiler_report(result)
        assert "PASS" in md or "FAIL" in md

    def test_contains_optimization_section(self, gen, result) -> None:
        md = gen.compiler_report(result)
        assert "Optimization" in md

    def test_contains_capabilities(self, gen, result) -> None:
        md = gen.compiler_report(result)
        assert "Capabilities" in md or "capabilities" in md

    def test_no_report_data(self, gen) -> None:
        from robotir.compiler import CompilerResult
        r = CompilerResult(success=False)
        md = gen.compiler_report(r)
        assert "No report" in md

class TestBenchmarkReport:
    def test_returns_markdown(self, gen, suite) -> None:
        md = gen.benchmark_report(suite)
        assert "#" in md

    def test_contains_suite_name(self, gen, suite) -> None:
        md = gen.benchmark_report(suite)
        assert "test-suite" in md

    def test_contains_results_table(self, gen, suite) -> None:
        md = gen.benchmark_report(suite)
        assert "|" in md

    def test_contains_pass_rate(self, gen, suite) -> None:
        md = gen.benchmark_report(suite)
        assert "100" in md  # 2/2 = 100%

    def test_contains_avg_time(self, gen, suite) -> None:
        md = gen.benchmark_report(suite)
        assert "ms" in md.lower() or "time" in md.lower()

class TestOptimizationReport:
    def test_returns_markdown(self, gen, result) -> None:
        md = gen.optimization_report(result)
        assert "#" in md

    def test_contains_pass_names(self, gen, result) -> None:
        md = gen.optimization_report(result)
        assert "dead-skill-elimination" in md or "constant-folding" in md

    def test_contains_total(self, gen, result) -> None:
        md = gen.optimization_report(result)
        assert "Total" in md

class TestCapabilityReport:
    def test_returns_markdown(self, gen, result) -> None:
        md = gen.capability_report(result)
        assert "#" in md

    def test_contains_capabilities(self, gen, result) -> None:
        md = gen.capability_report(result)
        assert "JOINT_MOTION" in md or "DIGITAL_OUTPUT" in md

    def test_compatible_message(self, gen, result) -> None:
        md = gen.capability_report(result)
        assert "compatible" in md.lower() or "supported" in md.lower()

class TestSafetyReport:
    def test_returns_markdown(self, gen, result) -> None:
        md = gen.safety_report(result)
        assert "#" in md

    def test_safe_status(self, gen, result) -> None:
        md = gen.safety_report(result)
        assert "SAFE" in md

    def test_no_safety_data(self, gen) -> None:
        from robotir.compiler import CompilerResult
        r = CompilerResult(success=True)
        md = gen.safety_report(r)
        assert "not run" in md.lower() or "Safety" in md

class TestSaveAll:
    def test_save_all_creates_files(self, gen, result, tmp_path) -> None:
        saved = gen.save_all(result, output_dir=tmp_path)
        names = [f.name for f in saved]
        assert "compiler_report.md" in names
        assert "optimization_report.md" in names
        assert "capability_report.md" in names
        assert "safety_report.md" in names

    def test_save_all_with_suite(self, gen, result, suite, tmp_path) -> None:
        saved = gen.save_all(result, suite=suite, output_dir=tmp_path)
        names = [f.name for f in saved]
        assert "benchmark_report.md" in names

    def test_files_are_nonempty(self, gen, result, tmp_path) -> None:
        saved = gen.save_all(result, output_dir=tmp_path)
        for f in saved:
            assert f.stat().st_size > 0
