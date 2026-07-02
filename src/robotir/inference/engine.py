"""
RobotIR Capability Inference Engine — Version 3.

Automatically infers the capabilities a program requires by inspecting
its IR, without requiring the user to annotate them manually.

Example:
    MoveL + SetDO(ch=0, True) → infers: requires_gripper, requires_movel,
                                         requires_cartesian_motion, requires_digital_io
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto

from robotir.diagnostics.engine import (
    DiagnosticCode,
    DiagnosticEngine,
    SourceSnippet,
)
from robotir.ir.nodes import (
    IONode,
    IOOperation,
    IfNode,
    IRNode,
    LoopNode,
    MotionNode,
    MotionType,
    WaitNode,
)
from robotir.ir.program import Program


class RequiredCapability(Enum):
    """Capabilities that can be inferred from the IR."""
    JOINT_MOTION        = auto()   # MoveJ present
    LINEAR_MOTION       = auto()   # MoveL present
    CIRCULAR_MOTION     = auto()   # MoveC present
    CARTESIAN_MOTION    = auto()   # any Cartesian (L or C)
    DIGITAL_OUTPUT      = auto()   # SetDO
    DIGITAL_INPUT       = auto()   # WaitDI / ReadDI
    ANALOG_OUTPUT       = auto()   # SetAO
    GRIPPER             = auto()   # SetDO on channel 0 (convention)
    FORCE_CONTROL       = auto()   # WaitCondition with force/torque keywords
    TIMING              = auto()   # WaitTime
    CONDITIONAL_LOGIC   = auto()   # IfNode
    LOOPING             = auto()   # LoopNode
    SKILL_COMPOSITION   = auto()   # SkillCallNode


def _walk(nodes: tuple[IRNode, ...]) -> list[IRNode]:
    result: list[IRNode] = []
    for node in nodes:
        result.append(node)
        if isinstance(node, IfNode):
            result.extend(_walk(node.then_body))
            result.extend(_walk(node.else_body))
        elif isinstance(node, LoopNode):
            result.extend(_walk(node.body))
    return result


@dataclass
class InferenceResult:
    """
    The inferred capabilities for a Program.

    Attributes:
        required:    Set of inferred capabilities.
        engine:      Diagnostic engine (INFO messages for each inference).
    """
    required: set[RequiredCapability] = field(default_factory=set)
    engine: DiagnosticEngine = field(default_factory=DiagnosticEngine)

    def has(self, cap: RequiredCapability) -> bool:
        return cap in self.required

    def __str__(self) -> str:
        if not self.required:
            return "Capability inference: no capabilities inferred."
        caps = ", ".join(c.name for c in sorted(self.required, key=lambda c: c.name))
        return f"Inferred capabilities: {caps}"


class CapabilityInferenceEngine:
    """
    Infers required capabilities by walking the program IR.

    Usage::

        engine = CapabilityInferenceEngine()
        result = engine.infer(program)
        print(result)
    """

    def infer(self, program: Program) -> InferenceResult:
        required: set[RequiredCapability] = set()
        diag = DiagnosticEngine()

        for skill in program.skills.values():
            for node in _walk(skill.body):
                self._infer_node(node, required)

        # Emit INFO diagnostics for each inferred capability
        for cap in sorted(required, key=lambda c: c.name):
            diag.info(
                DiagnosticCode.CAPABILITY_INFERRED,
                f"Inferred required capability: {cap.name}",
            )

        return InferenceResult(required=required, engine=diag)

    # ------------------------------------------------------------------

    def _infer_node(
        self, node: IRNode, required: set[RequiredCapability]
    ) -> None:
        from robotir.ir.nodes import SkillCallNode

        if isinstance(node, MotionNode):
            if node.motion_type == MotionType.MOVE_J:
                required.add(RequiredCapability.JOINT_MOTION)
            elif node.motion_type == MotionType.MOVE_L:
                required.add(RequiredCapability.LINEAR_MOTION)
                required.add(RequiredCapability.CARTESIAN_MOTION)
            elif node.motion_type == MotionType.MOVE_C:
                required.add(RequiredCapability.CIRCULAR_MOTION)
                required.add(RequiredCapability.CARTESIAN_MOTION)

        elif isinstance(node, IONode):
            if node.operation == IOOperation.SET_DO:
                required.add(RequiredCapability.DIGITAL_OUTPUT)
                if node.channel == 0:
                    required.add(RequiredCapability.GRIPPER)
            elif node.operation == IOOperation.SET_AO:
                required.add(RequiredCapability.ANALOG_OUTPUT)
            elif node.operation in (IOOperation.WAIT_DI, IOOperation.READ_DI):
                required.add(RequiredCapability.DIGITAL_INPUT)

        elif isinstance(node, WaitNode):
            from robotir.ir.nodes import WaitType
            if node.wait_type == WaitType.WAIT_TIME:
                required.add(RequiredCapability.TIMING)
            elif node.wait_type == WaitType.WAIT_CONDITION:
                if node.condition and any(
                    kw in (node.condition or "").lower()
                    for kw in ("force", "torque", "wrench")
                ):
                    required.add(RequiredCapability.FORCE_CONTROL)

        elif isinstance(node, IfNode):
            required.add(RequiredCapability.CONDITIONAL_LOGIC)

        elif isinstance(node, LoopNode):
            required.add(RequiredCapability.LOOPING)

        elif isinstance(node, SkillCallNode):
            required.add(RequiredCapability.SKILL_COMPOSITION)
