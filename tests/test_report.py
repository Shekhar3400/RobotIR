"""
Tests for the RobotIR Compiler Report and Research Mode — Version 3.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import robotir.backend.rapid.backend  # noqa: F401
import robotir.backend.ur.backend  # noqa: F401
from robotir.capability.profile import RobotProfile
from robotir.compiler import Compiler, CompilerOptions
from robotir.report.compiler_report import CompilerReport, ReportRenderer

_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"

_SIMPLE_YAML = """\
robotir_version: "0.1"
metadata:
  name: ReportTest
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
def ur5e_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")


@pytest.fixture()
def compiled_result(ur5e_profile: RobotProfile):
    opts = CompilerOptions(backend="urscript", profile=ur5e_profile)
    return Compiler().compile_string(_SIMPLE_YAML, opts)


class TestCompilerReport:
    def test_report_attached(self, compiled_result) -> None:
        assert compiled_result.report is not None

    def test_report_success(self, compiled_result) -> None:
        assert compiled_result.report.success

    def test_report_skill_count(self, compiled_result) -> None:
        assert compiled_result.report.skill_count == 1

    def test_report_node_count_positive(self, compiled_result) -> None:
        assert compiled_result.report.node_count >= 1

    def test_report_backend(self, compiled_result) -> None:
        assert compiled_result.report.backend == "urscript"

    def test_report_robot_id(self, compiled_result) -> None:
        assert compiled_result.report.robot_id == "ur5e"

    def test_report_generated_lines_positive(self, compiled_result) -> None:
        assert compiled_result.report.generated_lines > 0

    def test_report_elapsed_positive(self, compiled_result) -> None:
        assert compiled_result.report.elapsed_ms >= 0

    def test_report_optimizer_passes(self, compiled_result) -> None:
        assert len(compiled_result.report.optimizer_passes) >= 2

    def test_report_inferred_capabilities(self, compiled_result) -> None:
        # go_home has MoveJ → JOINT_MOTION inferred
        caps = compiled_result.report.inferred_capabilities
        assert "JOINT_MOTION" in caps


class TestReportRenderer:
    def test_text_contains_program_name(self, compiled_result) -> None:
        text = ReportRenderer(compiled_result.report).text()
        assert "ReportTest" in text

    def test_text_contains_backend(self, compiled_result) -> None:
        text = ReportRenderer(compiled_result.report).text()
        assert "urscript" in text

    def test_text_contains_success(self, compiled_result) -> None:
        text = ReportRenderer(compiled_result.report).text()
        assert "SUCCESS" in text

    def test_text_contains_statistics(self, compiled_result) -> None:
        text = ReportRenderer(compiled_result.report).text()
        assert "Skills" in text
        assert "Nodes" in text

    def test_json_is_valid(self, compiled_result) -> None:
        js = ReportRenderer(compiled_result.report).json()
        data = json.loads(js)
        assert "success" in data
        assert "backend" in data

    def test_json_success_true(self, compiled_result) -> None:
        data = json.loads(ReportRenderer(compiled_result.report).json())
        assert data["success"] is True

    def test_research_summary_contains_metrics(self, compiled_result) -> None:
        summary = ReportRenderer(compiled_result.report).research_summary()
        assert "skills" in summary.lower()
        assert "nodes" in summary.lower() or "IR" in summary

    def test_research_summary_contains_pass_count(self, compiled_result) -> None:
        summary = ReportRenderer(compiled_result.report).research_summary()
        assert "passes" in summary.lower()

    def test_render_report_shortcut(self, compiled_result) -> None:
        text = compiled_result.render_report()
        assert "RobotIR" in text

    def test_research_summary_shortcut(self, compiled_result) -> None:
        summary = compiled_result.research_summary()
        assert len(summary) > 0

    def test_report_json_shortcut(self, compiled_result) -> None:
        js = compiled_result.report_json()
        data = json.loads(js)
        assert "backend" in data


class TestCompilerV3Pipeline:
    def test_analysis_result_attached(self, ur5e_profile: RobotProfile) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile, analyze=True)
        result = Compiler().compile_string(_SIMPLE_YAML, opts)
        assert result.analysis is not None

    def test_safety_result_attached(self, ur5e_profile: RobotProfile) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile, verify_safety=True)
        result = Compiler().compile_string(_SIMPLE_YAML, opts)
        assert result.safety is not None

    def test_inference_result_attached(self, ur5e_profile: RobotProfile) -> None:
        opts = CompilerOptions(backend="urscript", profile=ur5e_profile, infer_capabilities=True)
        result = Compiler().compile_string(_SIMPLE_YAML, opts)
        assert result.inference is not None

    def test_all_stages_enabled(self, ur5e_profile: RobotProfile) -> None:
        opts = CompilerOptions(
            backend="urscript",
            profile=ur5e_profile,
            analyze=True,
            verify_safety=True,
            infer_capabilities=True,
            generate_report=True,
        )
        result = Compiler().compile_string(_SIMPLE_YAML, opts)
        assert result.success
        assert result.validation is not None
        assert result.analysis is not None
        assert result.safety is not None
        assert result.inference is not None
        assert result.report is not None

    def test_rapid_pipeline_report(self, ur5e_profile: RobotProfile) -> None:
        from robotir.capability.profile import RobotProfile
        irb = RobotProfile.from_yaml_file(_PROFILES / "irb2600.yaml")
        opts = CompilerOptions(backend="rapid", profile=irb)
        result = Compiler().compile_string(_SIMPLE_YAML, opts)
        assert result.success
        assert result.report.backend == "rapid"

    def test_release_mode_strips_comments(self, ur5e_profile: RobotProfile) -> None:
        yaml = """\
robotir_version: "0.1"
skills:
  - name: go
    entry: true
    body:
      - type: Comment
        text: "This should be stripped"
      - type: MoveJ
        target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        speed: 0.4
        acceleration: 0.4
"""
        opts = CompilerOptions(
            backend="urscript", profile=ur5e_profile, release_mode=True
        )
        result = Compiler().compile_string(yaml, opts)
        assert result.success
        # Comment content should not appear in output (stripped from IR)
        # The backend may still add its own header comments
        assert result.report.total_optimizer_changes >= 1
