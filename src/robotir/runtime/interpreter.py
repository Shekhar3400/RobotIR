"""
RobotIR Runtime Interpreter — Version 5.

Drives the full execution loop:
  1. Pull next instruction from Scheduler
  2. Evaluate control flow (If, Loop, Call)
  3. Delegate to Executor for leaf instructions
  4. Update RobotState
  5. Record execution log

The interpreter is separate from the compiler — it operates on the
already-validated IR produced by the v4 pipeline.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from robotir.ir.nodes import (
    AssignNode, CommentNode, IfNode, LoopNode, MotionNode,
    IONode, SkillCallNode, WaitNode,
)
from robotir.ir.program import Program
from robotir.runtime.clock import SimClock
from robotir.runtime.executor import Executor
from robotir.runtime.robot_state import ExecutionStatus, RobotState
from robotir.runtime.scheduler import Scheduler


@dataclass
class ExecutionEvent:
    """A single entry in the execution log."""
    sim_time: float
    skill: str
    instruction: str
    instruction_index: int
    state_snapshot: dict


@dataclass
class InterpreterConfig:
    """Configuration for the interpreter."""
    speed: float = 1.0
    motion_steps: int = 20       # interpolation steps per move
    max_instructions: int = 10_000
    record_log: bool = True
    on_instruction: Callable | None = None    # callback(state)
    on_complete: Callable | None = None       # callback(state, log)


class Interpreter:
    """
    RobotIR Runtime Interpreter.

    Executes a compiled Program against a virtual RobotState.

    Usage::

        state = RobotState()
        interp = Interpreter(program, state)
        interp.run()           # blocking
        # or
        interp.run_async()     # non-blocking, use pause/resume/step
    """

    def __init__(
        self,
        program: Program,
        state: RobotState | None = None,
        config: InterpreterConfig | None = None,
    ) -> None:
        self._program = program
        self._state = state or RobotState()
        self._config = config or InterpreterConfig()
        self._clock = SimClock(speed=self._config.speed)
        self._scheduler = Scheduler(program)
        self._executor = Executor(
            clock=self._clock,
            on_state_update=self._on_state_update,
            motion_steps=self._config.motion_steps,
        )
        self._log: list[ExecutionEvent] = []
        self._paused = False
        self._stopped = False
        self._thread: threading.Thread | None = None

    @property
    def state(self) -> RobotState:
        return self._state

    @property
    def log(self) -> list[ExecutionEvent]:
        return list(self._log)

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def run(self, entry_skill: str | None = None, args: dict | None = None) -> None:
        """Run synchronously (blocking)."""
        self._prepare(entry_skill, args)
        self._execute_loop()

    def run_async(
        self, entry_skill: str | None = None, args: dict | None = None
    ) -> threading.Thread:
        """Run in a background thread."""
        self._prepare(entry_skill, args)
        self._thread = threading.Thread(target=self._execute_loop, daemon=True)
        self._thread.start()
        return self._thread

    def pause(self) -> None:
        self._paused = True
        self._clock.pause()
        self._state.status = ExecutionStatus.PAUSED

    def resume(self) -> None:
        self._paused = False
        self._clock.resume()
        self._state.status = ExecutionStatus.RUNNING

    def stop(self) -> None:
        self._stopped = True
        self._state.status = ExecutionStatus.IDLE

    def reset(self) -> None:
        self._stopped = False
        self._paused = False
        self._log.clear()
        self._state.reset()
        self._scheduler.reset()
        self._clock.reset()

    def set_speed(self, speed: float) -> None:
        self._config.speed = speed
        self._clock.set_speed(speed)

    def step(self) -> bool:
        """Execute exactly one instruction. Returns False when done."""
        if self._scheduler.done or self._stopped:
            return False
        instr = self._scheduler.next_instruction()
        if instr is None:
            return False
        self._dispatch(instr.node, instr.skill_name)
        return True

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _prepare(
        self, entry_skill: str | None, args: dict | None
    ) -> None:
        self._stopped = False
        self._paused = False
        self._state.reset()
        self._scheduler.reset()
        self._clock.reset()
        self._log.clear()

        skill_name = entry_skill or (
            self._program.entry_skill.name
            if self._program.entry_skill
            else next(iter(self._program.skills))
        )
        self._scheduler.push_skill(skill_name, args=args or {})
        self._state.status = ExecutionStatus.RUNNING
        self._state.current_skill = skill_name
        self._state.instruction_count = sum(
            len(s.body) for s in self._program.skills.values()
        )

    def _execute_loop(self) -> None:
        count = 0
        try:
            while (
                not self._scheduler.done
                and not self._stopped
                and count < self._config.max_instructions
            ):
                # Honour pause
                while self._paused and not self._stopped:
                    time.sleep(0.05)

                instr = self._scheduler.next_instruction()
                if instr is None:
                    break

                self._dispatch(instr.node, instr.skill_name)
                self._state.instruction_index = instr.index
                self._state.execution_time = self._clock.current_sim_time

                if self._config.record_log:
                    self._log.append(ExecutionEvent(
                        sim_time=round(self._clock.current_sim_time, 4),
                        skill=instr.skill_name,
                        instruction=type(instr.node).__name__,
                        instruction_index=instr.index,
                        state_snapshot=self._state.snapshot(),
                    ))

                count += 1

        except Exception as exc:
            self._state.status = ExecutionStatus.ERROR
            self._state.error_message = str(exc)
        else:
            self._state.status = ExecutionStatus.COMPLETED

        if self._config.on_complete:
            self._config.on_complete(self._state, self._log)

    def _dispatch(self, node: Any, skill_name: str) -> None:
        """Route a node to control-flow handling or executor."""
        variables = self._scheduler.current_variables

        if isinstance(node, IfNode):
            result = self._eval_condition(node.condition, variables)
            self._scheduler.handle_if(node, result)

        elif isinstance(node, LoopNode):
            if node.count is not None:
                self._scheduler.handle_loop(node, variables)
            else:
                # Condition loop: evaluate once (simplified)
                result = self._eval_condition(node.condition or "True", variables)
                if result:
                    self._scheduler.handle_loop(
                        LoopNode(body=node.body, count=1, loc=node.loc),
                        variables
                    )

        elif isinstance(node, SkillCallNode):
            self._scheduler.handle_skill_call(node, variables)

        else:
            # Leaf instruction — delegate to executor
            self._executor.execute(node, self._state, variables, skill_name)

    def _eval_condition(self, condition: str, variables: dict) -> bool:
        """Safely evaluate a condition expression."""
        try:
            # Build a safe evaluation context
            ctx = dict(variables)
            ctx.update(self._state.variables)
            # Map common robot functions
            ctx["get_digital_in"] = lambda ch: self._state.digital_io.get_input(ch)
            ctx["True"] = True
            ctx["False"] = False
            result = eval(condition, {"__builtins__": {}}, ctx)  # noqa: S307
            return bool(result)
        except Exception:
            return False

    def _on_state_update(self, state: RobotState) -> None:
        if self._config.on_instruction:
            self._config.on_instruction(state)

    # ------------------------------------------------------------------
    # Log export
    # ------------------------------------------------------------------

    def save_log(self, path: str | Path) -> None:
        """Save execution log as JSON."""
        data = [
            {
                "sim_time": e.sim_time,
                "skill": e.skill,
                "instruction": e.instruction,
                "index": e.instruction_index,
                "state": e.state_snapshot,
            }
            for e in self._log
        ]
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")
