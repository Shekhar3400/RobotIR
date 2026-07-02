"""FANUC TP Code Emitter."""
from __future__ import annotations
from io import StringIO
from typing import Any
from robotir.backend.base import CompilationError
from robotir.backend.fanuc.intrinsics import (
    MOTION_FUNC, joints_to_pr, pose_to_pr,
    sanitise_label, speed_to_fanuc,
)
from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, IRNode, LoopNode, MotionNode, MotionType,
    SkillCallNode, WaitNode, WaitType,
)
from robotir.ir.program import Skill


class FANUCEmitter:
    """Emits FANUC TP source for a single skill/program."""

    def __init__(self, profile: RobotProfile) -> None:
        self._buf = StringIO()
        self._profile = profile
        self._warnings: list[str] = []
        self._line_num = 1
        self._pr_counter = 0
        self._pr_decls: list[str] = []

    @property
    def warnings(self) -> list[str]:
        return list(self._warnings)

    def emit_program(self, skill: Skill) -> str:
        """Emit a complete FANUC TP program file."""
        # TP header
        self._line(f"/PROG  {sanitise_label(skill.name)}")
        self._line("/ATTR")
        self._line("OWNER\t\t= MNEDITOR;")
        self._line("COMMENT\t\t= \"RobotIR generated\";")
        self._line("PROG_SIZE\t= 0;")
        self._line("CREATE\t\t= DATE 00-00-00  TIME 00:00:00;")
        self._line("MODIFIED\t= DATE 00-00-00  TIME 00:00:00;")
        self._line("FILE_NAME\t= ;")
        self._line("MEMORY_SIZE\t= 0;")
        self._line("/MN")
        self._line_num = 1
        for node in skill.body:
            self._emit_node(node, skill.name)
        self._line(f"   {self._line_num:3d}:  END ;")
        self._line("/POS")
        for decl in self._pr_decls:
            self._buf.write(decl + "\n")
        self._line("/END")
        return self._buf.getvalue()

    def _emit_node(self, node: IRNode, skill_name: str) -> None:
        if isinstance(node, MotionNode):
            self._emit_motion(node, skill_name)
        elif isinstance(node, IONode):
            self._emit_io(node)
        elif isinstance(node, WaitNode):
            self._emit_wait(node)
        elif isinstance(node, SkillCallNode):
            lbl = sanitise_label(node.skill_name)
            self._ln(f"CALL {lbl}")
        elif isinstance(node, IfNode):
            self._emit_if(node, skill_name)
        elif isinstance(node, LoopNode):
            self._emit_loop(node, skill_name)
        elif isinstance(node, AssignNode):
            self._ln(f"R[1:{node.variable}]={node.value}")
        elif isinstance(node, CommentNode):
            short = (node.text[:60] + "...") if len(node.text) > 60 else node.text
            self._ln(f"! {short}")

    def _emit_motion(self, node: MotionNode, skill_name: str) -> None:
        func = MOTION_FUNC[node.motion_type]
        speed = speed_to_fanuc(node.speed, node.motion_type)
        term = "FINE" if node.blend_radius == 0.0 else f"CNT{min(100,int(node.blend_radius*2000))}"

        if node.motion_type == MotionType.MOVE_J:
            self._pr_counter += 1
            decl, name = joints_to_pr(node.target, self._pr_counter)
            if decl: self._pr_decls.append(decl)
            self._ln(f"{func} {name} {speed} {term} ;")
        elif node.motion_type == MotionType.MOVE_C:
            if node.via is None:
                raise CompilationError("MoveC requires via", "fanuc", skill_name)
            self._pr_counter += 1
            vd, vn = pose_to_pr(node.via, self._pr_counter)
            if vd: self._pr_decls.append(vd)
            self._pr_counter += 1
            td, tn = pose_to_pr(node.target, self._pr_counter)
            if td: self._pr_decls.append(td)
            self._ln(f"{func} {vn} {tn} {speed} {term} ;")
        else:
            self._pr_counter += 1
            decl, name = pose_to_pr(node.target, self._pr_counter)
            if decl: self._pr_decls.append(decl)
            self._ln(f"{func} {name} {speed} {term} ;")

    def _emit_io(self, node: IONode) -> None:
        ch = node.channel
        if node.operation == IOOperation.SET_DO:
            val = "ON" if node.value else "OFF"
            self._ln(f"DO[{ch}]={val}")
        elif node.operation == IOOperation.SET_AO:
            self._ln(f"AO[{ch}]={node.value or 0.0:.3f}")
        elif node.operation == IOOperation.WAIT_DI:
            val = "ON" if node.value else "OFF"
            t = f",{node.timeout:.1f}(sec)" if node.timeout else ""
            self._ln(f"WAIT DI[{ch}]={val}{t}")
        elif node.operation == IOOperation.READ_DI:
            var = node.variable or f"DI_{ch}"
            self._ln(f"R[1:{var}]=DI[{ch}]")

    def _emit_wait(self, node: WaitNode) -> None:
        if node.wait_type == WaitType.WAIT_TIME:
            self._ln(f"WAIT {node.duration:.2f}(sec)")
        else:
            self._ln(f"WAIT ({node.condition or 'TRUE'})")

    def _emit_if(self, node: IfNode, skill_name: str) -> None:
        self._ln(f"IF ({node.condition}),JMP LBL[{self._line_num+1}]")
        for child in node.else_body:
            self._emit_node(child, skill_name)
        self._ln(f"JMP LBL[{self._line_num+10}]")
        self._ln(f"LBL[{self._line_num-1}:then]")
        for child in node.then_body:
            self._emit_node(child, skill_name)
        self._ln(f"LBL[{self._line_num+9}:end_if]")

    def _emit_loop(self, node: LoopNode, skill_name: str) -> None:
        start_lbl = self._line_num + 1
        self._ln(f"LBL[{start_lbl}:loop_start]")
        for child in node.body:
            self._emit_node(child, skill_name)
        if node.count:
            self._ln(f"; (loop {node.count} times - counter managed by calling code)")
        else:
            self._ln(f"JMP LBL[{start_lbl}]")
        self._ln(f"LBL[{start_lbl+99}:loop_end]")

    def _ln(self, text: str) -> None:
        self._buf.write(f"   {self._line_num:3d}:  {text}\n")
        self._line_num += 1

    def _line(self, text: str) -> None:
        self._buf.write(text + "\n")
