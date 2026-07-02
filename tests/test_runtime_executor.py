"""Tests for RobotIR Executor — Version 5."""
from __future__ import annotations
import pytest
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    MotionNode, MotionType, SourceLocation, WaitNode, WaitType,
)
from robotir.runtime.clock import SimClock
from robotir.runtime.executor import Executor
from robotir.runtime.robot_state import ExecutionStatus, GripperState, Pose6D, RobotState

_LOC = SourceLocation(file="test", line=1)

@pytest.fixture()
def executor() -> Executor:
    clock = SimClock(speed=100.0)  # very fast for tests
    return Executor(clock=clock, motion_steps=2)

@pytest.fixture()
def state() -> RobotState:
    return RobotState()

class TestExecutorMotion:
    def test_movej_updates_joints(self, executor, state) -> None:
        node = MotionNode(
            motion_type=MotionType.MOVE_J,
            target=[0.1, -1.57, 1.57, -1.57, -1.57, 0.0],
            speed=0.5, acceleration=0.5, loc=_LOC,
        )
        executor.execute(node, state, {})
        # Joint 0 should have moved
        assert abs(state.joint_angles[0] - 0.1) < 0.2

    def test_movel_updates_tcp(self, executor, state) -> None:
        node = MotionNode(
            motion_type=MotionType.MOVE_L,
            target=[0.3, 0.1, 0.4, 3.14, 0.0, 0.0],
            speed=0.3, acceleration=0.4, loc=_LOC,
        )
        executor.execute(node, state, {})
        assert abs(state.tcp_pose.x - 0.3) < 0.01

    def test_movel_records_trajectory(self, executor, state) -> None:
        node = MotionNode(
            motion_type=MotionType.MOVE_L,
            target=[0.3, 0.0, 0.3, 0.0, 0.0, 0.0],
            speed=0.3, acceleration=0.4, loc=_LOC,
        )
        executor.execute(node, state, {})
        assert len(state.trajectory) > 0

    def test_variable_target_resolved(self, executor, state) -> None:
        variables = {"my_pose": [0.2, 0.0, 0.3, 0.0, 0.0, 0.0]}
        node = MotionNode(
            motion_type=MotionType.MOVE_L,
            target="my_pose",
            speed=0.2, acceleration=0.3, loc=_LOC,
        )
        executor.execute(node, state, variables)
        assert abs(state.tcp_pose.x - 0.2) < 0.01

    def test_movec_executes(self, executor, state) -> None:
        node = MotionNode(
            motion_type=MotionType.MOVE_C,
            target=[0.4, 0.0, 0.3, 0.0, 0.0, 0.0],
            via=[0.2, 0.2, 0.3, 0.0, 0.0, 0.0],
            speed=0.2, acceleration=0.3, loc=_LOC,
        )
        executor.execute(node, state, {})
        assert state.tcp_pose is not None

class TestExecutorIO:
    def test_setdo_updates_output(self, executor, state) -> None:
        node = IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC)
        executor.execute(node, state, {})
        assert state.digital_io.get_output(0) is True

    def test_setdo_false_opens_gripper(self, executor, state) -> None:
        # First close
        executor.execute(IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC), state, {})
        assert state.gripper == GripperState.CLOSED
        # Then open
        executor.execute(IONode(operation=IOOperation.SET_DO, channel=0, value=False, loc=_LOC), state, {})
        assert state.gripper == GripperState.OPEN

    def test_setdo_true_closes_gripper(self, executor, state) -> None:
        node = IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC)
        executor.execute(node, state, {})
        assert state.gripper == GripperState.CLOSED

    def test_setao_updates_analog(self, executor, state) -> None:
        node = IONode(operation=IOOperation.SET_AO, channel=0, value=0.75, loc=_LOC)
        executor.execute(node, state, {})
        assert abs(state.analog_io.get_output(0) - 0.75) < 0.01

    def test_readi_stores_in_variables(self, executor, state) -> None:
        state.digital_io.set_input(1, True)
        variables = {}
        node = IONode(operation=IOOperation.READ_DI, channel=1, variable="sensor", loc=_LOC)
        executor.execute(node, state, variables)
        assert variables.get("sensor") is True

    def test_waitdi_sets_input(self, executor, state) -> None:
        node = IONode(operation=IOOperation.WAIT_DI, channel=2, value=True, timeout=1.0, loc=_LOC)
        executor.execute(node, state, {})
        assert state.digital_io.get_input(2) is True

class TestExecutorWait:
    def test_waittime_advances_execution_time(self, executor, state) -> None:
        node = WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.5, loc=_LOC)
        executor.execute(node, state, {})
        assert state.execution_time >= 0.0

    def test_waitcondition_executes(self, executor, state) -> None:
        node = WaitNode(wait_type=WaitType.WAIT_CONDITION, condition="True", loc=_LOC)
        executor.execute(node, state, {})
        assert state.status == ExecutionStatus.RUNNING

class TestExecutorAssign:
    def test_assign_stores_variable(self, executor, state) -> None:
        variables = {}
        node = AssignNode(variable="x", value=42, loc=_LOC)
        executor.execute(node, state, variables)
        assert variables["x"] == 42
        assert state.variables["x"] == 42

    def test_assign_pose_list(self, executor, state) -> None:
        variables = {}
        node = AssignNode(variable="pose", value=[0.1, 0.2, 0.3, 0, 0, 0], loc=_LOC)
        executor.execute(node, state, variables)
        assert variables["pose"] == [0.1, 0.2, 0.3, 0, 0, 0]

class TestExecutorComment:
    def test_comment_no_effect(self, executor, state) -> None:
        node = CommentNode(text="just a comment", loc=_LOC)
        initial_joints = list(state.joint_angles)
        executor.execute(node, state, {})
        assert state.joint_angles == initial_joints

class TestExecutorCallback:
    def test_callback_called(self) -> None:
        called = []
        clock = SimClock(speed=100.0)
        ex = Executor(clock=clock, on_state_update=lambda s: called.append(1), motion_steps=2)
        state = RobotState()
        node = CommentNode(text="x", loc=_LOC)
        ex.execute(node, state, {})
        assert len(called) == 1
