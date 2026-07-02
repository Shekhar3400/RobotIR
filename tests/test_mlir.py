"""Tests for the RobotIR MLIR dialect — v1.0."""
from __future__ import annotations
import pytest
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, LoopNode, MotionNode, MotionType,
    SkillCallNode, SourceLocation, WaitNode, WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill
from robotir.mlir.dialect import (
    BOOL_TYPE, F64_TYPE, I64_TYPE, JOINTS_TYPE, MLIRModule,
    MLIROperation, MLIRRegion, MLIRType, NONE_TYPE, POSE_TYPE, STR_TYPE,
    ir_type_to_mlir,
)
from robotir.mlir.lowering import RobotIRToMLIRLowering
from robotir.mlir.printer import MLIRPrinter

_LOC = SourceLocation(file="test", line=1)


def _prog(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(robotir_version="0.1", skills=skills,
                   entry_point=next(iter(skills)),
                   metadata=ProgramMetadata(name="MLIRTest"))


def _skill(name, *nodes, entry=True):
    return name, Skill(name=name, body=tuple(nodes), entry=entry)


class TestMLIRTypes:
    def test_pose_type_name(self):
        assert str(POSE_TYPE) == "!robotir.pose"

    def test_joints_type_name(self):
        assert str(JOINTS_TYPE) == "!robotir.joints"

    def test_f64_type(self):
        assert str(F64_TYPE) == "!robotir.f64"

    def test_bool_type(self):
        assert str(BOOL_TYPE) == "!robotir.bool"

    def test_str_type(self):
        assert str(STR_TYPE) == "!robotir.str"

    def test_ir_type_map_pose(self):
        assert ir_type_to_mlir("POSE") == POSE_TYPE

    def test_ir_type_map_joints(self):
        assert ir_type_to_mlir("JOINT_ANGLES") == JOINTS_TYPE

    def test_ir_type_map_float(self):
        assert ir_type_to_mlir("FLOAT") == F64_TYPE

    def test_ir_type_map_unknown(self):
        assert ir_type_to_mlir("UNKNOWN") == F64_TYPE


class TestMLIROperation:
    def test_op_name(self):
        op = MLIROperation("robotir.movej")
        assert op.op_name == "robotir.movej"

    def test_add_result(self):
        op = MLIROperation("robotir.assign")
        val = op.add_result(F64_TYPE)
        assert val.type == F64_TYPE
        assert len(op.results) == 1

    def test_op_with_attributes(self):
        op = MLIROperation("robotir.wait", attributes={"duration": 0.5})
        assert op.attributes["duration"] == 0.5


class TestMLIRLowering:
    def test_lower_program_returns_module(self):
        prog = _prog(_skill("s", CommentNode(text="x", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        assert isinstance(module, MLIRModule)

    def test_module_has_skill_op(self):
        prog = _prog(_skill("my_skill", CommentNode(text="x", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        assert len(module.operations) == 1
        assert module.operations[0].op_name == "robotir.skill"

    def test_skill_op_has_sym_name(self):
        prog = _prog(_skill("pick", CommentNode(text="x", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        assert module.operations[0].attributes["sym_name"] == "pick"

    def test_movej_lowered(self):
        prog = _prog(_skill("s", MotionNode(
            motion_type=MotionType.MOVE_J, target=[0.0]*6,
            speed=0.5, acceleration=0.5, loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        assert any(op.op_name == "robotir.movej" for op in ops)

    def test_movel_lowered(self):
        prog = _prog(_skill("s", MotionNode(
            motion_type=MotionType.MOVE_L, target=[0.1,0,0.3,0,0,0],
            speed=0.3, acceleration=0.4, loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        assert any(op.op_name == "robotir.movel" for op in ops)

    def test_setdo_lowered(self):
        prog = _prog(_skill("s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        assert any(op.op_name == "robotir.setdo" for op in ops)

    def test_wait_lowered(self):
        prog = _prog(_skill("s",
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.5, loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        assert any(op.op_name == "robotir.wait" for op in ops)

    def test_if_lowered_with_regions(self):
        prog = _prog(_skill("s", IfNode(
            condition="x > 0",
            then_body=(CommentNode(text="yes", loc=_LOC),),
            loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        if_ops = [op for op in ops if op.op_name == "robotir.if"]
        assert len(if_ops) == 1
        assert len(if_ops[0].regions) == 2

    def test_loop_lowered_with_region(self):
        prog = _prog(_skill("s", LoopNode(
            count=3, body=(CommentNode(text="x", loc=_LOC),), loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        loop_ops = [op for op in ops if op.op_name == "robotir.loop"]
        assert len(loop_ops) == 1
        assert loop_ops[0].attributes["count"] == 3

    def test_assign_lowered(self):
        prog = _prog(_skill("s",
            AssignNode(variable="x", value=42, loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        assert any(op.op_name == "robotir.assign" for op in ops)

    def test_comment_lowered(self):
        prog = _prog(_skill("s", CommentNode(text="hello", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        assert any(op.op_name == "robotir.comment" for op in ops)

    def test_skill_call_lowered(self):
        helper = _skill("helper", CommentNode(text="x", loc=_LOC), entry=False)
        main = _skill("main", SkillCallNode(skill_name="helper", loc=_LOC))
        prog = _prog(helper, main)
        module = RobotIRToMLIRLowering().lower(prog)
        assert len(module.operations) == 2

    def test_multi_skill_module(self):
        prog = _prog(
            _skill("skill_a", CommentNode(text="a", loc=_LOC)),
            _skill("skill_b", CommentNode(text="b", loc=_LOC), entry=False),
        )
        module = RobotIRToMLIRLowering().lower(prog)
        assert len(module.operations) == 2

    def test_return_op_in_skill(self):
        prog = _prog(_skill("s", CommentNode(text="x", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        region = module.operations[0].regions[0]
        ops = region.entry_block().operations
        assert ops[-1].op_name == "robotir.return"


class TestMLIRPrinter:
    def test_print_returns_string(self):
        prog = _prog(_skill("s", CommentNode(text="x", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        text = MLIRPrinter().print(module)
        assert isinstance(text, str)
        assert len(text) > 0

    def test_print_has_module_keyword(self):
        prog = _prog(_skill("s", CommentNode(text="x", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        text = MLIRPrinter().print(module)
        assert "module @" in text

    def test_print_has_robotir_skill(self):
        prog = _prog(_skill("my_func", CommentNode(text="x", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        text = MLIRPrinter().print(module)
        assert "robotir.skill" in text

    def test_print_has_movej(self):
        prog = _prog(_skill("s", MotionNode(
            motion_type=MotionType.MOVE_J, target=[0.0]*6,
            speed=0.5, acceleration=0.5, loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        text = MLIRPrinter().print(module)
        assert "robotir.movej" in text

    def test_print_has_wait(self):
        prog = _prog(_skill("s",
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.5, loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        text = MLIRPrinter().print(module)
        assert "robotir.wait" in text

    def test_print_attributes_in_output(self):
        prog = _prog(_skill("s", MotionNode(
            motion_type=MotionType.MOVE_L, target=[0.1,0,0.3,0,0,0],
            speed=0.3, acceleration=0.4, loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        text = MLIRPrinter().print(module)
        assert "speed" in text

    def test_print_closes_module(self):
        prog = _prog(_skill("s", CommentNode(text="x", loc=_LOC)))
        module = RobotIRToMLIRLowering().lower(prog)
        text = MLIRPrinter().print(module)
        assert text.strip().endswith("}")
