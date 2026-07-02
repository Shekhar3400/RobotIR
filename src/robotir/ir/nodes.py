"""
RobotIR AST Node Definitions.

All nodes are *immutable* frozen dataclasses.  The compiler never mutates
nodes in place; optimisation passes return new Program objects.

Design note on field ordering
------------------------------
Python dataclass inheritance requires that fields with defaults in a base
class come AFTER all fields without defaults in subclasses.  Because every
node needs an optional ``loc`` (source location), we declare ``loc`` as the
LAST field in each concrete class using ``field(default=...)``.  The base
``IRNode`` carries no fields — it exists purely as a type anchor.

Node hierarchy:
    IRNode (abstract base — no fields)
    ├── MotionNode     — robot motion commands
    ├── IONode         — digital/analog I/O operations
    ├── WaitNode       — time or condition waits
    ├── SkillCallNode  — call another skill
    ├── IfNode         — conditional branching
    ├── LoopNode       — counted or conditional loop
    ├── AssignNode     — variable assignment
    └── CommentNode    — source annotation (no code generation)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any


# ---------------------------------------------------------------------------
# Source location
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceLocation:
    """
    Records the origin of an IR node within the source file.

    Attributes:
        file:   Path to the .robotir.yaml file.
        line:   1-based line number.
        column: 1-based column number (best-effort from YAML parser).
    """

    file: str
    line: int
    column: int = 1

    def __str__(self) -> str:
        return f"{self.file}:{self.line}:{self.column}"


_UNKNOWN_LOCATION = SourceLocation(file="<unknown>", line=0, column=0)


# ---------------------------------------------------------------------------
# Base node  — no fields, purely a type anchor
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IRNode:
    """
    Abstract base class for all RobotIR AST nodes.

    Concrete subclasses add their own fields.  ``loc`` (source location) is
    declared last in every subclass so Python's dataclass field-ordering
    rules are satisfied (defaults must follow non-defaults).
    """


# ---------------------------------------------------------------------------
# Motion nodes
# ---------------------------------------------------------------------------


class MotionType(Enum):
    """Supported robot motion primitives."""

    MOVE_J = "MoveJ"   # Joint-interpolated motion
    MOVE_L = "MoveL"   # Linear Cartesian motion
    MOVE_C = "MoveC"   # Circular arc motion through a via-point


@dataclass(frozen=True)
class MotionNode(IRNode):
    """
    A single motion command that moves the robot's TCP.

    Attributes:
        motion_type:    The interpolation mode (MoveJ / MoveL / MoveC).
        target:         Target pose expression (variable name or literal list).
        speed:          Fraction of maximum speed [0.0, 1.0].
        acceleration:   Fraction of maximum acceleration [0.0, 1.0].
        blend_radius:   Zone radius in metres. 0.0 = fine point.
        via:            Via-point for MoveC (required for MoveC).
        frame:          Optional reference frame name override.
        loc:            Source location (always last — has default).
    """

    motion_type: MotionType
    target: Any                        # str (var ref) | list[float] (literal)
    speed: float = 0.25
    acceleration: float = 0.5
    blend_radius: float = 0.0
    via: Any | None = None
    frame: str | None = None
    loc: SourceLocation = field(default=_UNKNOWN_LOCATION, compare=False)

    def __post_init__(self) -> None:
        if self.motion_type is MotionType.MOVE_C and self.via is None:
            raise ValueError("MoveC requires a 'via' waypoint")
        if not (0.0 <= self.speed <= 1.0):
            raise ValueError(f"speed must be in [0, 1], got {self.speed}")
        if not (0.0 <= self.acceleration <= 1.0):
            raise ValueError(f"acceleration must be in [0, 1], got {self.acceleration}")
        if self.blend_radius < 0.0:
            raise ValueError(f"blend_radius must be >= 0, got {self.blend_radius}")


# ---------------------------------------------------------------------------
# I/O nodes
# ---------------------------------------------------------------------------


class IOOperation(Enum):
    """Supported I/O operations."""

    SET_DO = "SetDO"
    SET_AO = "SetAO"
    WAIT_DI = "WaitDI"
    READ_DI = "ReadDI"


@dataclass(frozen=True)
class IONode(IRNode):
    """
    A digital or analog I/O operation.

    Attributes:
        operation:  The I/O operation kind.
        channel:    I/O channel index (0-based) or named channel string.
        value:      Output value (bool for digital, float for analog).
        variable:   Destination variable name (ReadDI only).
        timeout:    Maximum wait time in seconds (WaitDI only).
        loc:        Source location (always last — has default).
    """

    operation: IOOperation
    channel: int | str
    value: bool | float | None = None
    variable: str | None = None
    timeout: float | None = None
    loc: SourceLocation = field(default=_UNKNOWN_LOCATION, compare=False)

    def __post_init__(self) -> None:
        if self.operation in (IOOperation.SET_DO, IOOperation.WAIT_DI):
            if self.value is not None and not isinstance(self.value, bool):
                if self.value not in (0, 1):
                    raise ValueError(
                        f"{self.operation.value} expects a boolean value, got {self.value!r}"
                    )
        if self.operation is IOOperation.SET_AO:
            if self.value is not None and not isinstance(self.value, (int, float)):
                raise ValueError(
                    f"SetAO expects a numeric value in [0, 1], got {self.value!r}"
                )


# ---------------------------------------------------------------------------
# Wait nodes
# ---------------------------------------------------------------------------


class WaitType(Enum):
    """Supported wait primitives."""

    WAIT_TIME = "WaitTime"
    WAIT_CONDITION = "WaitCondition"


@dataclass(frozen=True)
class WaitNode(IRNode):
    """
    Suspend execution for a time period or until a condition is met.

    Attributes:
        wait_type:  Which kind of wait.
        duration:   Seconds to wait (WaitTime only).
        condition:  Expression string (WaitCondition only).
        timeout:    Optional maximum wait time for WaitCondition.
        loc:        Source location (always last — has default).
    """

    wait_type: WaitType
    duration: float | None = None
    condition: str | None = None
    timeout: float | None = None
    loc: SourceLocation = field(default=_UNKNOWN_LOCATION, compare=False)

    def __post_init__(self) -> None:
        if self.wait_type is WaitType.WAIT_TIME and self.duration is None:
            raise ValueError("WaitTime requires 'duration'")
        if self.wait_type is WaitType.WAIT_CONDITION and self.condition is None:
            raise ValueError("WaitCondition requires 'condition'")


# ---------------------------------------------------------------------------
# Skill call node
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SkillCallNode(IRNode):
    """
    Invoke another skill by name, passing arguments.

    Attributes:
        skill_name:  Name of the skill to call.
        arguments:   Mapping of parameter name → expression string or literal.
        result_var:  Optional variable to capture the return value.
        loc:         Source location (always last — has default).
    """

    skill_name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    result_var: str | None = None
    loc: SourceLocation = field(default=_UNKNOWN_LOCATION, compare=False)


# ---------------------------------------------------------------------------
# Control flow nodes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IfNode(IRNode):
    """
    Conditional branch.

    Attributes:
        condition:   Expression string that evaluates to a boolean.
        then_body:   Nodes executed when condition is true.
        else_body:   Nodes executed when condition is false.
        loc:         Source location (always last — has default).
    """

    condition: str
    then_body: tuple[IRNode, ...] = field(default_factory=tuple)
    else_body: tuple[IRNode, ...] = field(default_factory=tuple)
    loc: SourceLocation = field(default=_UNKNOWN_LOCATION, compare=False)


@dataclass(frozen=True)
class LoopNode(IRNode):
    """
    Loop construct: fixed-count or condition-controlled.

    Attributes:
        body:       Nodes forming the loop body.
        count:      Number of iterations (mutually exclusive with condition).
        condition:  Expression string; loop continues while true.
        loc:        Source location (always last — has default).
    """

    body: tuple[IRNode, ...] = field(default_factory=tuple)
    count: int | None = None
    condition: str | None = None
    loc: SourceLocation = field(default=_UNKNOWN_LOCATION, compare=False)

    def __post_init__(self) -> None:
        if self.count is None and self.condition is None:
            raise ValueError("LoopNode requires either 'count' or 'condition'")
        if self.count is not None and self.count <= 0:
            raise ValueError(f"Loop count must be positive, got {self.count}")


# ---------------------------------------------------------------------------
# Assignment node
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AssignNode(IRNode):
    """
    Assign a value or expression to a named variable.

    Attributes:
        variable:    Name of the variable being assigned.
        value:       Literal value or expression string.
        type_hint:   Optional IRType name for type-checking purposes.
        loc:         Source location (always last — has default).
    """

    variable: str
    value: Any
    type_hint: str | None = None
    loc: SourceLocation = field(default=_UNKNOWN_LOCATION, compare=False)


# ---------------------------------------------------------------------------
# Comment node
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CommentNode(IRNode):
    """
    A source annotation — no semantics, no code generation.

    Attributes:
        text: The comment text.
        loc:  Source location (always last — has default).
    """

    text: str = ""
    loc: SourceLocation = field(default=_UNKNOWN_LOCATION, compare=False)


# ---------------------------------------------------------------------------
# Type alias for union of all concrete node types
# ---------------------------------------------------------------------------

AnyNode = (
    MotionNode
    | IONode
    | WaitNode
    | SkillCallNode
    | IfNode
    | LoopNode
    | AssignNode
    | CommentNode
)
