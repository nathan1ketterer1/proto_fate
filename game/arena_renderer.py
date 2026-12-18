"""Ursina 3D arena builder, dynamic pickups, lighting, and combat VFX particles."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ursina import AmbientLight, DirectionalLight, Entity, Sky, Vec3, color, destroy

from core.map_data import ARENA, ArenaDefinition
from game.textures import build_arena_textures


@dataclass
class _VFXItem:
    entity: Entity
    vx: float
    vy: float
    vz: float
    age: float
    lifetime: float
    expand_rate: float = 0.0


class ArenaRenderer:
    """Renders the Citadelle Aether 3D map, pickups, and ephemeral combat VFX."""

    def __init__(self, arena: ArenaDefinition = ARENA, textures: Optional[Dict[str, object]] = None) -> None:
        self.arena = arena
        self.textures = textures if textures is not None else build_arena_textures()
        self.world_root = Entity(name="ArenaRoot")
        self.pickup_entities: Dict[str, Entity] = {}
        self._vfx: List[_VFXItem] = []
        self._time = 0.0
        self._spire_crystal: Entity | None = None
        self._build_environment()

    def _tex_arg(self, key: str) -> object | None:
        return self.textures.get(key)

    def _build_environment(self) -> None:
        Sky(texture=None, color=color.rgb32(16, 22, 38))
        AmbientLight(parent=self.world_root, color=color.rgba32(145, 165, 205, 255))
        sun = DirectionalLight(parent=self.world_root, shadows=False)
        sun.look_at(Vec3(0.6, -1.0, 0.5))

        mat_map = {
            "floor": ("floor_grid", color.rgb32(190, 210, 235), 16.0),
            "wall": ("wall_panel", color.rgb32(170, 185, 210), 8.0),
            "platform": ("platform_hex", color.rgb32(205, 220, 240), 2.0),
            "ramp": ("ramp_chevron", color.rgb32(220, 220, 230), 1.0),
            "cover": ("cover_armor", color.rgb32(195, 210, 230), 1.0),
            "pillar": ("pillar_tech", color.rgb32(180, 200, 225), 1.0),
            "accent_cyan": (None, color.rgb32(0, 220, 255), 1.0),
            "accent_amber": (None, color.rgb32(255, 175, 45), 1.0),
        }

        for blk in self.arena.blocks:
            tex_key, tint, tile = mat_map.get(blk.material, (None, color.gray, 1.0))
            tex_obj = self._tex_arg(tex_key) if tex_key else None
            ent = Entity(
                parent=self.world_root,
                model="cube",
                position=(blk.cx, blk.cy, blk.cz),
                scale=(blk.sx, blk.sy, blk.sz),
                color=tint,
                texture=tex_obj,
                unlit=blk.material.startswith("accent_"),
            )
            if tex_obj is not None and tile > 1.0:
                ent.texture_scale = (tile, tile)

        # Floating central Aether Spire core
        self._spire_crystal = Entity(
            parent=self.world_root,
            model="diamond",
            color=color.rgb32(0, 235, 255),
            scale=(1.4, 2.2, 1.4),
            position=(0.0, 8.2, 0.0),
            unlit=True,
        )

        # Pickups
        for pk in self.arena.pickup_spawns:
            if pk.kind == "heal":
                ent = Entity(
                    parent=self.world_root,
                    model="cube",
                    color=color.rgb32(55, 235, 130),
                    scale=(0.65, 0.65, 0.65),
                    position=pk.pos,
                    unlit=True,
                )
            elif pk.kind == "ammo":
                ent = Entity(
                    parent=self.world_root,
                    model="cube",
                    color=color.rgb32(255, 185, 55),
                    scale=(0.68, 0.48, 0.68),
                    position=pk.pos,
                    unlit=True,
                )
            else:
                ent = Entity(
                    parent=self.world_root,
                    model="diamond",
                    color=color.rgb32(80, 230, 255),
                    scale=(0.75, 1.05, 0.75),
                    position=pk.pos,
                    unlit=True,
                )
            self.pickup_entities[pk.id] = ent

    def sync_pickups(self, pickups_payload: List[dict], dt: float) -> None:
        self._time += dt
        if self._spire_crystal is not None:
            self._spire_crystal.rotation_y += 45.0 * dt
            self._spire_crystal.y = 8.2 + math.sin(self._time * 2.0) * 0.35

        active_map = {p["id"]: bool(p["a"]) for p in pickups_payload}
        for pk in self.arena.pickup_spawns:
            ent = self.pickup_entities.get(pk.id)
            if ent is None:
                continue
            ent.enabled = active_map.get(pk.id, True)
            if ent.enabled:
                ent.rotation_y += 95.0 * dt
                ent.y = pk.pos[1] + math.sin(self._time * 3.2 + pk.pos[0]) * 0.18

    def spawn_tracer(
        self,
        start: Tuple[float, float, float],
        end: Tuple[float, float, float],
        rgb: Tuple[int, int, int] = (75, 220, 255),
    ) -> None:
        sx, sy, sz = start
        ex, ey, ez = end
        dx, dy, dz = ex - sx, ey - sy, ez - sz
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist < 0.15:
            return
        mid = ((sx + ex) * 0.5, (sy + ey) * 0.5, (sz + ez) * 0.5)
        beam = Entity(
            model="cube",
            color=color.rgb32(*rgb),
            position=mid,
            scale=(0.045, 0.045, dist),
            unlit=True,
        )
        beam.look_at(Vec3(ex, ey, ez))
        self._vfx.append(_VFXItem(beam, 0.0, 0.0, 0.0, 0.0, 0.09))

    def spawn_impact(
        self,
        pos: Tuple[float, float, float],
        rgb: Tuple[int, int, int] = (255, 200, 90),
        count: int = 5,
    ) -> None:
        for _ in range(count):
            vx = random.uniform(-4.5, 4.5)
            vy = random.uniform(1.0, 5.5)
            vz = random.uniform(-4.5, 4.5)
            spark = Entity(
                model="cube",
                color=color.rgb32(*rgb),
                position=pos,
                scale=0.11,
                unlit=True,
            )
            self._vfx.append(_VFXItem(spark, vx, vy, vz, 0.0, 0.28))

    def spawn_shockwave(
        self,
        pos: Tuple[float, float, float],
        radius: float,
        rgb: Tuple[int, int, int] = (255, 110, 45),
    ) -> None:
        ring = Entity(
            model="sphere",
            color=color.rgba32(rgb[0], rgb[1], rgb[2], 140),
            position=pos,
            scale=0.6,
            unlit=True,
        )
        self._vfx.append(_VFXItem(ring, 0.0, 0.0, 0.0, 0.0, 0.35, expand_rate=radius * 4.8))

    def update_vfx(self, dt: float) -> None:
        alive: List[_VFXItem] = []
        for item in self._vfx:
            item.age += dt
            if item.age >= item.lifetime:
                destroy(item.entity)
                continue
            item.entity.x += item.vx * dt
            item.entity.y += item.vy * dt
            item.entity.z += item.vz * dt
            if item.expand_rate > 0.0:
                item.entity.scale += Vec3(item.expand_rate * dt, item.expand_rate * dt * 0.35, item.expand_rate * dt)
            t = item.age / item.lifetime
            item.entity.alpha = max(0.0, 1.0 - t)
            alive.append(item)
        self._vfx = alive

    def destroy_all(self) -> None:
        for item in self._vfx:
            destroy(item.entity)
        self._vfx.clear()
        destroy(self.world_root)
