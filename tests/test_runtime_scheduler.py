"""Tests for RobotIR Scheduler — Version 5."""
from __future__ import annotations
import pytest
from robotir.ir.nodes import (
    AssignNode, CommentNode, IONode, IOOperation,
    IfNode, LoopNode, MotionNode, MotionType,
    SkillCallNode, SourceLocation, WaitNode, WaitType,
)
from robotir.ir.program import Program, ProgramMetadata, Skill
from robotir.runtime.scheduler import Scheduler

_LOC = SourceLocation(file="test", line=1)


def _prog(*skill_pairs) -> Program:
    skills = dict(skill_pairs)
    return Program(
        robotir_version="0.1",
        skills=skills,
        entry_point=next(iter(skills)),
        metadata=ProgramMetadata(name="SchedTest"),
    )


def _skill(name: str, *nodes, entry: bool = True) -> tuple[str, Skill]:
    return name, Skill(name=name, body=tuple(nodes), entry=entry)


class TestSchedulerBasic:
    def test_empty_skill_done_immediately(self) -> None:
        prog = _prog(_skill("s"))
        sched = Scheduler(prog)
        sched.push_skill("s")
        instr = sched.next_instruction()
        assert instr is None

    def test_single_comment_yielded(self) -> None:
        prog = _prog(_skill("s", CommentNode(text="x", loc=_LOC)))
        sched = Scheduler(prog)
        sched.push_skill("s")
        instr = sched.next_instruction()
        assert instr is not None
        assert isinstance(instr.node, CommentNode)

    def test_two_instructions_in_order(self) -> None:
        prog = _prog(_skill("s",
            AssignNode(variable="a", value=1, loc=_LOC),
            AssignNode(variable="b", value=2, loc=_LOC),
        ))
        sched = Scheduler(prog)
        sched.push_skill("s")
        i1 = sched.next_instruction()
        i2 = sched.next_instruction()
        i3 = sched.next_instruction()
        assert isinstance(i1.node, AssignNode)
        assert isinstance(i2.node, AssignNode)
        assert i3 is None

    def test_done_after_all_instructions(self) -> None:
        prog = _prog(_skill("s", CommentNode(text="x", loc=_LOC)))
        sched = Scheduler(prog)
        sched.push_skill("s")
        sched.next_instruction()
        # next_instruction pops the frame on the *following* call when pc >= len(body)
        # so we need one more call to trigger the pop
        sched.next_instruction()
        assert sched.done

    def test_not_done_before_finished(self) -> None:
        prog = _prog(_skill("s",
            CommentNode(text="a", loc=_LOC),
            CommentNode(text="b", loc=_LOC),
        ))
        sched = Scheduler(prog)
        sched.push_skill("s")
        sched.next_instruction()
        assert not sched.done

    def test_skill_name_in_instruction(self) -> None:
        prog = _prog(_skill("my_skill", CommentNode(text="x", loc=_LOC)))
        sched = Scheduler(prog)
        sched.push_skill("my_skill")
        instr = sched.next_instruction()
        assert instr.skill_name == "my_skill"

    def test_instruction_counter_increments(self) -> None:
        prog = _prog(_skill("s",
            CommentNode(text="a", loc=_LOC),
            CommentNode(text="b", loc=_LOC),
        ))
        sched = Scheduler(prog)
        sched.push_skill("s")
        sched.next_instruction()
        assert sched.instruction_counter == 1
        sched.next_instruction()
        assert sched.instruction_counter == 2

    def test_unknown_skill_raises(self) -> None:
        prog = _prog(_skill("s", CommentNode(text="x", loc=_LOC)))
        sched = Scheduler(prog)
        with pytest.raises(ValueError):
            sched.push_skill("nonexistent")

    def test_reset_clears_stack(self) -> None:
        prog = _prog(_skill("s",
            CommentNode(text="a", loc=_LOC),
            CommentNode(text="b", loc=_LOC),
        ))
        sched = Scheduler(prog)
        sched.push_skill("s")
        sched.next_instruction()
        sched.reset()
        assert sched.done
        assert sched.instruction_counter == 0

