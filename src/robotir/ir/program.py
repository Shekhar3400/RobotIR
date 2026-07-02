"""
RobotIR Program and Skill containers.

A Program is the top-level compilation unit.  It contains one or more
named Skills, each with typed parameters and a body of IR nodes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from robotir.ir.nodes import IRNode
from robotir.ir.types import IRType


@dataclass(frozen=True)
class Parameter:
    """
    A typed, optionally-defaulted skill parameter.

    Attributes:
        name:         Parameter identifier.
        ir_type:      The declared IRType for this parameter.
        default:      Optional default value (None means required).
        description:  Human-readable description for documentation.
    """

    name: str
    ir_type: IRType
    default: Any | None = None
    description: str | None = None

    @property
    def is_required(self) -> bool:
        """True when this parameter has no default value."""
        return self.default is None


@dataclass(frozen=True)
class Skill:
    """
    A named, parameterised unit of robot behaviour.

    A Skill is the primary abstraction in RobotIR — analogous to a function
    in a programming language or a motion program in a robot controller.

    Attributes:
        name:        Identifier used to call this skill.
        parameters:  Ordered list of typed parameters.
        body:        Sequence of IR nodes forming the skill body.
        metadata:    Arbitrary key-value metadata (author, description, etc.).
        entry:       True when this skill is the program's entry point.
    """

    name: str
    parameters: tuple[Parameter, ...] = field(default_factory=tuple)
    body: tuple[IRNode, ...] = field(default_factory=tuple)
    metadata: dict[str, str] = field(default_factory=dict, compare=False)
    entry: bool = False

    def get_parameter(self, name: str) -> Parameter | None:
        """Return a parameter by name, or None if not found."""
        for p in self.parameters:
            if p.name == name:
                return p
        return None

    @property
    def required_parameters(self) -> list[Parameter]:
        """Return only the parameters that have no default value."""
        return [p for p in self.parameters if p.is_required]


@dataclass(frozen=True)
class ProgramMetadata:
    """
    Top-level program metadata.

    Attributes:
        name:         Human-readable name of the program.
        author:       Author or team name.
        description:  What the program does.
        version:      Semantic version string.
        tags:         Free-form tag list for search/categorisation.
    """

    name: str = ""
    author: str = ""
    description: str = ""
    version: str = "0.1.0"
    tags: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Program:
    """
    The top-level RobotIR compilation unit.

    A Program holds a collection of named Skills and declares which skill
    is the entry point.  The compiler, validator, and backends all operate
    on a Program.

    Attributes:
        robotir_version: The RobotIR spec version this program targets.
        skills:          Ordered mapping of skill name → Skill.
        entry_point:     Name of the skill to execute first.
        metadata:        Program-level metadata.
    """

    robotir_version: str
    skills: dict[str, Skill] = field(default_factory=dict, compare=False)
    entry_point: str | None = None
    metadata: ProgramMetadata = field(default_factory=ProgramMetadata)

    def get_skill(self, name: str) -> Skill | None:
        """Return a skill by name, or None if not found."""
        return self.skills.get(name)

    @property
    def entry_skill(self) -> Skill | None:
        """Return the entry-point skill, if defined and present."""
        if self.entry_point:
            return self.skills.get(self.entry_point)
        # Fall back to any skill marked entry=True
        for skill in self.skills.values():
            if skill.entry:
                return skill
        # Last resort: single-skill program
        if len(self.skills) == 1:
            return next(iter(self.skills.values()))
        return None

    def with_skills(self, skills: dict[str, Skill]) -> "Program":
        """Return a new Program with an updated skills mapping (immutable update)."""
        return Program(
            robotir_version=self.robotir_version,
            skills=skills,
            entry_point=self.entry_point,
            metadata=self.metadata,
        )
