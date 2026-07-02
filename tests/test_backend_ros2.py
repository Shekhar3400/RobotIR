"""Tests for the ROS 2 Action Server backend — RobotIR v1.0."""
from __future__ import annotations
from pathlib import Path
import pytest
import robotir.backend.ros2.backend  # noqa: F401
from robotir.backend.registry import BackendRegistry
from robotir.backend.ros2.backend import ROS2Backend, ROS2Emitter
from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    CommentNode, IONode, IOOperation, MotionNode, MotionType,
    SkillCallNode, SourceLocation, WaitNode, WaitType,
)
from robotir.ir.program import Parameter, Program, ProgramMetadata, Skill
from robotir.ir.types import Pose, Float

_LOC = SourceLocation(file="test", line=1)

@pytest.fixture()
def ros2_profile() -> RobotProfile:
    return RobotProfile.from_yaml_string("""
robot_id: ros2_generic
manufacturer: Open Robotics
model: ROS 2 Generic
dof: 6
supported_motion_types: [MoveJ, MoveL]
max_tcp_speed: 1.0
max_tcp_acceleration: 1.3
max_payload_kg: 5.0
has_force_control: false
io_channels: []
""")

def _prog(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(robotir_version="0.1", skills=skills,
                   entry_point=next(iter(skills)),
                   metadata=ProgramMetadata(name="ROS2Test"))

def _skill(name, *nodes, params=(), entry=True):
    return name, Skill(name=name, body=tuple(nodes),
                       parameters=tuple(params), entry=entry)

class TestROS2BackendRegistry:
    def test_registered(self):
        assert BackendRegistry.get("ros2") is not None

    def test_name(self):
        assert ROS2Backend().name == "ros2"

    def test_vendor(self):
        assert "Open Robotics" in ROS2Backend().metadata.vendor

    def test_extension(self):
        assert ROS2Backend().metadata.file_extension == ".cpp"

    def test_language_cpp(self):
        assert "C++" in ROS2Backend().metadata.language

class TestROS2Emitter:
    def test_action_file_has_goal_result_feedback(self):
        skill = Skill(name="test",
                      parameters=(Parameter(name="pose", ir_type=Pose),),
                      body=(CommentNode(text="x", loc=_LOC),))
        e = ROS2Emitter()
        action = e.emit_action_file(skill)
        assert "---" in action
        assert "success" in action
        assert "progress" in action

    def test_action_file_param_type(self):
        skill = Skill(name="test",
                      parameters=(Parameter(name="pose", ir_type=Pose),),
                      body=())
        e = ROS2Emitter()
        action = e.emit_action_file(skill)
        assert "geometry_msgs/Pose pose" in action

    def test_cpp_has_rclcpp_include(self):
        skill = Skill(name="my_skill",
                      body=(CommentNode(text="x", loc=_LOC),))
        e = ROS2Emitter()
        cpp = e.emit_cpp(skill, "TestProg")
        assert "#include \"rclcpp/rclcpp.hpp\"" in cpp

    def test_cpp_has_class_definition(self):
        skill = Skill(name="my_skill",
                      body=(CommentNode(text="x", loc=_LOC),))
        e = ROS2Emitter()
        cpp = e.emit_cpp(skill, "TestProg")
        assert "class MySkillActionServer" in cpp

    def test_cpp_has_main(self):
        skill = Skill(name="my_skill",
                      body=(CommentNode(text="x", loc=_LOC),))
        e = ROS2Emitter()
        cpp = e.emit_cpp(skill, "TestProg")
        assert "int main(" in cpp

    def test_cpp_has_execute_function(self):
        skill = Skill(name="my_skill",
                      body=(CommentNode(text="x", loc=_LOC),))
        e = ROS2Emitter()
        cpp = e.emit_cpp(skill, "TestProg")
        assert "void execute(" in cpp

    def test_cmakelists(self):
        prog = _prog(_skill("go", CommentNode(text="x", loc=_LOC)))
        e = ROS2Emitter()
        cmake = e.emit_cmakelists(prog)
        assert "cmake_minimum_required" in cmake
        assert "ament_cmake" in cmake
        assert "ament_package()" in cmake

    def test_wait_time_emits_sleep(self):
        skill = Skill(name="test",
                      body=(WaitNode(wait_type=WaitType.WAIT_TIME,
                                     duration=0.5, loc=_LOC),))
        e = ROS2Emitter()
        cpp = e.emit_cpp(skill, "TestProg")
        assert "rclcpp::sleep_for" in cpp

class TestROS2FullCompilation:
    def test_compile_simple(self, simple_motion_program, ros2_profile):
        result = ROS2Backend().compile(simple_motion_program, ros2_profile)
        assert result.source_code != ""
        assert result.backend_name == "ros2"

    def test_output_has_rclcpp(self, simple_motion_program, ros2_profile):
        result = ROS2Backend().compile(simple_motion_program, ros2_profile)
        assert "rclcpp" in result.source_code

    def test_output_has_cmakelists(self, simple_motion_program, ros2_profile):
        result = ROS2Backend().compile(simple_motion_program, ros2_profile)
        assert "CMakeLists" in result.source_code

    def test_output_has_action_def(self, simple_motion_program, ros2_profile):
        result = ROS2Backend().compile(simple_motion_program, ros2_profile)
        assert "action/" in result.source_code

    def test_robot_id_in_header(self, simple_motion_program, ros2_profile):
        result = ROS2Backend().compile(simple_motion_program, ros2_profile)
        assert "ros2_generic" in result.source_code

    def test_feedback_in_cpp(self, simple_motion_program, ros2_profile):
        result = ROS2Backend().compile(simple_motion_program, ros2_profile)
        assert "feedback" in result.source_code

    def test_multi_skill_generates_multiple(self, multi_skill_program, ros2_profile):
        result = ROS2Backend().compile(multi_skill_program, ros2_profile)
        assert result.source_code.count("class") >= 2
