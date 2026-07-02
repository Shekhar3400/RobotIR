"""
ABB RAPID intrinsics and constants.

Contains RAPID-specific knowledge:
- Motion instruction names and argument order
- Speed/zone data constants
- Pose / joint-target formatting
- Identifier sanitisation
- Standard RAPID types

Reference: ABB RAPID Reference Manual, RobotWare 6/7.
"""

from __future__ import annotations

from robotir.ir.nodes import MotionType

# ---------------------------------------------------------------------------
# Motion instruction names
# ---------------------------------------------------------------------------

MOTION_FUNC: dict[MotionType, str] = {
    MotionType.MOVE_J: "MoveAbsJ",   # joint-space absolute move
    MotionType.MOVE_L: "MoveL",      # linear Cartesian move
    MotionType.MOVE_C: "MoveC",      # circular arc move
}

# ---------------------------------------------------------------------------
# Standard RAPID speed data names (mm/s, deg/s)
# ABB UR5e equivalent: max TCP ~1000 mm/s → v1000
# ---------------------------------------------------------------------------

# RobotIR speed fraction [0,1] → RAPID speed data name
# These are standard ABB predefined speed data constants.
def fraction_to_speed_data(fraction: float) -> str:
    """
    Map a RobotIR speed fraction [0, 1] to the nearest RAPID speed data name.

    RAPID speed data: v5, v10, v20, v30, v50, v100, v150, v200, v300,
    v400, v500, v600, v800, v1000, v1500, v2000, v2500, v3000, v4000,
    v5000, v6000, v7000, vmax
    """
    # Map fraction to mm/s (assuming 1000 mm/s max TCP speed for UR5e-class)
    mm_per_s = max(5.0, fraction * 1000.0)
    breakpoints = [
        (5, "v5"), (10, "v10"), (20, "v20"), (30, "v30"),
        (50, "v50"), (100, "v100"), (150, "v150"), (200, "v200"),
        (300, "v300"), (400, "v400"), (500, "v500"), (600, "v600"),
        (800, "v800"), (1000, "v1000"), (1500, "v1500"), (2000, "v2000"),
        (float("inf"), "vmax"),
    ]
    for threshold, name in breakpoints:
        if mm_per_s <= threshold:
            return name
    return "vmax"


# ---------------------------------------------------------------------------
# Zone data (blend radius → RAPID zone)
# ---------------------------------------------------------------------------

def blend_to_zone_data(blend_radius: float) -> str:
    """
    Map a blend_radius (metres) to the nearest RAPID zone data name.

    RAPID zone data: fine, z0, z1, z5, z10, z15, z20, z30, z40, z50,
    z60, z80, z100, z150, z200
    """
    if blend_radius <= 0.0:
        return "fine"
    mm = blend_radius * 1000.0
    breakpoints = [
        (0.3, "z0"), (1, "z1"), (5, "z5"), (10, "z10"),
        (15, "z15"), (20, "z20"), (30, "z30"), (40, "z40"),
        (50, "z50"), (60, "z60"), (80, "z80"), (100, "z100"),
        (150, "z150"), (float("inf"), "z200"),
    ]
    for threshold, name in breakpoints:
        if mm <= threshold:
            return name
    return "z200"


# ---------------------------------------------------------------------------
# Pose / target formatting
# ---------------------------------------------------------------------------

