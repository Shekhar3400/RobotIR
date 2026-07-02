"""
RobotIR Robot Capability Profile.

A RobotProfile describes what a physical robot can do.  The capability
checker uses profiles to determine whether a given RobotIR program is
compatible with a target robot before compilation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from robotir.ir.nodes import MotionType


@dataclass(frozen=True)
class IOChannelSpec:
    """Description of a single I/O channel on the robot controller."""

    index: int
    name: str
    channel_type: str   # "digital_out", "digital_in", "analog_out", "analog_in"


@dataclass(frozen=True)
class RobotProfile:
    """
    Describes the capabilities of a robot controller / arm combination.

    Attributes:
        robot_id:               Unique identifier (e.g. "ur5e").
        manufacturer:           Manufacturer name.
        model:                  Model name.
        dof:                    Degrees of freedom.
        supported_motion_types: Set of MotionType the robot supports.
        max_tcp_speed:          Maximum TCP speed in m/s.
        max_tcp_acceleration:   Maximum TCP acceleration in m/s².
        max_payload_kg:         Maximum payload in kilograms.
        has_force_control:      True if the robot supports force/torque control.
        io_channels:            Available I/O channels.
        extra:                  Vendor-specific extra fields.
    """

    robot_id: str
    manufacturer: str
    model: str
    dof: int
    supported_motion_types: frozenset[MotionType]
    max_tcp_speed: float
    max_tcp_acceleration: float
    max_payload_kg: float
    has_force_control: bool = False
    io_channels: tuple[IOChannelSpec, ...] = field(default_factory=tuple)
    extra: dict[str, Any] = field(default_factory=dict, compare=False)

    @classmethod
    def from_yaml_file(cls, path: str | Path) -> "RobotProfile":
        """Load a RobotProfile from a YAML capability file."""
        path = Path(path)
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls._from_dict(raw)

    @classmethod
    def from_yaml_string(cls, text: str) -> "RobotProfile":
        """Load a RobotProfile from a YAML string."""
        raw = yaml.safe_load(text)
        return cls._from_dict(raw)

    @classmethod
    def _from_dict(cls, raw: dict[str, Any]) -> "RobotProfile":
        motion_map = {mt.value: mt for mt in MotionType}
        supported = frozenset(
            motion_map[m]
            for m in raw.get("supported_motion_types", [])
            if m in motion_map
        )
        channels: list[IOChannelSpec] = []
        for ch in raw.get("io_channels", []):
            channels.append(
                IOChannelSpec(
                    index=int(ch["index"]),
                    name=str(ch.get("name", f"ch{ch['index']}")),
                    channel_type=str(ch["type"]),
                )
            )
        return cls(
            robot_id=str(raw["robot_id"]),
            manufacturer=str(raw.get("manufacturer", "")),
            model=str(raw.get("model", "")),
            dof=int(raw.get("dof", 6)),
            supported_motion_types=supported,
            max_tcp_speed=float(raw.get("max_tcp_speed", 1.0)),
            max_tcp_acceleration=float(raw.get("max_tcp_acceleration", 1.3)),
            max_payload_kg=float(raw.get("max_payload_kg", 5.0)),
            has_force_control=bool(raw.get("has_force_control", False)),
            io_channels=tuple(channels),
            extra={k: v for k, v in raw.items() if k not in (
                "robot_id", "manufacturer", "model", "dof",
                "supported_motion_types", "max_tcp_speed",
                "max_tcp_acceleration", "max_payload_kg",
                "has_force_control", "io_channels",
            )},
        )

    def supports_motion(self, motion_type: MotionType) -> bool:
        """Return True if this robot supports the given motion type."""
        return motion_type in self.supported_motion_types

    def io_channel_by_index(self, index: int) -> IOChannelSpec | None:
        """Look up an I/O channel by its zero-based index."""
        for ch in self.io_channels:
            if ch.index == index:
                return ch
        return None
