"""
RobotIR Animation Controller — Version 5.

Manages playback state, speed control, and frame scheduling
for the 3D visualizer.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class PlaybackState(Enum):
    STOPPED = auto()
    PLAYING = auto()
    PAUSED = auto()
    STEPPING = auto()


@dataclass
class AnimationController:
    """
    Controls playback speed and state for the 3D viewer.

    Attributes:
        state:       Current playback state.
        speed:       Simulation speed multiplier.
        frame_ms:    Target frame interval in milliseconds (16 ≈ 60 FPS).
    """
    state: PlaybackState = PlaybackState.STOPPED
    speed: float = 1.0
    frame_ms: int = 16      # ~60 FPS

    SPEED_OPTIONS = (0.25, 0.5, 1.0, 2.0, 4.0)

    def play(self) -> None:
        self.state = PlaybackState.PLAYING

    def pause(self) -> None:
        if self.state == PlaybackState.PLAYING:
            self.state = PlaybackState.PAUSED

    def resume(self) -> None:
        if self.state == PlaybackState.PAUSED:
            self.state = PlaybackState.PLAYING

    def stop(self) -> None:
        self.state = PlaybackState.STOPPED

    def step(self) -> None:
        self.state = PlaybackState.STEPPING

    def set_speed(self, speed: float) -> None:
        if speed in self.SPEED_OPTIONS:
            self.speed = speed

    def speed_up(self) -> None:
        idx = self.SPEED_OPTIONS.index(self.speed) if self.speed in self.SPEED_OPTIONS else 2
        if idx < len(self.SPEED_OPTIONS) - 1:
            self.speed = self.SPEED_OPTIONS[idx + 1]

    def speed_down(self) -> None:
        idx = self.SPEED_OPTIONS.index(self.speed) if self.speed in self.SPEED_OPTIONS else 2
        if idx > 0:
            self.speed = self.SPEED_OPTIONS[idx - 1]

    @property
    def is_playing(self) -> bool:
        return self.state == PlaybackState.PLAYING

    @property
    def is_paused(self) -> bool:
        return self.state == PlaybackState.PAUSED
