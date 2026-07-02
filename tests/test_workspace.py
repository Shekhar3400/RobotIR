"""
Tests for the RobotIR Workspace Analyzer — Version 3.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from robotir.capability.profile import RobotProfile
from robotir.diagnostics.engine import DiagnosticCode
from robotir.ir.nodes import MotionNode, MotionType, SourceLocation
from robotir.ir.program import Program, ProgramMetadata, Skill
from robotir.workspace.analyzer import WorkspaceAnalyzer

_LOC = SourceLocation(file="test", line=1)
_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"


def _program_with_motion(target, motion_type=MotionType.MOVE_L) -> Program:
    node = MotionNode(
        motion_type=motion_type,
        target=target,
        speed=0.3,
        acceleration=0.4,
        loc=_LOC,
    )
    skill = Skill(name="test", body=(node,), entry=True)
    return Program(
        robotir_version="0.1",
        skills={"test": skill},
        entry_point="test",
        metadata=ProgramMetadata(),
    )


@pytest.fixture()
def ur5e_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "ur5e.yaml")


@pytest.fixture()
def bounded_profile() -> RobotProfile:
    """A profile with a defined reach limit for testing."""
    yaml_str = """
robot_id: test_bot
manufacturer: TestCo
model: TestArm
dof: 6
supported_motion_types: [MoveJ, MoveL]
max_tcp_speed: 1.0
max_tcp_acceleration: 1.3
max_payload_kg: 5.0
has_force_control: false
io_channels: []
max_reach_m: 0.85
joint_limits:
  - [-360, 360]
  - [-360, 360]
  - [-360, 360]
  - [-360, 360]
  - [-360, 360]
  - [-360, 360]
"""
    return RobotProfile.from_yaml_string(yaml_str)


class TestWorkspaceAnalyzer:
    def test_reachable_target_passes(self, bounded_profile: RobotProfile) -> None:
        # Close target well within 0.85m reach
        prog = _program_with_motion([0.3, 0.0, 0.3, 0.0, 0.0, 0.0])
        result = WorkspaceAnalyzer().analyze(prog, bounded_profile)
        assert result.is_valid

    def test_unreachable_target_is_error(self, bounded_profile: RobotProfile) -> None:
        # Target at 1.5m — exceeds 0.85m reach
        prog = _program_with_motion([1.0, 0.8, 0.5, 0.0, 0.0, 0.0])
        result = WorkspaceAnalyzer().analyze(prog, bounded_profile)
        assert not result.is_valid
        assert result.engine.by_code(DiagnosticCode.WORKSPACE_TARGET_UNREACHABLE)

    def test_no_reach_limit_always_passes(self, ur5e_profile: RobotProfile) -> None:
        # ur5e profile has no max_reach_m in extra — all targets pass
        prog = _program_with_motion([2.0, 2.0, 2.0, 0.0, 0.0, 0.0])
        result = WorkspaceAnalyzer().analyze(prog, ur5e_profile)
        assert result.is_valid

    def test_variable_target_not_checked(self, bounded_profile: RobotProfile) -> None:
        # String targets (variable refs) cannot be checked at compile time
        prog = _program_with_motion("far_pose")
        result = WorkspaceAnalyzer().analyze(prog, bounded_profile)
        assert result.is_valid

    def test_result_str_valid(self, ur5e_profile: RobotProfile) -> None:
        prog = _program_with_motion([0.3, 0.0, 0.3, 0.0, 0.0, 0.0])
        result = WorkspaceAnalyzer().analyze(prog, ur5e_profile)
        assert "no issues" in str(result).lower()

    def test_result_str_invalid(self, bounded_profile: RobotProfile) -> None:
        prog = _program_with_motion([2.0, 2.0, 2.0, 0.0, 0.0, 0.0])
        result = WorkspaceAnalyzer().analyze(prog, bounded_profile)
        assert "error" in str(result).lower()

    def test_error_count(self, bounded_profile: RobotProfile) -> None:
        prog = _program_with_motion([2.0, 2.0, 2.0, 0.0, 0.0, 0.0])
        result = WorkspaceAnalyzer().analyze(prog, bounded_profile)
        assert result.error_count >= 1

    def test_movej_target_not_range_checked_without_limits(
        self, ur5e_profile: RobotProfile
    ) -> None:
        prog = _program_with_motion(
            [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0],
            motion_type=MotionType.MOVE_J,
        )
        result = WorkspaceAnalyzer().analyze(prog, ur5e_profile)
        assert result.is_valid
