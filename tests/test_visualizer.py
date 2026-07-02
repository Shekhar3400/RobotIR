"""
Tests for the RobotIR Visualizer — Version 3.
"""

from __future__ import annotations

import pytest

from robotir.visualizer.renderer import ProgramVisualizer


class TestProgramVisualizer:
    def test_ast_tree_contains_program_name(
        self, simple_motion_program
    ) -> None:
        viz = ProgramVisualizer(simple_motion_program)
        tree = viz.ast_tree()
        assert "Program:" in tree

    def test_ast_tree_contains_skill_name(
        self, simple_motion_program
    ) -> None:
        viz = ProgramVisualizer(simple_motion_program)
        tree = viz.ast_tree()
        assert "test_skill" in tree

    def test_ast_tree_contains_node_type(
        self, simple_motion_program
    ) -> None:
        viz = ProgramVisualizer(simple_motion_program)
        tree = viz.ast_tree()
        assert "MoveJ" in tree or "MoveL" in tree

    def test_ast_tree_multi_skill(self, multi_skill_program) -> None:
        viz = ProgramVisualizer(multi_skill_program)
        tree = viz.ast_tree()
        assert "helper" in tree
        assert "main" in tree

    def test_call_graph_dot_is_valid(self, simple_motion_program) -> None:
        viz = ProgramVisualizer(simple_motion_program)
        dot = viz.call_graph_dot()
        assert "digraph" in dot
        assert "ENDMODULE" not in dot  # not RAPID

    def test_call_graph_mermaid(self, multi_skill_program) -> None:
        viz = ProgramVisualizer(multi_skill_program)
        mmd = viz.call_graph_mermaid()
        assert "flowchart" in mmd

    def test_call_graph_json_parseable(self, multi_skill_program) -> None:
        import json
        viz = ProgramVisualizer(multi_skill_program)
        data = json.loads(viz.call_graph_json())
        assert "nodes" in data

    def test_pipeline_mermaid(self, simple_motion_program) -> None:
        viz = ProgramVisualizer(simple_motion_program)
        mmd = viz.pipeline_mermaid()
        assert "Parser" in mmd
        assert "Backend" in mmd
        assert "Safety" in mmd

    def test_capability_mermaid(self, simple_motion_program) -> None:
        viz = ProgramVisualizer(simple_motion_program)
        mmd = viz.capability_mermaid()
        assert "graph" in mmd

    def test_execution_order_contains_entry(
        self, simple_motion_program
    ) -> None:
        viz = ProgramVisualizer(simple_motion_program)
        order = viz.execution_order()
        assert "test_skill" in order
