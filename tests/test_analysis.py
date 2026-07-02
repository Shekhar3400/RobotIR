"""
Tests for the RobotIR Static Analysis Engine — Version 3.
"""

from __future__ import annotations

import pytest

from robotir.analysis.analyzer import (
    AnalysisResult,
    CircularDependencyRule,
    DeadSkillRule,
    DuplicateVariableRule,
    InfiniteRecursionRule,
    MissingRequiredParameterRule,
    StaticAnalyzer,
    UndefinedVariableRule,
    UnreachableCodeRule,
    UnusedVariableRule,
)
from robotir.diagnostics.engine import DiagnosticCode, DiagnosticEngine
from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    IfNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    SourceLocation,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Parameter, Program, ProgramMetadata, Skill
from robotir.ir.types import Pose

_LOC = SourceLocation(file="test", line=1)


def _program(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=next(iter(skills)),
        metadata=ProgramMetadata(name="AnalysisTest"),
    )


def _skill(name: str, *nodes, params=(), entry: bool = True) -> tuple[str, Skill]:
    return name, Skill(name=name, body=tuple(nodes), parameters=tuple(params), entry=entry)


def _movel(target="p1") -> MotionNode:
    return MotionNode(
        motion_type=MotionType.MOVE_L,
        target=target,
        speed=0.3, acceleration=0.4,
        loc=_LOC,
    )


def _movej() -> MotionNode:
    return MotionNode(
        motion_type=MotionType.MOVE_J,
        target=[0.0, -1.57, 1.57, -1.57, -1.57, 0.0],
        speed=0.5, acceleration=0.5,
        loc=_LOC,
    )


# ---------------------------------------------------------------------------
# Undefined Variable
# ---------------------------------------------------------------------------

class TestUndefinedVariableRule:
    def test_variable_defined_by_assign_passes(self) -> None:
        prog = _program(_skill(
            "s",
            AssignNode(variable="p1", value=[0.1, 0.2, 0.3, 0.0, 0.0, 0.0], loc=_LOC),
            _movel("p1"),
        ))
        engine = DiagnosticEngine()
        UndefinedVariableRule().check(prog, engine)
        assert not engine.has_errors

    def test_variable_as_param_passes(self) -> None:
        prog = _program(_skill(
            "s",
            _movel("pick_pose"),
            params=[Parameter(name="pick_pose", ir_type=Pose)],
        ))
        engine = DiagnosticEngine()
        UndefinedVariableRule().check(prog, engine)
        assert not engine.has_errors

    def test_undefined_variable_is_error(self) -> None:
        prog = _program(_skill("s", _movel("ghost_pose")))
        engine = DiagnosticEngine()
        UndefinedVariableRule().check(prog, engine)
        assert engine.has_errors
        assert engine.by_code(DiagnosticCode.ANALYSIS_UNDEFINED_VARIABLE)

    def test_literal_target_passes(self) -> None:
        prog = _program(_skill("s", _movej()))
        engine = DiagnosticEngine()
        UndefinedVariableRule().check(prog, engine)
        assert not engine.has_errors


# ---------------------------------------------------------------------------
# Duplicate Variable
# ---------------------------------------------------------------------------

class TestDuplicateVariableRule:
    def test_no_duplicates_passes(self) -> None:
        prog = _program(_skill(
            "s",
            AssignNode(variable="x", value=1.0, loc=_LOC),
            AssignNode(variable="y", value=2.0, loc=_LOC),
        ))
        engine = DiagnosticEngine()
        DuplicateVariableRule().check(prog, engine)
        assert not engine.has_errors

    def test_duplicate_assignment_warns(self) -> None:
        prog = _program(_skill(
            "s",
            AssignNode(variable="x", value=1.0, loc=_LOC),
            AssignNode(variable="x", value=2.0, loc=_LOC),
        ))
        engine = DiagnosticEngine()
        DuplicateVariableRule().check(prog, engine)
        assert engine.by_code(DiagnosticCode.ANALYSIS_DUPLICATE_VARIABLE)


# ---------------------------------------------------------------------------
# Unused Variable
# ---------------------------------------------------------------------------

