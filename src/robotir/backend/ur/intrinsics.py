"""
UR-specific intrinsics and constants.

This module contains UR-specific knowledge:
- Default speed and acceleration scaling factors
- URScript built-in function signatures
- Conversion helpers between RobotIR and URScript representations
"""

from __future__ import annotations

from robotir.ir.nodes import MotionType

# URScript motion function names
MOTION_FUNC: dict[MotionType, str] = {
    MotionType.MOVE_J: "movej",
    MotionType.MOVE_L: "movel",
    MotionType.MOVE_C: "movec",
}

# UR5e physical limits (used for scaling)
UR5E_MAX_JOINT_SPEED = 3.14159   # rad/s
UR5E_MAX_JOINT_ACCEL = 3.14159   # rad/s²
UR5E_MAX_TCP_SPEED = 1.0         # m/s
UR5E_MAX_TCP_ACCEL = 1.3         # m/s²

# Minimum blend radius to be treated as a blending move (metres)
MIN_BLEND_RADIUS = 0.0


def pose_to_urscript(pose: object) -> str:
    """
    Convert a pose value to a URScript ``p[…]`` literal.

    Accepts:
    - list/tuple of 6 floats [x, y, z, rx, ry, rz]
    - string variable reference (returned as-is)
    """
    if isinstance(pose, str):
        return pose  # variable reference
    if isinstance(pose, (list, tuple)) and len(pose) == 6:
        coords = ", ".join(f"{float(v):.6f}" for v in pose)
        return f"p[{coords}]"
    raise ValueError(f"Cannot convert pose value to URScript: {pose!r}")


def joints_to_urscript(joints: object) -> str:
    """
    Convert a joint-angles value to a URScript ``[…]`` literal.

    Accepts:
    - list/tuple of N floats (radians)
    - string variable reference
    """
    if isinstance(joints, str):
        return joints
    if isinstance(joints, (list, tuple)):
        coords = ", ".join(f"{float(v):.6f}" for v in joints)
        return f"[{coords}]"
    raise ValueError(f"Cannot convert joint-angles to URScript: {joints!r}")


def scale_speed(fraction: float, max_speed: float) -> float:
    """Convert a [0, 1] fraction to an absolute speed value."""
    return max(0.001, fraction * max_speed)


def scale_accel(fraction: float, max_accel: float) -> float:
    """Convert a [0, 1] fraction to an absolute acceleration value."""
    return max(0.001, fraction * max_accel)


def sanitise_identifier(name: str) -> str:
    """
    Convert an arbitrary string to a valid URScript identifier.

    URScript identifiers must start with a letter and contain only
    letters, digits, and underscores.
    """
    result = "".join(c if (c.isalnum() or c == "_") else "_" for c in name)
    if result and result[0].isdigit():
        result = "_" + result
    return result or "_unnamed"
