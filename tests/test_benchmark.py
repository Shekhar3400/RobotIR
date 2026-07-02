"""Tests for the RobotIR Benchmark Framework — Version 4."""
from __future__ import annotations
from pathlib import Path
import pytest
import robotir.backend.ur.backend  # noqa: F401
import robotir.backend.rapid.backend  # noqa: F401
from robotir.benchmark.runner import BenchmarkResult, BenchmarkRunner, BenchmarkSuite, StageTiming
from robotir.capability.profile import RobotProfile

_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"
_BENCH = Path(__file__).parent.parent / "benchmarks" / "programs"

_SIMPLE = """\
robotir_version: "0.1"
metadata:
  name: BenchmarkTest
skills:
  - name: go
    entry: true
    body:
      - type: MoveJ
        target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        speed: 0.4
        acceleration: 0.4
"""

@pytest.fixture()
def ur5e() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")

@pytest.fixture()
def runner(ur5e) -> BenchmarkRunner:
    return BenchmarkRunner(profile=ur5e, warmup_runs=0, measure_runs=1)

class TestBenchmarkResult:
    def test_format_contains_name(self) -> None:
        r = BenchmarkResult(name="test", source_file="f.yaml", backend="urscript",
                            robot_id="ur5e", success=True, total_ms=5.0)
        assert "test" in r.format()

    def test_format_shows_pass(self) -> None:
        r = BenchmarkResult(name="x", source_file="f.yaml", backend="urscript",
                            robot_id="ur5e", success=True)
        assert "PASS" in r.format()

    def test_format_shows_fail(self) -> None:
        r = BenchmarkResult(name="x", source_file="f.yaml", backend="urscript",
                            robot_id="ur5e", success=False, error_message="oops")
        assert "FAIL" in r.format()

    def test_optimization_ratio_zero_nodes(self) -> None:
        r = BenchmarkResult(name="x", source_file="f.yaml", backend="urscript",
                            robot_id="ur5e", success=True, input_nodes=0)
        assert r.optimization_ratio == 0.0

    def test_optimization_ratio_computed(self) -> None:
        r = BenchmarkResult(name="x", source_file="f.yaml", backend="urscript",
                            robot_id="ur5e", success=True, input_nodes=10,
                            optimizer_changes=2)
        assert abs(r.optimization_ratio - 0.2) < 1e-9

    def test_stage_timings_in_format(self) -> None:
        r = BenchmarkResult(name="x", source_file="f.yaml", backend="urscript",
                            robot_id="ur5e", success=True,
                            stage_timings=[StageTiming("parse", 1.5)])
        assert "parse" in r.format()

    def test_str_delegates_to_format(self) -> None:
        r = BenchmarkResult(name="x", source_file="f.yaml", backend="urscript",
                            robot_id="ur5e", success=True)
        assert str(r) == r.format()

class TestStageTiming:
    def test_str_format(self) -> None:
        s = StageTiming("parse", 2.345)
        text = str(s)
        assert "parse" in text
        assert "2.345" in text

class TestBenchmarkSuite:
    def _make_suite(self) -> BenchmarkSuite:
        suite = BenchmarkSuite(name="test-suite")
        suite.add(BenchmarkResult("a", "a.yaml", "urscript", "ur5e", True,
                                  total_ms=5.0, input_nodes=3, output_lines=10))
        suite.add(BenchmarkResult("b", "b.yaml", "urscript", "ur5e", True,
                                  total_ms=3.0, input_nodes=2, output_lines=8))
        suite.add(BenchmarkResult("c", "c.yaml", "urscript", "ur5e", False,
                                  error_message="parse error"))
        return suite

    def test_passed_count(self) -> None:
        assert len(self._make_suite().passed) == 2

    def test_failed_count(self) -> None:
        assert len(self._make_suite().failed) == 1

    def test_pass_rate(self) -> None:
        assert abs(self._make_suite().pass_rate - 66.666) < 0.1

    def test_avg_total_ms(self) -> None:
        assert abs(self._make_suite().avg_total_ms() - 4.0) < 0.01

    def test_min_max(self) -> None:
        s = self._make_suite()
        assert s.min_total_ms() == pytest.approx(3.0)
        assert s.max_total_ms() == pytest.approx(5.0)

    def test_total_input_nodes(self) -> None:
        assert self._make_suite().total_input_nodes() == 5

    def test_format_summary_contains_suite_name(self) -> None:
        assert "test-suite" in self._make_suite().format_summary()

    def test_format_table_has_header(self) -> None:
        t = self._make_suite().format_table()
        assert "Name" in t
        assert "ms" in t

    def test_to_markdown_contains_table(self) -> None:
        md = self._make_suite().to_markdown()
        assert "|" in md
        assert "test-suite" in md

    def test_empty_suite(self) -> None:
        s = BenchmarkSuite(name="empty")
        assert s.pass_rate == 0.0
        assert s.avg_total_ms() == 0.0

class TestBenchmarkRunner:
    def test_run_yaml_success(self, runner: BenchmarkRunner) -> None:
        result = runner.run_yaml(_SIMPLE, "simple-test")
        assert result.success
        assert result.name == "simple-test"
        assert result.backend == "urscript"

    def test_run_yaml_total_ms_positive(self, runner: BenchmarkRunner) -> None:
        result = runner.run_yaml(_SIMPLE, "timing-test")
        assert result.total_ms > 0

    def test_run_yaml_stage_timings_populated(self, runner: BenchmarkRunner) -> None:
        result = runner.run_yaml(_SIMPLE, "stages-test")
        assert len(result.stage_timings) > 0

    def test_run_yaml_output_lines(self, runner: BenchmarkRunner) -> None:
        result = runner.run_yaml(_SIMPLE, "lines-test")
        assert result.output_lines > 0

    def test_run_yaml_input_nodes(self, runner: BenchmarkRunner) -> None:
        result = runner.run_yaml(_SIMPLE, "nodes-test")
        assert result.input_nodes >= 1

    def test_run_yaml_invalid_fails_gracefully(self, runner: BenchmarkRunner) -> None:
        result = runner.run_yaml("}{invalid yaml", "bad-yaml")
        assert not result.success
        assert result.error_message != ""

    def test_run_file_beginner(self, runner: BenchmarkRunner) -> None:
        f = _BENCH / "beginner" / "b01_go_home.robotir.yaml"
        result = runner.run_file(f)
        assert result.success

    def test_run_directory(self, runner: BenchmarkRunner) -> None:
        suite = runner.run_directory(_BENCH / "beginner", label="beginner-suite")
        assert len(suite.results) >= 5
        assert suite.name == "beginner-suite"

    def test_suite_pass_rate_beginner(self, runner: BenchmarkRunner) -> None:
        suite = runner.run_directory(_BENCH / "beginner", label="beginner")
        assert suite.pass_rate > 80.0

    def test_run_intermediate(self, runner: BenchmarkRunner) -> None:
        suite = runner.run_directory(_BENCH / "intermediate", label="intermediate")
        assert len(suite.results) >= 5

    def test_run_advanced(self, runner: BenchmarkRunner) -> None:
        suite = runner.run_directory(_BENCH / "advanced", label="advanced")
        assert len(suite.results) >= 5
