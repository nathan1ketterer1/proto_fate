"""Pure-Python 3D math, vector helpers, and ray/AABB geometry utilities."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Optional, Tuple


@dataclass(frozen=True)
class AABB:
    """Axis-aligned bounding box in Ursina coordinate space (Y-up)."""

    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float
    tag: str = "solid"

    @classmethod
    def from_center(
        cls,
        cx: float,
        cy: float,
        cz: float,
        sx: float,
        sy: float,
        sz: float,
        tag: str = "solid",
    ) -> "AABB":
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        return cls(cx - hx, cy - hy, cz - hz, cx + hx, cy + hy, cz + hz, tag=tag)

    @property
    def center(self) -> Tuple[float, float, float]:
        return (
            (self.min_x + self.max_x) * 0.5,
            (self.min_y + self.max_y) * 0.5,
            (self.min_z + self.max_z) * 0.5,
        )

    @property
    def size(self) -> Tuple[float, float, float]:
        return (
            self.max_x - self.min_x,
            self.max_y - self.min_y,
            self.max_z - self.min_z,
        )

    def intersects_xz(self, x: float, z: float, radius: float) -> bool:
        return (
            x + radius > self.min_x
            and x - radius < self.max_x
            and z + radius > self.min_z
            and z - radius < self.max_z
        )

    def intersects_cylinder(self, x: float, y: float, z: float, radius: float, height: float) -> bool:
        return (
            y + height > self.min_y
            and y < self.max_y
            and self.intersects_xz(x, z, radius)
        )


def clamp(val: float, lo: float, hi: float) -> float:
    return lo if val < lo else (hi if val > hi else val)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t, 0.0, 1.0)


def normalize_angle_deg(angle: float) -> float:
    a = angle % 360.0
    if a > 180.0:
        a -= 360.0
    return a


def lerp_angle_deg(a: float, b: float, t: float) -> float:
    diff = normalize_angle_deg(b - a)
    return a + diff * clamp(t, 0.0, 1.0)


def vec_length(x: float, y: float, z: float) -> float:
    return math.sqrt(x * x + y * y + z * z)


def vec_normalize(x: float, y: float, z: float) -> Tuple[float, float, float]:
    length = vec_length(x, y, z)
    if length <= 1e-8:
        return (0.0, 0.0, 0.0)
    inv = 1.0 / length
    return (x * inv, y * inv, z * inv)


def yaw_pitch_to_dir(yaw_deg: float, pitch_deg: float) -> Tuple[float, float, float]:
    """Convert Ursina yaw (Y-axis, +Z forward at 0) and pitch (X-axis, +down) to unit direction.

    In Ursina:
    - rotation_y = 0 looks toward +Z
    - rotation_y = 90 looks toward +X
    - camera.rotation_x > 0 pitches downward, < 0 pitches upward
    """
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    cos_p = math.cos(pitch)
    dx = math.sin(yaw) * cos_p
    dy = -math.sin(pitch)
    dz = math.cos(yaw) * cos_p
    return vec_normalize(dx, dy, dz)


def dir_to_yaw_deg(dx: float, dz: float) -> float:
    return math.degrees(math.atan2(dx, dz))


def ray_aabb_intersect(
    origin: Tuple[float, float, float],
    direction: Tuple[float, float, float],
    box: AABB,
    max_dist: float,
) -> Optional[float]:
    """Return distance t in [0, max_dist] where ray hits AABB, or None."""
    ox, oy, oz = origin
    dx, dy, dz = direction

    tmin = 0.0
    tmax = max_dist

    for o, d, bmin, bmax in (
        (ox, dx, box.min_x, box.max_x),
        (oy, dy, box.min_y, box.max_y),
        (oz, dz, box.min_z, box.max_z),
    ):
        if abs(d) < 1e-8:
            if o < bmin or o > bmax:
                return None
        else:
            inv_d = 1.0 / d
            t1 = (bmin - o) * inv_d
            t2 = (bmax - o) * inv_d
            if t1 > t2:
                t1, t2 = t2, t1
            if t1 > tmin:
                tmin = t1
            if t2 < tmax:
                tmax = t2
            if tmin > tmax:
                return None
    return tmin if 0.0 <= tmin <= max_dist else None


def raycast_aabbs(
    origin: Tuple[float, float, float],
    direction: Tuple[float, float, float],
    boxes: Iterable[AABB],
    max_dist: float,
) -> Optional[Tuple[float, AABB]]:
    """Return closest (distance, AABB) hit by ray within max_dist, or None."""
    best_t: Optional[float] = None
    best_box: Optional[AABB] = None
    for box in boxes:
        t = ray_aabb_intersect(origin, direction, box, max_dist)
        if t is not None and (best_t is None or t < best_t):
            best_t = t
            best_box = box
    if best_t is None or best_box is None:
        return None
    return (best_t, best_box)


def has_line_of_sight(
    p1: Tuple[float, float, float],
    p2: Tuple[float, float, float],
    boxes: Iterable[AABB],
) -> bool:
    """Return True if segment p1->p2 is unobstructed by boxes."""
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    dz = p2[2] - p1[2]
    dist = vec_length(dx, dy, dz)
    if dist < 1e-5:
        return True
    direction = (dx / dist, dy / dist, dz / dist)
    hit = raycast_aabbs(p1, direction, boxes, dist - 0.05)
    return hit is None
