"""
Tests for Version 3 optimizer passes:
  - DeadSkillEliminationPass
  - ConstantFoldingPass
  - DuplicateWaitRemovalPass
  - CommentRemovalPass
"""

from __future__ import annotations

import pytest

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
from robotir.ir.program import Program, ProgramMetadata, Skill
from robotir.optimizer.passes.comment_removal import CommentRemovalPass
from robotir.optimizer.passes.constant_fold import ConstantFoldingPass
from robotir.optimizer.passes.dead_skill_elimination import DeadSkillEliminationPass
from robotir.optimizer.passes.duplicate_wait_removal import DuplicateWaitRemovalPass
from robotir.optimizer.pipeline import OptimizationPipeline

_LOC = SourceLocation(file="test", line=1)


def _prog(entry: str, *skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=entry,
        metadata=ProgramMetadata(name="OptimizerV3Test"),
    )


def _skill(name: str, *nodes, entry: bool = False) -> tuple[str, Skill]:
    return name, Skill(name=name, body=tuple(nodes), entry=entry)


def _comment(text: str = "x") -> CommentNode:
    return CommentNode(text=text, loc=_LOC)


def _wait(d: float = 0.5) -> WaitNode:
    return WaitNode(wait_type=WaitType.WAIT_TIME, duration=d, loc=_LOC)


# ---------------------------------------------------------------------------
# Dead Skill Elimination
# ---------------------------------------------------------------------------

class TestDeadSkillEliminationPass:
    def test_no_dead_skills_unchanged(self) -> None:
        prog = _prog("main",
            _skill("main", SkillCallNode(skill_name="helper", loc=_LOC), entry=True),
            _skill("helper", _comment()),
        )
        result, changes = DeadSkillEliminationPass().run(prog)
        assert changes == 0
        assert "helper" in result.skills

    def test_dead_skill_removed(self) -> None:
        prog = _prog("main",
            _skill("main", _comment(), entry=True),
            _skill("orphan", _comment()),
        )
        result, changes = DeadSkillEliminationPass().run(prog)
        assert changes == 1
        assert "orphan" not in result.skills
        assert "main" in result.skills

    def test_two_dead_skills_removed(self) -> None:
        prog = _prog("main",
            _skill("main", _comment(), entry=True),
            _skill("dead1", _comment()),
            _skill("dead2", _comment()),
        )
        result, changes = DeadSkillEliminationPass().run(prog)
        assert changes == 2

    def test_pass_name(self) -> None:
        assert DeadSkillEliminationPass().name == "dead-skill-elimination"

    def test_original_not_mutated(self) -> None:
        prog = _prog("main",
            _skill("main", _comment(), entry=True),
            _skill("orphan", _comment()),
        )
        original_count = len(prog.skills)
        DeadSkillEliminationPass().run(prog)
        assert len(prog.skills) == original_count

    def test_entry_skill_never_removed(self) -> None:
        prog = _prog("main", _skill("main", _comment(), entry=True))
        result, changes = DeadSkillEliminationPass().run(prog)
        assert "main" in result.skills


# ---------------------------------------------------------------------------
# Constant Folding
# ---------------------------------------------------------------------------

class TestConstantFoldingPass:
    def test_string_true_folded_to_bool(self) -> None:
        prog = _prog("main", _skill(
            "main",
            AssignNode(variable="flag", value="true", loc=_LOC),
            entry=True,
        ))
        result, changes = ConstantFoldingPass().run(prog)
        assert changes == 1
        node = result.skills["main"].body[0]
        assert isinstance(node, AssignNode)
        assert node.value is True

    def test_string_false_folded(self) -> None:
        prog = _prog("main", _skill(
            "main",
            AssignNode(variable="flag", value="false", loc=_LOC),
            entry=True,
        ))
        result, changes = ConstantFoldingPass().run(prog)
        node = result.skills["main"].body[0]
        assert node.value is False

    def test_string_number_folded(self) -> None:
        prog = _prog("main", _skill(
            "main",
            AssignNode(variable="x", value="3.14", loc=_LOC),
            entry=True,
        ))
        result, changes = ConstantFoldingPass().run(prog)
        assert changes == 1
        node = result.skills["main"].body[0]
        assert abs(node.value - 3.14) < 1e-9

    def test_string_int_folded(self) -> None:
        prog = _prog("main", _skill(
            "main",
            AssignNode(variable="n", value="42", loc=_LOC),
            entry=True,
        ))
        result, changes = ConstantFoldingPass().run(prog)
        node = result.skills["main"].body[0]
        assert node.value == 42

    def test_already_bool_unchanged(self) -> None:
        prog = _prog("main", _skill(
            "main",
            AssignNode(variable="flag", value=True, loc=_LOC),
            entry=True,
        ))
        result, changes = ConstantFoldingPass().run(prog)
        assert changes == 0

    def test_arbitrary_string_unchanged(self) -> None:
        prog = _prog("main", _skill(
            "main",
            AssignNode(variable="name", value="pick_pose", loc=_LOC),
            entry=True,
        ))
        result, changes = ConstantFoldingPass().run(prog)
        assert changes == 0

    def test_folds_inside_if(self) -> None:
        if_node = IfNode(
            condition="x > 0",
            then_body=(AssignNode(variable="y", value="99", loc=_LOC),),
            loc=_LOC,
        )
        prog = _prog("main", _skill("main", if_node, entry=True))
        result, changes = ConstantFoldingPass().run(prog)
        assert changes == 1

    def test_pass_name(self) -> None:
        assert ConstantFoldingPass().name == "constant-folding"


