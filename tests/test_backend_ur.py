"""
Tests for the Universal Robots URScript backend.
"""

from __future__ import annotations

import pytest

from robotir.backend.registry import BackendRegistry
from robotir.backend.ur.backend import URScriptBackend
from robotir.backend.ur.emitter import URScriptEmitter
from robotir.backend.ur.intrinsics import (
    joints_to_urscript,
    pose_to_urscript,
    sanitise_identifier,
    scale_accel,
    scale_speed,
)
from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    IONode,
    IOOperation,
    IfNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    SourceLocation,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill

# Trigger registration
import robotir.backend.ur.backend  # noqa: F401

_LOC = SourceLocation(file="test", line=1)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _compile(program: Program, profile: RobotProfile) -> str:
    backend = URScriptBackend()
    result = backend.compile(program, profile)
    return result.source_code


def _skill_source(skill: Skill, profile: RobotProfile) -> str:
    emitter = URScriptEmitter(profile=profile)
    return emitter.emit_skill(skill)


# ---------------------------------------------------------------------------
# Intrinsics
# ---------------------------------------------------------------------------

class TestIntrinsics:
    def test_pose_list_to_urscript(self) -> None:
        result = pose_to_urscript([0.1, 0.2, 0.3, 3.14, 0.0, 0.0])
        assert result.startswith("p[")
        assert result.endswith("]")
        assert "0.100000" in result

    def test_pose_variable_passthrough(self) -> None:
        assert pose_to_urscript("my_pose") == "my_pose"

    def test_pose_wrong_length_raises(self) -> None:
        with pytest.raises(ValueError):
            pose_to_urscript([1.0, 2.0])  # only 2 elements

    def test_joints_list_to_urscript(self) -> None:
        result = joints_to_urscript([0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0])
        assert result.startswith("[")
        assert result.endswith("]")

    def test_joints_variable_passthrough(self) -> None:
        assert joints_to_urscript("home") == "home"

    def test_scale_speed(self) -> None:
        assert scale_speed(0.5, 1.0) == pytest.approx(0.5)
        assert scale_speed(0.0, 1.0) == pytest.approx(0.001)  # min clamp

    def test_scale_accel(self) -> None:
        assert scale_accel(1.0, 1.3) == pytest.approx(1.3)

    def test_sanitise_identifier_spaces(self) -> None:
        assert sanitise_identifier("pick and place") == "pick_and_place"

    def test_sanitise_identifier_leading_digit(self) -> None:
        result = sanitise_identifier("3d_scan")
        assert result[0].isalpha() or result[0] == "_"

    def test_sanitise_identifier_valid(self) -> None:
        assert sanitise_identifier("pick_and_place") == "pick_and_place"


# ---------------------------------------------------------------------------
# Backend registration
# ---------------------------------------------------------------------------

class TestBackendRegistry:
    def test_urscript_registered(self) -> None:
        backend = BackendRegistry.get("urscript")
        assert backend is not None
        assert isinstance(backend, URScriptBackend)

    def test_backend_name(self) -> None:
        assert URScriptBackend().name == "urscript"

    def test_backend_description(self) -> None:
        assert "URScript" in URScriptBackend().description

    def test_supported_robots_includes_ur5e(self) -> None:
        assert "ur5e" in URScriptBackend().supported_robots


# ---------------------------------------------------------------------------
# Motion code generation
# ---------------------------------------------------------------------------

class TestMotionEmission:
    def test_movej_emits_movej(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_J,
                target=[0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0],
                speed=0.5,
                acceleration=0.5,
                loc=_LOC,
            ),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "movej(" in source

    def test_movel_emits_movel(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.2, 0.3, 0.0, 0.0, 0.0],
                speed=0.3,
                acceleration=0.4,
                loc=_LOC,
            ),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "movel(" in source

    def test_movec_emits_movec(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_C,
                target=[0.5, 0.0, 0.3, 0.0, 0.0, 0.0],
                via=[0.3, 0.2, 0.3, 0.0, 0.0, 0.0],
                speed=0.2,
                acceleration=0.4,
                loc=_LOC,
            ),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "movec(" in source

    def test_blend_radius_in_output(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
                speed=0.3,
                acceleration=0.4,
                blend_radius=0.02,
                loc=_LOC,
            ),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "r=0.02" in source

    def test_pose_literal_as_p_bracket(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.2, 0.3, 3.14, 0.0, 0.0],
                speed=0.3,
                acceleration=0.4,
                loc=_LOC,
            ),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "p[" in source

    def test_variable_target_passed_through(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_L,
                target="pick_pose",  # variable reference
                speed=0.3,
                acceleration=0.4,
                loc=_LOC,
            ),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "pick_pose" in source


# ---------------------------------------------------------------------------
# I/O code generation
# ---------------------------------------------------------------------------

