"""
RobotIR Validation Rules.

Each rule is a self-contained class that implements the ``ValidationRule``
protocol.  Rules are composed by ``Validator`` at construction time, making
it straightforward to add, remove, or reorder rules without touching the
validator core (Open/Closed Principle).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Protocol

from robotir.ir.nodes import (
    AssignNode,
    IfNode,
    IRNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
)
from robotir.ir.program import Program, Skill
from robotir.ir.types import resolve_type


class ValidationSeverity(Enum):
    """Severity level of a validation finding."""

    ERROR = auto()    # Compilation must not proceed
    WARNING = auto()  # Suspicious but not necessarily fatal


@dataclass(frozen=True)
class ValidationError:
    """
    A single validation finding.

    Attributes:
        severity: ERROR or WARNING.
        code:     Short identifier for the rule that fired.
        message:  Human-readable explanation.
        skill:    Name of the skill where the issue was found.
        node:     The IR node that triggered the finding (if applicable).
    """

    severity: ValidationSeverity
    code: str
    message: str
    skill: str | None = None
    node: IRNode | None = None

    def __str__(self) -> str:
        prefix = "ERROR" if self.severity == ValidationSeverity.ERROR else "WARNING"
        loc = f"[{self.skill}] " if self.skill else ""
        return f"{prefix} {self.code}: {loc}{self.message}"


class ValidationRule(Protocol):
    """Protocol that every validation rule must satisfy."""

    @property
    def code(self) -> str:
        """Short identifier for this rule (e.g. 'UNDEF_REF')."""
        ...

    def check(self, program: Program) -> list[ValidationError]:
        """
        Run this rule against the program.

        Returns a (possibly empty) list of ValidationError findings.
        """
        ...


# ---------------------------------------------------------------------------
# Concrete rules
# ---------------------------------------------------------------------------


class DuplicateSkillNameRule:
    """Ensure no two skills share the same name."""

    code = "DUPLICATE_SKILL"

    def check(self, program: Program) -> list[ValidationError]:
        # The parser already prevents duplicates in the dict, but a programmatic
        # Program could still contain them if skills dict keys don't match names.
        errors: list[ValidationError] = []
        for key, skill in program.skills.items():
            if key != skill.name:
                errors.append(
                    ValidationError(
                        severity=ValidationSeverity.ERROR,
                        code=self.code,
                        message=(
                            f"Skill dict key '{key}' does not match skill.name '{skill.name}'"
                        ),
                        skill=key,
                    )
                )
        return errors


class UndefinedSkillReferenceRule:
    """Ensure every SkillCallNode refers to a skill that exists in the program."""

    code = "UNDEF_SKILL_REF"

    def check(self, program: Program) -> list[ValidationError]:
        errors: list[ValidationError] = []
        for skill in program.skills.values():
            for node in self._walk(skill.body):
                if isinstance(node, SkillCallNode):
                    if node.skill_name not in program.skills:
                        errors.append(
                            ValidationError(
                                severity=ValidationSeverity.ERROR,
                                code=self.code,
                                message=(
                                    f"Call to undefined skill '{node.skill_name}'"
                                ),
                                skill=skill.name,
                                node=node,
                            )
                        )
        return errors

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


class EmptySkillBodyRule:
    """Warn when a skill has no body nodes."""

    code = "EMPTY_BODY"

    def check(self, program: Program) -> list[ValidationError]:
        errors: list[ValidationError] = []
        for skill in program.skills.values():
            if not skill.body:
                errors.append(
                    ValidationError(
                        severity=ValidationSeverity.WARNING,
                        code=self.code,
                        message=f"Skill '{skill.name}' has an empty body",
                        skill=skill.name,
                    )
                )
        return errors


class InvalidParameterTypeRule:
    """Ensure all parameter type names resolve to known IRTypes."""

    code = "INVALID_PARAM_TYPE"

    def check(self, program: Program) -> list[ValidationError]:
        # Types are resolved at parse time, so this rule catches programmatically
        # constructed Programs with bad type names.
        errors: list[ValidationError] = []
        for skill in program.skills.values():
            for param in skill.parameters:
                if param.ir_type is None:
                    errors.append(
                        ValidationError(
                            severity=ValidationSeverity.ERROR,
                            code=self.code,
                            message=(
                                f"Parameter '{param.name}' in skill '{skill.name}' "
                                f"has no type"
                            ),
                            skill=skill.name,
                        )
                    )
        return errors


class MoveCViaPresentRule:
    """Ensure every MoveC node has a 'via' waypoint."""

    code = "MOVEC_MISSING_VIA"

    def check(self, program: Program) -> list[ValidationError]:
        errors: list[ValidationError] = []
        for skill in program.skills.values():
            for node in self._walk(skill.body):
                if (
                    isinstance(node, MotionNode)
                    and node.motion_type is MotionType.MOVE_C
                    and node.via is None
                ):
                    errors.append(
                        ValidationError(
                            severity=ValidationSeverity.ERROR,
                            code=self.code,
                            message="MoveC node is missing required 'via' waypoint",
                            skill=skill.name,
                            node=node,
                        )
                    )
        return errors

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


class AssignTypeConsistencyRule:
    """
    Warn when an AssignNode has a type_hint that doesn't resolve.
    This is a soft check — backends may still handle it.
    """

    code = "UNKNOWN_ASSIGN_TYPE"

    def check(self, program: Program) -> list[ValidationError]:
        errors: list[ValidationError] = []
        for skill in program.skills.values():
            for node in self._walk(skill.body):
                if isinstance(node, AssignNode) and node.type_hint is not None:
                    if resolve_type(node.type_hint) is None:
                        errors.append(
                            ValidationError(
                                severity=ValidationSeverity.WARNING,
                                code=self.code,
                                message=(
                                    f"Assign to '{node.variable}' has unrecognised "
                                    f"type_hint '{node.type_hint}'"
                                ),
                                skill=skill.name,
                                node=node,
                            )
                        )
        return errors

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


class EntryPointExistsRule:
    """Ensure the declared entry_point skill actually exists."""

    code = "MISSING_ENTRY_POINT"

    def check(self, program: Program) -> list[ValidationError]:
        if program.entry_point and program.entry_point not in program.skills:
            return [
                ValidationError(
                    severity=ValidationSeverity.ERROR,
                    code=self.code,
                    message=(
                        f"Declared entry_point '{program.entry_point}' "
                        f"does not exist in this program"
                    ),
                )
            ]
        return []


class MotionSpeedRangeRule:
    """Ensure speed and acceleration are in [0, 1]."""

    code = "SPEED_OUT_OF_RANGE"

    def check(self, program: Program) -> list[ValidationError]:
        errors: list[ValidationError] = []
        for skill in program.skills.values():
            for node in self._walk(skill.body):
                if isinstance(node, MotionNode):
                    if not (0.0 <= node.speed <= 1.0):
                        errors.append(
                            ValidationError(
                                severity=ValidationSeverity.ERROR,
                                code=self.code,
                                message=(
                                    f"Motion node speed {node.speed} is outside [0, 1]"
                                ),
                                skill=skill.name,
                                node=node,
                            )
                        )
                    if not (0.0 <= node.acceleration <= 1.0):
                        errors.append(
                            ValidationError(
                                severity=ValidationSeverity.ERROR,
                                code=self.code,
                                message=(
                                    f"Motion node acceleration {node.acceleration} "
                                    f"is outside [0, 1]"
                                ),
                                skill=skill.name,
                                node=node,
                            )
                        )
        return errors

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


# ---------------------------------------------------------------------------
# Default rule set
# ---------------------------------------------------------------------------

DEFAULT_RULES: list[ValidationRule] = [
    DuplicateSkillNameRule(),
    UndefinedSkillReferenceRule(),
    EmptySkillBodyRule(),
    InvalidParameterTypeRule(),
    MoveCViaPresentRule(),
    AssignTypeConsistencyRule(),
    EntryPointExistsRule(),
    MotionSpeedRangeRule(),
]
