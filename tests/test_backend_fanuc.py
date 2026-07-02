"""Tests for the FANUC TP backend — RobotIR v1.0."""
from __future__ import annotations
import math
from pathlib import Path
import pytest
import robotir.backend.fanuc.backend  # noqa: F401
from robotir.backend.fanuc.backend import FANUCBackend
from robotir.backend.fanuc.emitter import FANUCEmitter
from robotir.backend.fanuc.intrinsics import (
    joints_to_pr, pose_to_pr, sanitise_label, speed_to_fanuc,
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
def fanuc_profile() -> RobotProfile:
    return RobotProfile.from_yaml_file(_PROFILES / "fanuc_r2000.yaml")

def _skill(name, *nodes, entry=True):
    return name, Skill(name=name, body=tuple(nodes), entry=entry)

def _movel():
    return MotionNode(motion_type=MotionType.MOVE_L, target=[0.1,0.0,0.3,0,0,0],
                      speed=0.3, acceleration=0.4, loc=_LOC)

def _movej():
    return MotionNode(motion_type=MotionType.MOVE_J, target=[0.0]*6,
                      speed=0.5, acceleration=0.5, loc=_LOC)

class TestFANUCIntrinsics:
    def test_pose_to_pr_decl(self):
        decl, name = pose_to_pr([0.1, 0.2, 0.3, 0, 0, 0], 1)
        assert "PR[1" in decl
        assert "100.00" in decl  # x in mm

    def test_pose_variable_passthrough(self):
        decl, name = pose_to_pr("my_pose", 1)
        assert decl == "" and name == "my_pose"

    def test_joints_to_pr(self):
        decl, name = joints_to_pr([0.0, -math.pi/2, math.pi/2, 0, 0, 0], 1)
        assert "PR[1" in decl
        assert "-90" in decl

    def test_speed_joint_percent(self):
        assert "50%" in speed_to_fanuc(0.5, MotionType.MOVE_J)

    def test_speed_linear_mm(self):
        assert "mm/sec" in speed_to_fanuc(0.5, MotionType.MOVE_L)

    def test_sanitise_label(self):
        assert sanitise_label("pick_and_place").upper() == "PICK_AND_PLACE"

    def test_sanitise_max_len(self):
        assert len(sanitise_label("a" * 20)) <= 16

class TestFANUCBackendRegistry:
    def test_fanuc_registered(self):
        assert BackendRegistry.get("fanuc") is not None

    def test_name(self):
        assert FANUCBackend().name == "fanuc"

    def test_vendor(self):
        assert FANUCBackend().metadata.vendor == "FANUC"

    def test_extension(self):
        assert FANUCBackend().metadata.file_extension == ".TP"

    def test_language(self):
        assert FANUCBackend().metadata.language == "FANUC TP"

class TestFANUCEmitter:
    def test_movej_emits_j(self, fanuc_profile):
        skill = Skill(name="TEST", body=(_movej(),), entry=True)
        e = FANUCEmitter(fanuc_profile)
        src = e.emit_program(skill)
        assert "J PR[" in src

    def test_movel_emits_l(self, fanuc_profile):
        skill = Skill(name="TEST", body=(_movel(),), entry=True)
        e = FANUCEmitter(fanuc_profile)
        src = e.emit_program(skill)
        assert "L PR[" in src

    def test_prog_header(self, fanuc_profile):
        skill = Skill(name="MY_SKILL", body=(_movej(),), entry=True)
        e = FANUCEmitter(fanuc_profile)
        src = e.emit_program(skill)
        assert "/PROG  MY_SKILL" in src

    def test_setdo_on(self, fanuc_profile):
        node = IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC)
        skill = Skill(name="TEST", body=(node,), entry=True)
        e = FANUCEmitter(fanuc_profile)
        src = e.emit_program(skill)
        assert "DO[0]=ON" in src

    def test_setdo_off(self, fanuc_profile):
        node = IONode(operation=IOOperation.SET_DO, channel=1, value=False, loc=_LOC)
        skill = Skill(name="TEST", body=(node,), entry=True)
        e = FANUCEmitter(fanuc_profile)
        src = e.emit_program(skill)
        assert "DO[1]=OFF" in src

    def test_wait_sec(self, fanuc_profile):
        node = WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.5, loc=_LOC)
        skill = Skill(name="TEST", body=(node,), entry=True)
        e = FANUCEmitter(fanuc_profile)
        src = e.emit_program(skill)
        assert "WAIT 0.50" in src

    def test_comment_exclamation(self, fanuc_profile):
        node = CommentNode(text="hello world", loc=_LOC)
        skill = Skill(name="TEST", body=(node,), entry=True)
        e = FANUCEmitter(fanuc_profile)
        src = e.emit_program(skill)
        assert "! hello world" in src

    def test_end_marker(self, fanuc_profile):
        skill = Skill(name="TEST", body=(_movej(),), entry=True)
        e = FANUCEmitter(fanuc_profile)
        src = e.emit_program(skill)
        assert "END" in src or "/END" in src

class TestFANUCFullCompilation:
    def test_compile_simple(self, simple_motion_program, fanuc_profile):
        result = FANUCBackend().compile(simple_motion_program, fanuc_profile)
        assert result.source_code != ""
        assert result.backend_name == "fanuc"

    def test_header_in_output(self, simple_motion_program, fanuc_profile):
        result = FANUCBackend().compile(simple_motion_program, fanuc_profile)
        assert "RobotIR" in result.source_code

    def test_robot_id_in_output(self, simple_motion_program, fanuc_profile):
        result = FANUCBackend().compile(simple_motion_program, fanuc_profile)
        assert "r2000ib" in result.source_code
