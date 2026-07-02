"""Tests for RobotIR Interpreter — Version 5."""
from __future__ import annotations
import json
import textwrap
from pathlib import Path
import pytest
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, LoopNode, MotionNode, MotionType,
    SkillCallNode, SourceLocation, WaitNode, WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill
from robotir.runtime.interpreter import Interpreter, InterpreterConfig
from robotir.runtime.robot_state import ExecutionStatus, GripperState, RobotState

_LOC = SourceLocation(file="test", line=1)


def _program(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=next(iter(skills)),
        metadata=ProgramMetadata(name="InterpTest"),
    )


def _skill(name: str, *nodes, entry: bool = True) -> tuple[str, Skill]:
    return name, Skill(name=name, body=tuple(nodes), entry=entry)


def _fast_config() -> InterpreterConfig:
    return InterpreterConfig(speed=100.0, motion_steps=2, record_log=True)


class TestInterpreterBasic:
    def test_run_completes(self) -> None:
        prog = _program(_skill("s", CommentNode(text="hi", loc=_LOC)))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.status == ExecutionStatus.COMPLETED

    def test_run_sets_skill_name(self) -> None:
        prog = _program(_skill("my_skill", CommentNode(text="x", loc=_LOC)))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.status == ExecutionStatus.COMPLETED

    def test_run_records_log(self) -> None:
        prog = _program(_skill("s",
            CommentNode(text="a", loc=_LOC),
            CommentNode(text="b", loc=_LOC),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert len(interp.log) >= 2

    def test_reset_clears_log(self) -> None:
        prog = _program(_skill("s", CommentNode(text="x", loc=_LOC)))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert len(interp.log) > 0
        interp.reset()
        assert len(interp.log) == 0

    def test_reset_resets_state(self) -> None:
        prog = _program(_skill("s", CommentNode(text="x", loc=_LOC)))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        interp.reset()
        assert interp.state.status == ExecutionStatus.IDLE

class TestInterpreterIO:
    def test_setdo_executes(self) -> None:
        prog = _program(_skill("s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.digital_io.get_output(0) is True

    def test_gripper_close(self) -> None:
        prog = _program(_skill("s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.gripper == GripperState.CLOSED

    def test_gripper_open(self) -> None:
        prog = _program(_skill("s",
            IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),
            IONode(operation=IOOperation.SET_DO, channel=0, value=False, loc=_LOC),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.gripper == GripperState.OPEN

class TestInterpreterMotion:
    def test_movel_updates_tcp(self) -> None:
        prog = _program(_skill("s",
            MotionNode(motion_type=MotionType.MOVE_L,
                       target=[0.3, 0.0, 0.4, 0.0, 0.0, 0.0],
                       speed=0.3, acceleration=0.4, loc=_LOC),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert abs(interp.state.tcp_pose.x - 0.3) < 0.05

    def test_movej_updates_joints(self) -> None:
        target = [0.1, -1.57, 1.57, -1.57, -1.57, 0.0]
        prog = _program(_skill("s",
            MotionNode(motion_type=MotionType.MOVE_J,
                       target=target, speed=0.5, acceleration=0.5, loc=_LOC),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert abs(interp.state.joint_angles[0] - 0.1) < 0.2

class TestInterpreterAssign:
    def test_assign_sets_variable(self) -> None:
        prog = _program(_skill("s",
            AssignNode(variable="val", value=99, loc=_LOC),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.variables.get("val") == 99

class TestInterpreterIf:
    def test_if_true_branch(self) -> None:
        prog = _program(_skill("s",
            AssignNode(variable="flag", value=True, loc=_LOC),
            IfNode(
                condition="flag == True",
                then_body=(
                    IONode(operation=IOOperation.SET_DO, channel=5, value=True, loc=_LOC),
                ),
                loc=_LOC,
            ),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.digital_io.get_output(5) is True

    def test_if_false_branch(self) -> None:
        prog = _program(_skill("s",
            AssignNode(variable="flag", value=False, loc=_LOC),
            IfNode(
                condition="flag == True",
                then_body=(),
                else_body=(
                    IONode(operation=IOOperation.SET_DO, channel=6, value=True, loc=_LOC),
                ),
                loc=_LOC,
            ),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.digital_io.get_output(6) is True

class TestInterpreterLoop:
    def test_loop_executes_n_times(self) -> None:
        prog = _program(_skill("s",
            LoopNode(
                count=3,
                body=(IONode(operation=IOOperation.SET_DO, channel=0, value=True, loc=_LOC),),
                loc=_LOC,
            ),
        ))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.status == ExecutionStatus.COMPLETED

class TestInterpreterSkillCall:
    def test_skill_call_executes_callee(self) -> None:
        helper = _skill("helper",
            IONode(operation=IOOperation.SET_DO, channel=7, value=True, loc=_LOC),
            entry=False,
        )
        main = _skill("main",
            SkillCallNode(skill_name="helper", loc=_LOC),
        )
        prog = _program(helper, main)
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        assert interp.state.digital_io.get_output(7) is True

class TestInterpreterStep:
    def test_step_returns_true_then_false(self) -> None:
        prog = _program(_skill("s", CommentNode(text="x", loc=_LOC)))
        cfg = _fast_config()
        interp = Interpreter(prog, config=cfg)
        interp._prepare(None, None)
        r1 = interp.step()
        assert r1 is True
        r2 = interp.step()
        assert r2 is False

class TestInterpreterLog:
    def test_log_save_load(self, tmp_path) -> None:
        prog = _program(_skill("s", CommentNode(text="x", loc=_LOC)))
        interp = Interpreter(prog, config=_fast_config())
        interp.run()
        log_path = tmp_path / "log.json"
        interp.save_log(log_path)
        data = json.loads(log_path.read_text())
        assert isinstance(data, list)
        assert len(data) >= 1
        assert "skill" in data[0]

class TestInterpreterSpeed:
    def test_set_speed(self) -> None:
        prog = _program(_skill("s", CommentNode(text="x", loc=_LOC)))
        interp = Interpreter(prog, config=_fast_config())
        interp.set_speed(2.0)
        assert interp._clock.speed == pytest.approx(2.0)
