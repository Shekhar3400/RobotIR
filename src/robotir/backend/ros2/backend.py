"""
ROS 2 Action Server Backend — RobotIR v1.0.

Generates a complete ROS 2 C++ action server node that executes
the RobotIR skill via MoveIt2 or a custom robot driver.

Output files (as a single string with section markers):
  --- action/SkillName.action ---
  --- src/skill_name_server.cpp ---
  --- CMakeLists.txt ---
"""
from __future__ import annotations
from datetime import datetime, timezone
from io import StringIO
from robotir.backend.base import (
    Backend, BackendMetadata, CompilationError,
    CompilationResult, CompilerContext,
)
from robotir.backend.registry import BackendRegistry
from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, IRNode, LoopNode, MotionNode, MotionType,
    SkillCallNode, WaitNode, WaitType,
)
from robotir.ir.program import Program, Skill

_SUPPORTED = frozenset({"ros2_generic","moveit2","universal_robot_ros2"})
_INDENT = "  "


def _safe_id(name: str) -> str:
    return "".join(c if c.isalnum() or c == "_" else "_" for c in name)


class ROS2Emitter:
    def __init__(self) -> None:
        self._buf = StringIO()
        self._warnings: list[str] = []

    def emit_action_file(self, skill: Skill) -> str:
        lines = ["# RobotIR-generated ROS 2 Action", "# Goal"]
        for p in skill.parameters:
            ros_type = {"POSE":"geometry_msgs/Pose","FLOAT":"float64",
                        "INT":"int32","BOOL":"bool","STRING":"string"
                        }.get(p.ir_type.kind.name if p.ir_type else "FLOAT","float64")
            lines.append(f"{ros_type} {p.name}")
        lines += ["---", "# Result", "bool success", "string message", "---",
                  "# Feedback", "float32 progress", "string current_instruction"]
        return "\n".join(lines)

    def emit_cpp(self, skill: Skill, program_name: str) -> str:
        safe_name = _safe_id(skill.name)
        class_name = "".join(w.capitalize() for w in safe_name.split("_")) + "ActionServer"
        buf = StringIO()

        buf.write(f"// RobotIR-generated ROS 2 Action Server\n")
        buf.write(f"// Program: {program_name}  Skill: {skill.name}\n\n")
        buf.write("#include <memory>\n#include <thread>\n")
        buf.write("#include \"rclcpp/rclcpp.hpp\"\n")
        buf.write("#include \"rclcpp_action/rclcpp_action.hpp\"\n")
        buf.write(f"#include \"robotir_skills/{safe_name}.hpp\"\n\n")
        buf.write(f"using {safe_name.upper()} = robotir_skills::action::")
        buf.write("".join(w.capitalize() for w in safe_name.split("_")) + ";\n\n")

        buf.write(f"class {class_name} : public rclcpp::Node {{\n")
        buf.write(f"public:\n")
        buf.write(f"  using GoalHandleSkill = rclcpp_action::ServerGoalHandle<{safe_name.upper()}>;\n\n")
        buf.write(f"  explicit {class_name}(const rclcpp::NodeOptions & options = rclcpp::NodeOptions())\n")
        buf.write(f"  : Node(\"{safe_name}_action_server\", options) {{\n")
        buf.write(f"    using namespace std::placeholders;\n")
        buf.write(f"    this->action_server_ = rclcpp_action::create_server<{safe_name.upper()}>(\n")
        buf.write(f"      this, \"{safe_name}\",\n")
        buf.write(f"      std::bind(&{class_name}::handle_goal, this, _1, _2),\n")
        buf.write(f"      std::bind(&{class_name}::handle_cancel, this, _1),\n")
        buf.write(f"      std::bind(&{class_name}::handle_accepted, this, _1));\n")
        buf.write(f"    RCLCPP_INFO(this->get_logger(), \"{class_name} ready.\");\n")
        buf.write(f"  }}\n\n")

        # Goal handler
        buf.write(f"private:\n")
        buf.write(f"  rclcpp_action::Server<{safe_name.upper()}>::SharedPtr action_server_;\n\n")
        buf.write(f"  rclcpp_action::GoalResponse handle_goal(\n")
        buf.write(f"    const rclcpp_action::GoalUUID & uuid,\n")
        buf.write(f"    std::shared_ptr<const {safe_name.upper()}::Goal> goal) {{\n")
        buf.write(f"    (void)uuid; (void)goal;\n")
        buf.write(f"    return rclcpp_action::GoalResponse::ACCEPT_AND_EXECUTE;\n  }}\n\n")

        buf.write(f"  rclcpp_action::CancelResponse handle_cancel(\n")
        buf.write(f"    const std::shared_ptr<GoalHandleSkill> goal_handle) {{\n")
        buf.write(f"    (void)goal_handle;\n")
        buf.write(f"    return rclcpp_action::CancelResponse::ACCEPT;\n  }}\n\n")

        buf.write(f"  void handle_accepted(\n")
        buf.write(f"    const std::shared_ptr<GoalHandleSkill> goal_handle) {{\n")
        buf.write(f"    std::thread{{[this, goal_handle]() {{\n")
        buf.write(f"      this->execute(goal_handle);\n")
        buf.write(f"    }}}}.detach();\n  }}\n\n")

        buf.write(f"  void execute(\n")
        buf.write(f"    const std::shared_ptr<GoalHandleSkill> goal_handle) {{\n")
        buf.write(f"    auto feedback = std::make_shared<{safe_name.upper()}::Feedback>();\n")
        buf.write(f"    auto result = std::make_shared<{safe_name.upper()}::Result>();\n")
        buf.write(f"    float total_steps = {len(skill.body)}.0f;\n")
        buf.write(f"    float step = 0.0f;\n\n")

        # Emit instructions as comments + placeholder calls
        total = len(skill.body)
        for i, node in enumerate(skill.body):
            instr_desc = self._node_description(node)
            buf.write(f"    // Step {i+1}/{total}: {instr_desc}\n")
            buf.write(f"    step += 1.0f;\n")
            buf.write(f"    feedback->progress = step / total_steps;\n")
            buf.write(f"    feedback->current_instruction = \"{instr_desc}\";\n")
            buf.write(f"    goal_handle->publish_feedback(feedback);\n")
            self._emit_ros2_node(node, buf)
            buf.write(f"\n")

        buf.write(f"    result->success = true;\n")
        buf.write(f"    result->message = \"Skill completed successfully\";\n")
        buf.write(f"    goal_handle->succeed(result);\n")
        buf.write(f"    RCLCPP_INFO(this->get_logger(), \"{skill.name} completed.\");\n")
        buf.write(f"  }}\n}}; // class {class_name}\n\n")

        buf.write(f"int main(int argc, char ** argv) {{\n")
        buf.write(f"  rclcpp::init(argc, argv);\n")
        buf.write(f"  auto node = std::make_shared<{class_name}>();\n")
        buf.write(f"  rclcpp::spin(node);\n")
        buf.write(f"  rclcpp::shutdown();\n")
        buf.write(f"  return 0;\n}}\n")
        return buf.getvalue()

    def emit_cmakelists(self, program: Program) -> str:
        name = _safe_id(program.metadata.name or "robotir_skills").lower()
        lines = [
            f"cmake_minimum_required(VERSION 3.8)",
            f"project({name})",
            "",
            "find_package(ament_cmake REQUIRED)",
            "find_package(rclcpp REQUIRED)",
            "find_package(rclcpp_action REQUIRED)",
            "find_package(rosidl_default_generators REQUIRED)",
            "",
            "rosidl_generate_interfaces(${PROJECT_NAME}",
        ]
        for sname in program.skills:
            lines.append(f'  "action/{_safe_id(sname)}.action"')
        lines += [
            "  DEPENDENCIES geometry_msgs",
            ")",
            "",
        ]
        for sname in program.skills:
            safe = _safe_id(sname)
            lines += [
                f"add_executable({safe}_server src/{safe}_server.cpp)",
                f"ament_target_dependencies({safe}_server rclcpp rclcpp_action)",
                f"rosidl_target_interfaces({safe}_server ${{PROJECT_NAME}} \"rosidl_typesupport_cpp\")",
                "",
            ]
        lines += ["ament_package()"]
        return "\n".join(lines)

    def _emit_ros2_node(self, node: IRNode, buf: StringIO) -> None:
        if isinstance(node, MotionNode):
            buf.write(f"    // TODO: call MoveIt2 move_group.setJointValueTarget() / setPoseTarget()\n")
            buf.write(f"    // move_group.move();\n")
        elif isinstance(node, IONode):
            buf.write(f"    // TODO: publish to /io_command topic\n")
        elif isinstance(node, WaitNode):
            if node.wait_type == WaitType.WAIT_TIME:
                ms = int((node.duration or 0) * 1000)
                buf.write(f"    rclcpp::sleep_for(std::chrono::milliseconds({ms}));\n")
        elif isinstance(node, SkillCallNode):
            buf.write(f"    // TODO: call sub-action {node.skill_name}\n")

    @staticmethod
    def _node_description(node: IRNode) -> str:
        if isinstance(node, MotionNode):
            return f"{node.motion_type.value}"
        if isinstance(node, IONode):
            return f"{node.operation.value}(ch={node.channel})"
        if isinstance(node, WaitNode):
            return f"{node.wait_type.value}"
        if isinstance(node, SkillCallNode):
            return f"Call({node.skill_name})"
        if isinstance(node, CommentNode):
            return f"Comment"
        return type(node).__name__


