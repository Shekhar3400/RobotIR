"""
RobotIR Virtual Robot State — Version 5.

Represents the complete state of the virtual robot at any point during
execution. This is the single source of truth for the 3D visualizer.

All units:
  - Positions: metres
  - Orientations: radians (rotation vector)
  - Angles: radians
  - Speed: fraction [0, 1]
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any


class ExecutionStatus(Enum):
    """Current execution status of the virtual robot."""
    IDLE = auto()
    RUNNING = auto()
    PAUSED = auto()
    WAITING = auto()    # WaitDI, WaitCondition
    MOVING = auto()     # active motion instruction
    COMPLETED = auto()
    ERROR = auto()


class GripperState(Enum):
    """Gripper state."""
    UNKNOWN = auto()
    OPEN = auto()
    CLOSED = auto()
    PARTIAL = auto()


@dataclass
class Vec3:
    """3D vector."""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def __add__(self, other: "Vec3") -> "Vec3":
        return Vec3(self.x + other.x, self.y + other.y, self.z + other.z)

    def __sub__(self, other: "Vec3") -> "Vec3":
        return Vec3(self.x - other.x, self.y - other.y, self.z - other.z)

    def __mul__(self, scalar: float) -> "Vec3":
        return Vec3(self.x * scalar, self.y * scalar, self.z * scalar)

    def length(self) -> float:
        return math.sqrt(self.x**2 + self.y**2 + self.z**2)

    def normalized(self) -> "Vec3":
        l = self.length()
        if l < 1e-10:
            return Vec3(0, 0, 1)
        return Vec3(self.x / l, self.y / l, self.z / l)

    def lerp(self, other: "Vec3", t: float) -> "Vec3":
        return Vec3(
            self.x + (other.x - self.x) * t,
            self.y + (other.y - self.y) * t,
            self.z + (other.z - self.z) * t,
        )

    def as_tuple(self) -> tuple[float, float, float]:
        return (self.x, self.y, self.z)

    def __repr__(self) -> str:
        return f"Vec3({self.x:.4f}, {self.y:.4f}, {self.z:.4f})"


@dataclass
class Pose6D:
    """6-DOF pose: position (x,y,z) in metres + rotation vector (rx,ry,rz) in radians."""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    rx: float = 0.0
    ry: float = 0.0
    rz: float = 0.0

    @classmethod
    def from_list(cls, lst: list[float]) -> "Pose6D":
        if len(lst) < 6:
            lst = lst + [0.0] * (6 - len(lst))
        return cls(*[float(v) for v in lst[:6]])

    def lerp(self, other: "Pose6D", t: float) -> "Pose6D":
        return Pose6D(
            self.x + (other.x - self.x) * t,
            self.y + (other.y - self.y) * t,
            self.z + (other.z - self.z) * t,
            self.rx + (other.rx - self.rx) * t,
            self.ry + (other.ry - self.ry) * t,
            self.rz + (other.rz - self.rz) * t,
        )

    def position(self) -> Vec3:
        return Vec3(self.x, self.y, self.z)

    def as_list(self) -> list[float]:
        return [self.x, self.y, self.z, self.rx, self.ry, self.rz]

    def __repr__(self) -> str:
        return (f"Pose6D(x={self.x:.3f}, y={self.y:.3f}, z={self.z:.3f}, "
                f"rx={self.rx:.3f}, ry={self.ry:.3f}, rz={self.rz:.3f})")


@dataclass
class DigitalIOState:
    """State of digital I/O channels."""
    outputs: dict[int, bool] = field(default_factory=dict)
    inputs: dict[int, bool] = field(default_factory=dict)

    def set_output(self, channel: int, value: bool) -> None:
        self.outputs[channel] = value

    def set_input(self, channel: int, value: bool) -> None:
        self.inputs[channel] = value

    def get_output(self, channel: int) -> bool:
        return self.outputs.get(channel, False)

    def get_input(self, channel: int) -> bool:
        return self.inputs.get(channel, False)


@dataclass
class AnalogIOState:
    """State of analog I/O channels."""
    outputs: dict[int, float] = field(default_factory=dict)
    inputs: dict[int, float] = field(default_factory=dict)

    def set_output(self, channel: int, value: float) -> None:
        self.outputs[channel] = max(0.0, min(1.0, value))

    def get_output(self, channel: int) -> float:
        return self.outputs.get(channel, 0.0)


@dataclass
class RobotState:
    """
    Complete state of the virtual robot.

    This is the single source of truth for the 3D visualizer and
    execution log. Updated by the Executor after each instruction.
    """

    # Joint configuration (N-DOF, radians)
    joint_angles: list[float] = field(
        default_factory=lambda: [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
    )
    # TCP pose in world frame
    tcp_pose: Pose6D = field(default_factory=Pose6D)

    # Motion state
    velocity: float = 0.0          # current speed fraction
    acceleration: float = 0.0
    target_pose: Pose6D | None = None
    motion_progress: float = 0.0   # 0.0 → 1.0 for current motion

    # Execution
    status: ExecutionStatus = ExecutionStatus.IDLE
    current_skill: str = ""
    current_instruction: str = ""
    instruction_index: int = 0
    instruction_count: int = 0
    execution_time: float = 0.0    # virtual seconds elapsed

    # I/O
    digital_io: DigitalIOState = field(default_factory=DigitalIOState)
    analog_io: AnalogIOState = field(default_factory=AnalogIOState)

    # Gripper
    gripper: GripperState = GripperState.OPEN

    # Variables (skill-scope)
    variables: dict[str, Any] = field(default_factory=dict)

    # Trajectory history
    trajectory: list[Vec3] = field(default_factory=list)
    trajectory_max_points: int = 500

    # Error
    error_message: str = ""

    # ------------------------------------------------------------------

    def update_tcp(self, pose: Pose6D) -> None:
        """Update TCP pose and record trajectory point."""
        self.tcp_pose = pose
        pt = pose.position()
        self.trajectory.append(pt)
        if len(self.trajectory) > self.trajectory_max_points:
            self.trajectory = self.trajectory[-self.trajectory_max_points:]

    def set_joints(self, angles: list[float]) -> None:
        self.joint_angles = list(angles)
        # Simple FK approximation for visualization (UR-style, metres)
        self.tcp_pose = self._simple_fk(angles)
        pt = self.tcp_pose.position()
        self.trajectory.append(pt)
        if len(self.trajectory) > self.trajectory_max_points:
            self.trajectory = self.trajectory[-self.trajectory_max_points:]

    def _simple_fk(self, joints: list[float]) -> Pose6D:
        """
        Very simplified forward kinematics for a 6-DOF robot arm.
        Computes approximate TCP position for visualization purposes only.
        Uses a simplified UR-style geometry (link lengths in metres).
        Not physically accurate — for display only.
        """
        if len(joints) < 6:
            joints = joints + [0.0] * (6 - len(joints))

        # UR5e approximate link lengths (metres)
        d1 = 0.1625   # base to shoulder
        a2 = -0.4250  # upper arm
        a3 = -0.3922  # forearm
        d4 = 0.1333   # wrist 1
        d5 = 0.0997   # wrist 2
        d6 = 0.0996   # wrist 3

        j0, j1, j2, j3, j4, j5 = joints

        # Cumulative approximate position (simplified DH)
        x = (a2 * math.cos(j1) + a3 * math.cos(j1 + j2)) * math.cos(j0)
        y = (a2 * math.cos(j1) + a3 * math.cos(j1 + j2)) * math.sin(j0)
        z = d1 + a2 * math.sin(j1) + a3 * math.sin(j1 + j2) + d4

        return Pose6D(x=x, y=y, z=z, rx=j3, ry=j4, rz=j5)

    def snapshot(self) -> dict:
        """Return a JSON-serialisable snapshot of the current state."""
        return {
            "joint_angles": list(self.joint_angles),
            "tcp_pose": self.tcp_pose.as_list(),
            "velocity": self.velocity,
            "status": self.status.name,
            "current_skill": self.current_skill,
            "current_instruction": self.current_instruction,
            "instruction_index": self.instruction_index,
            "execution_time": round(self.execution_time, 4),
            "digital_outputs": dict(self.digital_io.outputs),
            "analog_outputs": dict(self.analog_io.outputs),
            "gripper": self.gripper.name,
            "variables": {k: str(v) for k, v in self.variables.items()},
            "error": self.error_message,
        }

    def reset(self) -> None:
        """Reset to initial state."""
        self.joint_angles = [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
        self.tcp_pose = self._simple_fk(self.joint_angles)
        self.velocity = 0.0
        self.acceleration = 0.0
        self.target_pose = None
        self.motion_progress = 0.0
        self.status = ExecutionStatus.IDLE
        self.current_skill = ""
        self.current_instruction = ""
        self.instruction_index = 0
        self.execution_time = 0.0
        self.digital_io = DigitalIOState()
        self.analog_io = AnalogIOState()
        self.gripper = GripperState.OPEN
        self.variables = {}
        self.trajectory = []
        self.error_message = ""
