"""
RobotIR Simulation Object Library — v5.2.

Defines all pickable, placeable, and environment objects in the simulator.
Objects are lightweight data containers with a 3D position, orientation,
and visual properties. No physics engine — purely visual transforms.

Object parenting:
  When the gripper closes, the picked object's parent is set to the TCP.
  On each render frame, the object's world position = tcp_position + local_offset.
  When released, parent is cleared and the object stays at its last world position.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import tkinter as tk
from robotir.visualizer3d.scene import Camera


class ObjectType(Enum):
    CUBE = auto()
    BOX = auto()
    CYLINDER = auto()
    BOTTLE = auto()
    GEAR = auto()
    PALLET = auto()
    CONVEYOR_BOX = auto()
    INSPECTION_TARGET = auto()
    TOOL = auto()
    BIN = auto()
    WELD_SEAM = auto()


@dataclass
class SimObject:
    """A single simulation object with position, state, and visual properties."""
    obj_id: str
    obj_type: ObjectType
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    width: float = 0.08
    depth: float = 0.08
    height: float = 0.08
    color: str = "#EF5350"
    edge_color: str = "#222"
    label: str = ""
    is_attached: bool = False          # attached to TCP
    attach_offset: tuple = (0, 0, -0.04)  # offset from TCP when attached
    visible: bool = True
    state: str = "idle"                # idle / picked / placed / inspected / rejected
    inspection_result: str = ""        # PASS / FAIL

    def update_attached_position(self, tcp_x, tcp_y, tcp_z) -> None:
        if self.is_attached:
            ox, oy, oz = self.attach_offset
            self.x = tcp_x + ox
            self.y = tcp_y + oy
            self.z = tcp_z + oz

    def attach_to_tcp(self, tcp_x, tcp_y, tcp_z) -> None:
        self.is_attached = True
        self.state = "picked"
        ox = self.x - tcp_x
        oy = self.y - tcp_y
        oz = self.z - tcp_z
        self.attach_offset = (ox, oy, oz)

    def detach(self) -> None:
        self.is_attached = False
        self.state = "placed"
        self.attach_offset = (0, 0, -0.04)


def _shaded(hex_color: str, factor: float) -> str:
    r = max(0, min(255, int(int(hex_color[1:3], 16) * factor)))
    g = max(0, min(255, int(int(hex_color[3:5], 16) * factor)))
    b = max(0, min(255, int(int(hex_color[5:7], 16) * factor)))
    return f"#{r:02X}{g:02X}{b:02X}"


def _box_faces(x, y, z, w, d, h):
    """Return 6 faces (top/front/right/back/left/bottom) of a box as polygon vertex lists."""
    x0, x1 = x - w/2, x + w/2
    y0, y1 = y - d/2, y + d/2
    z0, z1 = z, z + h
    return [
        [(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)],  # top
        [(x0,y0,z0),(x1,y0,z0),(x1,y0,z1),(x0,y0,z1)],  # front
        [(x1,y0,z0),(x1,y1,z0),(x1,y1,z1),(x1,y0,z1)],  # right
        [(x0,y1,z0),(x1,y1,z0),(x1,y1,z1),(x0,y1,z1)],  # back
        [(x0,y0,z0),(x0,y1,z0),(x0,y1,z1),(x0,y0,z1)],  # left
        [(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0)],  # bottom
    ]


def _project_face(camera: Camera, face):
    pts = []
    for p in face:
        pt = camera.project(*p)
        if pt is None:
            return None
        pts.extend([pt.x, pt.y])
    return pts


FACE_SHADES = [1.0, 0.65, 0.80, 0.55, 0.70, 0.40]


class ObjectRenderer:
    """Renders all SimObjects onto the canvas."""

    def draw_all(self, canvas: "tk.Canvas", camera: Camera,
                 objects: list[SimObject]) -> None:
        # Sort back-to-front by depth
        sorted_objs = sorted(
            [o for o in objects if o.visible],
            key=lambda o: camera.depth(o.x, o.y, o.z),
            reverse=True,
        )
        for obj in sorted_objs:
            self._draw_object(canvas, camera, obj)

    def _draw_object(self, canvas: "tk.Canvas", camera: Camera,
                     obj: SimObject) -> None:
        if obj.obj_type in (ObjectType.CUBE, ObjectType.BOX,
                            ObjectType.CONVEYOR_BOX, ObjectType.INSPECTION_TARGET,
                            ObjectType.PALLET, ObjectType.BIN):
            self._draw_box(canvas, camera, obj)
        elif obj.obj_type == ObjectType.CYLINDER:
            self._draw_cylinder(canvas, camera, obj)
        elif obj.obj_type == ObjectType.WELD_SEAM:
            self._draw_weld_seam(canvas, camera, obj)
        # Draw label
        if obj.label or obj.inspection_result:
            self._draw_label(canvas, camera, obj)

    def _draw_box(self, canvas, camera, obj: SimObject) -> None:
        color = obj.color
        # Highlight attached objects
        if obj.is_attached:
            color = _shaded(color, 1.3)
        faces = _box_faces(obj.x, obj.y, obj.z,
                           obj.width, obj.depth, obj.height)
        for face, shade in zip(faces, FACE_SHADES):
            pts = _project_face(camera, face)
            if pts and len(pts) >= 6:
                fc = _shaded(color, shade)
                canvas.create_polygon(pts, fill=fc,
                                      outline=obj.edge_color, width=1,
                                      tags="objects")
        # Inspection overlay
        if obj.inspection_result == "PASS":
            self._draw_inspection_overlay(canvas, camera, obj, "#4CAF50")
        elif obj.inspection_result == "FAIL":
            self._draw_inspection_overlay(canvas, camera, obj, "#F44336")

    def _draw_cylinder(self, canvas, camera, obj: SimObject) -> None:
        r = obj.width / 2
        h = obj.height
        steps = 10
        top_pts, bot_pts = [], []
        for i in range(steps):
            angle = 2 * math.pi * i / steps
            px = obj.x + r * math.cos(angle)
            py = obj.y + r * math.sin(angle)
            tp = camera.project(px, py, obj.z + h)
            bp = camera.project(px, py, obj.z)
            if tp: top_pts.extend([tp.x, tp.y])
            if bp: bot_pts.extend([bp.x, bp.y])
        if len(top_pts) >= 6:
            canvas.create_polygon(top_pts, fill=_shaded(obj.color, 1.0),
                                  outline=obj.edge_color, width=1, tags="objects")
        # Side quads
        for i in range(steps):
            a0 = 2*math.pi*i/steps
            a1 = 2*math.pi*(i+1)/steps
            for ang, shade in [(a0, 0.65), (a1, 0.75)]:
                px = obj.x + r*math.cos(ang)
                py = obj.y + r*math.sin(ang)
                p0 = camera.project(px, py, obj.z)
                p1 = camera.project(px, py, obj.z+h)
                if p0 and p1:
                    canvas.create_line(p0.x, p0.y, p1.x, p1.y,
                                       fill=_shaded(obj.color, shade),
                                       width=2, tags="objects")

    def _draw_weld_seam(self, canvas, camera, obj: SimObject) -> None:
        # Draw as a glowing line segment
        pt = camera.project(obj.x, obj.y, obj.z)
        if pt:
            canvas.create_oval(pt.x-3, pt.y-3, pt.x+3, pt.y+3,
                               fill="#FF6F00", outline="#FFAB40",
                               tags="objects")

    def _draw_inspection_overlay(self, canvas, camera, obj: SimObject,
                                  color: str) -> None:
        # Draw a bounding box overlay around the object
        corners = [
            (obj.x - obj.width/2, obj.y - obj.depth/2, obj.z),
            (obj.x + obj.width/2, obj.y - obj.depth/2, obj.z),
            (obj.x + obj.width/2, obj.y + obj.depth/2, obj.z),
            (obj.x - obj.width/2, obj.y + obj.depth/2, obj.z),
            (obj.x - obj.width/2, obj.y - obj.depth/2, obj.z + obj.height),
            (obj.x + obj.width/2, obj.y - obj.depth/2, obj.z + obj.height),
            (obj.x + obj.width/2, obj.y + obj.depth/2, obj.z + obj.height),
            (obj.x - obj.width/2, obj.y + obj.depth/2, obj.z + obj.height),
        ]
        projected = [camera.project(*c) for c in corners]
        edges = [(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)]
        for a, b in edges:
            if projected[a] and projected[b]:
                canvas.create_line(
                    projected[a].x, projected[a].y,
                    projected[b].x, projected[b].y,
                    fill=color, width=2, dash=(4,2), tags="objects",
                )

    def _draw_label(self, canvas, camera, obj: SimObject) -> None:
        pt = camera.project(obj.x, obj.y, obj.z + obj.height + 0.03)
        if not pt:
            return
        result_colors = {"PASS": "#4CAF50", "FAIL": "#F44336"}
        text = obj.inspection_result or obj.label
        color = result_colors.get(obj.inspection_result, "#E0E0E0")
        canvas.create_text(pt.x, pt.y, text=text, fill=color,
                           font=("Consolas", 8, "bold"), tags="objects")
