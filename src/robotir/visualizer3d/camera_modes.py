"""
RobotIR Camera Modes — Version 5.1.

Provides named camera presets and the "follow" modes that
track the robot TCP or base in real time.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from robotir.visualizer3d.scene import Camera


class CameraMode(Enum):
    ORBIT    = auto()  # User-controlled orbit (default)
    TOP      = auto()  # Top-down orthographic
    FRONT    = auto()  # Front view
    SIDE     = auto()  # Side view (right)
    FOLLOW_TCP   = auto()  # Tracks TCP position
    FOLLOW_BASE  = auto()  # Orbits around robot base


# Preset camera configurations
PRESETS: dict[CameraMode, dict] = {
    CameraMode.ORBIT:  {"azimuth": 45,  "elevation": 25, "distance": 3.0},
    CameraMode.TOP:    {"azimuth": 0,   "elevation": 88, "distance": 4.0,
                        "target_z": 0.5},
    CameraMode.FRONT:  {"azimuth": 0,   "elevation": 15, "distance": 3.5},
    CameraMode.SIDE:   {"azimuth": 90,  "elevation": 15, "distance": 3.5},
    CameraMode.FOLLOW_TCP:  {"distance": 1.5, "elevation": 20},
    CameraMode.FOLLOW_BASE: {"azimuth": 45, "elevation": 25, "distance": 2.5},
}

MODE_LABELS: dict[CameraMode, str] = {
    CameraMode.ORBIT:       "Orbit  [1]",
    CameraMode.TOP:         "Top    [2]",
    CameraMode.FRONT:       "Front  [3]",
    CameraMode.SIDE:        "Side   [4]",
    CameraMode.FOLLOW_TCP:  "TCP    [5]",
    CameraMode.FOLLOW_BASE: "Robot  [6]",
}

KEYBOARD_MAP: dict[str, CameraMode] = {
    "1": CameraMode.ORBIT,
    "2": CameraMode.TOP,
    "3": CameraMode.FRONT,
    "4": CameraMode.SIDE,
    "5": CameraMode.FOLLOW_TCP,
    "6": CameraMode.FOLLOW_BASE,
}


def apply_preset(camera: Camera, mode: CameraMode) -> None:
    """Apply a camera preset, preserving user-set viewport size."""
    preset = PRESETS.get(mode, PRESETS[CameraMode.ORBIT])
    if "azimuth" in preset:
        camera.azimuth = preset["azimuth"]
    if "elevation" in preset:
        camera.elevation = preset["elevation"]
    if "distance" in preset:
        camera.distance = preset["distance"]
    if "target_z" in preset:
        camera.target_z = preset["target_z"]
    else:
        camera.target_z = 0.5
    camera.target_x = 0.0
    camera.target_y = 0.0


def update_follow_tcp(camera: Camera, tcp_x: float, tcp_y: float, tcp_z: float) -> None:
    """Update camera target to follow TCP position (smooth lag)."""
    alpha = 0.15  # smoothing factor
    camera.target_x += (tcp_x - camera.target_x) * alpha
    camera.target_y += (tcp_y - camera.target_y) * alpha
    camera.target_z += (tcp_z - camera.target_z) * alpha
