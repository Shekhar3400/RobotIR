"""
Tests for the RobotIR optimization pipeline and built-in passes.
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
    SourceLocation,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill
from robotir.optimizer.passes.dead_motion_elimination import DeadMotionEliminationPass
from robotir.optimizer.passes.motion_merge import MotionMergePass
from robotir.optimizer.pipeline import OptimizationPipeline

_LOC = SourceLocation(file="test", line=1)

_HOME = [0.0, -1.5708, 1.5708, -1.5708, -1.5708, 0.0]
_A = [0.1, 0.0, 0.3, 3.14, 0.0, 0.0]
_B = [0.2, 0.0, 0.3, 3.14, 0.0, 0.0]
_C = [0.3, 0.0, 0.3, 3.14, 0.0, 0.0]


def _make_skill(name: str, *nodes, entry: bool = True) -> tuple[str, Skill]:
    return name, Skill(name=name, body=tuple(nodes), entry=entry)


def _make_program(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=next(iter(skills)),
        metadata=ProgramMetadata(name="OptimizerTest"),
    )


def _movel(target, speed: float = 0.3, blend: float = 0.0) -> MotionNode:
    return MotionNode(
        motion_type=MotionType.MOVE_L,
        target=target,
        speed=speed,
        acceleration=0.5,
        blend_radius=blend,
        loc=_LOC,
    )


def _movej(target, speed: float = 0.4) -> MotionNode:
    return MotionNode(
        motion_type=MotionType.MOVE_J,
        target=target,
        speed=speed,
        acceleration=0.5,
        loc=_LOC,
    )


# ---------------------------------------------------------------------------
# Dead Motion Elimination
# ---------------------------------------------------------------------------

class TestDeadMotionEliminationPass:
    def test_no_duplicates_unchanged(self) -> None:
        prog = _make_program(_make_skill("s", _movel(_A), _movel(_B), _movel(_C)))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 0
        assert len(result.skills["s"].body) == 3

    def test_consecutive_duplicate_removed(self) -> None:
        prog = _make_program(_make_skill("s", _movel(_A), _movel(_A), _movel(_B)))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 1
        assert len(result.skills["s"].body) == 2

    def test_triple_duplicate_removes_two(self) -> None:
        prog = _make_program(_make_skill("s", _movel(_A), _movel(_A), _movel(_A)))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 2
        assert len(result.skills["s"].body) == 1

    def test_non_consecutive_duplicates_not_removed(self) -> None:
        prog = _make_program(_make_skill("s", _movel(_A), _movel(_B), _movel(_A)))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 0
        assert len(result.skills["s"].body) == 3

    def test_interleaved_non_motion_resets_dedup(self) -> None:
        prog = _make_program(_make_skill(
            "s",
            _movel(_A),
            CommentNode(text="separator", loc=_LOC),
            _movel(_A),  # same target but not consecutive motion
        ))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 0
        assert len(result.skills["s"].body) == 3

    def test_different_speed_not_deduplicated(self) -> None:
        prog = _make_program(_make_skill(
            "s",
            _movel(_A, speed=0.3),
            _movel(_A, speed=0.5),  # same target, different speed
        ))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 0

    def test_original_program_not_mutated(self) -> None:
        prog = _make_program(_make_skill("s", _movel(_A), _movel(_A)))
        original_len = len(prog.skills["s"].body)
        DeadMotionEliminationPass().run(prog)
        assert len(prog.skills["s"].body) == original_len  # original unchanged

    def test_dedup_inside_if_then(self) -> None:
        if_node = IfNode(
            condition="x > 0",
            then_body=(_movel(_A), _movel(_A)),
            else_body=(_movel(_B),),
            loc=_LOC,
        )
        prog = _make_program(_make_skill("s", if_node))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 1
        new_if = result.skills["s"].body[0]
        assert isinstance(new_if, IfNode)
        assert len(new_if.then_body) == 1

    def test_dedup_inside_loop(self) -> None:
        loop = LoopNode(
            count=5,
            body=(_movel(_A), _movel(_A)),
            loc=_LOC,
        )
        prog = _make_program(_make_skill("s", loop))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 1

    def test_pass_name(self) -> None:
        assert DeadMotionEliminationPass().name == "dead-motion-elimination"

    def test_empty_body_no_error(self) -> None:
        prog = _make_program(_make_skill("s"))
        result, changes = DeadMotionEliminationPass().run(prog)
        assert changes == 0


# ---------------------------------------------------------------------------
# Motion Merge Pass
# ---------------------------------------------------------------------------

class TestMotionMergePass:
    def test_single_movel_no_group(self) -> None:
        prog = _make_program(_make_skill("s", _movel(_A, blend=0.01)))
        result, groups = MotionMergePass().run(prog)
        # Single node can't form a group of >1
        assert groups == 0

    def test_two_blended_movels_form_group(self) -> None:
        prog = _make_program(_make_skill(
            "s",
            _movel(_A, speed=0.3, blend=0.01),
            _movel(_B, speed=0.3, blend=0.0),  # fine point terminates group
        ))
        result, groups = MotionMergePass().run(prog)
        assert groups == 1

    def test_three_blended_movels_one_group(self) -> None:
        prog = _make_program(_make_skill(
            "s",
            _movel(_A, speed=0.3, blend=0.01),
            _movel(_B, speed=0.3, blend=0.01),
            _movel(_C, speed=0.3, blend=0.0),
        ))
        result, groups = MotionMergePass().run(prog)
        assert groups == 1

    def test_different_speeds_no_group(self) -> None:
        prog = _make_program(_make_skill(
            "s",
            _movel(_A, speed=0.3, blend=0.01),
            _movel(_B, speed=0.5, blend=0.0),
        ))
        result, groups = MotionMergePass().run(prog)
        assert groups == 0

    def test_movej_not_grouped(self) -> None:
        prog = _make_program(_make_skill(
            "s",
            _movej(_HOME),
            _movej([0.1, 0.0, 0.3, 0.0, 0.0, 0.0]),
        ))
        result, groups = MotionMergePass().run(prog)
        assert groups == 0

    def test_zero_blend_radius_not_grouped(self) -> None:
        """Fine-point moves (blend=0) should not be grouped."""
        prog = _make_program(_make_skill(
            "s",
            _movel(_A, speed=0.3, blend=0.0),
            _movel(_B, speed=0.3, blend=0.0),
        ))
        result, groups = MotionMergePass().run(prog)
        assert groups == 0

    def test_group_metadata_recorded(self) -> None:
        prog = _make_program(_make_skill(
            "s",
            _movel(_A, speed=0.3, blend=0.01),
            _movel(_B, speed=0.3, blend=0.0),
        ))
        result, groups = MotionMergePass().run(prog)
        assert groups == 1
        assert result.skills["s"].metadata.get("_motion_merge_groups") == "1"

    def test_original_unchanged(self) -> None:
        prog = _make_program(_make_skill(
            "s",
            _movel(_A, speed=0.3, blend=0.01),
            _movel(_B, speed=0.3, blend=0.0),
        ))
        original_meta = dict(prog.skills["s"].metadata)
        MotionMergePass().run(prog)
        assert prog.skills["s"].metadata == original_meta

    def test_pass_name(self) -> None:
        assert MotionMergePass().name == "motion-merge"


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

class TestOptimizationPipeline:
    def test_default_pipeline_runs(self, simple_motion_program: Program) -> None:
        pipeline = OptimizationPipeline.default()
        result = pipeline.run(simple_motion_program)
        assert result.program is not None

    def test_empty_pipeline_identity(self, simple_motion_program: Program) -> None:
        pipeline = OptimizationPipeline.empty()
        result = pipeline.run(simple_motion_program)
        assert result.program is simple_motion_program
        assert result.total_changes == 0

    def test_stats_collected_per_pass(self, simple_motion_program: Program) -> None:
        pipeline = OptimizationPipeline.default()
        result = pipeline.run(simple_motion_program)
        # Default pipeline: dead-skill-elim, constant-fold, dead-motion-elim,
        # duplicate-wait-removal, motion-merge  (5 passes in v3)
        assert len(result.stats) >= 2
        stat_names = [s.pass_name for s in result.stats]
        assert "dead-motion-elimination" in stat_names
        assert "motion-merge" in stat_names

    def test_pipeline_str(self, simple_motion_program: Program) -> None:
        pipeline = OptimizationPipeline.default()
        result = pipeline.run(simple_motion_program)
        text = str(result)
        assert "Optimization" in text

    def test_duplicate_removal_through_pipeline(self) -> None:
        prog = _make_program(_make_skill("s", _movel(_A), _movel(_A), _movel(_B)))
        pipeline = OptimizationPipeline.default()
        result = pipeline.run(prog)
        assert len(result.program.skills["s"].body) == 2

    def test_multi_skill_pipeline(self, multi_skill_program: Program) -> None:
        pipeline = OptimizationPipeline.default()
        result = pipeline.run(multi_skill_program)
        assert set(result.program.skills.keys()) == set(multi_skill_program.skills.keys())
