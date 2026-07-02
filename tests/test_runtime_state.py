"""Tests for RobotIR Runtime — RobotState — Version 5."""
from __future__ import annotations
import math
import pytest
from robotir.runtime.robot_state import (
    AnalogIOState, DigitalIOState, ExecutionStatus,
    GripperState, Pose6D, RobotState, Vec3,
)

class TestVec3:
    def test_add(self) -> None:
        v = Vec3(1, 2, 3) + Vec3(4, 5, 6)
        assert v.x == pytest.approx(5)
        assert v.y == pytest.approx(7)
        assert v.z == pytest.approx(9)

    def test_sub(self) -> None:
        v = Vec3(5, 5, 5) - Vec3(1, 2, 3)
        assert v.x == pytest.approx(4)

    def test_mul(self) -> None:
        v = Vec3(1, 2, 3) * 2
        assert v.z == pytest.approx(6)

    def test_length(self) -> None:
        assert Vec3(3, 4, 0).length() == pytest.approx(5)

    def test_normalized(self) -> None:
        v = Vec3(0, 0, 5).normalized()
        assert v.z == pytest.approx(1.0)

    def test_normalized_zero(self) -> None:
        v = Vec3(0, 0, 0).normalized()
        assert v.z == pytest.approx(1.0)

    def test_lerp(self) -> None:
        v = Vec3(0, 0, 0).lerp(Vec3(10, 0, 0), 0.5)
        assert v.x == pytest.approx(5)

    def test_as_tuple(self) -> None:
        assert Vec3(1, 2, 3).as_tuple() == (1, 2, 3)

class TestPose6D:
    def test_from_list(self) -> None:
        p = Pose6D.from_list([0.1, 0.2, 0.3, 1.0, 2.0, 3.0])
        assert p.x == pytest.approx(0.1)
        assert p.rz == pytest.approx(3.0)

    def test_from_list_short(self) -> None:
        p = Pose6D.from_list([0.1, 0.2, 0.3])
        assert p.rx == pytest.approx(0.0)

    def test_lerp(self) -> None:
        p = Pose6D(0, 0, 0, 0, 0, 0).lerp(Pose6D(1, 1, 1, 1, 1, 1), 0.5)
        assert p.x == pytest.approx(0.5)

    def test_position(self) -> None:
        p = Pose6D(1, 2, 3)
        pos = p.position()
        assert pos.x == pytest.approx(1)

    def test_as_list(self) -> None:
        lst = Pose6D(1, 2, 3, 0.1, 0.2, 0.3).as_list()
        assert len(lst) == 6

class TestDigitalIOState:
    def test_set_get_output(self) -> None:
        io = DigitalIOState()
        io.set_output(0, True)
        assert io.get_output(0) is True

    def test_default_output_false(self) -> None:
        io = DigitalIOState()
        assert io.get_output(99) is False

    def test_set_input(self) -> None:
        io = DigitalIOState()
        io.set_input(1, True)
        assert io.get_input(1) is True

class TestAnalogIOState:
    def test_set_output_clamped(self) -> None:
        aio = AnalogIOState()
        aio.set_output(0, 1.5)
        assert aio.get_output(0) == pytest.approx(1.0)

    def test_set_output_negative(self) -> None:
        aio = AnalogIOState()
        aio.set_output(0, -0.5)
        assert aio.get_output(0) == pytest.approx(0.0)

    def test_default_zero(self) -> None:
        assert AnalogIOState().get_output(5) == pytest.approx(0.0)

class TestRobotState:
    def test_initial_status(self) -> None:
        assert RobotState().status == ExecutionStatus.IDLE

    def test_initial_gripper(self) -> None:
        assert RobotState().gripper == GripperState.OPEN

    def test_reset_clears_trajectory(self) -> None:
        s = RobotState()
        s.trajectory.append(Vec3(1, 2, 3))
        s.reset()
        assert len(s.trajectory) == 0

    def test_reset_clears_variables(self) -> None:
        s = RobotState()
        s.variables["x"] = 42
        s.reset()
        assert s.variables == {}

    def test_update_tcp_records_trajectory(self) -> None:
        s = RobotState()
        s.update_tcp(Pose6D(0.1, 0.2, 0.3))
        assert len(s.trajectory) == 1

    def test_trajectory_capped(self) -> None:
        s = RobotState()
        s.trajectory_max_points = 5
        for i in range(10):
            s.update_tcp(Pose6D(float(i), 0, 0))
        assert len(s.trajectory) == 5

    def test_set_joints_updates_tcp(self) -> None:
        s = RobotState()
        s.set_joints([0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0])
        assert s.tcp_pose is not None

    def test_snapshot_keys(self) -> None:
        snap = RobotState().snapshot()
        assert "joint_angles" in snap
        assert "tcp_pose" in snap
        assert "status" in snap
        assert "gripper" in snap

    def test_snapshot_status_string(self) -> None:
        snap = RobotState().snapshot()
        assert snap["status"] == "IDLE"

    def test_simple_fk_returns_pose(self) -> None:
        s = RobotState()
        pose = s._simple_fk([0.0]*6)
        assert isinstance(pose, Pose6D)

    def test_fk_nonzero_joint(self) -> None:
        s = RobotState()
        p1 = s._simple_fk([0.0]*6)
        p2 = s._simple_fk([1.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        # rotating base should change x/y
        assert abs(p1.x - p2.x) + abs(p1.y - p2.y) > 0.001