class ROS2Backend(Backend):
    """Compiles RobotIR to ROS 2 C++ Action Server."""

    @property
    def name(self) -> str:
        return "ros2"

    @property
    def description(self) -> str:
        return "ROS 2 Action Server (rclcpp + MoveIt2)"

    @property
    def supported_robots(self) -> frozenset[str]:
        return _SUPPORTED

    @property
    def metadata(self) -> BackendMetadata:
        return BackendMetadata(
            name="ros2", display_name="ROS 2 Action Backend",
            description="Generates ROS 2 C++ action server nodes",
            version="1.0.0", supported_robots=_SUPPORTED,
            file_extension=".cpp", language="C++ (ROS 2)",
            vendor="Open Robotics", maturity="alpha",
        )

    def compile_with_context(
        self, program: Program, profile: RobotProfile, context: CompilerContext
    ) -> CompilationResult:
        emitter = ROS2Emitter()
        sections: list[str] = []
        ts = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        sections.append(
            f"// RobotIR v{program.robotir_version} -> ROS 2 Action Server\n"
            f"// Generated: {ts}\n"
            f"// Robot: {profile.robot_id}\n\n"
        )

        for skill_name, skill in program.skills.items():
            try:
                safe = _safe_id(skill_name)
                sections.append(f"// === action/{safe}.action ===\n")
                sections.append(emitter.emit_action_file(skill))
                sections.append(f"\n\n// === src/{safe}_server.cpp ===\n")
                sections.append(emitter.emit_cpp(skill, program.metadata.name or ""))
            except Exception as exc:
                context.error("INTERNAL_ERROR", f"Error in '{skill_name}': {exc}",
                               backend=self.name, skill=skill_name)
                return CompilationResult(source_code="", backend_name=self.name,
                                         robot_id=profile.robot_id, context=context)

        sections.append("\n// === CMakeLists.txt ===\n")
        sections.append(emitter.emit_cmakelists(program))

        return CompilationResult(
            source_code="".join(sections),
            backend_name=self.name,
            robot_id=profile.robot_id,
            context=context,
        )


BackendRegistry.register_or_replace(ROS2Backend())
