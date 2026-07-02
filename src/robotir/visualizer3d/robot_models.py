"""
RobotIR Robot Model Definitions — Version 5.1.

Defines geometric robot models for the 3D visualizer.
Each model specifies DH-style link geometry for drawing articulated arms.
No mesh files required — robots are rendered as professional geometric shapes
using the tkinter Canvas.

Supported models:
  - UR5e  (Universal Robots)
  - IRB2600 (ABB)
  - Panda  (Franka Emika)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import NamedTuple


class RGBColor(NamedTuple):
    r: int
    g: int
    b: int

    def hex(self) -> str:
        return f"#{self.r:02X}{self.g:02X}{self.b:02X}"

    def darker(self, factor: float = 0.7) -> "RGBColor":
        return RGBColor(
            int(self.r * factor),
            int(self.g * factor),
            int(self.b * factor),
        )

    def lighter(self, factor: float = 1.3) -> "RGBColor":
        return RGBColor(
            min(255, int(self.r * factor)),
            min(255, int(self.g * factor)),
            min(255, int(self.b * factor)),
        )


# ---------------------------------------------------------------------------
# Link definition
# ---------------------------------------------------------------------------

@dataclass
class LinkDef:
    """
    Definition of a single robot link.

    Attributes:
        name:        Human-readable label.
        length:      Link length in metres.
        radius:      Visual radius of the link cylinder (for drawing width).
        color:       Primary color.
        joint_color: Color of the joint sphere at the start of this link.
        axis:        Rotation axis ('Z' or 'Y' or 'X').
        offset:      (dx, dy, dz) translation after rotation.
    """
    name: str
    length: float
    radius: float
    color: RGBColor
    joint_color: RGBColor
    axis: str = "Z"
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0)


@dataclass
class RobotModelDef:
    """
    Complete robot model definition.
    """
    robot_id: str
    display_name: str
    vendor: str
    dof: int
    links: list[LinkDef]
    base_radius: float = 0.08
    base_height: float = 0.05
    base_color: RGBColor = field(default_factory=lambda: RGBColor(60, 72, 80))
    tcp_color: RGBColor = field(default_factory=lambda: RGBColor(255, 87, 34))
    flange_color: RGBColor = field(default_factory=lambda: RGBColor(200, 200, 200))
    home_joints: list[float] = field(
        default_factory=lambda: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
    )


# ---------------------------------------------------------------------------
# UR5e Model
# ---------------------------------------------------------------------------

_UR_BLUE = RGBColor(33, 150, 243)
_UR_DARK = RGBColor(13, 71, 161)
_UR_JOINT = RGBColor(100, 181, 246)
_UR_BASE = RGBColor(55, 65, 75)

UR5E_MODEL = RobotModelDef(
    robot_id="ur5e",
    display_name="UR5e",
    vendor="Universal Robots",
    dof=6,
    base_radius=0.08,
    base_height=0.06,
    base_color=_UR_BASE,
    tcp_color=RGBColor(255, 87, 34),
    links=[
        LinkDef("shoulder", 0.1625, 0.07, _UR_BLUE, _UR_JOINT, "Z", (0.0, 0.0, 0.1625)),
        LinkDef("upper_arm", 0.4250, 0.055, _UR_BLUE, _UR_JOINT, "Y", (-0.4250, 0.0, 0.0)),
        LinkDef("forearm", 0.3922, 0.048, _UR_DARK, _UR_JOINT, "Y", (-0.3922, 0.0, 0.0)),
        LinkDef("wrist1", 0.1333, 0.040, _UR_BLUE, _UR_JOINT, "Y", (0.0, 0.0, -0.1333)),
        LinkDef("wrist2", 0.0997, 0.036, _UR_DARK, _UR_JOINT, "Z", (0.0, -0.0997, 0.0)),
        LinkDef("wrist3", 0.0996, 0.032, _UR_BLUE, _UR_JOINT, "Y", (0.0, 0.0, -0.0996)),
    ],
    home_joints=[0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0],
)


# ---------------------------------------------------------------------------
# ABB IRB2600 Model
# ---------------------------------------------------------------------------

_ABB_ORANGE = RGBColor(255, 112, 20)
_ABB_DARK = RGBColor(180, 70, 0)
_ABB_JOINT = RGBColor(255, 180, 60)
_ABB_BASE = RGBColor(50, 50, 50)

IRB2600_MODEL = RobotModelDef(
    robot_id="irb2600",
    display_name="IRB 2600",
    vendor="ABB",
    dof=6,
    base_radius=0.10,
    base_height=0.08,
    base_color=_ABB_BASE,
    tcp_color=RGBColor(255, 200, 0),
    links=[
        LinkDef("J1", 0.1800, 0.080, _ABB_ORANGE, _ABB_JOINT, "Z", (0.0, 0.0, 0.180)),
        LinkDef("J2", 0.4750, 0.065, _ABB_ORANGE, _ABB_JOINT, "Y", (-0.4750, 0.0, 0.0)),
        LinkDef("J3", 0.4250, 0.058, _ABB_DARK, _ABB_JOINT, "Y", (-0.4250, 0.0, 0.0)),
        LinkDef("J4", 0.1600, 0.045, _ABB_ORANGE, _ABB_JOINT, "Y", (0.0, 0.0, -0.160)),
        LinkDef("J5", 0.1000, 0.040, _ABB_DARK, _ABB_JOINT, "Z", (0.0, -0.100, 0.0)),
        LinkDef("J6", 0.0900, 0.035, _ABB_ORANGE, _ABB_JOINT, "Y", (0.0, 0.0, -0.090)),
    ],
    home_joints=[0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0],
)


# ---------------------------------------------------------------------------
# Franka Panda Model
# ---------------------------------------------------------------------------

_FRANKA_WHITE = RGBColor(240, 240, 240)
_FRANKA_DARK = RGBColor(120, 120, 130)
_FRANKA_JOINT = RGBColor(200, 200, 210)
_FRANKA_BLACK = RGBColor(40, 40, 40)

PANDA_MODEL = RobotModelDef(
    robot_id="franka_panda",
    display_name="Panda",
    vendor="Franka Emika",
    dof=7,
    base_radius=0.075,
    base_height=0.055,
    base_color=_FRANKA_BLACK,
    tcp_color=RGBColor(0, 229, 255),
    links=[
        LinkDef("link1", 0.3330, 0.065, _FRANKA_WHITE, _FRANKA_JOINT, "Z", (0.0, 0.0, 0.333)),
        LinkDef("link2", 0.3160, 0.060, _FRANKA_DARK, _FRANKA_JOINT, "Y", (0.0, 0.0, 0.316)),
        LinkDef("link3", 0.2840, 0.055, _FRANKA_WHITE, _FRANKA_JOINT, "Y", (0.0, -0.0825, 0.0)),
        LinkDef("link4", 0.2640, 0.050, _FRANKA_DARK, _FRANKA_JOINT, "Y", (-0.0825, 0.0, 0.0)),
        LinkDef("link5", 0.2600, 0.045, _FRANKA_WHITE, _FRANKA_JOINT, "Z", (0.0, 0.0, 0.266)),
        LinkDef("link6", 0.0880, 0.040, _FRANKA_DARK, _FRANKA_JOINT, "Y", (0.0, 0.0, 0.088)),
        LinkDef("link7", 0.1070, 0.035, _FRANKA_WHITE, _FRANKA_JOINT, "Z", (0.0880, 0.0, 0.0)),
    ],
    home_joints=[0.0, -0.785, 0.0, -2.356, 0.0, 1.571, 0.785],
)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

ROBOT_MODELS: dict[str, RobotModelDef] = {
    "ur5e": UR5E_MODEL,
    "ur3": UR5E_MODEL,   # same geometry, scaled
    "ur10": UR5E_MODEL,
    "irb2600": IRB2600_MODEL,
    "irb1200": IRB2600_MODEL,
    "franka_panda": PANDA_MODEL,
}


def get_model(robot_id: str) -> RobotModelDef:
    """Return the robot model for *robot_id*, falling back to UR5e."""
    return ROBOT_MODELS.get(robot_id.lower(), UR5E_MODEL)


# ---------------------------------------------------------------------------
# Articulated FK using model link definitions
# ---------------------------------------------------------------------------

def _rot_z(a: float) -> list[list[float]]:
    c, s = math.cos(a), math.sin(a)
    return [[c,-s,0,0],[s,c,0,0],[0,0,1,0],[0,0,0,1]]

def _rot_y(a: float) -> list[list[float]]:
    c, s = math.cos(a), math.sin(a)
    return [[c,0,s,0],[0,1,0,0],[-s,0,c,0],[0,0,0,1]]

def _rot_x(a: float) -> list[list[float]]:
    c, s = math.cos(a), math.sin(a)
    return [[1,0,0,0],[0,c,-s,0],[0,s,c,0],[0,0,0,1]]

def _trans(dx: float, dy: float, dz: float) -> list[list[float]]:
    m = [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    m[0][3] = dx; m[1][3] = dy; m[2][3] = dz
    return m

def _mul(A: list, B: list) -> list[list[float]]:
    n = 4
    C = [[0.0]*n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            C[i][j] = sum(A[i][k]*B[k][j] for k in range(n))
    return C

def _apply(M: list, v: tuple) -> tuple[float,float,float]:
    x = M[0][0]*v[0] + M[0][1]*v[1] + M[0][2]*v[2] + M[0][3]
    y = M[1][0]*v[0] + M[1][1]*v[1] + M[1][2]*v[2] + M[1][3]
    z = M[2][0]*v[0] + M[2][1]*v[1] + M[2][2]*v[2] + M[2][3]
    return (x, y, z)


def compute_joint_positions(
    model: RobotModelDef,
    joints: list[float],
) -> list[tuple[float, float, float]]:
    """
    Compute world-space joint positions using the model's link definitions.

    Returns a list of (x,y,z) positions:
      [0] = base origin
      [1..N] = joint frame origins
    """
    if len(joints) < model.dof:
        joints = list(joints) + [0.0] * (model.dof - len(joints))

    T = [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    positions: list[tuple[float,float,float]] = [(0.0, 0.0, 0.0)]

    for i, (link, angle) in enumerate(zip(model.links, joints[:model.dof])):
        # Apply joint rotation
        if link.axis == "Z":
            R = _rot_z(angle)
        elif link.axis == "Y":
            R = _rot_y(angle)
        else:
            R = _rot_x(angle)

        T = _mul(T, R)

        # Apply link offset (DH translation)
        dx, dy, dz = link.offset
        Tr = _trans(dx, dy, dz)
        T = _mul(T, Tr)

        pos = _apply(T, (0.0, 0.0, 0.0))
        positions.append(pos)

    return positions