# ---------------------------------------------------------------------------
# Duplicate Wait Removal
# ---------------------------------------------------------------------------

class TestDuplicateWaitRemovalPass:
    def test_no_duplicates_unchanged(self) -> None:
        prog = _prog("main", _skill(
            "main", _wait(0.5), _wait(1.0), entry=True
        ))
        result, changes = DuplicateWaitRemovalPass().run(prog)
        assert changes == 0
        assert len(result.skills["main"].body) == 2

    def test_consecutive_same_duration_removed(self) -> None:
        prog = _prog("main", _skill(
            "main", _wait(0.5), _wait(0.5), entry=True
        ))
        result, changes = DuplicateWaitRemovalPass().run(prog)
        assert changes == 1
        assert len(result.skills["main"].body) == 1

    def test_triple_duplicate_removes_two(self) -> None:
        prog = _prog("main", _skill(
            "main", _wait(0.3), _wait(0.3), _wait(0.3), entry=True
        ))
        result, changes = DuplicateWaitRemovalPass().run(prog)
        assert changes == 2

    def test_non_consecutive_not_removed(self) -> None:
        prog = _prog("main", _skill(
            "main", _wait(0.5), _comment(), _wait(0.5), entry=True
        ))
        result, changes = DuplicateWaitRemovalPass().run(prog)
        assert changes == 0

    def test_removes_inside_loop(self) -> None:
        loop = LoopNode(
            count=3,
            body=(_wait(0.1), _wait(0.1)),
            loc=_LOC,
        )
        prog = _prog("main", _skill("main", loop, entry=True))
        result, changes = DuplicateWaitRemovalPass().run(prog)
        assert changes == 1

    def test_pass_name(self) -> None:
        assert DuplicateWaitRemovalPass().name == "duplicate-wait-removal"

    def test_original_not_mutated(self) -> None:
        prog = _prog("main", _skill("main", _wait(0.5), _wait(0.5), entry=True))
        original_len = len(prog.skills["main"].body)
        DuplicateWaitRemovalPass().run(prog)
        assert len(prog.skills["main"].body) == original_len


# ---------------------------------------------------------------------------
# Comment Removal
# ---------------------------------------------------------------------------

class TestCommentRemovalPass:
    def test_removes_all_comments(self) -> None:
        prog = _prog("main", _skill(
            "main",
            _comment("intro"),
            MotionNode(
                motion_type=MotionType.MOVE_J,
                target=[0.0] * 6, speed=0.5, acceleration=0.5, loc=_LOC,
            ),
            _comment("outro"),
            entry=True,
        ))
        result, changes = CommentRemovalPass().run(prog)
        assert changes == 2
        for node in result.skills["main"].body:
            assert not isinstance(node, CommentNode)

    def test_no_comments_unchanged(self) -> None:
        prog = _prog("main", _skill(
            "main",
            MotionNode(
                motion_type=MotionType.MOVE_J,
                target=[0.0] * 6, speed=0.5, acceleration=0.5, loc=_LOC,
            ),
            entry=True,
        ))
        result, changes = CommentRemovalPass().run(prog)
        assert changes == 0

    def test_removes_inside_if(self) -> None:
        if_node = IfNode(
            condition="x > 0",
            then_body=(_comment("yes"),),
            else_body=(_comment("no"),),
            loc=_LOC,
        )
        prog = _prog("main", _skill("main", if_node, entry=True))
        result, changes = CommentRemovalPass().run(prog)
        assert changes == 2

    def test_pass_name(self) -> None:
        assert CommentRemovalPass().name == "comment-removal"

    def test_release_mode_via_pipeline(self) -> None:
        pipeline = OptimizationPipeline([CommentRemovalPass()])
        prog = _prog("main", _skill("main", _comment("x"), _comment("y"), entry=True))
        r = pipeline.run(prog)
        assert r.total_changes == 2
        for node in r.program.skills["main"].body:
            assert not isinstance(node, CommentNode)