class TestIOEmission:
    def test_set_do_true(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "set_digital_out(0, True)" in source

    def test_set_do_false(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(operation=IOOperation.SET_DO, channel=1, value=False, loc=_LOC),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "set_digital_out(1, False)" in source

    def test_set_ao(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(operation=IOOperation.SET_AO, channel=0, value=0.75, loc=_LOC),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "set_analog_out(0," in source
        assert "0.7500" in source

    def test_wait_di(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(operation=IOOperation.WAIT_DI, channel=1, value=True, loc=_LOC),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "get_digital_in(1)" in source

    def test_read_di(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(
                operation=IOOperation.READ_DI,
                channel=2,
                variable="sensor_val",
                loc=_LOC,
            ),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "sensor_val = get_digital_in(2)" in source


# ---------------------------------------------------------------------------
# Control flow code generation
# ---------------------------------------------------------------------------

class TestControlFlowEmission:
    def test_if_emits_if_end(self, ur5e_profile: RobotProfile) -> None:
        if_node = IfNode(
            condition="x > 0",
            then_body=(CommentNode(text="yes", loc=_LOC),),
            else_body=(CommentNode(text="no", loc=_LOC),),
            loc=_LOC,
        )
        skill = Skill(name="test", body=(if_node,))
        source = _skill_source(skill, ur5e_profile)
        assert "if x > 0:" in source
        assert "else:" in source
        assert "end" in source

    def test_loop_count_emits_while(self, ur5e_profile: RobotProfile) -> None:
        loop = LoopNode(
            count=3,
            body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.1, loc=_LOC),),
            loc=_LOC,
        )
        skill = Skill(name="test", body=(loop,))
        source = _skill_source(skill, ur5e_profile)
        assert "while" in source
        assert "< 3" in source

    def test_loop_condition_emits_while(self, ur5e_profile: RobotProfile) -> None:
        loop = LoopNode(
            condition="running == True",
            body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.05, loc=_LOC),),
            loc=_LOC,
        )
        skill = Skill(name="test", body=(loop,))
        source = _skill_source(skill, ur5e_profile)
        assert "while running == True:" in source


# ---------------------------------------------------------------------------
# Wait code generation
# ---------------------------------------------------------------------------

class TestWaitEmission:
    def test_wait_time_emits_sleep(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.5, loc=_LOC),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "sleep(1.5000)" in source

    def test_wait_condition_emits_while(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(WaitNode(wait_type=WaitType.WAIT_CONDITION, condition="sensor == True", loc=_LOC),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "while not (sensor == True):" in source


# ---------------------------------------------------------------------------
# Assignment and comment
# ---------------------------------------------------------------------------

class TestAssignAndComment:
    def test_assign_emits_assignment(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(AssignNode(variable="my_var", value=42, loc=_LOC),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "my_var = 42" in source

    def test_comment_emits_hash(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(CommentNode(text="hello world", loc=_LOC),),
        )
        source = _skill_source(skill, ur5e_profile)
        assert "# hello world" in source


# ---------------------------------------------------------------------------
# Full program compilation
# ---------------------------------------------------------------------------

class TestFullCompilation:
    def test_compile_simple_program(
        self, simple_motion_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        source = _compile(simple_motion_program, ur5e_profile)
        assert "def test_skill(" in source
        assert "end" in source

    def test_compile_multi_skill(
        self, multi_skill_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        source = _compile(multi_skill_program, ur5e_profile)
        assert "def helper(" in source
        assert "def main(" in source

    def test_header_contains_robot_id(
        self, simple_motion_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        source = _compile(simple_motion_program, ur5e_profile)
        assert "ur5e" in source

    def test_header_contains_robotir_version(
        self, simple_motion_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        source = _compile(simple_motion_program, ur5e_profile)
        assert "RobotIR" in source

    def test_main_entry_generated(
        self, simple_motion_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        source = _compile(simple_motion_program, ur5e_profile)
        assert "def main():" in source
        assert "main()" in source

    def test_compilation_result_backend_name(
        self, simple_motion_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        result = URScriptBackend().compile(simple_motion_program, ur5e_profile)
        assert result.backend_name == "urscript"
        assert result.robot_id == "ur5e"

    def test_skill_call_emits_function_call(
        self, multi_skill_program: Program, ur5e_profile: RobotProfile
    ) -> None:
        source = _compile(multi_skill_program, ur5e_profile)
        assert "helper()" in source

    def test_empty_skill_body_handled(self, ur5e_profile: RobotProfile) -> None:
        skill = Skill(name="empty_skill", body=())
        prog = Program(
            robotir_version="0.1",
            skills={"empty_skill": skill},
            metadata=ProgramMetadata(),
        )
        source = _compile(prog, ur5e_profile)
        assert "def empty_skill(" in source
        assert "empty skill body" in source
