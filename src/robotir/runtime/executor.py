"""
RobotIR Instruction Executor — Version 5.

Handles the actual execution of each IR node type against RobotState.
The Executor is stateless — it receives a node + state and returns an
updated state. All motion is linearly interpolated over simulation time.
"""

from __future__ import annotations

import math
import time
from typing import Any, Callable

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
from robotir.runtime.clock import SimClock
from robotir.runtime.robot_state import (
    ExecutionStatus,
    GripperState,
    Pose6D,
    RobotState,
    Vec3,
)


class ExecutionError(Exception):
    """Raised when an instruction cannot be executed."""


class Executor:
    """
    Executes a single IR instruction against RobotState.

    The executor uses the SimClock for timing and calls optional
    callbacks after each instruction (used by the visualizer).
    """

    def __init__(
        self,
        clock: SimClock,
        on_state_update: Callable[[RobotState], None] | None = None,
        motion_steps: int = 30,
    ) -> None:
        self._clock = clock
        self._on_update = on_state_update
        self._motion_steps = motion_steps  # interpolation steps per motion

    def execute(
        self,
        node: IRNode,
        state: RobotState,
        variables: dict[str, Any],
        skill_name: str = "",
    ) -> None:
        """
        Execute *node* against *state*, updating state in place.

        Args:
            node:       The IR node to execute.
            state:      Mutable robot state (updated in place).
            variables:  Skill-scope variable bindings.
            skill_name: Name of the enclosing skill (for logging).
        """
        state.current_skill = skill_name
        state.current_instruction = type(node).__name__

        if isinstance(node, MotionNode):
            self._exec_motion(node, state, variables)
        elif isinstance(node, IONode):
            self._exec_io(node, state, variables)
        elif isinstance(node, WaitNode):
            self._exec_wait(node, state)
        elif isinstance(node, AssignNode):
            self._exec_assign(node, state, variables)
        elif isinstance(node, CommentNode):
            pass  # no-op
        else:
            pass  # IfNode, LoopNode, SkillCallNode handled by interpreter

        if self._on_update:
            self._on_update(state)

    # ------------------------------------------------------------------
    # Motion
    # ------------------------------------------------------------------

    def _exec_motion(
        self, node: MotionNode, state: RobotState, variables: dict[str, Any]
    ) -> None:
        state.status = ExecutionStatus.MOVING
        state.velocity = node.speed
        state.acceleration = node.acceleration

        target = self._resolve_value(node.target, variables, state)

        if node.motion_type == MotionType.MOVE_J:
            # Joint motion: interpolate joint angles
            if isinstance(target, list) and len(target) >= 6:
                self._interpolate_joints(state, target, node.speed)
            elif isinstance(target, str):
                # Variable reference — try to resolve as pose or joints
                pass
        elif node.motion_type in (MotionType.MOVE_L, MotionType.MOVE_C):
            # Cartesian motion: interpolate TCP pose
            target_pose = self._to_pose6d(target, variables, state)
            if target_pose:
                if node.motion_type == MotionType.MOVE_C and node.via:
                    via_pose = self._to_pose6d(
                        self._resolve_value(node.via, variables, state),
                        variables, state
                    )
                    self._interpolate_arc(state, via_pose, target_pose, node.speed)
                else:
                    self._interpolate_linear(state, target_pose, node.speed)

        state.status = ExecutionStatus.RUNNING
        state.motion_progress = 1.0

    def _interpolate_joints(
        self, state: RobotState, target: list[float], speed: float
    ) -> None:
        current = list(state.joint_angles)
        if len(current) < 6:
            current += [0.0] * (6 - len(current))
        target_6 = list(target[:6])

        steps = max(2, self._motion_steps)
        # Compute duration: max angle change / speed
        max_change = max(abs(t - c) for t, c in zip(target_6, current))
        sim_duration = max_change / (3.14159 * max(speed, 0.01))

        for i in range(1, steps + 1):
            t = i / steps
            interp = [c + (tgt - c) * t for c, tgt in zip(current, target_6)]
            state.set_joints(interp)
            state.motion_progress = t
            self._clock.sleep_sim(sim_duration / steps)
            if self._on_update:
                self._on_update(state)

    def _interpolate_linear(
        self, state: RobotState, target: Pose6D, speed: float
    ) -> None:
        start = state.tcp_pose
        steps = max(2, self._motion_steps)
        dist = (target.position() - start.position()).length()
        sim_duration = dist / max(speed * 1.0, 0.001)  # 1.0 m/s max

        for i in range(1, steps + 1):
            t = i / steps
            interp = start.lerp(target, t)
            state.update_tcp(interp)
            state.motion_progress = t
            self._clock.sleep_sim(sim_duration / steps)
            if self._on_update:
                self._on_update(state)

    def _interpolate_arc(
        self, state: RobotState, via: Pose6D | None, target: Pose6D, speed: float
    ) -> None:
        """Approximate circular arc as two linear segments through via."""
        if via:
            self._interpolate_linear(state, via, speed)
        self._interpolate_linear(state, target, speed)

    # ------------------------------------------------------------------
    # I/O
    # ------------------------------------------------------------------

    def _exec_io(
        self, node: IONode, state: RobotState, variables: dict[str, Any]
    ) -> None:
        channel = node.channel if isinstance(node.channel, int) else 0

        if node.operation == IOOperation.SET_DO:
            value = bool(node.value) if node.value is not None else False
            state.digital_io.set_output(channel, value)
            # Update gripper state if channel 0
            if channel == 0:
                state.gripper = GripperState.CLOSED if value else GripperState.OPEN
            self._clock.sleep_sim(0.0)

        elif node.operation == IOOperation.SET_AO:
            value = float(node.value) if node.value is not None else 0.0
            state.analog_io.set_output(channel, value)

        elif node.operation == IOOperation.WAIT_DI:
            expected = bool(node.value) if node.value is not None else True
            timeout = node.timeout or 5.0
            elapsed = 0.0
            state.status = ExecutionStatus.WAITING
            # Simulate: DI becomes true after 0.1s (virtual robot)
            self._clock.sleep_sim(min(0.1, timeout))
            state.digital_io.set_input(channel, expected)
            state.status = ExecutionStatus.RUNNING

        elif node.operation == IOOperation.READ_DI:
            var = node.variable or f"di_{channel}"
            val = state.digital_io.get_input(channel)
            variables[var] = val
            state.variables[var] = val

    # ------------------------------------------------------------------
    # Wait
    # ------------------------------------------------------------------

    def _exec_wait(self, node: WaitNode, state: RobotState) -> None:
        state.status = ExecutionStatus.WAITING
        if node.wait_type == WaitType.WAIT_TIME:
            duration = node.duration or 0.0
            self._clock.sleep_sim(duration)
            state.execution_time += duration
        elif node.wait_type == WaitType.WAIT_CONDITION:
            timeout = node.timeout or 2.0
            self._clock.sleep_sim(min(0.5, timeout))
            state.execution_time += min(0.5, timeout)
        state.status = ExecutionStatus.RUNNING

    # ------------------------------------------------------------------
    # Assign
    # ------------------------------------------------------------------

    def _exec_assign(
        self, node: AssignNode, state: RobotState, variables: dict[str, Any]
    ) -> None:
        val = self._resolve_value(node.value, variables, state)
        variables[node.variable] = val
        state.variables[node.variable] = val

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _resolve_value(
        self, value: Any, variables: dict[str, Any], state: RobotState
    ) -> Any:
        if isinstance(value, str) and value in variables:
            return variables[value]
        if isinstance(value, str) and value in state.variables:
            return state.variables[value]
        return value

    def _to_pose6d(
        self, value: Any, variables: dict[str, Any], state: RobotState
    ) -> Pose6D | None:
        resolved = self._resolve_value(value, variables, state)
        if isinstance(resolved, list) and len(resolved) >= 6:
            return Pose6D.from_list(resolved)
        if isinstance(resolved, Pose6D):
            return resolved
        return None
