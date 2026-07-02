"""
Constant Folding Pass — Version 3.

Evaluates compile-time constant expressions in AssignNode values.
Currently handles:
  - Numeric literals (already stored as Python numbers — no-op)
  - Boolean literal strings ("true"/"false" → bool)
  - String-encoded numbers ("0.5" → 0.5)

This pass is intentionally conservative: it only folds values it can
prove are constant without running the program.
"""

from __future__ import annotations

from robotir.ir.nodes import AssignNode, IfNode, IRNode, LoopNode
from robotir.ir.program import Program, Skill


def _try_fold(value: object) -> tuple[object, bool]:
    """
    Attempt to fold *value* to a simpler constant.
    Returns (folded_value, was_changed).
    """
    if isinstance(value, str):
        lower = value.strip().lower()
        if lower == "true":
            return (True, True)
        if lower == "false":
            return (False, True)
        try:
            return (int(value), True)
        except ValueError:
            pass
        try:
            return (float(value), True)
        except ValueError:
            pass
    return (value, False)


def _fold_body(
    nodes: tuple[IRNode, ...],
) -> tuple[tuple[IRNode, ...], int]:
    result: list[IRNode] = []
    changes = 0
    for node in nodes:
        if isinstance(node, AssignNode):
            folded, changed = _try_fold(node.value)
            if changed:
                node = AssignNode(
                    variable=node.variable,
                    value=folded,
                    type_hint=node.type_hint,
                    loc=node.loc,
                )
                changes += 1
            result.append(node)
        elif isinstance(node, IfNode):
            new_then, c1 = _fold_body(node.then_body)
            new_else, c2 = _fold_body(node.else_body)
            changes += c1 + c2
            result.append(IfNode(
                condition=node.condition,
                then_body=new_then,
                else_body=new_else,
                loc=node.loc,
            ))
        elif isinstance(node, LoopNode):
            new_body, c = _fold_body(node.body)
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


class ConstantFoldingPass:
    """
    Evaluate compile-time constant expressions in AssignNode values.
    """

    @property
    def name(self) -> str:
        return "constant-folding"

    @property
    def description(self) -> str:
        return "Evaluates constant expressions in variable assignments."

    def run(self, program: Program) -> tuple[Program, int]:
        total = 0
        new_skills = {}
        for name, skill in program.skills.items():
            new_body, changes = _fold_body(skill.body)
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
