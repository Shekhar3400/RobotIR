"""
RobotIR Capability Checker.

Checks whether a compiled Program is compatible with a target RobotProfile.
Incompatibilities are reported as structured findings rather than exceptions,
allowing the user to see all issues at once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto

from robotir.ir.nodes import IONode, IOOperation, IfNode, IRNode, LoopNode, MotionNode
from robotir.ir.program import Program
from robotir.capability.profile import RobotProfile


class IncompatibilityKind(Enum):
    """Category of capability incompatibility."""

    UNSUPPORTED_MOTION_TYPE = auto()
    SPEED_EXCEEDS_LIMIT = auto()
    IO_CHANNEL_NOT_FOUND = auto()
    FORCE_CONTROL_UNAVAILABLE = auto()
    PAYLOAD_EXCEEDED = auto()


@dataclass(frozen=True)
class Incompatibility:
    """
    A single capability incompatibility finding.

    Attributes:
        kind:    Structured category.
        message: Human-readable description.
        skill:   The skill where the issue was found.
        node:    The IR node that triggered the finding.
    """

    kind: IncompatibilityKind
    message: str
    skill: str | None = None
    node: IRNode | None = None

    def __str__(self) -> str:
        loc = f"[{self.skill}] " if self.skill else ""
        return f"{self.kind.name}: {loc}{self.message}"


@dataclass
class CapabilityResult:
    """
    The outcome of a capability check.

    Attributes:
        incompatibilities: All findings.
        program:           The checked program.
        profile:           The robot profile it was checked against.
    """

    incompatibilities: list[Incompatibility] = field(default_factory=list)
    program: Program | None = None
    profile: RobotProfile | None = None

    @property
    def is_compatible(self) -> bool:
        """True when there are no incompatibilities."""
        return not self.incompatibilities

    def __str__(self) -> str:
        if not self.incompatibilities:
            return "Capability check passed."
        lines = [f"Capability check: {len(self.incompatibilities)} incompatibility(s)"]
        for item in self.incompatibilities:
            lines.append(f"  {item}")
        return "\n".join(lines)


class CapabilityChecker:
    """
    Checks a RobotIR Program against a RobotProfile for compatibility.

    Usage::

        profile = RobotProfile.from_yaml_file("profiles/ur5e.yaml")
        checker = CapabilityChecker()
        result = checker.check(program, profile)
        if not result.is_compatible:
            print(result)
    """

    def check(self, program: Program, profile: RobotProfile) -> CapabilityResult:
        """
        Run all capability checks.

        Args:
            program: The IR program to check.
            profile: The target robot profile.

        Returns:
            A CapabilityResult with all incompatibilities found.
        """
        findings: list[Incompatibility] = []
        for skill in program.skills.values():
            findings.extend(self._check_skill(skill.name, skill.body, profile))
        return CapabilityResult(
            incompatibilities=findings,
            program=program,
            profile=profile,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _check_skill(
        self,
        skill_name: str,
        nodes: tuple[IRNode, ...],
        profile: RobotProfile,
    ) -> list[Incompatibility]:
        findings: list[Incompatibility] = []
        for node in self._walk(nodes):
            findings.extend(self._check_node(node, skill_name, profile))
        return findings

    def _walk(self, nodes: tuple[IRNode, ...]) -> list[IRNode]:
        result: list[IRNode] = []
        for node in nodes:
            result.append(node)
            if isinstance(node, IfNode):
                result.extend(self._walk(node.then_body))
                result.extend(self._walk(node.else_body))
            elif isinstance(node, LoopNode):
                result.extend(self._walk(node.body))
        return result

    def _check_node(
        self,
        node: IRNode,
        skill_name: str,
        profile: RobotProfile,
    ) -> list[Incompatibility]:
        findings: list[Incompatibility] = []

        if isinstance(node, MotionNode):
            findings.extend(self._check_motion(node, skill_name, profile))
        elif isinstance(node, IONode):
            findings.extend(self._check_io(node, skill_name, profile))

        return findings

    def _check_motion(
        self,
        node: MotionNode,
        skill_name: str,
        profile: RobotProfile,
    ) -> list[Incompatibility]:
        findings: list[Incompatibility] = []

        # Unsupported motion type
        if not profile.supports_motion(node.motion_type):
            findings.append(
                Incompatibility(
                    kind=IncompatibilityKind.UNSUPPORTED_MOTION_TYPE,
                    message=(
                        f"{node.motion_type.value} is not supported by {profile.robot_id}"
                    ),
                    skill=skill_name,
                    node=node,
                )
            )

        # Speed exceeds maximum
        actual_speed = node.speed * profile.max_tcp_speed
        if node.speed > 1.0:
            findings.append(
                Incompatibility(
                    kind=IncompatibilityKind.SPEED_EXCEEDS_LIMIT,
                    message=(
                        f"Motion speed fraction {node.speed} > 1.0 "
                        f"(max {profile.max_tcp_speed} m/s on {profile.robot_id})"
                    ),
                    skill=skill_name,
                    node=node,
                )
            )

        return findings

    def _check_io(
        self,
        node: IONode,
        skill_name: str,
        profile: RobotProfile,
    ) -> list[Incompatibility]:
        findings: list[Incompatibility] = []

        # Only validate integer channel indices
        if isinstance(node.channel, int):
            channel = profile.io_channel_by_index(node.channel)
            if channel is None and len(profile.io_channels) > 0:
                # Profile has IO defined but this channel isn't in it
                findings.append(
                    Incompatibility(
                        kind=IncompatibilityKind.IO_CHANNEL_NOT_FOUND,
                        message=(
                            f"I/O channel {node.channel} is not defined "
                            f"in profile '{profile.robot_id}'"
                        ),
                        skill=skill_name,
                        node=node,
                    )
                )

        return findings
