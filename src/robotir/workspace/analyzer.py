"""
RobotIR Workspace Analysis — Version 3.

Checks that Cartesian targets are within the robot's reachable workspace
and that joint targets do not violate joint limits.

For v0.1 the workspace envelope is approximated as a sphere of radius
``profile.max_reach_m`` (an optional field in robot profiles).  A full
DH-parameter kinematics solver is a v0.2 item.

Joint limits are taken from the profile's ``joint_limits`` field (optional).
If the field is absent all joint targets pass.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from robotir.capability.profile import RobotProfile
from robotir.diagnostics.engine import (
    DiagnosticCode,
    DiagnosticEngine,
    SourceSnippet,
)
from robotir.ir.nodes import IfNode, IRNode, LoopNode, MotionNode, MotionType
from robotir.ir.program import Program


def _walk(nodes: tuple[IRNode, ...]) -> list[IRNode]:
    result: list[IRNode] = []
    for node in nodes:
        result.append(node)
        if isinstance(node, IfNode):
            result.extend(_walk(node.then_body))
            result.extend(_walk(node.else_body))
        elif isinstance(node, LoopNode):
            result.extend(_walk(node.body))
    return result


def _snip(skill: str, node: IRNode | None = None) -> SourceSnippet:
    loc = getattr(node, "loc", None)
    return SourceSnippet(
        file=loc.file if loc else "<unknown>",
        line=loc.line if loc else 0,
        skill=skill,
    )


@dataclass
class WorkspaceResult:
    """Result of a workspace analysis run."""
    engine: DiagnosticEngine = field(default_factory=DiagnosticEngine)

    @property
    def is_valid(self) -> bool:
        return not self.engine.has_errors

    @property
    def error_count(self) -> int:
        return len(self.engine.errors)

    @property
    def warning_count(self) -> int:
        return len(self.engine.warnings)

    def __str__(self) -> str:
        if not self.engine.all_diagnostics:
            return "Workspace analysis: no issues found."
        return (
            f"Workspace analysis: {self.error_count} error(s), "
            f"{self.warning_count} warning(s)\n"
            + self.engine.format_all()
        )


class WorkspaceAnalyzer:
    """
    Checks Cartesian and joint-space targets against robot workspace limits.

    Limitations in v0.1:
    - Workspace envelope is a sphere (``max_reach_m`` from profile.extra).
    - Joint limits are per-joint min/max from profile.extra['joint_limits'].
    - String variable references are not checked (unknown at compile time).
    """

    def analyze(self, program: Program, profile: RobotProfile) -> WorkspaceResult:
        engine = DiagnosticEngine()
        max_reach = float(profile.extra.get("max_reach_m", 0.0))
        joint_limits: list[tuple[float, float]] = self._parse_joint_limits(
            profile.extra.get("joint_limits", [])
        )

        for skill in program.skills.values():
            for node in _walk(skill.body):
                if not isinstance(node, MotionNode):
                    continue

                if node.motion_type in (MotionType.MOVE_L, MotionType.MOVE_C):
                    # Cartesian target
                    if isinstance(node.target, (list, tuple)) and len(node.target) >= 3:
                        x, y, z = float(node.target[0]), float(node.target[1]), float(node.target[2])
                        reach = math.sqrt(x * x + y * y + z * z)
                        if max_reach > 0 and reach > max_reach:
                            engine.error(
                                DiagnosticCode.WORKSPACE_TARGET_UNREACHABLE,
                                f"Cartesian target [{x:.3f}, {y:.3f}, {z:.3f}] "
                                f"is {reach:.3f} m from base, "
                                f"exceeds robot reach of {max_reach:.3f} m",
                                snippet=_snip(skill.name, node),
                                suggestion=(
                                    "Reduce reach distance or choose a robot "
                                    f"with reach > {reach:.3f} m."
                                ),
                                notes=[f"Profile: {profile.robot_id}, max reach: {max_reach} m"],
                            )

                elif node.motion_type is MotionType.MOVE_J:
                    # Joint-space target
                    if isinstance(node.target, (list, tuple)) and joint_limits:
                        for i, (angle, (lo, hi)) in enumerate(
                            zip(node.target, joint_limits)
                        ):
                            angle_deg = math.degrees(float(angle))
                            if not (lo <= angle_deg <= hi):
                                engine.error(
                                    DiagnosticCode.WORKSPACE_JOINT_LIMIT,
                                    f"Joint {i + 1} angle {angle_deg:.1f}° "
                                    f"violates limit [{lo:.1f}°, {hi:.1f}°]",
                                    snippet=_snip(skill.name, node),
                                    suggestion=(
                                        f"Adjust joint {i + 1} to be within "
                                        f"[{lo:.1f}°, {hi:.1f}°]."
                                    ),
                                )

        return WorkspaceResult(engine=engine)

    @staticmethod
    def _parse_joint_limits(raw: object) -> list[tuple[float, float]]:
        if not isinstance(raw, list):
            return []
        result = []
        for item in raw:
            if isinstance(item, dict):
                lo = float(item.get("min", -360))
                hi = float(item.get("max", 360))
                result.append((lo, hi))
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                result.append((float(item[0]), float(item[1])))
        return result
