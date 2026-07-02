"""
ABB RAPID Code Emitter.

Walks a RobotIR Skill and emits a RAPID MODULE containing one PROC per skill.

RAPID program structure emitted:
    MODULE ModuleName
        ! --- variable declarations ---
        CONST robtarget p0 := [...];
        CONST jointtarget j0 := [...];

        ! --- procedures ---
        PROC skill_name(Pose pick_pose, Pose place_pose)
            ! body ...
        ENDPROC

        PROC main()
            skill_name ...;
        ENDPROC
    ENDMODULE

References:
    ABB RAPID Reference Manual — Instructions, Functions and Data Types
    RobotWare 6.x / 7.x
"""

from __future__ import annotations

from io import StringIO
from typing import Any

from robotir.backend.base import CompilationError
from robotir.backend.rapid.intrinsics import (
    MOTION_FUNC,
    TOOL_DEFAULT,
    WOBJ_DEFAULT,
    blend_to_zone_data,
    fraction_to_speed_data,
    joints_to_jointtarget,
    pose_to_robtarget,
    sanitise_identifier,
)
from robotir.capability.profile import RobotProfile
from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    IONode,
    IOOperation,
    IfNode,
    IRNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Skill

_INDENT = "    "  # 4-space indent (ABB convention)


class RAPIDEmitter:
    """
    Emits ABB RAPID source for a collection of skills inside one MODULE.

    The emitter is stateful per compilation — create a new instance for
    each program.

    Attributes:
        _module_name:  Name of the RAPID MODULE block.
        _profile:      Target robot profile.
        _warnings:     Accumulated non-fatal warnings.
        _declarations: Collected CONST variable declarations.
        _procs:        Emitted PROC bodies (one per skill).
        _target_counter: Auto-incrementing counter for generated target names.
    """

    def __init__(self, module_name: str, profile: RobotProfile) -> None:
        self._module_name = sanitise_identifier(module_name)
        self._profile = profile
        self._warnings: list[str] = []
        self._declarations: list[str] = []
        self._procs: list[str] = []
        self._target_counter = 0

    @property
    def warnings(self) -> list[str]:
        return list(self._warnings)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def emit_skill(self, skill: Skill) -> None:
        """
        Emit one RAPID PROC for *skill* and collect its declarations.

        Call this once per skill.  After all skills, call ``render()`` to
        get the complete MODULE source.
        """
        buf = StringIO()
        depth = 1  # Inside MODULE, PROC body is depth 1

        safe_name = sanitise_identifier(skill.name)

        # PROC signature — RAPID parameters use type keyword
        param_strs: list[str] = []
        for p in skill.parameters:
            rapid_type = self._ir_type_to_rapid(p.ir_type.kind.name if p.ir_type else "num")
            param_strs.append(f"{rapid_type} {p.name}")

        params = ", ".join(param_strs)
        buf.write(f"{_INDENT}PROC {safe_name}({params})\n")

        # Body
        skill_decls: list[str] = []
        body_lines = self._emit_body(skill.body, skill.name, depth + 1, skill_decls)

        # Declarations go before body inside the proc (local VARs)
        for decl in skill_decls:
            buf.write(f"{_INDENT * 2}{decl}\n")
        if skill_decls:
            buf.write("\n")

        buf.write(body_lines)
        buf.write(f"{_INDENT}ENDPROC\n")

        self._procs.append(buf.getvalue())

    def render(self) -> str:
        """
        Render the complete RAPID MODULE source.

        Must be called after all ``emit_skill`` calls.
        """
        buf = StringIO()
        buf.write(f"MODULE {self._module_name}\n\n")

        # Module-level constant declarations
        if self._declarations:
            buf.write(f"{_INDENT}! --- RobotIR target declarations ---\n")
            for decl in self._declarations:
                buf.write(f"{_INDENT}{decl}\n")
            buf.write("\n")

        # PROC bodies
        for proc in self._procs:
            buf.write(proc)
            buf.write("\n")

        buf.write("ENDMODULE\n")
        return buf.getvalue()

    # ------------------------------------------------------------------
    # Body emission
    # ------------------------------------------------------------------

    def _emit_body(
        self,
        nodes: tuple[IRNode, ...],
        skill_name: str,
        depth: int,
        local_decls: list[str],
    ) -> str:
        buf = StringIO()
        for node in nodes:
            lines = self._emit_node(node, skill_name, depth, local_decls)
            buf.write(lines)
        return buf.getvalue()

    def _emit_node(
        self,
        node: IRNode,
        skill_name: str,
        depth: int,
        local_decls: list[str],
    ) -> str:
        if isinstance(node, MotionNode):
            return self._emit_motion(node, skill_name, depth, local_decls)
        if isinstance(node, IONode):
            return self._emit_io(node, skill_name, depth)
        if isinstance(node, WaitNode):
            return self._emit_wait(node, depth)
        if isinstance(node, SkillCallNode):
            return self._emit_skill_call(node, depth)
        if isinstance(node, IfNode):
            return self._emit_if(node, skill_name, depth, local_decls)
        if isinstance(node, LoopNode):
            return self._emit_loop(node, skill_name, depth, local_decls)
        if isinstance(node, AssignNode):
            return self._emit_assign(node, depth, local_decls)
        if isinstance(node, CommentNode):
            return self._emit_comment(node, depth)
        self._warnings.append(
            f"Skill '{skill_name}': unsupported node type {type(node).__name__} — skipped"
        )
        return ""

    # ------------------------------------------------------------------
    # Motion
    # ------------------------------------------------------------------

    def _emit_motion(
        self,
        node: MotionNode,
        skill_name: str,
        depth: int,
        local_decls: list[str],
    ) -> str:
        func = MOTION_FUNC[node.motion_type]
        speed = fraction_to_speed_data(node.speed)
        zone = blend_to_zone_data(node.blend_radius)
        indent = _INDENT * depth

        if node.motion_type is MotionType.MOVE_J:
            target_expr, decl = self._resolve_jointtarget(node.target)
            if decl:
                self._declarations.append(decl)
            # MoveAbsJ jTarget \NoEOffs, v500, z10, tool0;
            return f"{indent}{func} {target_expr} \\NoEOffs, {speed}, {zone}, {TOOL_DEFAULT};\n"

        elif node.motion_type is MotionType.MOVE_L:
            target_expr, decl = self._resolve_robtarget(node.target)
            if decl:
                self._declarations.append(decl)
            # MoveL pTarget, v200, z5, tool0 \WObj:=wobj0;
            return (
                f"{indent}{func} {target_expr}, {speed}, {zone}, "
                f"{TOOL_DEFAULT} \\WObj:={WOBJ_DEFAULT};\n"
            )

        elif node.motion_type is MotionType.MOVE_C:
            if node.via is None:
                raise CompilationError(
                    "MoveC requires a 'via' waypoint", backend="rapid", skill=skill_name
                )
            via_expr, via_decl = self._resolve_robtarget(node.via)
            tgt_expr, tgt_decl = self._resolve_robtarget(node.target)
            if via_decl:
                self._declarations.append(via_decl)
            if tgt_decl:
                self._declarations.append(tgt_decl)
            # MoveC pVia, pTarget, v200, z5, tool0 \WObj:=wobj0;
            return (
                f"{indent}{func} {via_expr}, {tgt_expr}, {speed}, {zone}, "
                f"{TOOL_DEFAULT} \\WObj:={WOBJ_DEFAULT};\n"
            )

        return ""

    def _resolve_robtarget(self, target: Any) -> tuple[str, str]:
        """Return (variable_name, declaration_or_empty) for a Cartesian target."""
        if isinstance(target, str):
            return (target, "")
        name = self._next_target_name("p")
        decl, var = pose_to_robtarget(target, name)
        return (var, decl)

    def _resolve_jointtarget(self, target: Any) -> tuple[str, str]:
        """Return (variable_name, declaration_or_empty) for a joint target."""
        if isinstance(target, str):
            return (target, "")
        name = self._next_target_name("j")
        decl, var = joints_to_jointtarget(target, name)
        return (var, decl)

    def _next_target_name(self, prefix: str) -> str:
        self._target_counter += 1
        return f"{prefix}{self._target_counter}"

    # ------------------------------------------------------------------
    # I/O
    # ------------------------------------------------------------------

    def _emit_io(self, node: IONode, skill_name: str, depth: int) -> str:
        indent = _INDENT * depth
        channel = node.channel

        if node.operation is IOOperation.SET_DO:
            value = "1" if node.value else "0"
            return f"{indent}SetDO do{channel}, {value};\n"

        elif node.operation is IOOperation.SET_AO:
            value = float(node.value) if node.value is not None else 0.0
            return f"{indent}SetAO ao{channel}, {value:.4f};\n"

        elif node.operation is IOOperation.WAIT_DI:
            value = "1" if node.value else "0"
            if node.timeout is not None:
                return (
                    f"{indent}WaitDI di{channel}, {value} "
                    f"\\MaxTime:={node.timeout:.4f} \\TimeFlag:=timeout_flag;\n"
                )
            return f"{indent}WaitDI di{channel}, {value};\n"

        elif node.operation is IOOperation.READ_DI:
            var = node.variable or "di_val"
            return f"{indent}{var} := di{channel};\n"

        else:
            self._warnings.append(f"Unhandled IO operation: {node.operation}")
            return ""

    # ------------------------------------------------------------------
    # Wait
    # ------------------------------------------------------------------

    def _emit_wait(self, node: WaitNode, depth: int) -> str:
        indent = _INDENT * depth
        if node.wait_type is WaitType.WAIT_TIME:
            return f"{indent}WaitTime {node.duration:.4f};\n"
        elif node.wait_type is WaitType.WAIT_CONDITION:
            cond = node.condition or "FALSE"
            if node.timeout is not None:
                return (
                    f"{indent}WaitUntil {cond} "
                    f"\\MaxTime:={node.timeout:.4f} \\TimeFlag:=timeout_flag;\n"
                )
            return f"{indent}WaitUntil {cond};\n"
        return ""

    # ------------------------------------------------------------------
    # Skill call
    # ------------------------------------------------------------------

    def _emit_skill_call(self, node: SkillCallNode, depth: int) -> str:
        indent = _INDENT * depth
        safe_name = sanitise_identifier(node.skill_name)
        if node.arguments:
            args = ", ".join(str(v) for v in node.arguments.values())
            call = f"{safe_name} {args}"
        else:
            call = safe_name
        if node.result_var:
            return f"{indent}{node.result_var} := {call};\n"
        return f"{indent}{call};\n"

    # ------------------------------------------------------------------
    # Control flow
    # ------------------------------------------------------------------

    def _emit_if(
        self,
        node: IfNode,
        skill_name: str,
        depth: int,
        local_decls: list[str],
    ) -> str:
        indent = _INDENT * depth
        buf = StringIO()
        buf.write(f"{indent}IF {node.condition} THEN\n")
        buf.write(self._emit_body(node.then_body, skill_name, depth + 1, local_decls))
        if node.else_body:
            buf.write(f"{indent}ELSE\n")
            buf.write(self._emit_body(node.else_body, skill_name, depth + 1, local_decls))
        buf.write(f"{indent}ENDIF\n")
        return buf.getvalue()

    def _emit_loop(
        self,
        node: LoopNode,
        skill_name: str,
        depth: int,
        local_decls: list[str],
    ) -> str:
        indent = _INDENT * depth
        buf = StringIO()
        if node.count is not None:
            # FOR i FROM 1 TO n DO ... ENDFOR
            buf.write(f"{indent}FOR i FROM 1 TO {node.count} DO\n")
            buf.write(self._emit_body(node.body, skill_name, depth + 1, local_decls))
            buf.write(f"{indent}ENDFOR\n")
        else:
            cond = node.condition or "TRUE"
            buf.write(f"{indent}WHILE {cond} DO\n")
            buf.write(self._emit_body(node.body, skill_name, depth + 1, local_decls))
            buf.write(f"{indent}ENDWHILE\n")
        return buf.getvalue()

    # ------------------------------------------------------------------
    # Assignment
    # ------------------------------------------------------------------

    def _emit_assign(
        self, node: AssignNode, depth: int, local_decls: list[str]
    ) -> str:
        indent = _INDENT * depth
        value_str = self._format_value(node.value, node.variable)

        # Determine if this is a pose literal that needs a declaration
        if isinstance(node.value, list) and len(node.value) == 6:
            # Emit as a robtarget declaration + assignment
            decl, var_name = pose_to_robtarget(node.value, node.variable)
            if decl:
                # Replace the generated name with the user's variable name
                self._declarations.append(decl)
            return ""  # Declaration already handles it
        elif isinstance(node.value, (int, float, bool, str)):
            return f"{indent}{node.variable} := {value_str};\n"
        else:
            return f"{indent}{node.variable} := {value_str};\n"

    # ------------------------------------------------------------------
    # Comment
    # ------------------------------------------------------------------

    def _emit_comment(self, node: CommentNode, depth: int) -> str:
        indent = _INDENT * depth
        lines = []
        for line in node.text.splitlines():
            lines.append(f"{indent}! {line}\n")
        return "".join(lines)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ir_type_to_rapid(type_name: str) -> str:
        """Map an IRTypeKind name to a RAPID parameter type keyword."""
        mapping = {
            "POSE": "robtarget",
            "JOINT_ANGLES": "jointtarget",
            "FLOAT": "num",
            "INT": "num",
            "BOOL": "bool",
            "STRING": "string",
            "VECTOR3": "pos",
            "QUATERNION": "orient",
            "FRAME": "wobjdata",
        }
        return mapping.get(type_name.upper(), "num")

    def _format_value(self, value: Any, hint_name: str = "val") -> str:
        """Format a literal value as a RAPID expression."""
        if isinstance(value, bool):
            return "TRUE" if value else "FALSE"
        if isinstance(value, (int, float)):
            return str(value)
        if isinstance(value, str):
            return value
        if isinstance(value, list) and len(value) == 6:
            _, var = pose_to_robtarget(value, hint_name)
            return var
        return str(value)
