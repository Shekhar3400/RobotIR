"""
Tests for the RobotIR Call Graph — Version 3.
"""

from __future__ import annotations

import json

import pytest

from robotir.graph.call_graph import CallGraph
from robotir.ir.nodes import CommentNode, SkillCallNode, SourceLocation
from robotir.ir.program import Program, ProgramMetadata, Skill

_LOC = SourceLocation(file="test", line=1)


def _prog(entry: str, *skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=entry,
        metadata=ProgramMetadata(name="GraphTest"),
    )


def _skill(name: str, *calls: str, entry: bool = False) -> tuple[str, Skill]:
    body = tuple(
        SkillCallNode(skill_name=c, loc=_LOC) for c in calls
    ) or (CommentNode(text="leaf", loc=_LOC),)
    return name, Skill(name=name, body=body, entry=entry)


class TestCallGraphBuild:
    def test_single_skill_graph(self) -> None:
        prog = _prog("main", _skill("main", entry=True))
        graph = CallGraph.build(prog)
        assert "main" in graph.nodes
        assert graph.nodes["main"].is_entry

    def test_two_skill_graph_edges(self) -> None:
        prog = _prog("main",
            _skill("main", "helper", entry=True),
            _skill("helper"),
        )
        graph = CallGraph.build(prog)
        assert "helper" in graph.nodes["main"].calls
        assert "main" in graph.nodes["helper"].called_by

    def test_leaf_skill(self) -> None:
        prog = _prog("main",
            _skill("main", "leaf", entry=True),
            _skill("leaf"),
        )
        graph = CallGraph.build(prog)
        assert graph.nodes["leaf"].is_leaf

    def test_entry_set_correctly(self) -> None:
        prog = _prog("main", _skill("main", entry=True), _skill("sub"))
        graph = CallGraph.build(prog)
        assert graph.entry == "main"

    def test_multi_skill_program(self, multi_skill_program: Program) -> None:
        graph = CallGraph.build(multi_skill_program)
        assert len(graph.nodes) == len(multi_skill_program.skills)


class TestCallGraphDeadSkills:
    def test_reachable_skills_not_dead(self) -> None:
        prog = _prog("main",
            _skill("main", "sub", entry=True),
            _skill("sub"),
        )
        graph = CallGraph.build(prog)
        assert "sub" not in graph.dead_skills()
        assert "main" not in graph.dead_skills()

    def test_unreachable_skill_is_dead(self) -> None:
        prog = _prog("main",
            _skill("main", entry=True),
            _skill("orphan"),  # never called
        )
        graph = CallGraph.build(prog)
        assert "orphan" in graph.dead_skills()

    def test_no_entry_no_dead_skills(self) -> None:
        prog = Program(
            robotir_version="0.1",
            skills={"a": Skill(name="a", body=(CommentNode(text="x", loc=_LOC),))},
            metadata=ProgramMetadata(),
        )
        graph = CallGraph.build(prog)
        # No entry_point → dead_skills returns []
        assert graph.dead_skills() == []


class TestCallGraphExecutionOrder:
    def test_linear_chain_order(self) -> None:
        prog = _prog("main",
            _skill("main", "mid", entry=True),
            _skill("mid", "leaf"),
            _skill("leaf"),
        )
        graph = CallGraph.build(prog)
        order = graph.execution_order()
        assert order.index("main") < order.index("mid")
        assert order.index("mid") < order.index("leaf")

    def test_single_skill_order(self) -> None:
        prog = _prog("main", _skill("main", entry=True))
        graph = CallGraph.build(prog)
        assert graph.execution_order() == ["main"]


class TestCallGraphDOT:
    def test_dot_starts_with_digraph(self) -> None:
        prog = _prog("main", _skill("main", entry=True))
        dot = CallGraph.build(prog).to_dot()
        assert dot.startswith("digraph")

    def test_dot_contains_node(self) -> None:
        prog = _prog("main", _skill("main", entry=True))
        dot = CallGraph.build(prog).to_dot()
        assert '"main"' in dot

    def test_dot_contains_edge(self) -> None:
        prog = _prog("main",
            _skill("main", "sub", entry=True),
            _skill("sub"),
        )
        dot = CallGraph.build(prog).to_dot()
        assert '"main" -> "sub"' in dot

    def test_dot_ends_with_brace(self) -> None:
        prog = _prog("main", _skill("main", entry=True))
        dot = CallGraph.build(prog).to_dot()
        assert dot.strip().endswith("}")


class TestCallGraphMermaid:
    def test_mermaid_starts_with_flowchart(self) -> None:
        prog = _prog("main", _skill("main", entry=True))
        mmd = CallGraph.build(prog).to_mermaid()
        assert mmd.startswith("flowchart")

    def test_mermaid_contains_skill(self) -> None:
        prog = _prog("main", _skill("main", entry=True))
        mmd = CallGraph.build(prog).to_mermaid()
        assert "main" in mmd

    def test_mermaid_contains_edge(self) -> None:
        prog = _prog("main",
            _skill("main", "sub", entry=True),
            _skill("sub"),
        )
        mmd = CallGraph.build(prog).to_mermaid()
        assert "main --> sub" in mmd


class TestCallGraphJSON:
    def test_json_is_valid(self) -> None:
        prog = _prog("main", _skill("main", "sub", entry=True), _skill("sub"))
        js = CallGraph.build(prog).to_json()
        data = json.loads(js)
        assert "nodes" in data
        assert "entry" in data

    def test_json_entry(self) -> None:
        prog = _prog("main", _skill("main", entry=True))
        data = json.loads(CallGraph.build(prog).to_json())
        assert data["entry"] == "main"

    def test_json_calls(self) -> None:
        prog = _prog("main",
            _skill("main", "sub", entry=True),
            _skill("sub"),
        )
        data = json.loads(CallGraph.build(prog).to_json())
        assert "sub" in data["nodes"]["main"]["calls"]