class TestUnusedVariableRule:
    def test_used_variable_passes(self) -> None:
        prog = _program(_skill(
            "s",
            AssignNode(variable="p1", value=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0], loc=_LOC),
            _movel("p1"),
        ))
        engine = DiagnosticEngine()
        UnusedVariableRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_UNUSED_VARIABLE)

    def test_unused_variable_warns(self) -> None:
        prog = _program(_skill(
            "s",
            AssignNode(variable="orphan", value=42, loc=_LOC),
            _movej(),
        ))
        engine = DiagnosticEngine()
        UnusedVariableRule().check(prog, engine)
        assert engine.by_code(DiagnosticCode.ANALYSIS_UNUSED_VARIABLE)


# ---------------------------------------------------------------------------
# Dead Skill
# ---------------------------------------------------------------------------

class TestDeadSkillRule:
    def test_called_skill_not_dead(self) -> None:
        helper = _skill("helper", CommentNode(text="hi", loc=_LOC), entry=False)
        main = _skill("main", SkillCallNode(skill_name="helper", loc=_LOC), entry=True)
        # Make sure "main" is the entry point by putting it first
        prog = Program(
            robotir_version="0.1",
            skills={"main": main[1], "helper": helper[1]},
            entry_point="main",
            metadata=ProgramMetadata(name="Test"),
        )
        engine = DiagnosticEngine()
        DeadSkillRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_DEAD_SKILL)

    def test_uncalled_skill_warns(self) -> None:
        orphan = _skill("orphan", CommentNode(text="hi", loc=_LOC), entry=False)
        main = _skill("main", _movej())
        prog = _program(orphan, main)
        engine = DiagnosticEngine()
        DeadSkillRule().check(prog, engine)
        assert engine.by_code(DiagnosticCode.ANALYSIS_DEAD_SKILL)

    def test_entry_skill_not_flagged(self) -> None:
        prog = _program(_skill("main", _movej()))
        engine = DiagnosticEngine()
        DeadSkillRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_DEAD_SKILL)


# ---------------------------------------------------------------------------
# Unreachable Code
# ---------------------------------------------------------------------------

class TestUnreachableCodeRule:
    def test_infinite_loop_flags_next(self) -> None:
        prog = _program(_skill(
            "s",
            LoopNode(
                condition="TRUE",
                body=(CommentNode(text="forever", loc=_LOC),),
                loc=_LOC,
            ),
            _movej(),  # unreachable
        ))
        engine = DiagnosticEngine()
        UnreachableCodeRule().check(prog, engine)
        assert engine.by_code(DiagnosticCode.ANALYSIS_UNREACHABLE_CODE)

    def test_finite_loop_no_flag(self) -> None:
        prog = _program(_skill(
            "s",
            LoopNode(
                count=3,
                body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.1, loc=_LOC),),
                loc=_LOC,
            ),
            _movej(),
        ))
        engine = DiagnosticEngine()
        UnreachableCodeRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_UNREACHABLE_CODE)

    def test_infinite_loop_last_no_flag(self) -> None:
        """Infinite loop at end of body — no subsequent nodes to flag."""
        prog = _program(_skill(
            "s",
            LoopNode(
                condition="TRUE",
                body=(CommentNode(text="forever", loc=_LOC),),
                loc=_LOC,
            ),
        ))
        engine = DiagnosticEngine()
        UnreachableCodeRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_UNREACHABLE_CODE)


# ---------------------------------------------------------------------------
# Infinite Recursion
# ---------------------------------------------------------------------------

class TestInfiniteRecursionRule:
    def test_self_call_is_error(self) -> None:
        prog = _program(_skill(
            "bad",
            SkillCallNode(skill_name="bad", loc=_LOC),
        ))
        engine = DiagnosticEngine()
        InfiniteRecursionRule().check(prog, engine)
        assert engine.by_code(DiagnosticCode.ANALYSIS_INFINITE_RECURSION)

    def test_call_to_other_passes(self) -> None:
        helper = _skill("helper", CommentNode(text="x", loc=_LOC), entry=False)
        main = _skill("main", SkillCallNode(skill_name="helper", loc=_LOC))
        prog = _program(helper, main)
        engine = DiagnosticEngine()
        InfiniteRecursionRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_INFINITE_RECURSION)

    def test_conditional_self_call_not_flagged(self) -> None:
        """Self-call inside If is not unconditional — not flagged by this rule."""
        prog = _program(_skill(
            "s",
            IfNode(
                condition="x > 0",
                then_body=(SkillCallNode(skill_name="s", loc=_LOC),),
                loc=_LOC,
            ),
        ))
        engine = DiagnosticEngine()
        InfiniteRecursionRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_INFINITE_RECURSION)


# ---------------------------------------------------------------------------
# Circular Dependency
# ---------------------------------------------------------------------------

