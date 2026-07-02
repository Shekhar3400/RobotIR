"""
RobotIR Task Simulation Engine — v5.2.

Bridges compiler IR events to visual task simulation.
Watches the runtime RobotState and automatically:
  - Attaches objects to TCP when gripper closes
  - Detaches objects when gripper opens
  - Moves objects with the TCP
  - Activates welding sparks on torch IO
  - Runs inspection overlays
  - Manages conveyor object movement
"""
from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Callable

from robotir.runtime.robot_state import GripperState, RobotState
from robotir.visualizer3d.effects import EffectsEngine
from robotir.visualizer3d.sim_objects import ObjectType, SimObject


@dataclass
class TaskEvent:
    event_type: str   # "grasp", "release", "weld_start", "weld_stop", "inspect", "task_done"
    timestamp: float = field(default_factory=time.monotonic)
    data: dict = field(default_factory=dict)


class TaskEngine:
    """
    Monitors RobotState changes and drives task-level simulation.

    Attach to the interpreter via the on_instruction callback.
    Call update() every render frame.
    """

    def __init__(self, objects: list[SimObject],
                 effects: EffectsEngine) -> None:
        self._objects = objects
        self._effects = effects
        self._prev_gripper = GripperState.OPEN
        self._prev_do: dict[int, bool] = {}
        self._welding_active = False
        self._inspecting = False
        self._task_complete = False
        self._task_name = ""
        self._events: list[TaskEvent] = []
        self._conveyor_speed = 0.0
        self._loop_counters: dict[str, int] = {}
        self._current_instruction = ""
        self._current_skill = ""
        self._last_tcp = (0.0, 0.0, 0.0)

    @property
    def task_complete(self) -> bool:
        return self._task_complete

    @property
    def current_instruction(self) -> str:
        return self._current_instruction

    def set_task(self, task_name: str) -> None:
        self._task_name = task_name
        self._task_complete = False

    def on_state_update(self, state: RobotState) -> None:
        """Called by interpreter on every instruction — detect state changes."""
        tcp = state.tcp_pose
        self._last_tcp = (tcp.x, tcp.y, tcp.z)
        self._current_instruction = state.current_instruction
        self._current_skill = state.current_skill

        # Detect gripper state changes
        gripper = state.gripper
        if gripper != self._prev_gripper:
            if gripper == GripperState.CLOSED:
                self._on_gripper_close(state)
            elif gripper == GripperState.OPEN:
                self._on_gripper_open(state)
            self._prev_gripper = gripper

        # Detect digital output changes (torch on ch=2)
        for ch, val in state.digital_io.outputs.items():
            prev = self._prev_do.get(ch, False)
            if val != prev:
                if ch == 2:  # welding torch
                    if val:
                        self._welding_active = True
                        self._effects.add_text("TORCH ON", tcp.x, tcp.y, tcp.z + 0.15,
                                               color="#FF6F00")
                    else:
                        self._welding_active = False
                        self._effects.add_text("WELD DONE", tcp.x, tcp.y, tcp.z + 0.15,
                                               color="#4CAF50")
                elif ch == 3:  # camera / inspection trigger
                    if val:
                        self._trigger_inspection(state)
                self._prev_do[ch] = val

        # Weld sparks while torch is on
        if self._welding_active:
            self._effects.add_sparks(tcp.x, tcp.y, tcp.z, count=3)
            self._effects.add_weld_point(tcp.x, tcp.y, tcp.z)

        # Check completion
        from robotir.runtime.robot_state import ExecutionStatus
        if state.status == ExecutionStatus.COMPLETED and not self._task_complete:
            self._task_complete = True
            self._effects.add_text("TASK COMPLETE", 0, 0, 1.2, color="#69F0AE")

    def update(self, state: RobotState, dt: float) -> None:
        """Call every render frame to update positions."""
        tcp = state.tcp_pose

        # Update attached objects
        for obj in self._objects:
            if obj.is_attached:
                obj.update_attached_position(tcp.x, tcp.y, tcp.z)

        # Conveyor movement
        if self._conveyor_speed > 0:
            for obj in self._objects:
                if not obj.is_attached and obj.obj_type == ObjectType.CONVEYOR_BOX:
                    if obj.state == "idle":
                        obj.y += self._conveyor_speed * dt

    def set_conveyor(self, speed: float) -> None:
        self._conveyor_speed = speed

    # ------------------------------------------------------------------

    def _on_gripper_close(self, state: RobotState) -> None:
        """Find nearest object to TCP and attach it."""
        tcp = state.tcp_pose
        nearest = self._find_nearest_object(tcp.x, tcp.y, tcp.z, radius=0.15)
        if nearest and not nearest.is_attached:
            nearest.attach_to_tcp(tcp.x, tcp.y, tcp.z)
            self._effects.add_text("GRASPED", tcp.x, tcp.y, tcp.z + 0.12,
                                   color="#69F0AE")
            self._events.append(TaskEvent("grasp", data={"obj": nearest.obj_id}))

    def _on_gripper_open(self, state: RobotState) -> None:
        """Detach any attached objects."""
        for obj in self._objects:
            if obj.is_attached:
                obj.detach()
                self._effects.add_text("RELEASED", obj.x, obj.y,
                                       obj.z + obj.height + 0.1, color="#FFC107")
                self._events.append(TaskEvent("release", data={"obj": obj.obj_id}))

    def _trigger_inspection(self, state: RobotState) -> None:
        """Inspect nearest object."""
        import random
        tcp = state.tcp_pose
        nearest = self._find_nearest_object(tcp.x, tcp.y, tcp.z, radius=0.4)
        if nearest:
            result = "PASS" if random.random() > 0.3 else "FAIL"
            nearest.inspection_result = result
            color = "#4CAF50" if result == "PASS" else "#F44336"
            self._effects.add_text(result, tcp.x, tcp.y, tcp.z + 0.2, color=color)
            self._events.append(TaskEvent("inspect", data={"obj": nearest.obj_id,
                                                            "result": result}))

    def _find_nearest_object(self, tx, ty, tz, radius=0.2) -> SimObject | None:
        best, best_dist = None, radius
        for obj in self._objects:
            if obj.is_attached:
                continue
            dist = ((obj.x-tx)**2 + (obj.y-ty)**2 + (obj.z+obj.height/2-tz)**2) ** 0.5
            if dist < best_dist:
                best, best_dist = obj, dist
        return best
