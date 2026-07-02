"""Tests for the RobotIR Compiler Metrics Collector — Version 4."""
from __future__ import annotations
import json
import pytest
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, LoopNode, MotionNode, MotionType, SkillCallNode,
    SourceLocation, WaitNode, WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill
from robotir.metrics.collector import CompilerMetrics, MetricsCollector, SkillMetrics

_LOC = SourceLocation(file="test", line=1)

def _prog(name: str, *skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=next(iter(skills)),
        metadata=ProgramMetadata(name=name),
    )

def _skill(name: str, *nodes, params=()) -> tuple[str, Skill]:
    return name, Skill(name=name, body=tuple(nodes), parameters=tuple(params), entry=True)

def _movel() -> MotionNode:
    return MotionNode(motion_type=MotionType.MOVE_L,
                      target=[0.1,0.0,0.3,0.0,0.0,0.0], speed=0.3,
                      acceleration=0.4, loc=_LOC)

def _movej() -> MotionNode:
    return MotionNode(motion_type=MotionType.MOVE_J,
                      target=[0.0]*6, speed=0.5, acceleration=0.5, loc=_LOC)

def _wait() -> WaitNode:
    return WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.5, loc=_LOC)

def _comment() -> CommentNode:
    return CommentNode(text="note", loc=_LOC)

class TestMetricsCollector:
    def test_skill_count(self) -> None:
        prog = _prog("P", _skill("a", _movej()), _skill("b", _movel()))
        m = MetricsCollector().collect(prog)
        assert m.skill_count == 2

    def test_node_count(self) -> None:
        prog = _prog("P", _skill("s", _movej(), _movel(), _wait()))
        m = MetricsCollector().collect(prog)
        assert m.total_nodes == 3

    def test_node_type_counts(self) -> None:
        prog = _prog("P", _skill("s", _movej(), _movej(), _movel()))
        m = MetricsCollector().collect(prog)
        assert m.node_type_counts["MotionNode"] == 3

    def test_motion_type_counts(self) -> None:
        prog = _prog("P", _skill("s", _movej(), _movej(), _movel()))
        m = MetricsCollector().collect(prog)
        assert m.motion_type_counts["MoveJ"] == 2
        assert m.motion_type_counts["MoveL"] == 1

    def test_cyclomatic_complexity_base(self) -> None:
        prog = _prog("P", _skill("s", _movej(), _movel()))
        m = MetricsCollector().collect(prog)
        assert m.skill_metrics[0].cyclomatic_complexity == 1

    def test_cyclomatic_complexity_with_if(self) -> None:
        if_node = IfNode(condition="x>0",
                         then_body=(_movej(),), else_body=(_movel(),), loc=_LOC)
        prog = _prog("P", _skill("s", if_node))
        m = MetricsCollector().collect(prog)
        assert m.skill_metrics[0].cyclomatic_complexity == 2

    def test_cyclomatic_with_loop(self) -> None:
        loop = LoopNode(count=3, body=(_movej(),), loc=_LOC)
        prog = _prog("P", _skill("s", loop))
        m = MetricsCollector().collect(prog)
        assert m.skill_metrics[0].cyclomatic_complexity == 2

    def test_max_nesting_depth_flat(self) -> None:
        prog = _prog("P", _skill("s", _movej(), _movel()))
        m = MetricsCollector().collect(prog)
        assert m.max_nesting_depth == 0

    def test_max_nesting_depth_nested(self) -> None:
        inner_if = IfNode(condition="y>0", then_body=(_movej(),), loc=_LOC)
        outer_if = IfNode(condition="x>0", then_body=(inner_if,), loc=_LOC)
        prog = _prog("P", _skill("s", outer_if))
        m = MetricsCollector().collect(prog)
        assert m.max_nesting_depth >= 2

    def test_parameter_count(self) -> None:
        from robotir.ir.program import Parameter
        from robotir.ir.types import Pose
        params = (Parameter(name="p", ir_type=Pose),
                  Parameter(name="q", ir_type=Pose))
        prog = _prog("P", _skill("s", _movej(), params=params))
        m = MetricsCollector().collect(prog)
        assert m.total_parameters == 2

    def test_program_name_captured(self) -> None:
        prog = _prog("MyProgram", _skill("s", _movej()))
        m = MetricsCollector().collect(prog)
        assert m.program_name == "MyProgram"

    def test_empty_program(self) -> None:
        prog = _prog("Empty", _skill("s", _comment()))
        m = MetricsCollector().collect(prog)
        assert m.skill_count == 1
        assert m.total_nodes == 1

    def test_format_text(self) -> None:
        prog = _prog("P", _skill("s", _movej(), _movel()))
        m = MetricsCollector().collect(prog)
        text = m.format_text()
        assert "P" in text
        assert "Skills" in text
        assert "MotionNode" in text

    def test_to_json_valid(self) -> None:
        prog = _prog("P", _skill("s", _movej()))
        m = MetricsCollector().collect(prog)
        data = json.loads(m.to_json())
        assert data["program"] == "P"
        assert data["skills"] == 1

    def test_to_markdown(self) -> None:
        prog = _prog("P", _skill("s", _movej()))
        m = MetricsCollector().collect(prog)
        md = m.to_markdown()
        assert "##" in md
        assert "|" in md

    def test_multi_skill_complexity(self, simple_motion_program) -> None:
        m = MetricsCollector().collect(simple_motion_program)
        assert m.skill_count == 1
        assert m.total_nodes >= 2

    def test_io_in_node_types(self) -> None:
        io = IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC)
        prog = _prog("P", _skill("s", io))
        m = MetricsCollector().collect(prog)
        assert "IONode" in m.node_type_counts

    def test_comment_in_node_types(self) -> None:
        prog = _prog("P", _skill("s", _comment()))
        m = MetricsCollector().collect(prog)
        assert "CommentNode" in m.node_type_counts

    def test_max_skill_complexity(self) -> None:
        if_node = IfNode(condition="x>0", then_body=(_movej(),), loc=_LOC)
        prog = _prog("P",
            _skill("simple", _movej()),
            _skill("complex", if_node, LoopNode(count=2, body=(_movej(),), loc=_LOC))
        )
        m = MetricsCollector().collect(prog)
        assert m.max_skill_complexity >= 3

    def test_avg_complexity_single_skill(self) -> None:
        prog = _prog("P", _skill("s", _movej()))
        m = MetricsCollector().collect(prog)
        assert m.avg_skill_complexity == pytest.approx(1.0)
