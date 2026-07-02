"""KUKA KRL Code Emitter."""
from __future__ import annotations
from io import StringIO
from typing import Any
from robotir.backend.base import CompilationError
from robotir.backend.krl.intrinsics import (
    MOTION_FUNC, fraction_to_vel, joints_to_krl,
    pose_to_krl, sanitise_identifier,
)
from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, IRNode, LoopNode, MotionNode, MotionType,
    SkillCallNode, WaitNode, WaitType,
)
from robotir.ir.program import Skill

_INDENT = "  "


class KRLEmitter:
    def __init__(self, profile: RobotProfile) -> None:
        self._buf = StringIO()
        self._profile = profile
        self._warnings: list[str] = []
        self._declarations: list[str] = []
        self._counter = 0

    @property
    def warnings(self) -> list[str]:
        return list(self._warnings)

    def emit_declarations(self) -> str:
        return "\n".join(self._declarations)

    def emit_def(self, skill: Skill) -> str:
        self._buf = StringIO()
        safe_name = sanitise_identifier(skill.name)
        params = ", ".join(
            f"{self._ir_type_to_krl(p.ir_type.kind.name if p.ir_type else 'REAL')} {p.name}"
            for p in skill.parameters
        )
        self._line(f"DEF {safe_name}({params})")
        self._line(f"; RobotIR skill: {skill.name}")
        if not skill.body:
            self._line("; (empty)")
        else:
            for node in skill.body:
                self._emit_node(node, skill.name)
        self._line("END")
        self._line("")
        return self._buf.getvalue()

    def _emit_node(self, node: IRNode, skill_name: str) -> None:
        if isinstance(node, MotionNode):
            self._emit_motion(node, skill_name)
        elif isinstance(node, IONode):
            self._emit_io(node)
        elif isinstance(node, WaitNode):
            self._emit_wait(node)
        elif isinstance(node, SkillCallNode):
            self._line(f"  {sanitise_identifier(node.skill_name)}()")
        elif isinstance(node, IfNode):
            self._emit_if(node, skill_name)
        elif isinstance(node, LoopNode):
            self._emit_loop(node, skill_name)
        elif isinstance(node, AssignNode):
            self._line(f"  {node.variable} = {node.value}")
        elif isinstance(node, CommentNode):
            for ln in node.text.splitlines():
                self._line(f"  ; {ln}")

    def _emit_motion(self, node: MotionNode, skill_name: str) -> None:
        func = MOTION_FUNC[node.motion_type]
        vel = fraction_to_vel(node.speed)
        if node.motion_type == MotionType.MOVE_J:
            self._counter += 1
            decl, name = joints_to_krl(node.target, f"JHOME_{self._counter}")
            if decl:
                self._declarations.append(decl)
            self._line(f"  {func} {name} Vel={vel} % PDAT1 Tool[1]")
        else:
            if node.motion_type == MotionType.MOVE_C:
                if node.via is None:
                    raise CompilationError("MoveC requires via", "krl", skill_name)
                self._counter += 1
                vd, vn = pose_to_krl(node.via, f"P{self._counter}_VIA")
                if vd: self._declarations.append(vd)
                self._counter += 1
                td, tn = pose_to_krl(node.target, f"P{self._counter}_TGT")
                if td: self._declarations.append(td)
                self._line(f"  {func} {vn} {tn} Vel={vel} m/s CPDAT1 Tool[1]")
            else:
                self._counter += 1
                decl, name = pose_to_krl(node.target, f"P{self._counter}")
                if decl: self._declarations.append(decl)
                self._line(f"  {func} {name} Vel={vel} m/s CPDAT1 Tool[1]")

    def _emit_io(self, node: IONode) -> None:
        ch = node.channel
        if node.operation == IOOperation.SET_DO:
            val = "TRUE" if node.value else "FALSE"
            self._line(f"  $OUT[{ch}] = {val}")
        elif node.operation == IOOperation.SET_AO:
            val = float(node.value or 0.0)
            self._line(f"  $ANOUT[{ch}] = {val:.4f}")
        elif node.operation == IOOperation.WAIT_DI:
            val = "TRUE" if node.value else "FALSE"
            self._line(f"  WAIT FOR $IN[{ch}]=={val}")
        elif node.operation == IOOperation.READ_DI:
            var = node.variable or f"DI_{ch}"
            self._line(f"  {var} = $IN[{ch}]")

    def _emit_wait(self, node: WaitNode) -> None:
        if node.wait_type == WaitType.WAIT_TIME:
            self._line(f"  WAIT SEC {node.duration:.4f}")
        else:
            cond = node.condition or "TRUE"
            self._line(f"  WAIT FOR {cond}")

    def _emit_if(self, node: IfNode, skill_name: str) -> None:
        self._line(f"  IF {node.condition} THEN")
        for child in node.then_body:
            self._emit_node(child, skill_name)
        if node.else_body:
            self._line("  ELSE")
            for child in node.else_body:
                self._emit_node(child, skill_name)
        self._line("  ENDIF")

    def _emit_loop(self, node: LoopNode, skill_name: str) -> None:
        if node.count is not None:
            self._line(f"  FOR i = 1 TO {node.count}")
            for child in node.body:
                self._emit_node(child, skill_name)
            self._line("  ENDFOR")
        else:
            cond = node.condition or "TRUE"
            self._line(f"  WHILE {cond}")
            for child in node.body:
                self._emit_node(child, skill_name)
            self._line("  ENDWHILE")

    def _line(self, text: str) -> None:
        self._buf.write(text + "\n")

    @staticmethod
    def _ir_type_to_krl(kind: str) -> str:
        return {
            "POSE": "E6POS", "JOINT_ANGLES": "E6AXIS",
            "FLOAT": "REAL", "INT": "INT", "BOOL": "BOOL",
            "STRING": "CHAR[64]",
        }.get(kind.upper(), "REAL")
