"""KUKA KRL intrinsics and constants."""
from __future__ import annotations
import math
from robotir.ir.nodes import MotionType

MOTION_FUNC: dict[MotionType, str] = {
    MotionType.MOVE_J: "PTP",
    MotionType.MOVE_L: "LIN",
    MotionType.MOVE_C: "CIRC",
}

def pose_to_krl(pose: object, name: str) -> tuple[str, str]:
    """Convert a pose to a KRL E6POS variable declaration and name."""
    if isinstance(pose, str):
        return ("", pose)
    if isinstance(pose, (list, tuple)) and len(pose) >= 6:
        x, y, z, rx, ry, rz = [float(v) for v in pose[:6]]
        # KRL uses mm for position, degrees for rotation
        decl = (
            f"DECL E6POS {name} = {{X {x*1000:.3f}, Y {y*1000:.3f}, "
            f"Z {z*1000:.3f}, A {math.degrees(rx):.3f}, "
            f"B {math.degrees(ry):.3f}, C {math.degrees(rz):.3f}, "
            f"E1 0, E2 0, E3 0, E4 0, E5 0, E6 0}}"
        )
        return (decl, name)
    raise ValueError(f"Cannot convert to KRL E6POS: {pose!r}")


def joints_to_krl(joints: object, name: str) -> tuple[str, str]:
    """Convert joint angles to a KRL E6AXIS variable declaration."""
    if isinstance(joints, str):
        return ("", joints)
    if isinstance(joints, (list, tuple)):
        deg = [math.degrees(float(j)) for j in joints]
        axes = ", ".join(f"A{i+1} {d:.3f}" for i, d in enumerate(deg[:6]))
        ext = ", E1 0, E2 0, E3 0, E4 0, E5 0, E6 0"
        decl = f"DECL E6AXIS {name} = {{{axes}{ext}}}"
        return (decl, name)
    raise ValueError(f"Cannot convert to KRL E6AXIS: {joints!r}")


def fraction_to_vel(fraction: float) -> str:
    pct = max(1, min(100, int(fraction * 100)))
    return f"{pct}"


def sanitise_identifier(name: str, max_len: int = 24) -> str:
    result = "".join(c if (c.isalnum() or c == "_") else "_" for c in name)
    if result and result[0].isdigit():
        result = "F_" + result
    return (result or "UNNAMED")[:max_len].upper()
