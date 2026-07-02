"""
Tests for the RobotIR Capability Inference Engine — Version 3.
"""

from __future__ import annotations

import pytest

from robotir.inference.engine import (
    CapabilityInferenceEngine,
    RequiredCapability,
)
from robotir.ir.nodes import (
    AssignNode,
    CommentNode,
    IONode,
    IOOperation,
    IfNode,
    LoopNode,
    MotionNode,
    MotionType,
    SkillCallNode,
    SourceLocation,
    WaitNode,
    WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill

_LOC = SourceLocation(file="test", line=1)


def _prog(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=next(iter(skills)),
        metadata=ProgramMetadata(),
    )


def _skill(name: str, *nodes) -> tuple[str, Skill]:
    return name, Skill(name=name, body=tuple(nodes), entry=True)


class TestCapabilityInference:
    def test_movej_infers_joint_motion(self) -> None:
        prog = _prog(_skill("s", MotionNode(
            motion_type=MotionType.MOVE_J,
            target=[0.0] * 6, speed=0.5, acceleration=0.5, loc=_LOC,
        )))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.JOINT_MOTION)

    def test_movel_infers_linear_and_cartesian(self) -> None:
        prog = _prog(_skill("s", MotionNode(
            motion_type=MotionType.MOVE_L,
            target=[0.1, 0.0, 0.3, 0.0, 0.0, 0.0], speed=0.3, acceleration=0.4, loc=_LOC,
        )))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.LINEAR_MOTION)
        assert result.has(RequiredCapability.CARTESIAN_MOTION)

    def test_movec_infers_circular_and_cartesian(self) -> None:
        prog = _prog(_skill("s", MotionNode(
            motion_type=MotionType.MOVE_C,
            target=[0.5, 0.0, 0.3, 0.0, 0.0, 0.0],
            via=[0.3, 0.2, 0.3, 0.0, 0.0, 0.0],
            speed=0.2, acceleration=0.4, loc=_LOC,
        )))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.CIRCULAR_MOTION)
        assert result.has(RequiredCapability.CARTESIAN_MOTION)

    def test_setdo_channel0_infers_gripper(self) -> None:
        prog = _prog(_skill("s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),
        ))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.GRIPPER)
        assert result.has(RequiredCapability.DIGITAL_OUTPUT)

    def test_setdo_other_channel_not_gripper(self) -> None:
        prog = _prog(_skill("s",
            IONode(operation=IOOperation.SET_DO, channel=3, value=True, loc=_LOC),
        ))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.DIGITAL_OUTPUT)
        assert not result.has(RequiredCapability.GRIPPER)

    def test_setao_infers_analog_output(self) -> None:
        prog = _prog(_skill("s",
            IONode(operation=IOOperation.SET_AO, channel=0, value=0.5, loc=_LOC),
        ))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.ANALOG_OUTPUT)

    def test_waitdi_infers_digital_input(self) -> None:
        prog = _prog(_skill("s",
            IONode(operation=IOOperation.WAIT_DI, channel=1, value=True, loc=_LOC),
        ))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.DIGITAL_INPUT)

    def test_waittime_infers_timing(self) -> None:
        prog = _prog(_skill("s",
            WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.5, loc=_LOC),
        ))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.TIMING)

    def test_if_infers_conditional_logic(self) -> None:
        prog = _prog(_skill("s",
            IfNode(
                condition="x > 0",
                then_body=(CommentNode(text="yes", loc=_LOC),),
                loc=_LOC,
            ),
        ))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.CONDITIONAL_LOGIC)

    def test_loop_infers_looping(self) -> None:
        prog = _prog(_skill("s",
            LoopNode(
                count=3,
                body=(WaitNode(wait_type=WaitType.WAIT_TIME, duration=0.1, loc=_LOC),),
                loc=_LOC,
            ),
        ))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.LOOPING)

    def test_skill_call_infers_composition(self) -> None:
        helper = _skill("helper", CommentNode(text="x", loc=_LOC))
        main = _skill("main", SkillCallNode(skill_name="helper", loc=_LOC))
        prog = _prog(helper, main)
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.SKILL_COMPOSITION)

    def test_force_control_inferred_from_condition(self) -> None:
        prog = _prog(_skill("s",
            WaitNode(
                wait_type=WaitType.WAIT_CONDITION,
                condition="force_z > 10.0",
                loc=_LOC,
            ),
        ))
        result = CapabilityInferenceEngine().infer(prog)
        assert result.has(RequiredCapability.FORCE_CONTROL)

    def test_empty_program_no_capabilities(self) -> None:
        prog = _prog(_skill("s", CommentNode(text="nothing", loc=_LOC)))
        result = CapabilityInferenceEngine().infer(prog)
        assert RequiredCapability.JOINT_MOTION not in result.required
        assert RequiredCapability.LINEAR_MOTION not in result.required

    def test_result_str(self) -> None:
        prog = _prog(_skill("s", MotionNode(
            motion_type=MotionType.MOVE_J,
            target=[0.0] * 6, speed=0.5, acceleration=0.5, loc=_LOC,
        )))
        result = CapabilityInferenceEngine().infer(prog)
        assert "JOINT_MOTION" in str(result)

    def test_full_pick_and_place_inference(
        self, simple_motion_program: Program
    ) -> None:
        result = CapabilityInferenceEngine().infer(simple_motion_program)
        # simple_motion_program has MoveJ and MoveL
        assert result.has(RequiredCapability.JOINT_MOTION)
        assert result.has(RequiredCapability.LINEAR_MOTION)
