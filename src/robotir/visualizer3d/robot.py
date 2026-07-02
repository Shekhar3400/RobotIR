"""
RobotIR Articulated Robot Renderer — Version 5.1.

Renders a professional-looking articulated robot arm using the
model definitions from robot_models.py. Each link is drawn as a
thick capsule-style segment with joint spheres, using shading to
simulate metallic materials.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import tkinter as tk

from robotir.runtime.robot_state import GripperState, RobotState
from robotir.visualizer3d.robot_models import (
    RobotModelDef,
    RGBColor,
    compute_joint_positions,
    get_model,
)
from robotir.visualizer3d.scene import Camera

# Trajectory colours
TRAJECTORY_COLOR = "#00E5FF"
TRAJ_DONE = "#00BCD4"
TRAJ_FUTURE = "#334"

TCP_GLOW_RADIUS = 10
TCP_GLOW_STEPS = 4


def _hex(r: int, g: int, b: int) -> str:
    return f"#{max(0,min(255,r)):02X}{max(0,min(255,g)):02X}{max(0,min(255,b)):02X}"


def _shade(color: RGBColor, factor: float) -> str:
    return _hex(int(color.r * factor), int(color.g * factor), int(color.b * factor))


class RobotRenderer:
    """Renders the full articulated robot model."""

    def draw(
        self,
        canvas: "tk.Canvas",
        camera: Camera,
        state: RobotState,
        robot_id: str = "ur5e",
    ) -> None:
        model = get_model(robot_id)
        positions = compute_joint_positions(model, state.joint_angles)
        self._draw_shadow(canvas, camera, positions)
        self._draw_base(canvas, camera, model)
        self._draw_links(canvas, camera, model, positions)
        self._draw_gripper(canvas, camera, model, positions, state.gripper)
        self._draw_tcp_glow(canvas, camera, positions[-1], model.tcp_color)
        if state.target_pose:
            self._draw_target_marker(
                canvas, camera,
                state.target_pose.x, state.target_pose.y, state.target_pose.z,
            )

    # ------------------------------------------------------------------
    # Shadow
    # ------------------------------------------------------------------

    def _draw_shadow(self, canvas, camera, positions):
        """Draw a simple ground shadow ellipse under the robot."""
        base = positions[0]
        tcp = positions[-1]
        cx = (base[0] + tcp[0]) / 2
        cy = (base[1] + tcp[1]) / 2
        # Project shadow onto floor (z=0)
        p = camera.project(cx, cy, 0.0)
        if p:
            canvas.create_oval(
                p.x - 30, p.y - 8, p.x + 30, p.y + 8,
                fill="#0A0A18", outline="", tags="robot_shadow",
            )

    # ------------------------------------------------------------------
    # Base
    # ------------------------------------------------------------------

    def _draw_base(self, canvas, camera, model: RobotModelDef):
        cx, cy = 0.0, 0.0
        r = model.base_radius
        h = model.base_height
        col = model.base_color

        # Draw base as a cylinder (top ellipse + body)
        top_pts = []
        sides = 12
        for i in range(sides):
            angle = 2 * math.pi * i / sides
            px = cx + r * math.cos(angle)
            py = cy + r * math.sin(angle)
            pt = camera.project(px, py, h)
            if pt:
                top_pts.extend([pt.x, pt.y])

        if len(top_pts) >= 6:
            canvas.create_polygon(top_pts,
                                  fill=_shade(col, 1.1),
                                  outline=_shade(col, 1.4),
                                  width=1, tags="robot")

        # Cylinder sides — draw as vertical lines
        for i in range(0, sides, 2):
            angle = 2 * math.pi * i / sides
            px = cx + r * math.cos(angle)
            py = cy + r * math.sin(angle)
            p_top = camera.project(px, py, h)
            p_bot = camera.project(px, py, 0)
            if p_top and p_bot:
                canvas.create_line(
                    p_top.x, p_top.y, p_bot.x, p_bot.y,
                    fill=_shade(col, 0.7), width=2, tags="robot",
                )

    # ------------------------------------------------------------------
    # Links
    # ------------------------------------------------------------------

    def _draw_links(self, canvas, camera, model: RobotModelDef, positions):
        for i, link in enumerate(model.links):
            if i + 1 >= len(positions):
                break

            p0 = positions[i]
            p1 = positions[i + 1]
            pt0 = camera.project(*p0)
            pt1 = camera.project(*p1)

            if not pt0 or not pt1:
                continue

            # Link "capsule" — draw as a thick line with a highlight
            width = max(3, int(link.radius * 250))
            depth_factor = 1.0 / (0.5 + camera.depth(*p0))

            # Shadow line (slightly offset)
            canvas.create_line(
                pt0.x + 2, pt0.y + 2, pt1.x + 2, pt1.y + 2,
                fill="#111120", width=width + 2,
                capstyle="round", tags="robot",
            )

            # Main link body
            canvas.create_line(
                pt0.x, pt0.y, pt1.x, pt1.y,
                fill=_shade(link.color, 0.85),
                width=width, capstyle="round", tags="robot",
            )

            # Specular highlight (thin bright line offset toward light)
            canvas.create_line(
                pt0.x - 1, pt0.y - 1, pt1.x - 1, pt1.y - 1,
                fill=_shade(link.color, 1.4),
                width=max(1, width // 3), capstyle="round", tags="robot",
            )

            # Joint sphere at start of link
            self._draw_joint_sphere(canvas, pt0, link.joint_color,
                                    max(4, width + 2))

        # Final joint (TCP flange)
        if positions:
            pt = camera.project(*positions[-1])
            if pt:
                self._draw_joint_sphere(canvas, pt, model.flange_color, 8)

    def _draw_joint_sphere(self, canvas, pt, color: RGBColor, r: int):
        """Draw a sphere at a joint position."""
        canvas.create_oval(
            pt.x - r, pt.y - r, pt.x + r, pt.y + r,
            fill=_shade(color, 0.9),
            outline=_shade(color, 1.5),
            width=1, tags="robot",
        )
        # Specular highlight
        hs = max(1, r // 3)
        canvas.create_oval(
            pt.x - hs, pt.y - hs - hs // 2,
            pt.x + hs // 2, pt.y + hs // 2,
            fill=_shade(color, 1.8), outline="", tags="robot",
        )

    # ------------------------------------------------------------------
    # Gripper
    # ------------------------------------------------------------------

    def _draw_gripper(self, canvas, camera, model: RobotModelDef,
                      positions, gripper: GripperState):
        if not positions:
            return
        tcp = positions[-1]
        pt = camera.project(*tcp)
        if not pt:
            return

        # Gripper finger spread
        spread = 0.04 if gripper == GripperState.OPEN else 0.01
        col_body = _shade(model.flange_color, 0.9)
        col_finger = _shade(RGBColor(180, 180, 190), 0.85)

        # Flange plate
        canvas.create_oval(
            pt.x - 9, pt.y - 5, pt.x + 9, pt.y + 5,
            fill=col_body, outline="#555", width=1, tags="robot",
        )

        # Two fingers offset by spread
        for sign in (-1, +1):
            for fwd in (0.0, 0.04):
                p_tip = camera.project(
                    tcp[0] + sign * spread,
                    tcp[1],
                    tcp[2] - fwd,
                )
                if pt and p_tip:
                    canvas.create_line(
                        pt.x + sign * 8, pt.y,
                        p_tip.x + sign * 8, p_tip.y,
                        fill=col_finger, width=4,
                        capstyle="round", tags="robot",
                    )

    # ------------------------------------------------------------------
    # TCP glow
    # ------------------------------------------------------------------

    def _draw_tcp_glow(self, canvas, camera, tcp_pos, color: RGBColor):
        pt = camera.project(*tcp_pos)
        if not pt:
            return
        # Outer glow rings
        for i in range(TCP_GLOW_STEPS, 0, -1):
            r_outer = TCP_GLOW_RADIUS + i * 3
            alpha = int(60 * i / TCP_GLOW_STEPS)
            glow_col = _hex(
                min(255, color.r + 30),
                min(255, color.g + 30),
                min(255, color.b + 30),
            )
            canvas.create_oval(
                pt.x - r_outer, pt.y - r_outer,
                pt.x + r_outer, pt.y + r_outer,
                outline=glow_col, width=1, fill="", tags="robot",
            )
        # Core dot
        canvas.create_oval(
            pt.x - 6, pt.y - 6, pt.x + 6, pt.y + 6,
            fill=color.hex(), outline="white", width=1, tags="robot",
        )
        canvas.create_text(
            pt.x + 12, pt.y - 10,
            text="TCP", fill=color.hex(),
            font=("Consolas", 8, "bold"), tags="robot",
        )

    # ------------------------------------------------------------------
    # Target marker
    # ------------------------------------------------------------------

    def _draw_target_marker(self, canvas, camera, tx, ty, tz):
        pt = camera.project(tx, ty, tz)
        if pt:
            s = 7
            # Diamond shape
            pts = [pt.x, pt.y - s, pt.x + s, pt.y, pt.x, pt.y + s, pt.x - s, pt.y]
            canvas.create_polygon(pts, outline="#FFFF00", fill="",
                                  width=2, tags="robot")
            canvas.create_text(pt.x + 10, pt.y - 10,
                               text="TARGET", fill="#FFFF00",
                               font=("Consolas", 7), tags="robot")


# Re-export for v1 compatibility
def forward_kinematics(joints):
    from robotir.visualizer3d.robot_models import compute_joint_positions, UR5E_MODEL
    return compute_joint_positions(UR5E_MODEL, joints)