def pose_to_robtarget(pose: object, name: str) -> tuple[str, str]:
    """
    Convert a pose value to a RAPID robtarget variable declaration and name.

    RAPID robtarget format:
        CONST robtarget pName := [[x,y,z],[q1,q2,q3,q4],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];

    RobotIR uses rotation-vector [rx, ry, rz]; RAPID uses quaternion [q1,q2,q3,q4].
    For v0.1 we store a placeholder quaternion and note the conversion needed.

    Returns:
        (declaration_line, variable_name)
    """
    if isinstance(pose, str):
        # Variable reference — assume already declared as robtarget
        return ("", pose)

    if isinstance(pose, (list, tuple)) and len(pose) == 6:
        x, y, z, rx, ry, rz = [float(v) for v in pose]
        # Convert metres → millimetres for RAPID
        x_mm, y_mm, z_mm = x * 1000.0, y * 1000.0, z * 1000.0
        # Rotation vector → quaternion (simplified: identity-adjacent approximation)
        # A full Rodrigues conversion is a v0.2 item; for v0.1 we emit the
        # rotation vector components as a comment and use a placeholder quaternion.
        # This is sufficient for structural validation and simulation.
        q1, q2, q3, q4 = _rotvec_to_quaternion(rx, ry, rz)
        decl = (
            f"CONST robtarget {name} := "
            f"[[{x_mm:.4f},{y_mm:.4f},{z_mm:.4f}],"
            f"[{q1:.6f},{q2:.6f},{q3:.6f},{q4:.6f}],"
            f"[0,0,0,0],"
            f"[9E9,9E9,9E9,9E9,9E9,9E9]];"
        )
        return (decl, name)

    raise ValueError(f"Cannot convert pose to RAPID robtarget: {pose!r}")


def _rotvec_to_quaternion(rx: float, ry: float, rz: float) -> tuple[float, float, float, float]:
    """
    Convert a rotation vector (axis * angle) to a unit quaternion.

    Uses the standard Rodrigues formula:
        angle = ||[rx, ry, rz]||
        axis  = [rx, ry, rz] / angle   (if angle > 0)
        q = [cos(angle/2), sin(angle/2)*ax, sin(angle/2)*ay, sin(angle/2)*az]

    RAPID quaternion order: [q1, q2, q3, q4] = [w, x, y, z]
    """
    import math
    angle = math.sqrt(rx * rx + ry * ry + rz * rz)
    if angle < 1e-10:
        return (1.0, 0.0, 0.0, 0.0)  # identity
    ax, ay, az = rx / angle, ry / angle, rz / angle
    half = angle / 2.0
    s = math.sin(half)
    w = math.cos(half)
    return (w, ax * s, ay * s, az * s)


def joints_to_jointtarget(joints: object, name: str) -> tuple[str, str]:
    """
    Convert a joint-angles list (radians) to a RAPID jointtarget declaration.

    RAPID jointtarget format:
        CONST jointtarget jName := [[j1,j2,j3,j4,j5,j6],[9E9,9E9,9E9,9E9,9E9,9E9]];

    RAPID expects degrees; RobotIR uses radians.

    Returns:
        (declaration_line, variable_name)
    """
    import math
    if isinstance(joints, str):
        return ("", joints)
    if isinstance(joints, (list, tuple)):
        deg = [math.degrees(float(j)) for j in joints]
        j_str = ",".join(f"{d:.4f}" for d in deg)
        decl = (
            f"CONST jointtarget {name} := "
            f"[[{j_str}],"
            f"[9E9,9E9,9E9,9E9,9E9,9E9]];"
        )
        return (decl, name)
    raise ValueError(f"Cannot convert joints to RAPID jointtarget: {joints!r}")


# ---------------------------------------------------------------------------
# Identifier sanitisation
# ---------------------------------------------------------------------------

def sanitise_identifier(name: str, max_len: int = 32) -> str:
    """
    Convert an arbitrary string to a valid RAPID identifier.

    RAPID identifiers:
    - Start with a letter
    - Contain only letters, digits, underscores
    - Max 32 characters (RobotWare 6) / 80 characters (RobotWare 7)
    - Case-insensitive but we preserve case
    """
    result = "".join(c if (c.isalnum() or c == "_") else "_" for c in name)
    if result and result[0].isdigit():
        result = "r_" + result
    result = result or "unnamed"
    return result[:max_len]


# ---------------------------------------------------------------------------
# Standard tool / work object references
# ---------------------------------------------------------------------------

TOOL_DEFAULT = "tool0"     # Default tool (TCP at flange)
WOBJ_DEFAULT = "wobj0"     # Default work object (world frame)
