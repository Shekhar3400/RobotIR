"""
RobotIR Simulation Clock — Version 5.

Provides virtual time for the runtime, decoupled from wall-clock time.
This allows speed control (0.25x, 0.5x, 1x, 2x, 4x) and deterministic
replay without depending on real elapsed time.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class SimClock:
    """
    Virtual simulation clock.

    Attributes:
        speed:          Playback speed multiplier (0.25 / 0.5 / 1.0 / 2.0 / 4.0).
        sim_time:       Accumulated virtual time in seconds.
        wall_start:     Wall-clock time at last resume.
        paused:         Whether the clock is paused.
        total_wall_s:   Total wall seconds elapsed (excluding paused time).
    """

    speed: float = 1.0
    sim_time: float = 0.0
    wall_start: float = field(default_factory=time.monotonic)
    paused: bool = False
    _wall_offset: float = 0.0

    VALID_SPEEDS = (0.25, 0.5, 1.0, 2.0, 4.0)

    def pause(self) -> None:
        if not self.paused:
            self._wall_offset += time.monotonic() - self.wall_start
            self.paused = True

    def resume(self) -> None:
        if self.paused:
            self.wall_start = time.monotonic()
            self.paused = False

    def reset(self) -> None:
        self.sim_time = 0.0
        self.wall_start = time.monotonic()
        self._wall_offset = 0.0
        self.paused = False

    def set_speed(self, speed: float) -> None:
        if speed not in self.VALID_SPEEDS:
            raise ValueError(f"Speed must be one of {self.VALID_SPEEDS}, got {speed}")
        # Capture current sim_time before changing speed
        self.sim_time = self.current_sim_time
        self.wall_start = time.monotonic()
        self._wall_offset = 0.0
        self.speed = speed

    @property
    def current_sim_time(self) -> float:
        """Current virtual time in seconds."""
        if self.paused:
            elapsed_wall = self._wall_offset
        else:
            elapsed_wall = self._wall_offset + (time.monotonic() - self.wall_start)
        return self.sim_time + elapsed_wall * self.speed

    def advance(self, sim_seconds: float) -> None:
        """Advance the virtual clock by a fixed amount (used in step mode)."""
        self.sim_time += sim_seconds

    def sleep_sim(self, sim_seconds: float) -> None:
        """Block for the wall-clock equivalent of sim_seconds at current speed."""
        if self.speed > 0:
            wall_seconds = sim_seconds / self.speed
            time.sleep(max(0, wall_seconds))
        self.sim_time = self.current_sim_time
