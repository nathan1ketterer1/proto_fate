"""Shared 3D arena definition ("Citadelle Aether") for server physics and Ursina rendering."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from core.math_utils import AABB

ARENA_HALF_SIZE = 32.0


@dataclass(frozen=True)
class VisualBlock:
    """A 3D box primitive shared between collision geometry and Ursina visuals."""

    cx: float
    cy: float
    cz: float
    sx: float
    sy: float
    sz: float
    material: str  # "floor", "wall", "platform", "ramp", "cover", "pillar", "accent_cyan", "accent_amber"
    collider: bool = True

    def to_aabb(self) -> AABB:
        return AABB.from_center(self.cx, self.cy, self.cz, self.sx, self.sy, self.sz, tag=self.material)


@dataclass(frozen=True)
class PickupSpawn:
    """Spawn definition for arena pickups."""

    id: str
    kind: str  # "heal", "ammo", "crystal"
    pos: Tuple[float, float, float]
    respawn_time: float


@dataclass(frozen=True)
class ArenaDefinition:
    """Complete immutable description of the Citadelle Aether arena."""

    name: str
    blocks: Tuple[VisualBlock, ...]
    colliders: Tuple[AABB, ...]
    player_spawns: Tuple[Tuple[float, float, float, float], ...]  # x, y, z, yaw
    enemy_patrol_points: Tuple[Tuple[float, float, float], ...]
    sentinel_spots: Tuple[Tuple[float, float, float], ...]
    boss_spawn: Tuple[float, float, float]
    pickup_spawns: Tuple[PickupSpawn, ...]


def _add_stepped_ramp(
    blocks: List[VisualBlock],
    base_x: float,
    base_z: float,
    dir_x: int,
    dir_z: int,
    width: float,
    steps: int = 4,
    total_height: float = 2.0,
    run_per_step: float = 1.4,
) -> None:
    """Build a smooth stepped ramp navigable by STEP_HEIGHT physics."""
    step_h = total_height / steps
    for i in range(steps):
        h = step_h * (i + 1)
        offset = (i + 0.5) * run_per_step
        cx = base_x + dir_x * offset
        cz = base_z + dir_z * offset
        sx = run_per_step if dir_x != 0 else width
        sz = run_per_step if dir_z != 0 else width
        blocks.append(VisualBlock(cx, h * 0.5, cz, sx, h, sz, material="ramp", collider=True))


def build_arena() -> ArenaDefinition:
    blocks: List[VisualBlock] = []
    half = ARENA_HALF_SIZE

    # Main floor
    blocks.append(VisualBlock(0.0, -0.5, 0.0, half * 2.0, 1.0, half * 2.0, material="floor", collider=True))

    # Perimeter walls + neon trim
    wall_h = 8.0
    wall_t = 2.0
    blocks.extend(
        [
            VisualBlock(0.0, wall_h * 0.5, half + wall_t * 0.5, half * 2 + wall_t * 2, wall_h, wall_t, "wall"),
            VisualBlock(0.0, wall_h * 0.5, -half - wall_t * 0.5, half * 2 + wall_t * 2, wall_h, wall_t, "wall"),
            VisualBlock(half + wall_t * 0.5, wall_h * 0.5, 0.0, wall_t, wall_h, half * 2, "wall"),
            VisualBlock(-half - wall_t * 0.5, wall_h * 0.5, 0.0, wall_t, wall_h, half * 2, "wall"),
            # Glowing top wall trims (visual only)
            VisualBlock(0.0, wall_h + 0.15, half + 0.4, half * 2, 0.25, 0.3, "accent_cyan", collider=False),
            VisualBlock(0.0, wall_h + 0.15, -half - 0.4, half * 2, 0.25, 0.3, "accent_cyan", collider=False),
            VisualBlock(half + 0.4, wall_h + 0.15, 0.0, 0.3, 0.25, half * 2, "accent_cyan", collider=False),
            VisualBlock(-half - 0.4, wall_h + 0.15, 0.0, 0.3, 0.25, half * 2, "accent_cyan", collider=False),
        ]
    )

    # Central Citadel Platform (12x12, height 2.0)
    blocks.append(VisualBlock(0.0, 1.0, 0.0, 12.0, 2.0, 12.0, "platform"))
    # Central Aether Spire column + floating crystal visual
    blocks.append(VisualBlock(0.0, 4.0, 0.0, 2.4, 4.0, 2.4, "pillar"))
    blocks.append(VisualBlock(0.0, 6.2, 0.0, 2.8, 0.35, 2.8, "accent_amber", collider=False))
    # 4 corner cover blocks on central platform
    for sx in (-4.4, 4.4):
        for sz in (-4.4, 4.4):
            blocks.append(VisualBlock(sx, 2.8, sz, 1.4, 1.6, 1.4, "cover"))

    # 4 stepped ramps leading up to the central platform (from outer edge inward)
    _add_stepped_ramp(blocks, 0.0, -11.6, 0, 1, width=4.0)
    _add_stepped_ramp(blocks, 0.0, 11.6, 0, -1, width=4.0)
    _add_stepped_ramp(blocks, -11.6, 0.0, 1, 0, width=4.0)
    _add_stepped_ramp(blocks, 11.6, 0.0, -1, 0, width=4.0)

    # 2 Elevated Side Bastions (East / West at x = +-21, z = 0)
    for sign in (-1.0, 1.0):
        bx = sign * 21.0
        blocks.append(VisualBlock(bx, 1.0, 0.0, 7.0, 2.0, 10.0, "platform"))
        blocks.append(VisualBlock(bx - sign * 2.6, 2.75, 0.0, 1.0, 1.5, 4.2, "cover"))
        blocks.append(VisualBlock(bx, 2.15, 0.0, 7.1, 0.18, 10.1, "accent_cyan", collider=False))
        _add_stepped_ramp(blocks, bx, -10.6, 0, 1, width=3.4)
        _add_stepped_ramp(blocks, bx, 10.6, 0, -1, width=3.4)

    # North & South Archways / Bunkers (z = +-21, x = 0)
    for sign in (-1.0, 1.0):
        bz = sign * 21.0
        blocks.append(VisualBlock(-4.5, 2.0, bz, 2.6, 4.0, 2.6, "pillar"))
        blocks.append(VisualBlock(4.5, 2.0, bz, 2.6, 4.0, 2.6, "pillar"))
        blocks.append(VisualBlock(0.0, 4.4, bz, 12.0, 0.9, 2.8, "platform"))
        blocks.append(VisualBlock(0.0, 4.95, bz, 12.2, 0.2, 3.0, "accent_amber", collider=False))
        blocks.append(VisualBlock(0.0, 0.9, bz - sign * 2.8, 4.4, 1.8, 1.1, "cover"))

    # Diagonal Mid-Ring Cover Walls & Tall Pillars (quadrants)
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            # L-shaped tactical cover
            blocks.append(VisualBlock(sx * 14.0, 1.1, sz * 14.0, 4.2, 2.2, 1.2, "cover"))
            blocks.append(VisualBlock(sx * 15.5, 1.1, sz * 12.5, 1.2, 2.2, 3.2, "cover"))
            # Outer corner pylon
            blocks.append(VisualBlock(sx * 23.0, 2.6, sz * 21.0, 2.4, 5.2, 2.4, "pillar"))
            blocks.append(VisualBlock(sx * 23.0, 5.3, sz * 21.0, 2.6, 0.25, 2.6, "accent_cyan", collider=False))
            # Low cover near outer lane
            blocks.append(VisualBlock(sx * 12.5, 0.8, sz * 22.5, 3.6, 1.6, 1.2, "cover"))

    colliders = tuple(b.to_aabb() for b in blocks if b.collider)

    player_spawns = (
        (-26.0, 0.1, -26.0, 45.0),
        (26.0, 0.1, 26.0, -135.0),
        (-26.0, 0.1, 26.0, 135.0),
        (26.0, 0.1, -26.0, -45.0),
        (0.0, 0.1, -27.5, 0.0),
        (0.0, 0.1, 27.5, 180.0),
        (-27.5, 0.1, 0.0, 90.0),
        (27.5, 0.1, 0.0, -90.0),
    )

    enemy_patrol_points = (
        (-13.5, 0.1, -10.0),
        (13.5, 0.1, -10.0),
        (-13.5, 0.1, 10.0),
        (13.5, 0.1, 10.0),
        (0.0, 0.1, -15.5),
        (0.0, 0.1, 15.5),
        (-18.0, 0.1, -18.0),
        (18.0, 0.1, 18.0),
    )

    sentinel_spots = (
        (-21.0, 2.1, 0.0),
        (21.0, 2.1, 0.0),
        (-4.0, 2.1, 0.0),
        (4.0, 2.1, 0.0),
    )

    boss_spawn = (0.0, 2.1, -3.5)

    pickup_spawns = (
        PickupSpawn("heal_nw", "heal", (-17.5, 0.8, -17.5), 14.0),
        PickupSpawn("heal_se", "heal", (17.5, 0.8, 17.5), 14.0),
        PickupSpawn("heal_ne", "heal", (17.5, 0.8, -17.5), 14.0),
        PickupSpawn("heal_sw", "heal", (-17.5, 0.8, 17.5), 14.0),
        PickupSpawn("ammo_w", "ammo", (-21.0, 2.8, 2.8), 12.0),
        PickupSpawn("ammo_e", "ammo", (21.0, 2.8, -2.8), 12.0),
        PickupSpawn("ammo_n", "ammo", (0.0, 0.8, 25.0), 12.0),
        PickupSpawn("ammo_s", "ammo", (0.0, 0.8, -25.0), 12.0),
        PickupSpawn("crystal_mid", "crystal", (0.0, 2.8, 4.2), 20.0),
        PickupSpawn("crystal_w", "crystal", (-11.5, 0.8, 0.0), 18.0),
        PickupSpawn("crystal_e", "crystal", (11.5, 0.8, 0.0), 18.0),
    )

    return ArenaDefinition(
        name="Citadelle Aether",
        blocks=tuple(blocks),
        colliders=colliders,
        player_spawns=player_spawns,
        enemy_patrol_points=enemy_patrol_points,
        sentinel_spots=sentinel_spots,
        boss_spawn=boss_spawn,
        pickup_spawns=pickup_spawns,
    )


ARENA = build_arena()
