"""
RobotIR MLIR Dialect — v1.0.

Pure-Python implementation of an MLIR-compatible IR for RobotIR.
Follows MLIR conventions: Operations, Blocks, Regions, Types, Attributes.
Produces standard MLIR textual format that can be consumed by mlir-opt.

Dialect name: robotir

Operations:
  robotir.program  — top-level program container
  robotir.skill    — skill definition (like a func)
  robotir.movej    — joint-space motion
  robotir.movel    — linear Cartesian motion
  robotir.movec    — circular arc motion
  robotir.wait     — wait instruction
  robotir.setdo    — set digital output
  robotir.setao    — set analog output
  robotir.waitdi   — wait for digital input
  robotir.assign   — variable assignment
  robotir.call     — skill call
  robotir.if       — conditional branch
  robotir.loop     — loop construct
  robotir.comment  — source annotation
  robotir.return   — skill return

Types:
  !robotir.pose        — 6-DOF Cartesian pose
  !robotir.joints      — N-DOF joint state
  !robotir.f64         — double-precision scalar
  !robotir.i64         — 64-bit integer
  !robotir.bool        — boolean
  !robotir.str         — UTF-8 string
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


# ── MLIR Types ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class MLIRType:
    """An MLIR type in the robotir dialect."""
    name: str      # e.g. "!robotir.pose"

    def __str__(self) -> str:
        return self.name


# Standard robotir types
POSE_TYPE    = MLIRType("!robotir.pose")
JOINTS_TYPE  = MLIRType("!robotir.joints")
F64_TYPE     = MLIRType("!robotir.f64")
I64_TYPE     = MLIRType("!robotir.i64")
BOOL_TYPE    = MLIRType("!robotir.bool")
STR_TYPE     = MLIRType("!robotir.str")
NONE_TYPE    = MLIRType("!robotir.none")

_IR_TYPE_MAP: dict[str, MLIRType] = {
    "POSE": POSE_TYPE, "JOINT_ANGLES": JOINTS_TYPE,
    "FLOAT": F64_TYPE, "INT": I64_TYPE,
    "BOOL": BOOL_TYPE, "STRING": STR_TYPE,
}

def ir_type_to_mlir(kind_name: str) -> MLIRType:
    return _IR_TYPE_MAP.get(kind_name.upper(), F64_TYPE)


# ── MLIR Attributes ───────────────────────────────────────────────────────────

@dataclass(frozen=True)
class MLIRAttribute:
    """An MLIR attribute (compile-time constant)."""
    value: Any
    type: MLIRType = F64_TYPE

    def __str__(self) -> str:
        if isinstance(self.value, bool):
            return f"{'true' if self.value else 'false'}"
        if isinstance(self.value, (int, float)):
            return f"{self.value} : {self.type}"
        if isinstance(self.value, str):
            return f'"{self.value}"'
        if isinstance(self.value, (list, tuple)):
            vals = ", ".join(str(v) for v in self.value)
            return f"[{vals}]"
        return str(self.value)


# ── MLIR Values (SSA) ─────────────────────────────────────────────────────────

_ssa_counter = 0

def _fresh_ssa() -> str:
    global _ssa_counter
    _ssa_counter += 1
    return f"%{_ssa_counter}"


@dataclass
class MLIRValue:
    """An MLIR SSA value."""
    name: str
    type: MLIRType

    def __str__(self) -> str:
        return self.name


# ── MLIR Operations ───────────────────────────────────────────────────────────

@dataclass
class MLIROperation:
    """
    A single MLIR operation in the robotir dialect.

    Fields:
        op_name:    Full operation name (e.g. "robotir.movej")
        attributes: Named attributes dict
        operands:   Input SSA values
        results:    Output SSA values
        regions:    Child regions (for if/loop/skill bodies)
        source_loc: Source location string
    """
    op_name: str
    attributes: dict[str, Any] = field(default_factory=dict)
    operands: list[MLIRValue] = field(default_factory=list)
    results: list[MLIRValue] = field(default_factory=list)
    regions: list["MLIRRegion"] = field(default_factory=list)
    source_loc: str = ""

    def add_result(self, type: MLIRType) -> MLIRValue:
        val = MLIRValue(_fresh_ssa(), type)
        self.results.append(val)
        return val


# ── MLIR Block ────────────────────────────────────────────────────────────────

@dataclass
class MLIRBlock:
    """A basic block in an MLIR region."""
    label: str = ""
    arguments: list[MLIRValue] = field(default_factory=list)
    operations: list[MLIROperation] = field(default_factory=list)

    def add(self, op: MLIROperation) -> MLIROperation:
        self.operations.append(op)
        return op


# ── MLIR Region ───────────────────────────────────────────────────────────────

@dataclass
class MLIRRegion:
    """A region containing one or more basic blocks."""
    blocks: list[MLIRBlock] = field(default_factory=list)

    def entry_block(self) -> MLIRBlock:
        if not self.blocks:
            self.blocks.append(MLIRBlock())
        return self.blocks[0]

    def add_block(self, block: MLIRBlock | None = None) -> MLIRBlock:
        b = block or MLIRBlock()
        self.blocks.append(b)
        return b


# ── MLIR Module ───────────────────────────────────────────────────────────────

@dataclass
class MLIRModule:
    """
    Top-level MLIR module for a RobotIR program.
    Contains a list of skill operations at module level.
    """
    name: str = "module"
    operations: list[MLIROperation] = field(default_factory=list)
    attributes: dict[str, str] = field(default_factory=dict)

    def add(self, op: MLIROperation) -> MLIROperation:
        self.operations.append(op)
        return op
