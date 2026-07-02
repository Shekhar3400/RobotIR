"""
RobotIR Runtime Engine — Version 5.

Executes RobotIR programs directly without a physical robot,
URSim, ROS, or Gazebo.

Architecture:
    Interpreter   — walks the IR AST and dispatches instructions
    RobotState    — mutable virtual robot state
    Scheduler     — instruction sequencing and timing
    Executor      — instruction-level execution
    Clock         — virtual time management
"""

from robotir.runtime.robot_state import (
    DigitalIOState,
    ExecutionStatus,
    GripperState,
    RobotState,
)
from robotir.runtime.interpreter import Interpreter, InterpreterConfig
from robotir.runtime.clock import SimClock
from robotir.runtime.scheduler import Scheduler, ScheduledInstruction

__all__ = [
    "RobotState",
    "ExecutionStatus",
    "GripperState",
    "DigitalIOState",
    "Interpreter",
    "InterpreterConfig",
    "SimClock",
    "Scheduler",
    "ScheduledInstruction",
]
