"""
RobotIR Industrial Scene Objects — Version 5.1.

Renders the workshop environment: floor grid, workbench, pallet,
conveyor belt, boxes, and coordinate axes — all using tkinter Canvas
2D projection.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import tkinter as tk

from robotir.visualizer3d.scene import Camera, Point2D

# ── Scene colours ──────────────────────────────────────────────────────────
FLOOR_MAJOR  = "#1E1E3A"
FLOOR_MINOR  = "#16162A"
FLOOR_BORDER = "#2A2A5A"
BENCH_COLOR  = "#3E2723"
BENCH_EDGE   = "#5D4037"
PALLET_COLOR = "#8D6E63"
PALLET_EDGE  = "#6D4C41"
CONV_COLOR   = "#37474F"
CONV_EDGE    = "#546E7A"
BOX_COLORS   = ["#EF5350", "#42A5F5", "#66BB6A", "#FFA726", "#AB47BC"]
BOX_EDGE     = "#222"
AXIS_X       = "#FF5252"
AXIS_Y       = "#69F0AE"
AXIS_Z       = "#40C4FF"
SHADOW_COLOR = "#111122"


def _project_poly(
    camera: Camera,
    points_3d: list[tuple[float, float, float]],
) -> list[float] | None:
    """Project a 3D polygon to canvas flat coords. Returns None if any point is behind camera."""
    flat: list[float] = []
    for p in points_3d:
        pt = camera.project(*p)
        if pt is None:
            return None
        flat.extend([pt.x, pt.y])
    return flat


class SceneRenderer:
    """Renders all industrial scene objects onto the canvas."""

    def draw(self, canvas: "tk.Canvas", camera: Camera) -> None:
        self._draw_floor(canvas, camera)
        self._draw_axes(canvas, camera)
        self._draw_workbench(canvas, camera)
        self._draw_pallet(canvas, camera)
        self._draw_conveyor(canvas, camera)
        self._draw_boxes(canvas, camera)

    # ------------------------------------------------------------------
    # Floor
    # ------------------------------------------------------------------

    def _draw_floor(self, canvas: "tk.Canvas", camera: Camera) -> None:
        size = 2.5
        step_minor = 0.25
        step_major = 1.0
        n = int(size / step_minor)

        for i in range(-n, n + 1):
            v = i * step_minor
            is_major = abs(round(v / step_major) - v / step_major) < 0.001
            color = FLOOR_BORDER if is_major else FLOOR_MAJOR
            width = 2 if is_major else 1

            p1 = camera.project(v, -size, 0)
            p2 = camera.project(v, size, 0)
            if p1 and p2:
                canvas.create_line(p1.x, p1.y, p2.x, p2.y,
                                   fill=color, width=width, tags="scene")

            p1 = camera.project(-size, v, 0)
            p2 = camera.project(size, v, 0)
            if p1 and p2:
                canvas.create_line(p1.x, p1.y, p2.x, p2.y,
                                   fill=color, width=width, tags="scene")

    # ------------------------------------------------------------------
    # Coordinate axes
    # ------------------------------------------------------------------

    def _draw_axes(self, canvas: "tk.Canvas", camera: Camera) -> None:
        origin = camera.project(0, 0, 0)
        if not origin:
            return
        for (ex, ey, ez, col, lbl) in [
            (0.35, 0, 0, AXIS_X, "X"),
            (0, 0.35, 0, AXIS_Y, "Y"),
            (0, 0, 0.35, AXIS_Z, "Z"),
        ]:
            pt = camera.project(ex, ey, ez)
            if pt:
                canvas.create_line(origin.x, origin.y, pt.x, pt.y,
                                   fill=col, width=3, arrow="last",
                                   arrowshape=(8, 10, 3), tags="scene")
                canvas.create_text(pt.x + 6, pt.y - 6,
                                   text=lbl, fill=col,
                                   font=("Consolas", 9, "bold"), tags="scene")

    # ------------------------------------------------------------------
    # Workbench
    # ------------------------------------------------------------------

    def _draw_workbench(self, canvas: "tk.Canvas", camera: Camera) -> None:
        # Bench at x=0.6..1.0, y=-0.5..0.2, z=0..0.8
        x0, x1 = 0.7, 1.05
        y0, y1 = -0.45, 0.25
        z0, z1 = 0.0, 0.75
        self._draw_box_shape(canvas, camera, x0, y0, z0, x1, y1, z1,
                             BENCH_COLOR, BENCH_EDGE, "scene")

    # ------------------------------------------------------------------
    # Pallet
    # ------------------------------------------------------------------

    def _draw_pallet(self, canvas: "tk.Canvas", camera: Camera) -> None:
        x0, x1 = -1.0, -0.4
        y0, y1 = -0.3, 0.3
        z0, z1 = 0.0, 0.12
        self._draw_box_shape(canvas, camera, x0, y0, z0, x1, y1, z1,
                             PALLET_COLOR, PALLET_EDGE, "scene")
        # Slats on top
        for i in range(4):
            ys = y0 + i * (y1 - y0) / 3
            p1 = camera.project(x0, ys, z1)
            p2 = camera.project(x1, ys, z1)
            if p1 and p2:
                canvas.create_line(p1.x, p1.y, p2.x, p2.y,
                                   fill=PALLET_EDGE, width=2, tags="scene")

    # ------------------------------------------------------------------
    # Conveyor belt
    # ------------------------------------------------------------------

    def _draw_conveyor(self, canvas: "tk.Canvas", camera: Camera) -> None:
        x0, x1 = -0.25, 0.25
        y0, y1 = 0.6, 1.4
        z0, z1 = 0.0, 0.65
        self._draw_box_shape(canvas, camera, x0, y0, z0, x1, y1, z1,
                             CONV_COLOR, CONV_EDGE, "scene")
        # Belt lines
        belt_top = z1 + 0.02
        for i in range(6):
            yt = y0 + i * (y1 - y0) / 5
            p1 = camera.project(x0, yt, belt_top)
            p2 = camera.project(x1, yt, belt_top)
            if p1 and p2:
                canvas.create_line(p1.x, p1.y, p2.x, p2.y,
                                   fill=CONV_EDGE, width=1, tags="scene")

    # ------------------------------------------------------------------
    # Boxes (pick targets)
    # ------------------------------------------------------------------

    def _draw_boxes(self, canvas: "tk.Canvas", camera: Camera) -> None:
        positions = [
            (-0.85, -0.15, 0.12),
            (-0.70, -0.05, 0.12),
            (-0.85, 0.10, 0.12),
        ]
        size = 0.08
        for idx, (bx, by, bz) in enumerate(positions):
            color = BOX_COLORS[idx % len(BOX_COLORS)]
            self._draw_box_shape(
                canvas, camera,
                bx, by, bz,
                bx + size, by + size, bz + size,
                color, BOX_EDGE, "scene",
            )

    # ------------------------------------------------------------------
    # Generic box helper
    # ------------------------------------------------------------------

    def _draw_box_shape(
        self,
        canvas: "tk.Canvas",
        camera: Camera,
        x0: float, y0: float, z0: float,
        x1: float, y1: float, z1: float,
        fill: str, outline: str,
        tag: str,
    ) -> None:
        """Draw a filled 3D box using visible faces."""
        depth = camera.depth((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)

        # Define 6 faces as quads (only draw the ones facing the camera)
        faces = [
            # top
            [(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)],
            # front (lower y)
            [(x0,y0,z0),(x1,y0,z0),(x1,y0,z1),(x0,y0,z1)],
            # right (higher x)
            [(x1,y0,z0),(x1,y1,z0),(x1,y1,z1),(x1,y0,z1)],
            # back
            [(x0,y1,z0),(x1,y1,z0),(x1,y1,z1),(x0,y1,z1)],
            # left
            [(x0,y0,z0),(x0,y1,z0),(x0,y1,z1),(x0,y0,z1)],
            # bottom
            [(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0)],
        ]
        # Simple shading: top brightest, sides darker
        shades = [1.0, 0.65, 0.80, 0.55, 0.70, 0.40]

        for face, shade in zip(faces, shades):
            pts = _project_poly(camera, face)
            if pts and len(pts) >= 6:
                # Apply shading by darkening the fill color
                r = int(int(fill[1:3], 16) * shade)
                g = int(int(fill[3:5], 16) * shade)
                b = int(int(fill[5:7], 16) * shade)
                r = max(0, min(255, r))
                g = max(0, min(255, g))
                b = max(0, min(255, b))
                shaded = f"#{r:02X}{g:02X}{b:02X}"
                canvas.create_polygon(pts, fill=shaded, outline=outline,
                                      width=1, tags=tag)
