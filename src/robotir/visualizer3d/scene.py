"""
RobotIR 3D Scene and Projection — Version 5.

Provides a software 3D → 2D projection using a simple perspective camera.
No external dependencies — pure Python math.

Coordinate system:
  X: right
  Y: forward (depth)
  Z: up

Camera orbits around the world origin using azimuth/elevation angles.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import NamedTuple


class Point2D(NamedTuple):
    x: float
    y: float


@dataclass
class Camera:
    """Orbital perspective camera."""
    azimuth: float = 45.0       # degrees, horizontal rotation
    elevation: float = 25.0     # degrees, vertical tilt
    distance: float = 3.0       # metres from target
    target_x: float = 0.0
    target_y: float = 0.0
    target_z: float = 0.5
    fov: float = 60.0           # field of view degrees
    near: float = 0.01
    far: float = 100.0
    viewport_w: float = 800
    viewport_h: float = 600

    def orbit(self, d_az: float, d_el: float) -> None:
        self.azimuth = (self.azimuth + d_az) % 360
        self.elevation = max(-89.0, min(89.0, self.elevation + d_el))

    def zoom(self, factor: float) -> None:
        self.distance = max(0.5, min(20.0, self.distance * factor))

    def pan(self, dx: float, dz: float) -> None:
        self.target_x += dx
        self.target_z += dz

    def eye_position(self) -> tuple[float, float, float]:
        az = math.radians(self.azimuth)
        el = math.radians(self.elevation)
        r = self.distance
        ex = self.target_x + r * math.cos(el) * math.sin(az)
        ey = self.target_y + r * math.cos(el) * math.cos(az)
        ez = self.target_z + r * math.sin(el)
        return ex, ey, ez

    def project(self, x: float, y: float, z: float) -> Point2D | None:
        """Project a world point to canvas 2D coordinates."""
        ex, ey, ez = self.eye_position()

        # Translate to camera space
        dx, dy, dz = x - ex, y - ey, z - ez

        # Camera axes
        az = math.radians(self.azimuth)
        el = math.radians(self.elevation)

        # Right vector (perpendicular to view direction, in XY plane)
        rx = math.cos(az)
        ry = -math.sin(az)
        rz = 0.0

        # Up vector
        ux = -math.sin(el) * math.sin(az)
        uy = -math.sin(el) * math.cos(az)
        uz = math.cos(el)

        # Forward vector (eye → target)
        fx = math.cos(el) * math.sin(az)
        fy = math.cos(el) * math.cos(az)
        fz = math.sin(el)

        # Dot products
        cam_x = dx * rx + dy * ry + dz * rz
        cam_y = dx * ux + dy * uy + dz * uz
        cam_z = -(dx * fx + dy * fy + dz * fz)  # depth (positive = in front)

        if cam_z < self.near:
            return None  # behind camera

        # Perspective divide
        f = 1.0 / math.tan(math.radians(self.fov / 2))
        aspect = self.viewport_w / max(self.viewport_h, 1)
        sx = (cam_x / cam_z) * f / aspect
        sy = (cam_y / cam_z) * f

        # Convert to canvas coordinates
        cx = (sx + 1) * 0.5 * self.viewport_w
        cy = (1 - (sy + 1) * 0.5) * self.viewport_h

        return Point2D(cx, cy)

    def depth(self, x: float, y: float, z: float) -> float:
        """Return depth of a world point from the camera."""
        ex, ey, ez = self.eye_position()
        return math.sqrt((x-ex)**2 + (y-ey)**2 + (z-ez)**2)


def project_segment(
    camera: Camera,
    x1: float, y1: float, z1: float,
    x2: float, y2: float, z2: float,
) -> tuple[Point2D, Point2D] | None:
    """Project a 3D line segment. Returns None if either endpoint is behind camera."""
    p1 = camera.project(x1, y1, z1)
    p2 = camera.project(x2, y2, z2)
    if p1 is None or p2 is None:
        return None
    return p1, p2
