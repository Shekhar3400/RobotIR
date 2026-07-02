"""FANUC TP (Teach Pendant) intrinsics."""
from __future__ import annotations
import math
from robotir.ir.nodes import MotionType

# FANUC TP motion types
MOTION_FUNC: dict[MotionType, str] = {
    MotionType.MOVE_J: "J",
    MotionType.MOVE_L: "L",
    MotionType.MOVE_C: "C",
}

def pose_to_pr(pose: object, pr_num: int) -> tuple[str, str]:
    """Convert a pose to a FANUC PR[] assignment statement."""
    if isinstance(pose, str):
        return ("", pose)
    if isinstance(pose, (list, tuple)) and len(pose) >= 6:
        x, y, z, rx, ry, rz = [float(v) for v in pose[:6]]
        # FANUC uses mm and degrees
        decl = (
            f"  PR[{pr_num},1:pos]={{G:0, "
            f"X:{x*1000:.2f}, Y:{y*1000:.2f}, Z:{z*1000:.2f}, "
            f"W:{math.degrees(rx):.2f}, P:{math.degrees(ry):.2f}, "
            f"R:{math.degrees(rz):.2f}}}"
        )
        return (decl, f"PR[{pr_num}]")
    raise ValueError(f"Cannot convert to FANUC PR: {pose!r}")


def joints_to_pr(joints: object, pr_num: int) -> tuple[str, str]:
    """Convert joint angles to a FANUC PR[] joint position."""
    if isinstance(joints, str):
        return ("", joints)
    if isinstance(joints, (list, tuple)):
        axes = [math.degrees(float(j)) for j in joints[:6]]
        decl = (
            f"  PR[{pr_num},1:pos]={{J1:{axes[0]:.2f}, J2:{axes[1]:.2f}, "
            f"J3:{axes[2]:.2f}, J4:{axes[3]:.2f}, J5:{axes[4]:.2f}, "
            f"J6:{axes[5]:.2f}}}"
        )
        return (decl, f"PR[{pr_num}]")
    raise ValueError(f"Cannot convert to FANUC joints PR: {joints!r}")


def speed_to_fanuc(fraction: float, motion_type: MotionType) -> str:
    if motion_type == MotionType.MOVE_J:
        pct = max(1, min(100, int(fraction * 100)))
        return f"{pct}%"
    else:
        mm_s = max(1, int(fraction * 2000))
        return f"{mm_s}mm/sec"


def sanitise_label(name: str) -> str:
    result = "".join(c if (c.isalnum() or c == "_") else "_" for c in name)
    return (result or "LABEL")[:16].upper()
