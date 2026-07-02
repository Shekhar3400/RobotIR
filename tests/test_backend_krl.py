"""Tests for the KUKA KRL backend — RobotIR v1.0."""
from __future__ import annotations
from pathlib import Path
import pytest
import robotir.backend.krl.backend  # noqa: F401
from robotir.backend.krl.backend import KRLBackend
from robotir.backend.krl.emitter import KRLEmitter
from robotir.backend.krl.intrinsics import (
    fraction_to_vel, joints_to_krl, pose_to_krl, sanitise_identifier,
)
from robotir.backend.registry import BackendRegistry
from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, LoopNode, MotionNode, MotionType,
    SkillCallNode, SourceLocation, WaitNode, WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill

_LOC = SourceLocation(file="test", line=1)
_PROFILES = Path(__file__).parent.parent / "src" / "robotir" / "capability" / "profiles"

@pytest.fixture()
def krl_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "kr10_r1100.yaml")

def _prog(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(robotir_version="0.1", skills=skills,
                   entry_point=next(iter(skills)),
                   metadata=ProgramMetadata(name="KRLTest"))

def _skill(name, *nodes, entry=True):
    return name, Skill(name=name, body=tuple(nodes), entry=entry)

def _movel():
    return MotionNode(motion_type=MotionType.MOVE_L, target=[0.1,0.0,0.3,0,0,0],
                      speed=0.3, acceleration=0.4, loc=_LOC)

def _movej():
    return MotionNode(motion_type=MotionType.MOVE_J, target=[0.0]*6,
                      speed=0.5, acceleration=0.5, loc=_LOC)

class TestKRLIntrinsics:
    def test_pose_to_krl_decl(self):
        decl, name = pose_to_krl([0.1,0.2,0.3,0,0,0], "P1")
        assert "DECL E6POS P1" in decl
        assert "100.000" in decl  # x in mm

    def test_pose_variable_passthrough(self):
        decl, name = pose_to_krl("my_pose", "P1")
        assert decl == "" and name == "my_pose"

    def test_joints_to_krl(self):
        import math
        decl, name = joints_to_krl([0.0, -math.pi/2, math.pi/2, 0,0,0], "J1")
        assert "DECL E6AXIS J1" in decl
        assert "-90" in decl

    def test_fraction_to_vel(self):
        assert fraction_to_vel(0.5) == "50"
        assert fraction_to_vel(1.0) == "100"
        assert fraction_to_vel(0.0) == "1"

    def test_sanitise_identifier(self):
        assert sanitise_identifier("pick_and_place") == "PICK_AND_PLACE"

    def test_sanitise_leading_digit(self):
        r = sanitise_identifier("3d_scan")
        assert r[0].isalpha() or r[0] == "_"

    def test_sanitise_max_len(self):
        assert len(sanitise_identifier("a" * 50)) <= 24

class TestKRLBackendRegistry:
    def test_krl_registered(self):
        assert BackendRegistry.get("krl") is not None

    def test_name(self):
        assert KRLBackend().name == "krl"

    def test_vendor(self):
        assert KRLBackend().metadata.vendor == "KUKA"

    def test_extension(self):
        assert KRLBackend().metadata.file_extension == ".src"

    def test_language(self):
        assert KRLBackend().metadata.language == "KRL"

class TestKRLEmitter:
    def test_movej_emits_ptp(self, krl_profile):
        skill = Skill(name="test", body=(_movej(),))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "PTP" in src

    def test_movel_emits_lin(self, krl_profile):
        skill = Skill(name="test", body=(_movel(),))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "LIN" in src

    def test_movec_emits_circ(self, krl_profile):
        node = MotionNode(motion_type=MotionType.MOVE_C,
                          target=[0.4,0,0.3,0,0,0], via=[0.2,0.2,0.3,0,0,0],
                          speed=0.2, acceleration=0.3, loc=_LOC)
        skill = Skill(name="test", body=(node,))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "CIRC" in src

    def test_setdo_emits_out(self, krl_profile):
        node = IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC)
        skill = Skill(name="test", body=(node,))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "$OUT[0] = TRUE" in src

    def test_wait_emits_wait_sec(self, krl_profile):
        node = WaitNode(wait_type=WaitType.WAIT_TIME, duration=1.5, loc=_LOC)
        skill = Skill(name="test", body=(node,))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "WAIT SEC" in src

    def test_comment_emits_semicolon(self, krl_profile):
        node = CommentNode(text="hello", loc=_LOC)
        skill = Skill(name="test", body=(node,))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "; hello" in src

    def test_if_emits_if_endif(self, krl_profile):
        if_node = IfNode(condition="x > 0",
                         then_body=(CommentNode(text="yes", loc=_LOC),),
                         loc=_LOC)
        skill = Skill(name="test", body=(if_node,))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "IF x > 0 THEN" in src
        assert "ENDIF" in src

    def test_loop_count_emits_for(self, krl_profile):
        loop = LoopNode(count=3, body=(CommentNode(text="x", loc=_LOC),), loc=_LOC)
        skill = Skill(name="test", body=(loop,))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "FOR i = 1 TO 3" in src
        assert "ENDFOR" in src

    def test_def_end_structure(self, krl_profile):
        skill = Skill(name="my_skill", body=(_movej(),))
        e = KRLEmitter(krl_profile)
        src = e.emit_def(skill)
        assert "DEF MY_SKILL(" in src
        assert "END" in src

class TestKRLFullCompilation:
    def test_compile_simple(self, simple_motion_program, krl_profile):
        result = KRLBackend().compile(simple_motion_program, krl_profile)
        assert result.source_code != ""
        assert "DEF" in result.source_code
        assert result.backend_name == "krl"

    def test_header_in_output(self, simple_motion_program, krl_profile):
        result = KRLBackend().compile(simple_motion_program, krl_profile)
        assert "RobotIR" in result.source_code
        assert "KRL" in result.source_code

    def test_defdat_in_output(self, simple_motion_program, krl_profile):
        result = KRLBackend().compile(simple_motion_program, krl_profile)
        assert "DEFDAT" in result.source_code
        assert "ENDDAT" in result.source_code

    def test_main_generated(self, simple_motion_program, krl_profile):
        result = KRLBackend().compile(simple_motion_program, krl_profile)
        assert "DEF MAIN()" in result.source_code

    def test_robot_id_in_output(self, simple_motion_program, krl_profile):
        result = KRLBackend().compile(simple_motion_program, krl_profile)
        assert "kr10_r1100" in result.source_code
