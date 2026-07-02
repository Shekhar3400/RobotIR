"""
RobotIR Call Graph — Version 3.

Builds and exports:
  - Skill Call Graph (which skill calls which)
  - Dependency Graph (reverse: which skill is required by which)
  - Execution Graph (call order from entry point)

Export formats: GraphViz DOT, Mermaid, JSON.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from robotir.ir.nodes import IfNode, IRNode, LoopNode, SkillCallNode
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


@dataclass
class CallGraphNode:
    """A node in the skill call graph."""
    name: str
    is_entry: bool = False
    calls: list[str] = field(default_factory=list)
    called_by: list[str] = field(default_factory=list)

    @property
    def is_leaf(self) -> bool:
        return not self.calls


@dataclass
class CallGraph:
    """
    Directed graph of skill call relationships.

    Attributes:
        nodes:  Mapping of skill name → CallGraphNode.
        entry:  Entry point skill name.
    """
    nodes: dict[str, CallGraphNode] = field(default_factory=dict)
    entry: str = ""

    @classmethod
    def build(cls, program: Program) -> "CallGraph":
        """Construct a CallGraph from a Program."""
        graph = cls()
        entry = program.entry_skill
        graph.entry = entry.name if entry else ""

        # Create nodes
        for name, skill in program.skills.items():
            is_entry = (name == graph.entry) or skill.entry
            graph.nodes[name] = CallGraphNode(name=name, is_entry=is_entry)

        # Build edges
        for name, skill in program.skills.items():
            for node in _walk(skill.body):
                if isinstance(node, SkillCallNode):
                    callee = node.skill_name
                    if callee not in graph.nodes[name].calls:
                        graph.nodes[name].calls.append(callee)
                    if callee in graph.nodes:
                        if name not in graph.nodes[callee].called_by:
                            graph.nodes[callee].called_by.append(name)

        return graph

    # ------------------------------------------------------------------
    # Exports
    # ------------------------------------------------------------------

    def to_dot(self, title: str = "RobotIR Call Graph") -> str:
        """Export as GraphViz DOT format."""
        lines = [
            f'digraph "{title}" {{',
            "  rankdir=LR;",
            '  node [shape=box, style=filled, fontname="Helvetica"];',
            "",
        ]
        for name, node in self.nodes.items():
            color = "#4CAF50" if node.is_entry else "#90CAF9" if not node.is_leaf else "#FFE082"
            lines.append(f'  "{name}" [fillcolor="{color}"];')

        lines.append("")
        for name, node in self.nodes.items():
            for callee in node.calls:
                lines.append(f'  "{name}" -> "{callee}";')

        lines.append("}")
        return "\n".join(lines)

    def to_mermaid(self) -> str:
        """Export as Mermaid flowchart."""
        lines = ["flowchart LR"]
        for name, node in self.nodes.items():
            shape = f"[{name}]" if not node.is_entry else f"([{name}])"
            lines.append(f"  {name}{shape}")
        lines.append("")
        for name, node in self.nodes.items():
            for callee in node.calls:
                lines.append(f"  {name} --> {callee}")
        return "\n".join(lines)

    def to_json(self) -> str:
        """Export as JSON."""
        data = {
            "entry": self.entry,
            "nodes": {
                name: {
                    "is_entry": node.is_entry,
                    "is_leaf": node.is_leaf,
                    "calls": node.calls,
                    "called_by": node.called_by,
                }
                for name, node in self.nodes.items()
            },
        }
        return json.dumps(data, indent=2)

    def execution_order(self) -> list[str]:
        """
        Return a topological execution order starting from the entry point.
        Nodes not reachable from the entry are appended at the end.
        """
        if not self.entry or self.entry not in self.nodes:
            return list(self.nodes.keys())

        visited: list[str] = []
        seen: set[str] = set()

        def dfs(name: str) -> None:
            if name in seen:
                return
            seen.add(name)
            for callee in self.nodes[name].calls:
                dfs(callee)
            visited.append(name)

        dfs(self.entry)
        # Append any unreachable skills
        for name in self.nodes:
            if name not in seen:
                visited.append(name)
        return list(reversed(visited))

    def dead_skills(self) -> list[str]:
        """Return skills that are not reachable from the entry point."""
        if not self.entry:
            return []
        reachable: set[str] = set()

        def dfs(name: str) -> None:
            if name in reachable:
                return
            reachable.add(name)
            for callee in self.nodes.get(name, CallGraphNode(name="")).calls:
                if callee in self.nodes:
                    dfs(callee)

        dfs(self.entry)
        return [n for n in self.nodes if n not in reachable]