class TestSchedulerParameters:
    def test_default_param_bound(self) -> None:
        from robotir.ir.program import Parameter
        from robotir.ir.types import Float
        param = Parameter(name="speed", ir_type=Float, default=0.3)
        prog = Program(
            robotir_version="0.1",
            skills={"s": Skill(name="s", parameters=(param,),
                               body=(CommentNode(text="x", loc=_LOC),))},
            entry_point="s",
            metadata=ProgramMetadata(),
        )
        sched = Scheduler(prog)
        sched.push_skill("s")
        assert sched.current_variables.get("speed") == pytest.approx(0.3)

    def test_args_override_defaults(self) -> None:
        from robotir.ir.program import Parameter
        from robotir.ir.types import Float
        param = Parameter(name="speed", ir_type=Float, default=0.3)
        prog = Program(
            robotir_version="0.1",
            skills={"s": Skill(name="s", parameters=(param,),
                               body=(CommentNode(text="x", loc=_LOC),))},
            entry_point="s",
            metadata=ProgramMetadata(),
        )
        sched = Scheduler(prog)
        sched.push_skill("s", args={"speed": 0.8})
        assert sched.current_variables.get("speed") == pytest.approx(0.8)

class TestSchedulerIf:
    def test_handle_if_true_pushes_then(self) -> None:
        then = (IONode(operation=IOOperation.SET_DO, channel=1, value=True, loc=_LOC),)
        else_ = (IONode(operation=IOOperation.SET_DO, channel=2, value=True, loc=_LOC),)
        if_node = IfNode(condition="True", then_body=then, else_body=else_, loc=_LOC)
        prog = _prog(_skill("s", if_node))
        sched = Scheduler(prog)
        sched.push_skill("s")
        instr = sched.next_instruction()  # gets IfNode
        sched.handle_if(if_node, condition_result=True)
        next_instr = sched.next_instruction()
        assert isinstance(next_instr.node, IONode)
        assert next_instr.node.channel == 1

    def test_handle_if_false_pushes_else(self) -> None:
        then = (IONode(operation=IOOperation.SET_DO, channel=1, value=True, loc=_LOC),)
        else_ = (IONode(operation=IOOperation.SET_DO, channel=2, value=True, loc=_LOC),)
        if_node = IfNode(condition="False", then_body=then, else_body=else_, loc=_LOC)
        prog = _prog(_skill("s", if_node))
        sched = Scheduler(prog)
        sched.push_skill("s")
        sched.next_instruction()
        sched.handle_if(if_node, condition_result=False)
        next_instr = sched.next_instruction()
        assert isinstance(next_instr.node, IONode)
        assert next_instr.node.channel == 2

class TestSchedulerLoop:
    def test_handle_loop_executes_body(self) -> None:
        loop = LoopNode(
            count=2,
            body=(AssignNode(variable="x", value=1, loc=_LOC),),
            loc=_LOC,
        )
        prog = _prog(_skill("s", loop))
        sched = Scheduler(prog)
        sched.push_skill("s")
        sched.next_instruction()  # consume LoopNode
        sched.handle_loop(loop, {})
        count = 0
        while not sched.done:
            sched.next_instruction()
            count += 1
            if count > 10:
                break
        assert count >= 2

class TestSchedulerSkillCall:
    def test_skill_call_pushes_callee(self) -> None:
        helper = _skill("helper",
            AssignNode(variable="done", value=True, loc=_LOC),
            entry=False,
        )
        main = _skill("main",
            SkillCallNode(skill_name="helper", loc=_LOC),
        )
        prog = _prog(helper, main)
        sched = Scheduler(prog)
        sched.push_skill("main")
        instr = sched.next_instruction()  # gets SkillCallNode
        assert isinstance(instr.node, SkillCallNode)
        sched.handle_skill_call(instr.node, {})
        next_instr = sched.next_instruction()
        assert isinstance(next_instr.node, AssignNode)
