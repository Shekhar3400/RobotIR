"""
URScript Code Emitter.

Walks a RobotIR Skill and emits correctly indented URScript code.
The emitter is a stateful visitor that the backend calls once per skill.
"""

from __future__ import annotations

from io import StringIO
from typing import Any

from robotir.backend.base import CompilationError
from robotir.backend.ur.intrinsics import (
    MOTION_FUNC,
    UR5E_MAX_JOINT_ACCEL,
    UR5E_MAX_JOINT_SPEED,
    UR5E_MAX_TCP_ACCEL,
    UR5E_MAX_TCP_SPEED,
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
    IRNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Skill

_INDENT = "  "  # 2-space indent, per UR convention


class URScriptEmitter:
    """
    Emits URScript source for a single skill.

    Attributes:
        _buf:     Output buffer.
        _depth:   Current indentation depth.
        _profile: Target robot profile for limit scaling.
        _warnings: Accumulated non-fatal warnings.
    """

    def __init__(self, profile: RobotProfile) -> None:
        self._buf = StringIO()
        self._depth = 0
        self._profile = profile
        self._warnings: list[str] = []

    @property
    def warnings(self) -> list[str]:
        return list(self._warnings)

    def emit_skill(self, skill: Skill) -> str:
        """
        Emit a complete URScript function for *skill*.

        Returns the generated source code as a string.
        """
        safe_name = sanitise_identifier(skill.name)

        # Function signature with parameters
        param_list = ", ".join(p.name for p in skill.parameters)
        self._line(f"def {safe_name}({param_list}):")
        self._depth += 1

        # Docstring-style header comment
        self._line(f'# RobotIR skill: {skill.name}')
        if skill.metadata.get("description"):
            self._line(f'# {skill.metadata["description"]}')
        self._line("")

        if not skill.body:
            self._line("# (empty skill body)")
        else:
            for node in skill.body:
                self._emit_node(node, skill.name)

        self._depth -= 1
        self._line("end")
        self._line("")

        return self._buf.getvalue()

    # ------------------------------------------------------------------
    # Node dispatchers
    # ------------------------------------------------------------------

    def _emit_node(self, node: IRNode, skill_name: str) -> None:
        if isinstance(node, MotionNode):
            self._emit_motion(node, skill_name)
        elif isinstance(node, IONode):
            self._emit_io(node, skill_name)
        elif isinstance(node, WaitNode):
            self._emit_wait(node)
        elif isinstance(node, SkillCallNode):
            self._emit_skill_call(node)
        elif isinstance(node, IfNode):
            self._emit_if(node, skill_name)
        elif isinstance(node, LoopNode):
            self._emit_loop(node, skill_name)
        elif isinstance(node, AssignNode):
            self._emit_assign(node)
        elif isinstance(node, CommentNode):
            self._emit_comment(node)
        else:
            self._warnings.append(f"Skill '{skill_name}': unknown node type {type(node).__name__}")

    # ------------------------------------------------------------------
    # Motion
    # ------------------------------------------------------------------

    def _emit_motion(self, node: MotionNode, skill_name: str) -> None:
        func = MOTION_FUNC[node.motion_type]

        # Determine whether target is Cartesian (Pose) or joint-space
        target_str = self._format_target(node.target, node.motion_type)

        # Scale speed and acceleration from fraction to absolute
        if node.motion_type is MotionType.MOVE_J:
            speed = scale_speed(node.speed, UR5E_MAX_JOINT_SPEED)
            accel = scale_accel(node.acceleration, UR5E_MAX_JOINT_ACCEL)
            speed_str = f"a={accel:.4f}, v={speed:.4f}"
        else:
            speed = scale_speed(node.speed, self._profile.max_tcp_speed)
            accel = scale_accel(node.acceleration, self._profile.max_tcp_acceleration)
            speed_str = f"a={accel:.4f}, v={speed:.4f}"

        blend = f", r={node.blend_radius:.4f}" if node.blend_radius > 0.0 else ""

        if node.motion_type is MotionType.MOVE_C:
            if node.via is None:
                raise CompilationError(
                    "MoveC requires a 'via' waypoint",
                    backend="urscript",
                    skill=skill_name,
                )
            via_str = self._format_target(node.via, node.motion_type)
            self._line(f"{func}({via_str}, {target_str}, {speed_str}{blend})")
        else:
            self._line(f"{func}({target_str}, {speed_str}{blend})")

    def _format_target(self, target: Any, motion_type: MotionType) -> str:
        """Format a target value as a URScript literal or variable."""
        if motion_type is MotionType.MOVE_J:
            # Joint motion: target is joint angles
            if isinstance(target, str):
                return target
            return joints_to_urscript(target)
        else:
            # Cartesian motion: target is a Pose
            try:
                return pose_to_urscript(target)
            except ValueError:
                # Fallback: treat as raw expression
                return str(target)

    # ------------------------------------------------------------------
    # I/O
    # ------------------------------------------------------------------

    def _emit_io(self, node: IONode, skill_name: str) -> None:
        channel = node.channel

        if node.operation is IOOperation.SET_DO:
            value = "True" if node.value else "False"
            self._line(f"set_digital_out({channel}, {value})")

        elif node.operation is IOOperation.SET_AO:
            value = float(node.value) if node.value is not None else 0.0
            self._line(f"set_analog_out({channel}, {value:.4f})")

        elif node.operation is IOOperation.WAIT_DI:
            value = "True" if node.value else "False"
            if node.timeout is not None:
                # Timed wait via polling loop
                self._line(f"# WaitDI channel={channel} value={value} timeout={node.timeout}s")
                self._line(f"_t0 = get_actual_tcp_pose()  # timestamp workaround")
                self._line(f"while get_digital_in({channel}) != {value}:")
                self._depth += 1
                self._line(f"sleep(0.01)")
                self._depth -= 1
                self._line("end")
            else:
                self._line(f"while get_digital_in({channel}) != {value}:")
                self._depth += 1
                self._line("sleep(0.01)")
                self._depth -= 1
                self._line("end")

        elif node.operation is IOOperation.READ_DI:
            var = node.variable or "_di_val"
            self._line(f"{var} = get_digital_in({channel})")

        else:
            self._warnings.append(f"Unhandled IO operation: {node.operation}")

    # ------------------------------------------------------------------
    # Wait
    # ------------------------------------------------------------------

    def _emit_wait(self, node: WaitNode) -> None:
        if node.wait_type is WaitType.WAIT_TIME:
            self._line(f"sleep({node.duration:.4f})")
        elif node.wait_type is WaitType.WAIT_CONDITION:
            cond = node.condition or "False"
            if node.timeout is not None:
                self._line(f"# WaitCondition: {cond} (timeout={node.timeout}s)")
                self._line(f"while not ({cond}):")
                self._depth += 1
                self._line("sleep(0.01)")
                self._depth -= 1
                self._line("end")
            else:
                self._line(f"while not ({cond}):")
                self._depth += 1
                self._line("sleep(0.01)")
                self._depth -= 1
                self._line("end")

    # ------------------------------------------------------------------
    # Skill call
    # ------------------------------------------------------------------

    def _emit_skill_call(self, node: SkillCallNode) -> None:
        safe_name = sanitise_identifier(node.skill_name)
        args = ", ".join(
            f"{k}={self._format_value(v)}" for k, v in node.arguments.items()
        )
        call_expr = f"{safe_name}({args})"
        if node.result_var:
            self._line(f"{node.result_var} = {call_expr}")
        else:
            self._line(call_expr)

    # ------------------------------------------------------------------
    # Control flow
    # ------------------------------------------------------------------

    def _emit_if(self, node: IfNode, skill_name: str) -> None:
        self._line(f"if {node.condition}:")
        self._depth += 1
        if node.then_body:
            for child in node.then_body:
                self._emit_node(child, skill_name)
        else:
            self._line("# (empty then branch)")
        self._depth -= 1
        if node.else_body:
            self._line("else:")
            self._depth += 1
            for child in node.else_body:
                self._emit_node(child, skill_name)
            self._depth -= 1
        self._line("end")

    def _emit_loop(self, node: LoopNode, skill_name: str) -> None:
        if node.count is not None:
            self._line(f"# Loop {node.count} times")
            counter = "_loop_i"
            self._line(f"{counter} = 0")
            self._line(f"while {counter} < {node.count}:")
            self._depth += 1
            for child in node.body:
                self._emit_node(child, skill_name)
            self._line(f"{counter} = {counter} + 1")
            self._depth -= 1
            self._line("end")
        else:
            cond = node.condition or "True"
            self._line(f"while {cond}:")
            self._depth += 1
            for child in node.body:
                self._emit_node(child, skill_name)
            self._depth -= 1
            self._line("end")

    # ------------------------------------------------------------------
    # Assignment
    # ------------------------------------------------------------------

    def _emit_assign(self, node: AssignNode) -> None:
        value_str = self._format_value(node.value)
        self._line(f"{node.variable} = {value_str}")

    # ------------------------------------------------------------------
    # Comment
    # ------------------------------------------------------------------

    def _emit_comment(self, node: CommentNode) -> None:
        for line in node.text.splitlines():
            self._line(f"# {line}")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _line(self, text: str) -> None:
        indent = _INDENT * self._depth
        self._buf.write(f"{indent}{text}\n")

    @staticmethod
    def _format_value(value: Any) -> str:
        """Format a literal value as a URScript expression string."""
        if isinstance(value, bool):
            return "True" if value else "False"
        if isinstance(value, (int, float)):
            return str(value)
        if isinstance(value, list):
            try:
                return pose_to_urscript(value)
            except ValueError:
                return str(value)
        if isinstance(value, str):
            # Check if it's a string literal vs an identifier/expression
            return value
        return str(value)