class TestCircularDependencyRule:
    def test_no_cycle_passes(self) -> None:
        helper = _skill("helper", CommentNode(text="x", loc=_LOC), entry=False)
        main = _skill("main", SkillCallNode(skill_name="helper", loc=_LOC))
        prog = _program(helper, main)
        engine = DiagnosticEngine()
        CircularDependencyRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_CIRCULAR_DEPENDENCY)

    def test_two_skill_cycle_is_error(self) -> None:
        a = _skill("a", SkillCallNode(skill_name="b", loc=_LOC))
        b = _skill("b", SkillCallNode(skill_name="a", loc=_LOC), entry=False)
        prog = _program(a, b)
        engine = DiagnosticEngine()
        CircularDependencyRule().check(prog, engine)
        assert engine.by_code(DiagnosticCode.ANALYSIS_CIRCULAR_DEPENDENCY)

    def test_three_skill_cycle_is_error(self) -> None:
        a = _skill("a", SkillCallNode(skill_name="b", loc=_LOC))
        b = _skill("b", SkillCallNode(skill_name="c", loc=_LOC), entry=False)
        c = _skill("c", SkillCallNode(skill_name="a", loc=_LOC), entry=False)
        prog = _program(a, b, c)
        engine = DiagnosticEngine()
        CircularDependencyRule().check(prog, engine)
        assert engine.by_code(DiagnosticCode.ANALYSIS_CIRCULAR_DEPENDENCY)


# ---------------------------------------------------------------------------
# Missing Required Parameter
# ---------------------------------------------------------------------------

class TestMissingRequiredParameterRule:
    def test_all_params_provided_passes(self) -> None:
        callee = _skill(
            "callee",
            CommentNode(text="x", loc=_LOC),
            params=[Parameter(name="pose", ir_type=Pose)],
            entry=False,
        )
        caller = _skill(
            "caller",
            SkillCallNode(
                skill_name="callee",
                arguments={"pose": "p1"},
                loc=_LOC,
            ),
        )
        prog = _program(callee, caller)
        engine = DiagnosticEngine()
        MissingRequiredParameterRule().check(prog, engine)
        assert not engine.by_code(DiagnosticCode.ANALYSIS_MISSING_PARAM)

    def test_missing_required_param_is_error(self) -> None:
        callee = _skill(
            "callee",
            CommentNode(text="x", loc=_LOC),
            params=[Parameter(name="pose", ir_type=Pose)],  # required
            entry=False,
        )
        caller = _skill(
            "caller",
            SkillCallNode(skill_name="callee", arguments={}, loc=_LOC),  # no args
        )
        prog = _program(callee, caller)
        engine = DiagnosticEngine()
        MissingRequiredParameterRule().check(prog, engine)
        assert engine.by_code(DiagnosticCode.ANALYSIS_MISSING_PARAM)


# ---------------------------------------------------------------------------
# StaticAnalyzer integration
# ---------------------------------------------------------------------------

class TestStaticAnalyzer:
    def test_clean_program_passes(self, simple_motion_program: Program) -> None:
        result = StaticAnalyzer().analyze(simple_motion_program)
        assert result.is_clean

    def test_multi_skill_passes(self, multi_skill_program: Program) -> None:
        result = StaticAnalyzer().analyze(multi_skill_program)
        assert result.is_clean

    def test_result_str_no_issues(self, simple_motion_program: Program) -> None:
        result = StaticAnalyzer().analyze(simple_motion_program)
        assert "no issues" in str(result).lower()

    def test_result_str_with_issues(self) -> None:
        prog = _program(_skill("s", _movel("undefined_var")))
        result = StaticAnalyzer().analyze(prog)
        assert not result.is_clean
        assert "error" in str(result).lower()

    def test_custom_rules_empty(self, simple_motion_program: Program) -> None:
        result = StaticAnalyzer(rules=[]).analyze(simple_motion_program)
        assert result.is_clean

    def test_error_count(self) -> None:
        prog = _program(_skill(
            "s",
            SkillCallNode(skill_name="s", loc=_LOC),  # infinite recursion
        ))
        result = StaticAnalyzer().analyze(prog)
        assert result.error_count >= 1

    def test_warning_count_dead_skill(self) -> None:
        orphan = _skill("orphan", CommentNode(text="x", loc=_LOC), entry=False)
        main = _skill("main", _movej())
        prog = _program(orphan, main)
        result = StaticAnalyzer().analyze(prog)
        assert result.warning_count >= 1
