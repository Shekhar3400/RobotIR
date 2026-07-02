"""
Tests for the ABB RAPID backend — Version 2.
"""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from robotir.backend.rapid.backend import RAPIDBackend
from robotir.backend.rapid.emitter import RAPIDEmitter
from robotir.backend.rapid.intrinsics import (
    blend_to_zone_data,
    fraction_to_speed_data,
    joints_to_jointtarget,
    pose_to_robtarget,
    sanitise_identifier,
)
from robotir.backend.registry import BackendRegistry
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

import robotir.backend.rapid.backend  # noqa: F401 — trigger registration

_LOC = SourceLocation(file="test", line=1)


@pytest.fixture()
def irb2600_profile() -> RobotProfile:
    profiles_dir = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"
    return RobotProfile.from_yaml_file(profiles_dir / "irb2600.yaml")


def _make_program(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=next(iter(skills)),
        metadata=ProgramMetadata(name="TestProgram", author="Pytest"),
    )


def _make_skill(name: str, *nodes, entry: bool = True) -> tuple[str, Skill]:
    return name, Skill(name=name, body=tuple(nodes), entry=entry)


def _compile(program: Program, profile: RobotProfile) -> str:
    return RAPIDBackend().compile(program, profile).source_code


def _emit(skill: Skill, profile: RobotProfile, module: str = "Test") -> str:
    emitter = RAPIDEmitter(module_name=module, profile=profile)
    emitter.emit_skill(skill)
    return emitter.render()


# ---------------------------------------------------------------------------
# Intrinsics
# ---------------------------------------------------------------------------

