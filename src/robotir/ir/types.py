"""
RobotIR Type System.

Defines the value types that can appear in a RobotIR program.
Types are immutable descriptors — they carry no runtime data.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class IRTypeKind(Enum):
    """Enumeration of all primitive and composite type kinds in RobotIR."""

    POSE = auto()          # 6-DOF Cartesian pose [x, y, z, rx, ry, rz]
    JOINT_ANGLES = auto()  # N-dimensional joint-space vector (radians)
    FRAME = auto()         # Named coordinate frame (reference + offset pose)
    VECTOR3 = auto()       # 3D Euclidean vector [x, y, z]  (metres)
    QUATERNION = auto()    # Unit quaternion [qx, qy, qz, qw]
    FLOAT = auto()         # IEEE-754 double-precision scalar
    INT = auto()           # 64-bit signed integer scalar
    BOOL = auto()          # Boolean (true / false)
    STRING = auto()        # UTF-8 string (for labels, comments, identifiers)


@dataclass(frozen=True)
class IRType:
    """
    A type descriptor in the RobotIR type system.

    Attributes:
        kind:  The IRTypeKind for this type.
        label: Optional human-readable label (used for Frame names, etc.).
    """

    kind: IRTypeKind
    label: str | None = None

    def __str__(self) -> str:
        if self.label:
            return f"{self.kind.name}[{self.label}]"
        return self.kind.name

    def is_numeric(self) -> bool:
        """Return True if this type represents a numeric scalar."""
        return self.kind in (IRTypeKind.FLOAT, IRTypeKind.INT)

    def is_spatial(self) -> bool:
        """Return True if this type carries spatial/geometry information."""
        return self.kind in (
            IRTypeKind.POSE,
            IRTypeKind.JOINT_ANGLES,
            IRTypeKind.FRAME,
            IRTypeKind.VECTOR3,
            IRTypeKind.QUATERNION,
        )


# ---------------------------------------------------------------------------
# Convenience singletons — use these instead of constructing IRType directly.
# ---------------------------------------------------------------------------

Pose = IRType(kind=IRTypeKind.POSE)
JointAngles = IRType(kind=IRTypeKind.JOINT_ANGLES)
Frame = IRType(kind=IRTypeKind.FRAME)
Vector3 = IRType(kind=IRTypeKind.VECTOR3)
Quaternion = IRType(kind=IRTypeKind.QUATERNION)
Float = IRType(kind=IRTypeKind.FLOAT)
Int = IRType(kind=IRTypeKind.INT)
RobotIRBool = IRType(kind=IRTypeKind.BOOL)
String = IRType(kind=IRTypeKind.STRING)

# ---------------------------------------------------------------------------
# Type name → IRType mapping used by the parser and validator.
# ---------------------------------------------------------------------------

TYPE_REGISTRY: dict[str, IRType] = {
    "Pose": Pose,
    "JointAngles": JointAngles,
    "Frame": Frame,
    "Vector3": Vector3,
    "Quaternion": Quaternion,
    "Float": Float,
    "Int": Int,
    "Bool": RobotIRBool,
    "String": String,
}


def resolve_type(name: str) -> IRType | None:
    """
    Resolve a type name string to an IRType.

    Returns None if the name is not a known type.
    """
    return TYPE_REGISTRY.get(name)
