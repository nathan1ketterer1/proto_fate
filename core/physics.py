"""Shared physics, collision resolution, combat hit detection, and ragdoll simulation."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

from core.config import GRAVITY, STEP_HEIGHT
from core.math_utils import AABB, clamp, ray_aabb_intersect, raycast_aabbs, vec_length, vec_normalize


@dataclass
class BodyState:
    """Kinematic state of a player or AI character."""

    x: float
    y: float
    z: float
    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0
    yaw: float = 0.0
    pitch: float = 0.0
    grounded: bool = False
    knock_vx: float = 0.0
    knock_vy: float = 0.0
    knock_vz: float = 0.0


def _collides_at(
    x: float,
    y: float,
    z: float,
    radius: float,
    height: float,
    colliders: Sequence[AABB],
) -> bool:
    for box in colliders:
        if box.intersects_cylinder(x, y, z, radius, height):
            return True
    return False


def _support_y_at(
    x: float,
    y: float,
    z: float,
    radius: float,
    height: float,
    colliders: Sequence[AABB],
) -> Optional[float]:
    """Find highest valid floor surface <= y + STEP_HEIGHT under character footprint."""
    best_top: Optional[float] = None
    for box in colliders:
        if box.intersects_xz(x, z, radius):
            if box.max_y <= y + STEP_HEIGHT + 1e-4 and box.min_y < y + height:
                if best_top is None or box.max_y > best_top:
                    best_top = box.max_y
    return best_top


def step_character_physics(
    body: BodyState,
    wish_dx: float,
    wish_dz: float,
    jump_pressed: bool,
    speed: float,
    jump_speed: float,
    radius: float,
    height: float,
    colliders: Sequence[AABB],
    dt: float,
) -> None:
    """Advance character position with sliding AABB collisions, step-up, jump, and knockback."""
    dt = clamp(dt, 0.0, 0.05)

    # Decay external knockback smoothly
    decay = math.exp(-7.5 * dt)
    body.knock_vx *= decay
    body.knock_vz *= decay
    if abs(body.knock_vx) < 0.05:
        body.knock_vx = 0.0
    if abs(body.knock_vz) < 0.05:
        body.knock_vz = 0.0

    # Normalize horizontal wish direction
    wish_len = math.hypot(wish_dx, wish_dz)
    if wish_len > 1e-6:
        nx, nz = wish_dx / wish_len, wish_dz / wish_len
    else:
        nx, nz = 0.0, 0.0

    body.vx = nx * speed + body.knock_vx
    body.vz = nz * speed + body.knock_vz

    if jump_pressed and body.grounded:
        body.vy = jump_speed
        body.grounded = False

    if body.knock_vy > 0.0:
        body.vy = max(body.vy, body.knock_vy)
        body.knock_vy = 0.0
        body.grounded = False

    body.vy -= GRAVITY * dt
    if body.vy < -38.0:
        body.vy = -38.0

    # Horizontal X move with step-up support
    target_x = body.x + body.vx * dt
    if not _collides_at(target_x, body.y + 0.02, body.z, radius, height - 0.02, colliders):
        body.x = target_x
    else:
        step_top = _support_y_at(target_x, body.y, body.z, radius, height, colliders)
        if step_top is not None and step_top - body.y <= STEP_HEIGHT:
            if not _collides_at(target_x, step_top + 0.02, body.z, radius, height - 0.02, colliders):
                body.x = target_x
                body.y = step_top
                body.vy = max(0.0, body.vy)
            else:
                body.vx = 0.0
                body.knock_vx = 0.0
        else:
            body.vx = 0.0
            body.knock_vx = 0.0

    # Horizontal Z move with step-up support
    target_z = body.z + body.vz * dt
    if not _collides_at(body.x, body.y + 0.02, target_z, radius, height - 0.02, colliders):
        body.z = target_z
    else:
        step_top = _support_y_at(body.x, body.y, target_z, radius, height, colliders)
        if step_top is not None and step_top - body.y <= STEP_HEIGHT:
            if not _collides_at(body.x, step_top + 0.02, target_z, radius, height - 0.02, colliders):
                body.z = target_z
                body.y = step_top
                body.vy = max(0.0, body.vy)
            else:
                body.vz = 0.0
                body.knock_vz = 0.0
        else:
            body.vz = 0.0
            body.knock_vz = 0.0

    # Vertical movement
    next_y = body.y + body.vy * dt
    body.grounded = False
    if body.vy <= 0.0:
        best_floor: Optional[float] = None
        for box in colliders:
            if box.intersects_xz(body.x, body.z, radius):
                if box.max_y <= body.y + 0.08 and box.max_y >= next_y - 0.02:
                    if best_floor is None or box.max_y > best_floor:
                        best_floor = box.max_y
        if best_floor is not None:
            body.y = best_floor
            body.vy = 0.0
            body.grounded = True
        else:
            body.y = next_y
    else:
        # Ceiling check
        if _collides_at(body.x, next_y, body.z, radius, height, colliders):
            body.vy = 0.0
        else:
            body.y = next_y

    # Safety floor clamp so nobody ever falls out of the world
    if body.y < -10.0:
        body.y = 0.5
        body.vy = 0.0
        body.grounded = True


def apply_knockback(
    body: BodyState,
    dir_x: float,
    dir_y: float,
    dir_z: float,
    impulse: float,
) -> None:
    """Apply directional knockback velocity impulse to a BodyState."""
    nx, ny, nz = vec_normalize(dir_x, dir_y, dir_z)
    body.knock_vx += nx * impulse
    body.knock_vz += nz * impulse
    up_boost = max(1.8, ny * impulse * 0.45 + impulse * 0.22)
    body.knock_vy = max(body.knock_vy, clamp(up_boost, 1.5, 9.5))


@dataclass(frozen=True)
class CombatTarget:
    """Target hitbox descriptor for hitscan and melee resolution."""

    entity_id: str
    kind: str  # "player" or "enemy"
    x: float
    y: float
    z: float
    radius: float
    height: float


@dataclass(frozen=True)
class CombatHit:
    """Resolved hit result."""

    target_id: Optional[str]
    target_kind: str  # "player", "enemy", "world", or "none"
    distance: float
    hit_point: Tuple[float, float, float]
    headshot: bool = False


def raycast_combat(
    origin: Tuple[float, float, float],
    direction: Tuple[float, float, float],
    max_range: float,
    shooter_id: str,
    colliders: Sequence[AABB],
    targets: Iterable[CombatTarget],
) -> CombatHit:
    """Perform server-authoritative raycast against map geometry and combat targets."""
    world_hit = raycast_aabbs(origin, direction, colliders, max_range)
    max_t = world_hit[0] if world_hit is not None else max_range

    best_t = max_t
    best_target: Optional[CombatTarget] = None
    best_headshot = False

    for target in targets:
        if target.entity_id == shooter_id:
            continue
        box = AABB(
            target.x - target.radius,
            target.y,
            target.z - target.radius,
            target.x + target.radius,
            target.y + target.height,
            target.z + target.radius,
            tag=target.kind,
        )
        t = ray_aabb_intersect(origin, direction, box, best_t)
        if t is not None and t < best_t:
            best_t = t
            best_target = target
            hit_y = origin[1] + direction[1] * t
            best_headshot = hit_y >= (target.y + target.height * 0.75)

    hit_pt = (
        origin[0] + direction[0] * best_t,
        origin[1] + direction[1] * best_t,
        origin[2] + direction[2] * best_t,
    )

    if best_target is not None:
        return CombatHit(
            target_id=best_target.entity_id,
            target_kind=best_target.kind,
            distance=best_t,
            hit_point=hit_pt,
            headshot=best_headshot,
        )
    if world_hit is not None:
        return CombatHit(
            target_id=None,
            target_kind="world",
            distance=best_t,
            hit_point=hit_pt,
        )
    return CombatHit(
        target_id=None,
        target_kind="none",
        distance=max_range,
        hit_point=hit_pt,
    )


def melee_arc_hits(
    origin: Tuple[float, float, float],
    direction: Tuple[float, float, float],
    max_range: float,
    attacker_id: str,
    colliders: Sequence[AABB],
    targets: Iterable[CombatTarget],
    min_dot: float = 0.25,
) -> List[CombatHit]:
    """Return all targets struck inside a forward melee cone unobstructed by walls."""
    hits: List[CombatHit] = []
    fx, fy, fz = vec_normalize(*direction)
    for target in targets:
        if target.entity_id == attacker_id:
            continue
        tx = target.x - origin[0]
        ty = (target.y + target.height * 0.55) - origin[1]
        tz = target.z - origin[2]
        dist = vec_length(tx, ty, tz)
        if dist > max_range + target.radius:
            continue
        if dist < 1e-5:
            dot = 1.0
            nd = (fx, fy, fz)
        else:
            nd = (tx / dist, ty / dist, tz / dist)
            dot = nd[0] * fx + nd[1] * fy + nd[2] * fz
        if dot < min_dot:
            continue
        wall = raycast_aabbs(origin, nd, colliders, max(0.1, dist - target.radius))
        if wall is not None:
            continue
        hits.append(
            CombatHit(
                target_id=target.entity_id,
                target_kind=target.kind,
                distance=dist,
                hit_point=(target.x, target.y + target.height * 0.6, target.z),
                headshot=False,
            )
        )
    return hits


@dataclass
class RagdollPart:
    """Single rigid body segment of a ragdoll."""

    name: str
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float
    rx: float
    ry: float
    rz: float
    avx: float
    avy: float
    avz: float
    half_extent: float


@dataclass
class RagdollBody:
    """Physics-driven multi-part ragdoll simulation triggered on death."""

    parts: List[RagdollPart]
    age: float = 0.0
    lifetime: float = 3.2
    primary_rgb: Tuple[int, int, int] = (120, 160, 220)
    accent_rgb: Tuple[int, int, int] = (0, 220, 255)
    is_enemy: bool = False

    @classmethod
    def spawn(
        cls,
        x: float,
        y: float,
        z: float,
        yaw: float,
        impulse_dir: Tuple[float, float, float],
        impulse_force: float,
        primary_rgb: Tuple[int, int, int],
        accent_rgb: Tuple[int, int, int],
        is_enemy: bool = False,
        seed: Optional[int] = None,
    ) -> "RagdollBody":
        rng = random.Random(seed)
        ix, iy, iz = vec_normalize(*impulse_dir)
        force = clamp(impulse_force, 3.0, 18.0)

        rad = math.radians(yaw)
        right_x = math.cos(rad)
        right_z = -math.sin(rad)

        layout = [
            ("head", 0.0, 1.62, 0.0, 0.20, 1.25),
            ("torso", 0.0, 1.12, 0.0, 0.26, 1.0),
            ("arm_l", -0.36 * right_x, 1.15, -0.36 * right_z, 0.14, 1.15),
            ("arm_r", 0.36 * right_x, 1.15, 0.36 * right_z, 0.14, 1.15),
            ("leg_l", -0.16 * right_x, 0.45, -0.16 * right_z, 0.15, 0.85),
            ("leg_r", 0.16 * right_x, 0.45, 0.16 * right_z, 0.15, 0.85),
        ]

        parts: List[RagdollPart] = []
        for name, ox, oy, oz, ext, mult in layout:
            jitter_x = rng.uniform(-1.8, 1.8)
            jitter_y = rng.uniform(1.6, 4.2)
            jitter_z = rng.uniform(-1.8, 1.8)
            parts.append(
                RagdollPart(
                    name=name,
                    x=x + ox,
                    y=y + oy,
                    z=z + oz,
                    vx=ix * force * mult + jitter_x,
                    vy=max(1.8, iy * force * 0.45 + jitter_y),
                    vz=iz * force * mult + jitter_z,
                    rx=rng.uniform(-25.0, 25.0),
                    ry=yaw + rng.uniform(-20.0, 20.0),
                    rz=rng.uniform(-25.0, 25.0),
                    avx=rng.uniform(-360.0, 360.0),
                    avy=rng.uniform(-260.0, 260.0),
                    avz=rng.uniform(-360.0, 360.0),
                    half_extent=ext,
                )
            )
        return cls(
            parts=parts,
            primary_rgb=primary_rgb,
            accent_rgb=accent_rgb,
            is_enemy=is_enemy,
        )

    @property
    def expired(self) -> bool:
        return self.age >= self.lifetime

    def step(self, dt: float, colliders: Sequence[AABB]) -> None:
        dt = clamp(dt, 0.0, 0.05)
        self.age += dt
        for p in self.parts:
            p.vy -= GRAVITY * dt
            nx = p.x + p.vx * dt
            ny = p.y + p.vy * dt
            nz = p.z + p.vz * dt

            # Bounce against floor/platform surfaces
            floor_y = 0.0
            for box in colliders:
                if box.intersects_xz(nx, nz, p.half_extent):
                    if box.max_y <= p.y + p.half_extent + 0.25 and box.max_y > floor_y:
                        floor_y = box.max_y

            min_center_y = floor_y + p.half_extent
            if ny <= min_center_y:
                ny = min_center_y
                if p.vy < -1.2:
                    p.vy = -p.vy * 0.35
                else:
                    p.vy = 0.0
                # Ground friction & spin damping
                p.vx *= max(0.0, 1.0 - 5.5 * dt)
                p.vz *= max(0.0, 1.0 - 5.5 * dt)
                p.avx *= max(0.0, 1.0 - 5.0 * dt)
                p.avy *= max(0.0, 1.0 - 5.0 * dt)
                p.avz *= max(0.0, 1.0 - 5.0 * dt)
            else:
                p.vx *= max(0.0, 1.0 - 0.6 * dt)
                p.vz *= max(0.0, 1.0 - 0.6 * dt)

            # Simple wall bounce inside arena bounds
            for limit in (31.4,):
                if nx < -limit or nx > limit:
                    nx = clamp(nx, -limit, limit)
                    p.vx = -p.vx * 0.45
                if nz < -limit or nz > limit:
                    nz = clamp(nz, -limit, limit)
                    p.vz = -p.vz * 0.45

            p.x, p.y, p.z = nx, ny, nz
            p.rx += p.avx * dt
            p.ry += p.avy * dt
            p.rz += p.avz * dt
