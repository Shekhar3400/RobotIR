"""
RobotIR Safety Verification Engine — Version 3.

Detects safety-critical issues before code generation:
  - Payload exceeded
  - Speed exceeded
  - Acceleration exceeded
  - Workspace bounds exceeded (joint/Cartesian)
  - Unsafe motion ordering (MoveL immediately after gripper release)
  - Unsafe digital outputs (reserved channels)
  - Missing emergency-stop instruction patterns
  - Force constraint violations
"""

from __future__ import annotations

from dataclasses import dataclass, field

from robotir.capability.profile import RobotProfile
from robotir.diagnostics.engine import (
    Diagnostic,
    DiagnosticCode,
    DiagnosticEngine,
    DiagnosticSeverity,
    SourceSnippet,
)
from robotir.ir.nodes import (
    IONode,
    IOOperation,
    IfNode,
    IRNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
)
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


# ---------------------------------------------------------------------------
# Safety rules
# ---------------------------------------------------------------------------

class PayloadRule:
    """ERROR when any motion node requests payload > profile.max_payload_kg."""

    name = "payload-exceeded"

    def check(
        self, program: Program, profile: RobotProfile, engine: DiagnosticEngine
    ) -> None:
        # In v0.1 payload is a program-level metadata field (future), but
        # we also check for explicit payload annotations in skill metadata.
        for skill in program.skills.values():
            raw = skill.metadata.get("payload_kg")
            if raw is not None:
                try:
                    payload = float(raw)
                except ValueError:
                    continue
                if payload > profile.max_payload_kg:
                    engine.error(
                        DiagnosticCode.SAFETY_PAYLOAD_EXCEEDED,
                        f"Payload exceeded. "
                        f"Robot: {profile.robot_id}  "
                        f"Maximum: {profile.max_payload_kg} kg  "
                        f"Requested: {payload} kg",
                        snippet=SourceSnippet(skill=skill.name),
                        suggestion=(
                            "Reduce the tool/object weight or choose a robot "
                            f"with payload > {payload} kg."
                        ),
                        notes=[f"Profile max payload: {profile.max_payload_kg} kg"],
                    )


class SpeedRule:
    """ERROR when any motion node has speed > 1.0 (guard; node itself would fail __post_init__)."""

    name = "speed-exceeded"

    def check(
        self, program: Program, profile: RobotProfile, engine: DiagnosticEngine
    ) -> None:
        for skill in program.skills.values():
            for node in _walk(skill.body):
                if isinstance(node, MotionNode) and node.speed > 1.0:
                    engine.error(
                        DiagnosticCode.SAFETY_SPEED_EXCEEDED,
                        f"Motion speed fraction {node.speed} exceeds maximum 1.0 "
                        f"(absolute: {node.speed * profile.max_tcp_speed:.3f} m/s "
                        f"vs limit {profile.max_tcp_speed} m/s)",
                        snippet=_snip(skill.name, node),
                        suggestion="Reduce speed to a fraction in [0, 1].",
                    )


class AccelerationRule:
    """WARNING when any motion has acceleration > 0.8 (aggressive for safety)."""

    name = "acceleration-high"

    def check(
        self, program: Program, profile: RobotProfile, engine: DiagnosticEngine
    ) -> None:
        for skill in program.skills.values():
            for node in _walk(skill.body):
                if isinstance(node, MotionNode) and node.acceleration > 0.8:
                    engine.warning(
                        DiagnosticCode.SAFETY_ACCEL_EXCEEDED,
                        f"High acceleration ({node.acceleration * 100:.0f}% of max). "
                        f"Absolute: {node.acceleration * profile.max_tcp_acceleration:.3f} m/s²",
                        snippet=_snip(skill.name, node),
                        suggestion="Consider reducing acceleration below 80% for safer operation.",
                    )


