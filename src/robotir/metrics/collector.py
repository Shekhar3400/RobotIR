"""
RobotIR Compiler Metrics Collector — Version 4.

Collects and reports quantitative metrics about a compiled program:
  - Lines of source YAML
  - IR node counts per type
  - Skill complexity (cyclomatic approximation)
  - Capability usage frequency
  - Error/warning statistics
  - Optimization statistics
  - Backend output statistics
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field

from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    IONode,
    IfNode,
    IRNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    WaitNode,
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


@dataclass
class SkillMetrics:
    """Per-skill metrics."""
    name: str
    node_count: int
    parameter_count: int
    cyclomatic_complexity: int  # 1 + branches
    motion_count: int
    io_count: int
    call_count: int
    max_nesting_depth: int

    def __str__(self) -> str:
        return (
            f"{self.name}: {self.node_count} nodes, "
            f"complexity={self.cyclomatic_complexity}, "
            f"depth={self.max_nesting_depth}"
        )


@dataclass
class CompilerMetrics:
    """
    Full metrics report for a compiled program.
    """
    program_name: str = ""
    robotir_version: str = ""

    # Program-level
    skill_count: int = 0
    total_nodes: int = 0
    total_parameters: int = 0
    max_skill_complexity: int = 0
    avg_skill_complexity: float = 0.0
    max_nesting_depth: int = 0

    # Node type distribution
    node_type_counts: dict[str, int] = field(default_factory=dict)

    # Motion type distribution
    motion_type_counts: dict[str, int] = field(default_factory=dict)

    # Per-skill metrics
    skill_metrics: list[SkillMetrics] = field(default_factory=list)

    # Capability usage
    capability_counts: dict[str, int] = field(default_factory=dict)

    def format_text(self) -> str:
        lines = [
            f"Compiler Metrics: {self.program_name}",
            f"  RobotIR : v{self.robotir_version}",
            f"  Skills  : {self.skill_count}",
            f"  Nodes   : {self.total_nodes}",
            f"  Params  : {self.total_parameters}",
            f"  Max complexity : {self.max_skill_complexity}",
            f"  Avg complexity : {self.avg_skill_complexity:.1f}",
            f"  Max nesting    : {self.max_nesting_depth}",
            "",
            "  Node type distribution:",
        ]
        for node_type, count in sorted(self.node_type_counts.items()):
            pct = count / max(self.total_nodes, 1) * 100
            lines.append(f"    {node_type:<25} {count:>4}  ({pct:.1f}%)")
        if self.motion_type_counts:
            lines.append("")
            lines.append("  Motion type distribution:")
            for mt, count in sorted(self.motion_type_counts.items()):
                lines.append(f"    {mt:<25} {count:>4}")
        if self.skill_metrics:
            lines.append("")
            lines.append("  Per-skill complexity:")
            for sm in sorted(self.skill_metrics, key=lambda s: -s.cyclomatic_complexity):
                lines.append(f"    {sm}")
        return "\n".join(lines)

    def to_json(self) -> str:
        return json.dumps({
            "program": self.program_name,
            "robotir_version": self.robotir_version,
            "skills": self.skill_count,
            "total_nodes": self.total_nodes,
            "total_parameters": self.total_parameters,
            "max_complexity": self.max_skill_complexity,
            "avg_complexity": round(self.avg_skill_complexity, 2),
            "max_nesting": self.max_nesting_depth,
            "node_types": self.node_type_counts,
            "motion_types": self.motion_type_counts,
            "capabilities": self.capability_counts,
        }, indent=2)

    def to_markdown(self) -> str:
        lines = [
            f"## Metrics: {self.program_name}",
            "",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Skills | {self.skill_count} |",
            f"| Total nodes | {self.total_nodes} |",
            f"| Parameters | {self.total_parameters} |",
            f"| Max complexity | {self.max_skill_complexity} |",
            f"| Avg complexity | {self.avg_skill_complexity:.1f} |",
            f"| Max nesting depth | {self.max_nesting_depth} |",
            "",
            "### Node Type Distribution",
            "",
            "| Type | Count | % |",
            "|------|-------|---|",
        ]
        for nt, count in sorted(self.node_type_counts.items()):
            pct = count / max(self.total_nodes, 1) * 100
            lines.append(f"| {nt} | {count} | {pct:.1f}% |")
        return "\n".join(lines)


class MetricsCollector:
    """
    Collects compiler metrics from a Program.

    Usage::

        metrics = MetricsCollector().collect(program)
        print(metrics.format_text())
    """

    def collect(self, program: Program) -> CompilerMetrics:
        m = CompilerMetrics(
            program_name=program.metadata.name,
            robotir_version=program.robotir_version,
        )
        m.skill_count = len(program.skills)

        node_type_counter: Counter[str] = Counter()
        motion_type_counter: Counter[str] = Counter()
        complexities: list[int] = []
        depths: list[int] = []

        for skill in program.skills.values():
            sm = self._skill_metrics(skill.name, skill.body,
                                     len(skill.parameters))
            m.skill_metrics.append(sm)
            complexities.append(sm.cyclomatic_complexity)
            depths.append(sm.max_nesting_depth)
            m.total_nodes += sm.node_count
            m.total_parameters += sm.parameter_count

            for node in _walk(skill.body):
                node_type_counter[type(node).__name__] += 1
                if isinstance(node, MotionNode):
                    motion_type_counter[node.motion_type.value] += 1

        m.node_type_counts = dict(node_type_counter)
        m.motion_type_counts = dict(motion_type_counter)

        if complexities:
            m.max_skill_complexity = max(complexities)
            m.avg_skill_complexity = sum(complexities) / len(complexities)
        if depths:
            m.max_nesting_depth = max(depths)

        return m

    def _skill_metrics(
        self,
        name: str,
        body: tuple[IRNode, ...],
        param_count: int,
    ) -> SkillMetrics:
        all_nodes = _walk(body)
        node_count = len(all_nodes)
        branches = sum(1 for n in all_nodes if isinstance(n, (IfNode, LoopNode)))
        cyclomatic = 1 + branches
        motion_count = sum(1 for n in all_nodes if isinstance(n, MotionNode))
        io_count = sum(1 for n in all_nodes if isinstance(n, IONode))
        call_count = sum(1 for n in all_nodes if isinstance(n, SkillCallNode))
        max_depth = self._max_depth(body, 0)

        return SkillMetrics(
            name=name,
            node_count=node_count,
            parameter_count=param_count,
            cyclomatic_complexity=cyclomatic,
            motion_count=motion_count,
            io_count=io_count,
            call_count=call_count,
            max_nesting_depth=max_depth,
        )

    def _max_depth(self, nodes: tuple[IRNode, ...], current: int) -> int:
        if not nodes:
            return current
        max_d = current
        for node in nodes:
            if isinstance(node, IfNode):
                d1 = self._max_depth(node.then_body, current + 1)
                d2 = self._max_depth(node.else_body, current + 1)
                max_d = max(max_d, d1, d2)
            elif isinstance(node, LoopNode):
                d = self._max_depth(node.body, current + 1)
                max_d = max(max_d, d)
        return max_d
