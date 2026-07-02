"""
Shared pytest fixtures for the RobotIR test suite.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    CommentNode,
    IONode,
    IOOperation,
    MotionNode,
    MotionType,
    SkillCallNode,
    SourceLocation,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Parameter, Program, ProgramMetadata, Skill
from robotir.ir.types import Float, Pose

_LOC = SourceLocation(file="test", line=1)

# ---------------------------------------------------------------------------
# Simple pick-and-place program fixture
# ---------------------------------------------------------------------------

@pytest.fixture()
def simple_motion_program() -> Program:
    """A minimal valid program with two motion nodes."""
    body = (
        MotionNode(
            motion_type=MotionType.MOVE_J,
            target=[0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0],
            speed=0.5,
            acceleration=0.5,
            loc=_LOC,
        ),
        MotionNode(
            motion_type=MotionType.MOVE_L,
            target=[0.4, -0.2, 0.3, 3.14159, 0.0, 0.0],
            speed=0.2,
            acceleration=0.3,
            loc=_LOC,
        ),
    )
    skill = Skill(
        name="test_skill",
        body=body,
        entry=True,
    )
    return Program(
        robotir_version="0.1",
        skills={"test_skill": skill},
        entry_point="test_skill",
        metadata=ProgramMetadata(name="Test", author="Tests"),
    )


@pytest.fixture()
def multi_skill_program() -> Program:
    """A program with two skills where main calls helper."""
    helper = Skill(
        name="helper",
        body=(CommentNode(text="I am a helper", loc=_LOC),),
    )
    main = Skill(
        name="main",
        body=(
            SkillCallNode(skill_name="helper", loc=_LOC),
            MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.3, 0.0, 0.4, 3.14159, 0.0, 0.0],
                speed=0.3,
                acceleration=0.4,
                loc=_LOC,
            ),
        ),
        entry=True,
    )
    return Program(
        robotir_version="0.1",
        skills={"helper": helper, "main": main},
        entry_point="main",
        metadata=ProgramMetadata(name="MultiSkill"),
    )


@pytest.fixture()
def ur5e_profile() -> RobotProfile:
    """UR5e capability profile loaded from the bundled YAML file."""
    profiles_dir = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"
    return RobotProfile.from_yaml_file(profiles_dir / "ur5e.yaml")


@pytest.fixture()
def minimal_yaml() -> str:
    return textwrap.dedent("""\
        robotir_version: "0.1"
        metadata:
          name: Minimal
        skills:
          - name: go_home
            body:
              - type: MoveJ
                target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
                speed: 0.4
                acceleration: 0.4
    """)


@pytest.fixture()
def full_yaml() -> str:
    return textwrap.dedent("""\
        robotir_version: "0.1"
        metadata:
          name: Full Test
          author: Pytest
        entry_point: main
        skills:
          - name: open_gripper
            body:
              - type: SetDO
                channel: 0
                value: false
              - type: WaitTime
                duration: 0.3

          - name: main
            entry: true
            parameters:
              - name: pick_pose
                type: Pose
              - name: speed
                type: Float
                default: 0.3
            body:
              - type: MoveJ
                target: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
                speed: 0.5
                acceleration: 0.5
                blend_radius: 0.01
              - type: MoveL
                target: pick_pose
                speed: 0.2
                acceleration: 0.3
              - type: Call
                skill: open_gripper
              - type: If
                condition: get_digital_in(1) == True
                then:
                  - type: Comment
                    text: Grasp confirmed
                else:
                  - type: Comment
                    text: Grasp failed
              - type: Loop
                count: 3
                body:
                  - type: WaitTime
                    duration: 0.1
    """)


# ---------------------------------------------------------------------------
# Golden file option (Version 2)
# ---------------------------------------------------------------------------

def pytest_addoption(parser):
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="Regenerate golden files instead of comparing.",
    )
