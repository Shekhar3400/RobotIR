"""
RobotIR Visual Effects — v5.2.
Sparks for welding, inspection overlays, loop counters, variable popups.
"""
from __future__ import annotations
import math, random, time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    import tkinter as tk
from robotir.visualizer3d.scene import Camera


@dataclass
class Spark:
    x: float; y: float; z: float
    vx: float; vy: float; vz: float
    life: float = 1.0
    max_life: float = 1.0
    color: str = "#FF6F00"


@dataclass
class FloatingText:
    text: str
    x: float; y: float; z: float
    life: float = 2.0
    max_life: float = 2.0
    color: str = "#FFFFFF"


class EffectsEngine:
    """Manages and renders all transient visual effects."""

    def __init__(self) -> None:
        self._sparks: list[Spark] = []
        self._texts: list[FloatingText] = []
        self._weld_points: list[tuple] = []   # (x,y,z) completed weld spots
        self._last_tick = time.monotonic()

    def add_sparks(self, x: float, y: float, z: float, count: int = 8) -> None:
        for _ in range(count):
            angle = random.uniform(0, 2*math.pi)
            speed = random.uniform(0.05, 0.2)
            self._sparks.append(Spark(
                x=x, y=y, z=z,
                vx=speed*math.cos(angle)*0.3,
                vy=speed*math.sin(angle)*0.3,
                vz=random.uniform(0.1, 0.4),
                life=random.uniform(0.3, 0.8),
                max_life=0.8,
                color=random.choice(["#FF6F00","#FFAB40","#FFF176","#FF5722"]),
            ))

    def add_weld_point(self, x: float, y: float, z: float) -> None:
        self._weld_points.append((x, y, z))

    def add_text(self, text: str, x: float, y: float, z: float,
                 color: str = "#FFFFFF") -> None:
        self._texts.append(FloatingText(text=text, x=x, y=y, z=z, color=color))

    def clear_weld(self) -> None:
        self._weld_points.clear()

    def tick(self, speed: float = 1.0) -> None:
        now = time.monotonic()
        dt = (now - self._last_tick) * speed
        self._last_tick = now
        for s in self._sparks:
            s.x += s.vx * dt; s.y += s.vy * dt; s.z += s.vz * dt
            s.vz -= 0.5 * dt   # gravity
            s.life -= dt
        self._sparks = [s for s in self._sparks if s.life > 0]
        for t in self._texts:
            t.z += 0.02 * dt
            t.life -= dt
        self._texts = [t for t in self._texts if t.life > 0]

    def draw(self, canvas: "tk.Canvas", camera: Camera) -> None:
        # Weld seam trail
        for (x, y, z) in self._weld_points:
            pt = camera.project(x, y, z)
            if pt:
                canvas.create_oval(pt.x-2, pt.y-2, pt.x+2, pt.y+2,
                                   fill="#FF6F00", outline="", tags="effects")

        # Sparks
        for s in self._sparks:
            pt = camera.project(s.x, s.y, s.z)
            if pt:
                alpha = s.life / s.max_life
                r = max(1, int(3 * alpha))
                canvas.create_oval(pt.x-r, pt.y-r, pt.x+r, pt.y+r,
                                   fill=s.color, outline="", tags="effects")

        # Floating texts
        for t in self._texts:
            pt = camera.project(t.x, t.y, t.z)
            if pt:
                alpha_val = min(1.0, t.life / t.max_life)
                canvas.create_text(pt.x, pt.y, text=t.text,
                                   fill=t.color, font=("Consolas", 10, "bold"),
                                   tags="effects")
