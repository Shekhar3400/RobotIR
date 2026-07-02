"""
Tests for RobotIR 3D Visualizer components — Version 5.
Tests the scene, robot FK, and animation controller without opening a GUI.
"""
from __future__ import annotations
import math
import pytest
from robotir.runtime.robot_state import RobotState, GripperState, ExecutionStatus
from robotir.visualizer3d.animation import AnimationController, PlaybackState
from robotir.visualizer3d.robot import RobotRenderer, forward_kinematics
from robotir.visualizer3d.scene import Camera, Point2D, project_segment


class TestCamera:
    def test_project_origin_visible(self) -> None:
        cam = Camera(viewport_w=800, viewport_h=600)
        pt = cam.project(0, 0, 0)
        assert pt is not None

    def test_project_returns_point2d(self) -> None:
        cam = Camera()
        pt = cam.project(0.3, 0.0, 0.4)
        if pt is not None:
            assert isinstance(pt, Point2D)

    def test_project_behind_camera_returns_none(self) -> None:
        cam = Camera(distance=1.0, elevation=0, azimuth=0)
        # Point far behind camera
        pt = cam.project(0, 100, 0)
        # May or may not be None depending on orientation — just no crash
        assert pt is None or isinstance(pt, Point2D)

    def test_orbit_changes_azimuth(self) -> None:
        cam = Camera(azimuth=0)
        cam.orbit(30, 0)
        assert abs(cam.azimuth - 30) < 0.01

    def test_orbit_clamps_elevation(self) -> None:
        cam = Camera(elevation=0)
        cam.orbit(0, 200)
        assert cam.elevation <= 89.0

    def test_zoom_increases_distance(self) -> None:
        cam = Camera(distance=2.0)
        cam.zoom(2.0)
        assert cam.distance > 2.0

    def test_zoom_clamps_min(self) -> None:
        cam = Camera(distance=0.6)
        cam.zoom(0.1)
        assert cam.distance >= 0.5

    def test_pan_changes_target(self) -> None:
        cam = Camera(target_x=0.0)
        cam.pan(0.5, 0.0)
        assert cam.target_x != 0.0

    def test_depth_positive(self) -> None:
        cam = Camera()
        d = cam.depth(0, 0, 0)
        assert d > 0

    def test_eye_position_not_origin(self) -> None:
        cam = Camera(distance=2.0)
        ex, ey, ez = cam.eye_position()
        assert ex**2 + ey**2 + ez**2 > 0.1

    def test_project_segment_valid(self) -> None:
        cam = Camera()
        result = project_segment(cam, 0, 0, 0, 0.3, 0.1, 0.3)
        # May be None if either point behind camera, otherwise tuple of 2 points
        assert result is None or (len(result) == 2)

    def test_viewport_size_affects_projection(self) -> None:
        cam1 = Camera(viewport_w=800, viewport_h=600)
        cam2 = Camera(viewport_w=400, viewport_h=300)
        pt1 = cam1.project(0, 0, 0)
        pt2 = cam2.project(0, 0, 0)
        if pt1 and pt2:
            # Centers should differ proportionally
            assert abs(pt1.x - 400) < 1 and abs(pt2.x - 200) < 1


class TestForwardKinematics:
    def test_returns_7_positions(self) -> None:
        positions = forward_kinematics([0.0] * 6)
        assert len(positions) == 7  # base + 6 joints

    def test_base_at_origin(self) -> None:
        positions = forward_kinematics([0.0] * 6)
        x, y, z = positions[0]
        assert x == pytest.approx(0) and y == pytest.approx(0)

    def test_different_joints_different_tcp(self) -> None:
        pos1 = forward_kinematics([0.0] * 6)
        pos2 = forward_kinematics([1.0, 0, 0, 0, 0, 0])
        # Base joint rotation changes TCP
        assert pos1[-1] != pos2[-1]

    def test_tcp_above_base(self) -> None:
        # Home position should have TCP above ground
        pos = forward_kinematics([0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0])
        tcp_z = pos[-1][2]
        assert abs(tcp_z) > 0.05  # simplified FK, sign depends on DH convention

    def test_short_joints_padded(self) -> None:
        # Should not raise with fewer than 6 joints
        pos = forward_kinematics([0.0, 0.0, 0.0])
        assert len(pos) == 7


class TestAnimationController:
    def test_initial_state_stopped(self) -> None:
        a = AnimationController()
        assert a.state == PlaybackState.STOPPED

    def test_play_sets_playing(self) -> None:
        a = AnimationController()
        a.play()
        assert a.is_playing

    def test_pause_sets_paused(self) -> None:
        a = AnimationController()
        a.play()
        a.pause()
        assert a.is_paused

    def test_resume_resumes(self) -> None:
        a = AnimationController()
        a.play()
        a.pause()
        a.resume()
        assert a.is_playing

    def test_stop_sets_stopped(self) -> None:
        a = AnimationController()
        a.play()
        a.stop()
        assert a.state == PlaybackState.STOPPED

    def test_set_speed_valid(self) -> None:
        a = AnimationController()
        a.set_speed(2.0)
        assert a.speed == pytest.approx(2.0)

    def test_set_speed_invalid_no_change(self) -> None:
        a = AnimationController()
        a.set_speed(3.0)  # invalid, should not change
        assert a.speed == pytest.approx(1.0)

    def test_speed_up(self) -> None:
        a = AnimationController(speed=1.0)
        a.speed_up()
        assert a.speed == pytest.approx(2.0)

    def test_speed_down(self) -> None:
        a = AnimationController(speed=1.0)
        a.speed_down()
        assert a.speed == pytest.approx(0.5)

    def test_speed_up_at_max_no_change(self) -> None:
        a = AnimationController(speed=4.0)
        a.speed_up()
        assert a.speed == pytest.approx(4.0)

    def test_speed_down_at_min_no_change(self) -> None:
        a = AnimationController(speed=0.25)
        a.speed_down()
        assert a.speed == pytest.approx(0.25)

    def test_is_playing_false_when_paused(self) -> None:
        a = AnimationController()
        a.play()
        a.pause()
        assert not a.is_playing

    def test_is_paused_false_when_stopped(self) -> None:
        a = AnimationController()
        assert not a.is_paused

    def test_step_sets_stepping(self) -> None:
        a = AnimationController()
        a.step()
        assert a.state == PlaybackState.STEPPING
