"""
RobotIR → MLIR Lowering — v1.0.

Translates a RobotIR AST Program into an MLIRModule.
Each Skill becomes a robotir.skill operation.
Each IR node becomes the corresponding robotir.* operation.
"""
from __future__ import annotations
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, IRNode, LoopNode, MotionNode, MotionType,
    SkillCallNode, WaitNode, WaitType,
)
from robotir.ir.program import Program, Skill
from robotir.mlir.dialect import (
    BOOL_TYPE, F64_TYPE, I64_TYPE, JOINTS_TYPE, MLIRAttribute,
    MLIRBlock, MLIRModule, MLIROperation, MLIRRegion, MLIRValue,
    NONE_TYPE, POSE_TYPE, STR_TYPE, _fresh_ssa, ir_type_to_mlir,
)


class RobotIRToMLIRLowering:
    """
    Lowers a RobotIR Program to an MLIRModule.

    Usage::

        module = RobotIRToMLIRLowering().lower(program)
    """

    def lower(self, program: Program) -> MLIRModule:
        module = MLIRModule(
            name=program.metadata.name or "unnamed",
            attributes={
                "robotir.version": program.robotir_version,
                "robotir.author": program.metadata.author,
            },
        )
        for skill_name, skill in program.skills.items():
            skill_op = self._lower_skill(skill)
            module.add(skill_op)
        return module

    def _lower_skill(self, skill: Skill) -> MLIROperation:
        # Skill parameters become block arguments
        region = MLIRRegion()
        entry = region.entry_block()

        param_values: list[MLIRValue] = []
        for p in skill.parameters:
            mlir_type = ir_type_to_mlir(p.ir_type.kind.name if p.ir_type else "FLOAT")
            val = MLIRValue(_fresh_ssa(), mlir_type)
            entry.arguments.append(val)
            param_values.append(val)

        # Lower body nodes
        for node in skill.body:
            ops = self._lower_node(node)
            for op in ops:
                entry.add(op)

        # Terminator
        entry.add(MLIROperation("robotir.return", results=[]))

        return MLIROperation(
            op_name="robotir.skill",
            attributes={
                "sym_name": skill.name,
                "entry": skill.entry,
                "parameters": [p.name for p in skill.parameters],
            },
            regions=[region],
        )

    def _lower_node(self, node: IRNode) -> list[MLIROperation]:
        if isinstance(node, MotionNode):
            return [self._lower_motion(node)]
        if isinstance(node, IONode):
            return [self._lower_io(node)]
        if isinstance(node, WaitNode):
            return [self._lower_wait(node)]
        if isinstance(node, SkillCallNode):
            return [self._lower_call(node)]
        if isinstance(node, IfNode):
            return [self._lower_if(node)]
        if isinstance(node, LoopNode):
            return [self._lower_loop(node)]
        if isinstance(node, AssignNode):
            return [self._lower_assign(node)]
        if isinstance(node, CommentNode):
            return [self._lower_comment(node)]
        return []

    def _lower_motion(self, node: MotionNode) -> MLIROperation:
        op_map = {
            MotionType.MOVE_J: "robotir.movej",
            MotionType.MOVE_L: "robotir.movel",
            MotionType.MOVE_C: "robotir.movec",
        }
        op_name = op_map[node.motion_type]
        attrs: dict = {
            "speed": node.speed,
            "acceleration": node.acceleration,
            "blend_radius": node.blend_radius,
        }
        if isinstance(node.target, str):
            attrs["target_ref"] = node.target
        else:
            attrs["target"] = node.target
        if node.via is not None:
            attrs["via"] = node.via
        if node.frame:
            attrs["frame"] = node.frame
        return MLIROperation(op_name=op_name, attributes=attrs)

    def _lower_io(self, node: IONode) -> MLIROperation:
        op_map = {
            IOOperation.SET_DO: "robotir.setdo",
            IOOperation.SET_AO: "robotir.setao",
            IOOperation.WAIT_DI: "robotir.waitdi",
            IOOperation.READ_DI: "robotir.readdi",
        }
        op = MLIROperation(
            op_name=op_map.get(node.operation, "robotir.io"),
            attributes={
                "channel": node.channel,
                "value": node.value,
                "variable": node.variable,
                "timeout": node.timeout,
            },
        )
        if node.operation == IOOperation.READ_DI and node.variable:
            op.add_result(BOOL_TYPE)
        return op

    def _lower_wait(self, node: WaitNode) -> MLIROperation:
        attrs = {
            "kind": node.wait_type.value,
            "duration": node.duration,
            "condition": node.condition,
            "timeout": node.timeout,
        }
        return MLIROperation(op_name="robotir.wait", attributes=attrs)

    def _lower_call(self, node: SkillCallNode) -> MLIROperation:
        return MLIROperation(
            op_name="robotir.call",
            attributes={
                "callee": node.skill_name,
                "args": dict(node.arguments),
                "result_var": node.result_var,
            },
        )

    def _lower_if(self, node: IfNode) -> MLIROperation:
        then_region = MLIRRegion()
        else_region = MLIRRegion()
        then_block = then_region.entry_block()
        else_block = else_region.entry_block()
        for child in node.then_body:
            for op in self._lower_node(child):
                then_block.add(op)
        for child in node.else_body:
            for op in self._lower_node(child):
                else_block.add(op)
        then_block.add(MLIROperation("robotir.return"))
        else_block.add(MLIROperation("robotir.return"))
        return MLIROperation(
            op_name="robotir.if",
            attributes={"condition": node.condition},
            regions=[then_region, else_region],
        )

    def _lower_loop(self, node: LoopNode) -> MLIROperation:
        body_region = MLIRRegion()
        body_block = body_region.entry_block()
        for child in node.body:
            for op in self._lower_node(child):
                body_block.add(op)
        body_block.add(MLIROperation("robotir.return"))
        return MLIROperation(
            op_name="robotir.loop",
            attributes={"count": node.count, "condition": node.condition},
            regions=[body_region],
        )

    def _lower_assign(self, node: AssignNode) -> MLIROperation:
        result_type = ir_type_to_mlir(node.type_hint or "FLOAT") if node.type_hint else F64_TYPE
        op = MLIROperation(
            op_name="robotir.assign",
            attributes={"variable": node.variable, "value": node.value,
                        "type_hint": node.type_hint},
        )
        op.add_result(result_type)
        return op

    def _lower_comment(self, node: CommentNode) -> MLIROperation:
        return MLIROperation(
            op_name="robotir.comment",
            attributes={"text": node.text},
        )
