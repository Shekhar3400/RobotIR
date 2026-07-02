"""
RobotIR Program Visualizer — Version 3.

Generates visual representations of:
  - Skill Call Graph (DOT / Mermaid / JSON)
  - AST tree (text)
  - Compiler pipeline diagram (Mermaid)
  - Capability graph (Mermaid)

No external dependencies — uses stdlib and string rendering only.
"""

from __future__ import annotations

from robotir.graph.call_graph import CallGraph
from robotir.inference.engine import CapabilityInferenceEngine, InferenceResult
from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    IONode,
    IfNode,
    IRNode,
    LoopNode,
    MotionNode,
    SkillCallNode,
    WaitNode,
)
from robotir.ir.program import Program


class ProgramVisualizer:
    """
    Generates multiple views of a RobotIR Program.

    Usage::

        viz = ProgramVisualizer(program)
        print(viz.call_graph_dot())
        print(viz.ast_tree())
        print(viz.pipeline_mermaid())
    """

    def __init__(self, program: Program) -> None:
        self._program = program
        self._call_graph = CallGraph.build(program)
        self._inference: InferenceResult | None = None

    # ------------------------------------------------------------------
    # Call graph
    # ------------------------------------------------------------------

    def call_graph_dot(self) -> str:
        """GraphViz DOT representation of the skill call graph."""
        return self._call_graph.to_dot(
            title=f"RobotIR — {self._program.metadata.name or 'Program'}"
        )

    def call_graph_mermaid(self) -> str:
        """Mermaid flowchart representation of the skill call graph."""
        return self._call_graph.to_mermaid()

    def call_graph_json(self) -> str:
        """JSON representation of the skill call graph."""
        return self._call_graph.to_json()

    def execution_order(self) -> list[str]:
        """Topological execution order of skills."""
        return self._call_graph.execution_order()

    # ------------------------------------------------------------------
    # AST tree
    # ------------------------------------------------------------------

    def ast_tree(self) -> str:
        """
        Render a readable text tree of the entire IR AST.

        Example:
            Program: Pick and Place
            ├── Skill: open_gripper
            │   ├── SetDO(ch=0, val=False)
            │   └── WaitTime(0.3s)
            └── Skill: pick_and_place [entry]
                ├── Comment: === Pick Phase ===
                └── MoveJ(target=pre_pick, speed=0.5)
        """
        lines = [
            f"Program: {self._program.metadata.name or 'unnamed'}",
            f"  RobotIR v{self._program.robotir_version}",
            f"  Author: {self._program.metadata.name}",
        ]
        skill_list = list(self._program.skills.values())
        for idx, skill in enumerate(skill_list):
            is_last = idx == len(skill_list) - 1
            prefix = "└── " if is_last else "├── "
            entry_mark = " [entry]" if skill.entry or skill.name == self._program.entry_point else ""
            params = ", ".join(f"{p.name}: {p.ir_type}" for p in skill.parameters)
            params_str = f"({params})" if params else "()"
            lines.append(f"{prefix}Skill: {skill.name}{params_str}{entry_mark}")
            child_prefix = "    " if is_last else "│   "
            body_list = list(skill.body)
            for bidx, node in enumerate(body_list):
                is_last_node = bidx == len(body_list) - 1
                node_prefix = "└── " if is_last_node else "├── "
                lines.append(
                    f"{child_prefix}{node_prefix}{self._format_node(node, child_prefix)}"
                )
        return "\n".join(lines)

    def _format_node(self, node: IRNode, indent: str = "") -> str:
        if isinstance(node, MotionNode):
            tgt = node.target if isinstance(node.target, str) else "literal"
            return f"{node.motion_type.value}(target={tgt}, speed={node.speed})"
        if isinstance(node, IONode):
            return f"{node.operation.value}(ch={node.channel}, val={node.value})"
        if isinstance(node, WaitNode):
            d = node.duration if node.duration else node.condition
            return f"{node.wait_type.value}({d})"
        if isinstance(node, SkillCallNode):
            return f"Call({node.skill_name})"
        if isinstance(node, AssignNode):
            return f"Assign({node.variable} = ...)"
        if isinstance(node, CommentNode):
            short = (node.text[:40] + "…") if len(node.text) > 40 else node.text
            return f"Comment: {short}"
        if isinstance(node, IfNode):
            return f"If({node.condition[:30]}...)"
        if isinstance(node, LoopNode):
            label = f"count={node.count}" if node.count else f"cond={node.condition}"
            return f"Loop({label})"
        return type(node).__name__

    # ------------------------------------------------------------------
    # Pipeline diagram
    # ------------------------------------------------------------------

    def pipeline_mermaid(self) -> str:
        """Mermaid flowchart of the full v3 compiler pipeline."""
        return """\
flowchart TD
    A([.robotir.yaml]) --> B[Parser]
    B --> C[IR AST]
    C --> D[Validator]
    D --> E[Static Analyzer]
    E --> F[Safety Verifier]
    F --> G[Capability Inference]
    G --> H[Workspace Analysis]
    H --> I[Optimization Pipeline]
    I --> J{Backend Selection}
    J -->|urscript| K([.script])
    J -->|rapid| L([.mod])
    J -->|krl| M([.src])
    style A fill:#4CAF50,color:#fff
    style K fill:#2196F3,color:#fff
    style L fill:#2196F3,color:#fff
    style M fill:#9E9E9E,color:#fff"""

    # ------------------------------------------------------------------
    # Capability graph
    # ------------------------------------------------------------------

    def capability_mermaid(self) -> str:
        """Mermaid graph showing inferred capabilities per skill."""
        if self._inference is None:
            engine = CapabilityInferenceEngine()
            self._inference = engine.infer(self._program)

        lines = ["graph LR"]
        for cap in sorted(self._inference.required, key=lambda c: c.name):
            lines.append(f"  Program --> {cap.name}")
        return "\n".join(lines)