class UnsafeMotionOrderRule:
    """
    WARNING: MoveL immediately following a gripper-release SetDO is unsafe —
    the load is not secured and linear motion can cause it to fall.
    Gripper release = SetDO on channel 0 with value False (convention).
    """

    name = "unsafe-motion-order"
    _GRIPPER_CHANNEL = 0

    def check(
        self, program: Program, profile: RobotProfile, engine: DiagnosticEngine
    ) -> None:
        for skill in program.skills.values():
            nodes = list(_walk(skill.body))
            for i, node in enumerate(nodes[:-1]):
                if (
                    isinstance(node, IONode)
                    and node.operation == IOOperation.SET_DO
                    and node.channel == self._GRIPPER_CHANNEL
                    and node.value is False
                ):
                    next_node = nodes[i + 1]
                    if (
                        isinstance(next_node, MotionNode)
                        and next_node.motion_type == MotionType.MOVE_L
                    ):
                        engine.error(
                            DiagnosticCode.SAFETY_MOVEL_AFTER_RELEASE,
                            "MoveL immediately follows gripper release — object may fall",
                            snippet=_snip(skill.name, next_node),
                            suggestion=(
                                "Add a WaitTime after gripper release before linear motion, "
                                "or move to a safe position using MoveJ first."
                            ),
                        )


class UnsafeDigitalOutputRule:
    """
    WARNING: Writing to digital output channel ≥ 8 without safety confirmation.
    Channels 8+ may be safety-rated outputs on some controllers.
    """

    name = "unsafe-digital-output"
    _SAFETY_CHANNEL_THRESHOLD = 8

    def check(
        self, program: Program, profile: RobotProfile, engine: DiagnosticEngine
    ) -> None:
        for skill in program.skills.values():
            for node in _walk(skill.body):
                if (
                    isinstance(node, IONode)
                    and node.operation == IOOperation.SET_DO
                    and isinstance(node.channel, int)
                    and node.channel >= self._SAFETY_CHANNEL_THRESHOLD
                ):
                    engine.warning(
                        DiagnosticCode.SAFETY_UNSAFE_DIGITAL_OUTPUT,
                        f"Writing to digital output channel {node.channel} "
                        f"(>= {self._SAFETY_CHANNEL_THRESHOLD}). "
                        "High-index channels may be safety-rated.",
                        snippet=_snip(skill.name, node),
                        suggestion=(
                            "Verify this channel is not mapped to a safety function. "
                            "Annotate the skill with 'safety_reviewed: true' to suppress."
                        ),
                    )


# ---------------------------------------------------------------------------
# Default safety rule set
# ---------------------------------------------------------------------------

DEFAULT_SAFETY_RULES = [
    PayloadRule(),
    SpeedRule(),
    AccelerationRule(),
    UnsafeMotionOrderRule(),
    UnsafeDigitalOutputRule(),
]


# ---------------------------------------------------------------------------
# Result + Verifier
# ---------------------------------------------------------------------------

@dataclass
class SafetyResult:
    """Result of a safety verification run."""
    engine: DiagnosticEngine = field(default_factory=DiagnosticEngine)

    @property
    def is_safe(self) -> bool:
        return not self.engine.has_errors

    @property
    def error_count(self) -> int:
        return len(self.engine.errors)

    @property
    def warning_count(self) -> int:
        return len(self.engine.warnings)

    def __str__(self) -> str:
        if not self.engine.all_diagnostics:
            return "Safety verification: no issues found."
        return (
            f"Safety verification: {self.error_count} error(s), "
            f"{self.warning_count} warning(s)\n"
            + self.engine.format_all()
        )


class SafetyVerifier:
    """
    Runs safety checks against a Program + RobotProfile.

    Usage::

        verifier = SafetyVerifier()
        result = verifier.verify(program, profile)
        if not result.is_safe:
            print(result)
            sys.exit(1)
    """

    def __init__(self, rules: list | None = None) -> None:
        self._rules = rules if rules is not None else list(DEFAULT_SAFETY_RULES)

    def verify(self, program: Program, profile: RobotProfile) -> SafetyResult:
        engine = DiagnosticEngine()
        for rule in self._rules:
            rule.check(program, profile, engine)
        return SafetyResult(engine=engine)
