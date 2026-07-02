"""Tests for RobotIR robot model definitions and FK — Version 5.1."""
from __future__ import annotations
import math
import pytest
from robotir.visualizer3d.robot_models import (
    ROBOT_MODELS, RGBColor, compute_joint_positions,
    get_model, IRB2600_MODEL, PANDA_MODEL, UR5E_MODEL,
)
from robotir.visualizer3d.camera_modes import (
    CameraMode, KEYBOARD_MAP, apply_preset,
)
from robotir.visualizer3d.scene import Camera

class TestRGBColor:
    def test_hex_format(self):
        assert RGBColor(255, 0, 0).hex() == "#FF0000"

    def test_hex_black(self):
        assert RGBColor(0, 0, 0).hex() == "#000000"

    def test_darker(self):
        c = RGBColor(100, 100, 100).darker(0.5)
        assert c.r == 50 and c.g == 50

    def test_lighter_clamps(self):
        c = RGBColor(200, 200, 200).lighter(2.0)
        assert c.r == 255

class TestRobotModels:
    def test_ur5e_exists(self):
        assert "ur5e" in ROBOT_MODELS

    def test_irb2600_exists(self):
        assert "irb2600" in ROBOT_MODELS

    def test_panda_exists(self):
        assert "franka_panda" in ROBOT_MODELS

    def test_ur5e_6dof(self):
        assert UR5E_MODEL.dof == 6
        assert len(UR5E_MODEL.links) == 6

    def test_irb2600_6dof(self):
        assert IRB2600_MODEL.dof == 6

    def test_panda_7dof(self):
        assert PANDA_MODEL.dof == 7
        assert len(PANDA_MODEL.links) == 7

    def test_get_model_ur5e(self):
        m = get_model("ur5e")
        assert m.robot_id == "ur5e"

    def test_get_model_fallback(self):
        m = get_model("unknown_robot_xyz")
        assert m is not None

    def test_ur5e_vendor(self):
        assert "Universal" in UR5E_MODEL.vendor

    def test_abb_vendor(self):
        assert "ABB" in IRB2600_MODEL.vendor

    def test_franka_vendor(self):
        assert "Franka" in PANDA_MODEL.vendor

class TestComputeJointPositions:
    def test_returns_n_plus_1_positions(self):
        pos = compute_joint_positions(UR5E_MODEL, [0.0]*6)
        assert len(pos) == 7  # base + 6

    def test_panda_returns_8(self):
        pos = compute_joint_positions(PANDA_MODEL, [0.0]*7)
        assert len(pos) == 8

    def test_base_at_origin(self):
        pos = compute_joint_positions(UR5E_MODEL, [0.0]*6)
        assert pos[0] == (0.0, 0.0, 0.0)

    def test_different_j0_changes_x_y(self):
        p1 = compute_joint_positions(UR5E_MODEL, [0.0]*6)
        p2 = compute_joint_positions(UR5E_MODEL, [1.5]*6)
        assert p1[-1] != p2[-1]

    def test_short_joints_padded(self):
        pos = compute_joint_positions(UR5E_MODEL, [0.0, 0.0])
        assert len(pos) == 7

    def test_irb2600_fk(self):
        pos = compute_joint_positions(IRB2600_MODEL, [0.0]*6)
        assert len(pos) == 7

    def test_panda_fk_nonzero_tcp(self):
        pos = compute_joint_positions(PANDA_MODEL, [0.0]*7)
        tcp = pos[-1]
        mag = sum(v**2 for v in tcp) ** 0.5
        assert mag > 0.1

class TestCameraModes:
    def test_all_modes_in_map(self):
        for key, mode in KEYBOARD_MAP.items():
            assert isinstance(mode, CameraMode)

    def test_apply_orbit_preset(self):
        cam = Camera()
        apply_preset(cam, CameraMode.ORBIT)
        assert abs(cam.azimuth - 45) < 1

    def test_apply_top_preset(self):
        cam = Camera()
        apply_preset(cam, CameraMode.TOP)
        assert cam.elevation > 80

    def test_apply_front_preset(self):
        cam = Camera()
        apply_preset(cam, CameraMode.FRONT)
        assert abs(cam.azimuth) < 1

    def test_apply_side_preset(self):
        cam = Camera()
        apply_preset(cam, CameraMode.SIDE)
        assert abs(cam.azimuth - 90) < 1

    def test_keyboard_1_is_orbit(self):
        assert KEYBOARD_MAP.get("1") == CameraMode.ORBIT

    def test_keyboard_2_is_top(self):
        assert KEYBOARD_MAP.get("2") == CameraMode.TOP
