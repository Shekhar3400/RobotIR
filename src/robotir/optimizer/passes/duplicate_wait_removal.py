"""
Duplicate Wait Removal Pass — Version 3.

Removes consecutive WaitTime nodes with the same duration.
When two adjacent waits have equal duration they can be merged into one
(or the duplicate removed — preserving total wait time is a future concern;
this pass removes the exact duplicate).
"""

from __future__ import annotations

from robotir.ir.nodes import IfNode, IRNode, LoopNode, WaitNode, WaitType
from robotir.ir.program import Program, Skill


def _deduplicate_waits(
    nodes: tuple[IRNode, ...],
) -> tuple[tuple[IRNode, ...], int]:
    result: list[IRNode] = []
    changes = 0
    last_wait: WaitNode | None = None

    for node in nodes:
        if isinstance(node, WaitNode) and node.wait_type == WaitType.WAIT_TIME:
            if (
                last_wait is not None
                and last_wait.wait_type == WaitType.WAIT_TIME
                and last_wait.duration == node.duration
            ):
                changes += 1
                continue
            last_wait = node
            result.append(node)
        else:
            last_wait = None
            if isinstance(node, IfNode):
                new_then, c1 = _deduplicate_waits(node.then_body)
                new_else, c2 = _deduplicate_waits(node.else_body)
                changes += c1 + c2
                result.append(IfNode(
                    condition=node.condition,
                    then_body=new_then,
                    else_body=new_else,
                    loc=node.loc,
                ))
            elif isinstance(node, LoopNode):
                new_body, c = _deduplicate_waits(node.body)
                changes += c
                result.append(LoopNode(
                    count=node.count,
                    condition=node.condition,
                    body=new_body,
                    loc=node.loc,
                ))
            else:
                result.append(node)

    return tuple(result), changes


class DuplicateWaitRemovalPass:
    """Remove consecutive WaitTime nodes with identical duration."""

    @property
    def name(self) -> str:
        return "duplicate-wait-removal"

    @property
    def description(self) -> str:
        return "Removes consecutive WaitTime nodes with identical duration."

    def run(self, program: Program) -> tuple[Program, int]:
        total = 0
        new_skills = {}
        for name, skill in program.skills.items():
            new_body, changes = _deduplicate_waits(skill.body)
            total += changes
            if changes:
                new_skills[name] = Skill(
                    name=skill.name,
                    parameters=skill.parameters,
                    body=new_body,
                    metadata=skill.metadata,
                    entry=skill.entry,
                )
            else:
                new_skills[name] = skill
        return program.with_skills(new_skills), total
