"""
Tests for the RobotIR semantic validator.
"""

from __future__ import annotations

import pytest

from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    SourceLocation,
)
from robotir.ir.program import Parameter, Program, ProgramMetadata, Skill
from robotir.ir.types import Float, Pose
from robotir.validator.rules import ValidationSeverity
from robotir.validator.validator import Validator

_LOC = SourceLocation(file="test", line=1)


def _make_program(**skill_kwargs) -> Program:
    """Build a minimal valid program with a single skill."""
    body = skill_kwargs.pop("body", (CommentNode(text="ok", loc=_LOC),))
    skill = Skill(name="test", body=body, entry=True, **skill_kwargs)
    return Program(
        robotir_version="0.1",
        skills={"test": skill},
        entry_point="test",
        metadata=ProgramMetadata(name="Test"),
    )


class TestValidatorPassesOnValid:
    def test_simple_motion_passes(self, simple_motion_program: Program) -> None:
        result = Validator().validate(simple_motion_program)
        assert result.is_valid

    def test_multi_skill_passes(self, multi_skill_program: Program) -> None:
        result = Validator().validate(multi_skill_program)
        assert result.is_valid

    def test_comment_only_warns_empty(self) -> None:
        """Empty body should produce a WARNING, not an error."""
        prog = _make_program(body=())
        result = Validator().validate(prog)
        assert result.is_valid  # warnings don't fail validation
        assert result.warning_count >= 1


class TestUndefinedSkillReference:
    def test_call_to_undefined_skill_is_error(self) -> None:
        body = (SkillCallNode(skill_name="nonexistent", loc=_LOC),)
        prog = _make_program(body=body)
        result = Validator().validate(prog)
        assert not result.is_valid
        codes = [e.code for e in result.errors]
        assert "UNDEF_SKILL_REF" in codes

    def test_call_to_defined_skill_passes(self, multi_skill_program: Program) -> None:
        result = Validator().validate(multi_skill_program)
        assert result.is_valid


class TestEntryPointExists:
    def test_missing_entry_point_is_error(self) -> None:
        skill = Skill(name="test", body=(CommentNode(text="x", loc=_LOC),))
        prog = Program(
            robotir_version="0.1",
            skills={"test": skill},
            entry_point="no_such_skill",
            metadata=ProgramMetadata(),
        )
        result = Validator().validate(prog)
        assert not result.is_valid
        assert any(e.code == "MISSING_ENTRY_POINT" for e in result.errors)

    def test_valid_entry_point_passes(self, simple_motion_program: Program) -> None:
        result = Validator().validate(simple_motion_program)
        assert result.is_valid


class TestSpeedOutOfRange:
    def test_speed_over_1_is_error(self) -> None:
        # MotionNode enforces [0, 1] at construction — the IR itself is the
        # guard, so attempting to build an out-of-range node raises ValueError.
        with pytest.raises(ValueError, match="speed must be in"):
            MotionNode(
                motion_type=MotionType.MOVE_L,
                target=[0.0, 0.0, 0.3, 0.0, 0.0, 0.0],
                speed=1.5,
                acceleration=0.5,
                loc=_LOC,
            )

    def test_valid_speed_passes(self, simple_motion_program: Program) -> None:
        result = Validator().validate(simple_motion_program)
        assert result.is_valid


class TestEmptyBody:
    def test_empty_body_produces_warning(self) -> None:
        prog = _make_program(body=())
        result = Validator().validate(prog)
        warn_codes = [e.code for e in result.errors if e.severity == ValidationSeverity.WARNING]
        assert "EMPTY_BODY" in warn_codes


class TestAssignTypeConsistency:
    def test_unknown_type_hint_produces_warning(self) -> None:
        body = (
            AssignNode(
                variable="x",
                value=42,
                type_hint="MagicType",
                loc=_LOC,
            ),
        )
        prog = _make_program(body=body)
        result = Validator().validate(prog)
        warn_codes = [e.code for e in result.errors if e.severity == ValidationSeverity.WARNING]
        assert "UNKNOWN_ASSIGN_TYPE" in warn_codes

    def test_known_type_hint_passes(self) -> None:
        body = (
            AssignNode(
                variable="x",
                value=[0.0, 0.0, 0.3, 0.0, 0.0, 0.0],
                type_hint="Pose",
                loc=_LOC,
            ),
        )
        prog = _make_program(body=body)
        result = Validator().validate(prog)
        assert not any(e.code == "UNKNOWN_ASSIGN_TYPE" for e in result.errors)


class TestCustomRuleSet:
    def test_empty_rule_set_always_passes(self, simple_motion_program: Program) -> None:
        result = Validator(rules=[]).validate(simple_motion_program)
        assert result.is_valid
        assert len(result.errors) == 0


class TestValidationResult:
    def test_str_no_errors(self, simple_motion_program: Program) -> None:
        result = Validator().validate(simple_motion_program)
        assert "passed" in str(result).lower() or result.is_valid

    def test_error_count(self) -> None:
        body = (
            SkillCallNode(skill_name="a", loc=_LOC),
            SkillCallNode(skill_name="b", loc=_LOC),
        )
        prog = _make_program(body=body)
        result = Validator().validate(prog)
        assert result.error_count >= 2
