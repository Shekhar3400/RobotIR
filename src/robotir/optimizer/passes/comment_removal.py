"""
Comment Removal Pass — Version 3.

Strips all CommentNodes from the IR in release mode.
This reduces generated code size when documentation is not needed.
Should only be applied when the 'release' flag is set in compiler options.
"""

from __future__ import annotations

from robotir.ir.nodes import CommentNode, IfNode, IRNode, LoopNode
from robotir.ir.program import Program, Skill


def _strip_comments(
    nodes: tuple[IRNode, ...],
) -> tuple[tuple[IRNode, ...], int]:
    result: list[IRNode] = []
    removed = 0
    for node in nodes:
        if isinstance(node, CommentNode):
            removed += 1
            continue
        if isinstance(node, IfNode):
            new_then, c1 = _strip_comments(node.then_body)
            new_else, c2 = _strip_comments(node.else_body)
            removed += c1 + c2
            result.append(IfNode(
                condition=node.condition,
                then_body=new_then,
                else_body=new_else,
                loc=node.loc,
            ))
        elif isinstance(node, LoopNode):
            new_body, c = _strip_comments(node.body)
            removed += c
            result.append(LoopNode(
                count=node.count,
                condition=node.condition,
                body=new_body,
                loc=node.loc,
            ))
        else:
            result.append(node)
    return tuple(result), removed


class CommentRemovalPass:
    """
    Remove all CommentNodes from the IR.

    Intended for release-mode builds where output file size matters.
    Not included in the default pipeline — add explicitly.
    """

    @property
    def name(self) -> str:
        return "comment-removal"

    @property
    def description(self) -> str:
        return "Strips all CommentNodes from the IR (release mode)."

    def run(self, program: Program) -> tuple[Program, int]:
        total = 0
        new_skills = {}
        for name, skill in program.skills.items():
            new_body, removed = _strip_comments(skill.body)
            total += removed
            if removed:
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