class TestRAPIDIntrinsics:
    def test_speed_data_low(self) -> None:
        assert fraction_to_speed_data(0.1) == "v100"

    def test_speed_data_medium(self) -> None:
        assert fraction_to_speed_data(0.5) == "v500"

    def test_speed_data_full(self) -> None:
        assert fraction_to_speed_data(1.0) == "v1000"

    def test_speed_data_minimum_clamp(self) -> None:
        result = fraction_to_speed_data(0.0)
        assert result == "v5"

    def test_zone_fine(self) -> None:
        assert blend_to_zone_data(0.0) == "fine"

    def test_zone_small_blend(self) -> None:
        assert blend_to_zone_data(0.01) in ("z5", "z10")

    def test_zone_medium_blend(self) -> None:
        assert blend_to_zone_data(0.02) in ("z10", "z20", "z30")

    def test_pose_list_creates_robtarget(self) -> None:
        decl, name = pose_to_robtarget([0.4, -0.2, 0.35, 3.14159, 0.0, 0.0], "p1")
        assert "CONST robtarget p1" in decl
        assert "400.0000" in decl   # x in mm
        assert "-200.0000" in decl  # y in mm

    def test_pose_variable_passthrough(self) -> None:
        decl, name = pose_to_robtarget("pick_pose", "p1")
        assert decl == ""
        assert name == "pick_pose"

    def test_joints_list_creates_jointtarget(self) -> None:
        joints = [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        decl, name = joints_to_jointtarget(joints, "j1")
        assert "CONST jointtarget j1" in decl
        assert "0.0000" in decl
        # -1.5708 rad ≈ -90 degrees
        assert "-90" in decl

    def test_joints_degrees_conversion(self) -> None:
        decl, _ = joints_to_jointtarget([math.pi / 2], "j1")
        assert "90.0000" in decl

    def test_sanitise_identifier_basic(self) -> None:
        assert sanitise_identifier("pick_and_place") == "pick_and_place"

    def test_sanitise_identifier_spaces(self) -> None:
        assert sanitise_identifier("pick and place") == "pick_and_place"

    def test_sanitise_identifier_leading_digit(self) -> None:
        result = sanitise_identifier("3d_scan")
        assert result[0] not in "0123456789"

    def test_sanitise_identifier_max_len(self) -> None:
        long_name = "a" * 50
        result = sanitise_identifier(long_name)
        assert len(result) <= 32


# ---------------------------------------------------------------------------
# Backend registration
# ---------------------------------------------------------------------------

class TestRAPIDBackendRegistry:
    def test_rapid_registered(self) -> None:
        backend = BackendRegistry.get("rapid")
        assert backend is not None
        assert isinstance(backend, RAPIDBackend)

    def test_backend_name(self) -> None:
        assert RAPIDBackend().name == "rapid"

    def test_backend_description(self) -> None:
        assert "RAPID" in RAPIDBackend().description

    def test_metadata_vendor(self) -> None:
        assert RAPIDBackend().metadata.vendor == "ABB"

    def test_metadata_language(self) -> None:
        assert RAPIDBackend().metadata.language == "RAPID"

    def test_metadata_extension(self) -> None:
        assert RAPIDBackend().metadata.file_extension == ".mod"

    def test_both_backends_registered(self) -> None:
        names = BackendRegistry.names()
        assert "urscript" in names
        assert "rapid" in names


# ---------------------------------------------------------------------------
# MODULE structure
# ---------------------------------------------------------------------------

class TestRAPIDModuleStructure:
    def test_module_block(self, irb2600_profile: RobotProfile) -> None:
        prog = _make_program(_make_skill(
            "s",
            CommentNode(text="hello", loc=_LOC),
        ))
        source = _compile(prog, irb2600_profile)
        assert "MODULE" in source
        assert "ENDMODULE" in source

    def test_proc_endproc(self, irb2600_profile: RobotProfile) -> None:
        prog = _make_program(_make_skill(
            "s",
            CommentNode(text="x", loc=_LOC),
        ))
        source = _compile(prog, irb2600_profile)
        assert "PROC s(" in source
        assert "ENDPROC" in source

    def test_header_contains_robot_id(self, irb2600_profile: RobotProfile) -> None:
        prog = _make_program(_make_skill("s", CommentNode(text="x", loc=_LOC)))
        source = _compile(prog, irb2600_profile)
        assert "irb2600" in source

    def test_header_comment_marker(self, irb2600_profile: RobotProfile) -> None:
        prog = _make_program(_make_skill("s", CommentNode(text="x", loc=_LOC)))
        source = _compile(prog, irb2600_profile)
        assert source.startswith("!")

    def test_main_proc_generated(self, irb2600_profile: RobotProfile) -> None:
        prog = _make_program(_make_skill("s", CommentNode(text="x", loc=_LOC)))
        source = _compile(prog, irb2600_profile)
        assert "PROC main(" in source


# ---------------------------------------------------------------------------
# Motion emission
# ---------------------------------------------------------------------------

class TestRAPIDMotionEmission:
    def test_movej_emits_moveabsj(self, irb2600_profile: RobotProfile) -> None:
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
        source = _emit(skill, irb2600_profile)
        assert "MoveAbsJ" in source
        assert "\\NoEOffs" in source

    def test_movel_emits_movel(self, irb2600_profile: RobotProfile) -> None:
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
        source = _emit(skill, irb2600_profile)
        assert "MoveL" in source
        assert "WObj:=wobj0" in source

    def test_movec_emits_movec(self, irb2600_profile: RobotProfile) -> None:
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
        source = _emit(skill, irb2600_profile)
        assert "MoveC" in source

    def test_fine_zone_for_zero_blend(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
                speed=0.3,
                acceleration=0.4,
                blend_radius=0.0,
                loc=_LOC,
            ),),
        )
        source = _emit(skill, irb2600_profile)
        assert "fine" in source

    def test_speed_data_in_output(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0],
                speed=0.5,
                acceleration=0.4,
                loc=_LOC,
            ),),
        )
        source = _emit(skill, irb2600_profile)
        assert "v" in source  # e.g. v500

    def test_robtarget_declaration_in_module(self, irb2600_profile: RobotProfile) -> None:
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
        source = _emit(skill, irb2600_profile)
        assert "CONST robtarget" in source

    def test_jointtarget_declaration_in_module(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_J,
                target=[0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0],
                speed=0.4,
                acceleration=0.4,
                loc=_LOC,
            ),),
        )
        source = _emit(skill, irb2600_profile)
        assert "CONST jointtarget" in source

    def test_variable_target_passthrough(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(MotionNode(
                motion_type=MotionType.MOVE_L,
                target="pick_pose",
                speed=0.3,
                acceleration=0.4,
                loc=_LOC,
            ),),
        )
        source = _emit(skill, irb2600_profile)
        assert "pick_pose" in source


# ---------------------------------------------------------------------------
# I/O emission
# ---------------------------------------------------------------------------

