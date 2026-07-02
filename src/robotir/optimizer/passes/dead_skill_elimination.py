"""
Dead Skill Elimination Pass — Version 3.

Removes skills that are defined but never called and are not the entry point.
Reduces generated code size and eliminates confusion from orphaned skills.
"""

from __future__ import annotations

from robotir.graph.call_graph import CallGraph
from robotir.ir.program import Program, Skill


class DeadSkillEliminationPass:
    """
    Remove skills not reachable from the entry point.

    A skill is dead if:
    - It is not the entry point, AND
    - No other skill calls it (transitively from the entry).
    """

    @property
    def name(self) -> str:
        return "dead-skill-elimination"

    @property
    def description(self) -> str:
        return "Removes skills that are never called from the entry point."

    def run(self, program: Program) -> tuple[Program, int]:
        graph = CallGraph.build(program)
        dead = set(graph.dead_skills())

        if not dead:
            return program, 0

        new_skills = {
            name: skill
            for name, skill in program.skills.items()
            if name not in dead
        }
        return program.with_skills(new_skills), len(dead)
