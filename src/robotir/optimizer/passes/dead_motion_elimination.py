"""
Dead Motion Elimination Pass.

Removes MotionNodes that appear after a SkillCallNode which is known to
never return to the parent sequence (i.e., the call is the terminal instruction).

More practically: removes trailing MotionNodes after the last substantive
instruction if those nodes are unreachable due to a preceding unconditional
complete-path (heuristic: comment-only nodes following the last motion are
stripped, but this pass's primary role is removing consecutive duplicate
MoveL/MoveJ to an identical target).

In this v0.1 implementation the pass removes *duplicate consecutive motion
nodes* that have the same target, motion_type, and speed — a common pattern
when hand-authoring skills or when multiple skills are composed.
"""

from __future__ import annotations

from robotir.ir.nodes import IfNode, IRNode, LoopNode, MotionNode
from robotir.ir.program import Program, Skill


class DeadMotionEliminationPass:
    """
    Removes consecutive duplicate motion nodes within a skill body.

    A duplicate motion node is one whose (motion_type, target, speed) triple
    is identical to the immediately preceding motion node at the same nesting
    level.
    """

    @property
    def name(self) -> str:
        return "dead-motion-elimination"

    @property
    def description(self) -> str:
        return (
            "Removes consecutive duplicate motion nodes with identical "
            "target, type, and speed."
        )

    def run(self, program: Program) -> tuple[Program, int]:
        """
        Run the pass.

        Returns:
            (new_program, total_nodes_removed)
        """
        total_removed = 0
        new_skills: dict[str, Skill] = {}

        for skill_name, skill in program.skills.items():
            new_body, removed = self._eliminate(skill.body)
            total_removed += removed
            if removed > 0:
                new_skills[skill_name] = Skill(
                    name=skill.name,
                    parameters=skill.parameters,
                    body=tuple(new_body),
                    metadata=skill.metadata,
                    entry=skill.entry,
                )
            else:
                new_skills[skill_name] = skill

        return program.with_skills(new_skills), total_removed

    def _eliminate(self, nodes: tuple[IRNode, ...]) -> tuple[list[IRNode], int]:
        result: list[IRNode] = []
        removed = 0
        last_motion_key: tuple | None = None

        for node in nodes:
            if isinstance(node, MotionNode):
                key = (node.motion_type, self._target_key(node.target), node.speed)
                if key == last_motion_key:
                    removed += 1
                    continue
                last_motion_key = key
                result.append(node)
            else:
                # Non-motion nodes reset the dedup key
                last_motion_key = None
                if isinstance(node, IfNode):
                    new_then, r1 = self._eliminate(node.then_body)
                    new_else, r2 = self._eliminate(node.else_body)
                    removed += r1 + r2
                    result.append(IfNode(
                        condition=node.condition,
                        then_body=tuple(new_then),
                        else_body=tuple(new_else),
                        loc=node.loc,
                    ))
                elif isinstance(node, LoopNode):
                    new_body, r = self._eliminate(node.body)
                    removed += r
                    result.append(LoopNode(
                        count=node.count,
                        condition=node.condition,
                        body=tuple(new_body),
                        loc=node.loc,
                    ))
                else:
                    result.append(node)

        return result, removed

    @staticmethod
    def _target_key(target: object) -> object:
        """Convert a target value into a hashable key."""
        if isinstance(target, list):
            return tuple(target)
        return target