class TestRAPIDIOEmission:
    def test_set_do_true(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),),
        )
        source = _emit(skill, irb2600_profile)
        assert "SetDO do0, 1" in source

    def test_set_do_false(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(operation=IOOperation.SET_DO, channel=1, value=False, loc=_LOC),),
        )
        source = _emit(skill, irb2600_profile)
        assert "SetDO do1, 0" in source

    def test_set_ao(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(operation=IOOperation.SET_AO, channel=0, value=0.75, loc=_LOC),),
        )
        source = _emit(skill, irb2600_profile)
        assert "SetAO ao0" in source
        assert "0.7500" in source

    def test_wait_di(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(IONode(operation=IOOperation.WAIT_DI, channel=1, value=True, loc=_LOC),),
        )
        source = _emit(skill, irb2600_profile)
        assert "WaitDI di1, 1" in source


# ---------------------------------------------------------------------------
# Wait emission
# ---------------------------------------------------------------------------

class TestRAPIDWaitEmission:
    def test_wait_time_emits_waittime(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.5, loc=_LOC),),
        )
        source = _emit(skill, irb2600_profile)
        assert "WaitTime 1.5000" in source

    def test_wait_condition_emits_waituntil(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(WaitNode(
                wait_type=WaitType.WAIT_CONDITION,
                condition="sensor_ready = TRUE",
                loc=_LOC,
            ),),
        )
        source = _emit(skill, irb2600_profile)
        assert "WaitUntil sensor_ready = TRUE" in source


# ---------------------------------------------------------------------------
# Control flow
# ---------------------------------------------------------------------------

class TestRAPIDControlFlow:
    def test_if_emits_if_then_endif(self, irb2600_profile: RobotProfile) -> None:
        if_node = IfNode(
            condition="di1 = 1",
            then_body=(CommentNode(text="yes", loc=_LOC),),
            else_body=(CommentNode(text="no", loc=_LOC),),
            loc=_LOC,
        )
        skill = Skill(name="test", body=(if_node,))
        source = _emit(skill, irb2600_profile)
        assert "IF di1 = 1 THEN" in source
        assert "ELSE" in source
        assert "ENDIF" in source

    def test_loop_count_emits_for(self, irb2600_profile: RobotProfile) -> None:
        loop = LoopNode(
            count=3,
            body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.1, loc=_LOC),),
            loc=_LOC,
        )
        skill = Skill(name="test", body=(loop,))
        source = _emit(skill, irb2600_profile)
        assert "FOR i FROM 1 TO 3 DO" in source
        assert "ENDFOR" in source

    def test_loop_condition_emits_while(self, irb2600_profile: RobotProfile) -> None:
        loop = LoopNode(
            condition="running = TRUE",
            body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.05, loc=_LOC),),
            loc=_LOC,
        )
        skill = Skill(name="test", body=(loop,))
        source = _emit(skill, irb2600_profile)
        assert "WHILE running = TRUE DO" in source
        assert "ENDWHILE" in source


# ---------------------------------------------------------------------------
# Comment emission
# ---------------------------------------------------------------------------

class TestRAPIDCommentEmission:
    def test_comment_emits_bang(self, irb2600_profile: RobotProfile) -> None:
        skill = Skill(
            name="test",
            body=(CommentNode(text="hello world", loc=_LOC),),
        )
        source = _emit(skill, irb2600_profile)
        assert "! hello world" in source


# ---------------------------------------------------------------------------
# Full compilation
# ---------------------------------------------------------------------------

class TestRAPIDFullCompilation:
    def test_compile_simple_program(
        self, simple_motion_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        source = _compile(simple_motion_program, irb2600_profile)
        assert "PROC test_skill(" in source
        assert "ENDPROC" in source
        assert "ENDMODULE" in source

    def test_compile_multi_skill(
        self, multi_skill_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        source = _compile(multi_skill_program, irb2600_profile)
        assert "PROC helper(" in source
        assert "PROC main_skill(" in source or "PROC main(" in source

    def test_skill_call_emits_proc_call(
        self, multi_skill_program: Program, irb2600_profile: RobotProfile
    ) -> None:
        source = _compile(multi_skill_program, irb2600_profile)
        assert "helper;" in source

    def test_compilation_result_backend_name(self, irb2600_profile: RobotProfile) -> None:
        prog = _make_program(_make_skill("s", CommentNode(text="x", loc=_LOC)))
        result = RAPIDBackend().compile(prog, irb2600_profile)
        assert result.backend_name == "rapid"
        assert result.robot_id == "irb2600"
