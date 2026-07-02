"""
RobotIR Instruction Scheduler — Version 5.

Flattens the IR tree into a linear sequence of scheduled instructions,
resolving control flow (If, Loop) lazily during execution.

The scheduler maintains:
  - A flat list of ScheduledInstruction ready to execute
  - A program counter (pc)
  - Call stack for skill invocations
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from robotir.ir.nodes import IRNode, IfNode, LoopNode, SkillCallNode
from robotir.ir.program import Program, Skill


@dataclass
class ScheduledInstruction:
    """A single instruction ready for execution."""
    node: IRNode
    skill_name: str
    index: int            # position within skill body
    loop_iteration: int = 0
    depth: int = 0        # call stack depth

    @property
    def label(self) -> str:
        return f"{self.skill_name}[{self.index}] {type(self.node).__name__}"


@dataclass
class CallFrame:
    """A stack frame for a skill call."""
    skill: Skill
    pc: int = 0
    variables: dict[str, Any] = field(default_factory=dict)
    loop_stack: list[tuple[LoopNode, int, int]] = field(
        default_factory=list
    )  # (node, current_iter, total_iters)


class Scheduler:
    """
    Manages the execution stack and yields instructions one at a time.

    Usage::

        scheduler = Scheduler(program)
        scheduler.push_skill("pick_and_place", args={"pick_pose": [...]})

        while not scheduler.done:
            instr = scheduler.next_instruction()
            executor.execute(instr.node, state, scheduler.current_variables)

            # Handle control flow results
            if isinstance(instr.node, IfNode):
                scheduler.handle_if(instr.node, state)
    """

    def __init__(self, program: Program) -> None:
        self._program = program
        self._stack: list[CallFrame] = []
        self._instruction_counter = 0

    @property
    def done(self) -> bool:
        return len(self._stack) == 0

    @property
    def current_variables(self) -> dict[str, Any]:
        if self._stack:
            return self._stack[-1].variables
        return {}

    @property
    def current_skill_name(self) -> str:
        if self._stack:
            return self._stack[-1].skill.name
        return ""

    @property
    def instruction_counter(self) -> int:
        return self._instruction_counter

    def push_skill(
        self, skill_name: str, args: dict[str, Any] | None = None
    ) -> None:
        """Push a skill onto the call stack."""
        skill = self._program.skills.get(skill_name)
        if skill is None:
            raise ValueError(f"Skill '{skill_name}' not found in program")
        frame = CallFrame(skill=skill)
        # Bind parameters
        if args:
            frame.variables.update(args)
        # Bind parameter defaults
        for param in skill.parameters:
            if param.name not in frame.variables and param.default is not None:
                frame.variables[param.name] = param.default
        self._stack.append(frame)

    def next_instruction(self) -> ScheduledInstruction | None:
        """
        Return the next instruction to execute, advancing the PC.
        Returns None if execution is complete.
        """
        while self._stack:
            frame = self._stack[-1]
            body = frame.skill.body

            # Check loop stack
            if frame.loop_stack:
                loop_node, cur_iter, max_iter = frame.loop_stack[-1]
                if cur_iter < len(loop_node.body):
                    node = loop_node.body[cur_iter]
                    frame.loop_stack[-1] = (loop_node, cur_iter + 1, max_iter)
                    self._instruction_counter += 1
                    return ScheduledInstruction(
                        node=node,
                        skill_name=frame.skill.name,
                        index=self._instruction_counter,
                        depth=len(self._stack),
                    )
                else:
                    # One loop iteration done
                    loop_node, _, max_iter = frame.loop_stack.pop()
                    # Check if more iterations
                    if isinstance(loop_node.count, int):
                        # We track iterations by re-pushing
                        pass
                    continue

            if frame.pc >= len(body):
                # Skill complete — pop frame
                self._stack.pop()
                continue

            node = body[frame.pc]
            frame.pc += 1
            self._instruction_counter += 1

            return ScheduledInstruction(
                node=node,
                skill_name=frame.skill.name,
                index=self._instruction_counter,
                depth=len(self._stack),
            )

        return None

    def handle_if(
        self, node: IfNode, condition_result: bool
    ) -> None:
        """Push the appropriate branch onto the call stack."""
        body = node.then_body if condition_result else node.else_body
        if body:
            # Create a synthetic skill for the branch
            branch_skill = self._synthetic_skill(
                f"__if_branch_{self._instruction_counter}", body
            )
            frame = CallFrame(skill=branch_skill)
            if self._stack:
                frame.variables = dict(self._stack[-1].variables)
            self._stack.append(frame)

    def handle_loop(
        self, node: LoopNode, variables: dict[str, Any]
    ) -> None:
        """Push a loop body onto the loop stack."""
        frame = self._stack[-1] if self._stack else None
        if frame is None:
            return

        count = node.count or 1
        # Push a synthetic skill for each loop body execution
        # Simple approach: push the body skill count times
        for _ in range(count):
            loop_skill = self._synthetic_skill(
                f"__loop_{self._instruction_counter}", node.body
            )
            loop_frame = CallFrame(
                skill=loop_skill,
                variables=dict(variables),
            )
            # Push in reverse order so first iteration executes first
            self._stack.append(loop_frame)

        # Reverse the pushed loop frames so they execute in order
        # (They're LIFO so we need to reverse)
        if count > 1:
            loop_frames = self._stack[-count:]
            self._stack[-count:] = list(reversed(loop_frames))

    def handle_skill_call(
        self, node: SkillCallNode, variables: dict[str, Any]
    ) -> None:
        """Push the called skill onto the stack."""
        args = dict(node.arguments or {})
        # Resolve variable references
        for k, v in list(args.items()):
            if isinstance(v, str) and v in variables:
                args[k] = variables[v]
        self.push_skill(node.skill_name, args=args)

    def reset(self) -> None:
        self._stack.clear()
        self._instruction_counter = 0

    @staticmethod
    def _synthetic_skill(name: str, body: tuple) -> "Skill":
        """Create a synthetic Skill for a branch/loop body."""
        from robotir.ir.program import Skill
        return Skill(name=name, body=body)
