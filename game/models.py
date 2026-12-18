"""Ursina 3D hierarchical character models, AI enemy models, viewmodels, and ragdoll visuals."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ursina import Entity, Text, Vec3, color

from core.config import ENEMY_ARCHETYPES, PLAYER_CLASSES, WEAPONS
from core.math_utils import clamp, lerp
from core.physics import RagdollBody


def _rgb(rgb: Tuple[int, int, int]) -> color.Color:
    return color.rgb32(rgb[0], rgb[1], rgb[2])


class CharacterRig(Entity):
    """Animated 3D humanoid rig for remote players with class armor & weapon."""

    def __init__(self, player_id: str, name: str, class_id: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.player_id = player_id
        self.class_id = class_id if class_id in PLAYER_CLASSES else "avant_garde"
        spec = PLAYER_CLASSES[self.class_id]
        c_main = _rgb(spec.primary_rgb)
        c_acc = _rgb(spec.accent_rgb)
        c_dark = color.rgb32(34, 40, 52)

        # Class silhouette width scaling
        torso_w = 0.56 if self.class_id == "mastodonte" else (0.42 if self.class_id == "eclaireur" else 0.48)
        torso_d = 0.34 if self.class_id == "mastodonte" else 0.28

        self.body_pivot = Entity(parent=self)
        self.torso = Entity(
            parent=self.body_pivot,
            model="cube",
            color=c_main,
            scale=(torso_w, 0.66, torso_d),
            position=(0, 1.12, 0),
        )
        # Chest core accent
        Entity(
            parent=self.torso,
            model="cube",
            color=c_acc,
            scale=(0.45, 0.28, 1.06),
            position=(0, 0.12, 0),
        )
        if self.class_id == "mastodonte":
            for sx in (-0.65, 0.65):
                Entity(
                    parent=self.torso,
                    model="cube",
                    color=c_acc,
                    scale=(0.35, 0.35, 1.1),
                    position=(sx, 0.38, 0),
                )

        # Head + visor
        self.head_pivot = Entity(parent=self.body_pivot, position=(0, 1.56, 0))
        self.head = Entity(
            parent=self.head_pivot,
            model="cube",
            color=c_dark,
            scale=(0.34, 0.34, 0.34),
            position=(0, 0.12, 0),
        )
        Entity(
            parent=self.head,
            model="cube",
            color=c_acc,
            scale=(0.82, 0.28, 0.22),
            position=(0, 0.08, 0.46),
        )

        # Left & Right Legs
        self.leg_l = Entity(parent=self.body_pivot, position=(-0.14, 0.78, 0))
        Entity(parent=self.leg_l, model="cube", color=c_dark, scale=(0.18, 0.76, 0.20), position=(0, -0.38, 0))
        self.leg_r = Entity(parent=self.body_pivot, position=(0.14, 0.78, 0))
        Entity(parent=self.leg_r, model="cube", color=c_dark, scale=(0.18, 0.76, 0.20), position=(0, -0.38, 0))

        # Left & Right Arms
        arm_x = torso_w * 0.5 + 0.11
        self.arm_l = Entity(parent=self.body_pivot, position=(-arm_x, 1.38, 0))
        Entity(parent=self.arm_l, model="cube", color=c_main, scale=(0.16, 0.58, 0.18), position=(0, -0.24, 0))

        self.arm_r = Entity(parent=self.body_pivot, position=(arm_x, 1.38, 0))
        Entity(parent=self.arm_r, model="cube", color=c_main, scale=(0.16, 0.58, 0.18), position=(0, -0.24, 0))

        # Held weapons attached to right hand
        ranged_spec = WEAPONS[spec.ranged_weapon]
        melee_spec = WEAPONS[spec.melee_weapon]
        self.ranged_mesh = Entity(
            parent=self.arm_r,
            model="cube",
            color=_rgb(ranged_spec.color_rgb),
            scale=(0.10, 0.14, 0.68),
            position=(0, -0.45, 0.28),
        )
        self.melee_mesh = Entity(
            parent=self.arm_r,
            model="cube",
            color=_rgb(melee_spec.color_rgb),
            scale=(0.08, 0.76, 0.14) if spec.melee_weapon == "energy_blade" else (0.24, 0.80, 0.24),
            position=(0, -0.42, 0.34),
            rotation=(45, 0, 0),
            enabled=False,
        )

        # Overhead name & HP bar
        self.label = Text(
            parent=self,
            text=name,
            position=(0, 2.22, 0),
            origin=(0, 0),
            scale=4.5,
            billboard=True,
            color=color.white,
        )
        self.hp_bg = Entity(
            parent=self,
            model="quad",
            color=color.rgba32(10, 12, 18, 190),
            scale=(0.9, 0.10),
            position=(0, 2.02, 0),
            billboard=True,
        )
        self.hp_fill = Entity(
            parent=self.hp_bg,
            model="quad",
            color=_rgb(spec.accent_rgb),
            scale=(0.96, 0.75),
            position=(0, 0, -0.01),
        )

        self._walk_phase = 0.0
        self._attack_timer = 0.0

    def update_animation(
        self,
        anim_state: str,
        active_slot: int,
        pitch: float,
        hp: float,
        max_hp: float,
        dt: float,
    ) -> None:
        self.ranged_mesh.enabled = active_slot == 0
        self.melee_mesh.enabled = active_slot == 1
        self.head_pivot.rotation_x = clamp(pitch * 0.65, -45.0, 45.0)

        ratio = clamp(hp / max(1.0, max_hp), 0.0, 1.0)
        self.hp_fill.scale_x = max(0.001, 0.96 * ratio)
        self.hp_fill.x = -(1.0 - ratio) * 0.48

        if anim_state == "attack":
            self._attack_timer = 0.22
        self._attack_timer = max(0.0, self._attack_timer - dt)

        if anim_state in ("walk", "sprint"):
            freq = 12.0 if anim_state == "sprint" else 8.2
            amp = 38.0 if anim_state == "sprint" else 26.0
            self._walk_phase += dt * freq
            swing = math.sin(self._walk_phase) * amp
            self.leg_l.rotation_x = swing
            self.leg_r.rotation_x = -swing
            self.arm_l.rotation_x = -swing * 0.7
            self.arm_r.rotation_x = swing * 0.4 - 45.0
        elif anim_state == "jump":
            self.leg_l.rotation_x = 22.0
            self.leg_r.rotation_x = -18.0
            self.arm_l.rotation_x = -35.0
            self.arm_r.rotation_x = -65.0
        else:
            self.leg_l.rotation_x = lerp(self.leg_l.rotation_x, 0.0, 10.0 * dt)
            self.leg_r.rotation_x = lerp(self.leg_r.rotation_x, 0.0, 10.0 * dt)
            self.arm_l.rotation_x = lerp(self.arm_l.rotation_x, 0.0, 10.0 * dt)
            self.arm_r.rotation_x = lerp(self.arm_r.rotation_x, -55.0 if active_slot == 0 else -15.0, 10.0 * dt)

        if self._attack_timer > 0.0:
            if active_slot == 1:
                self.arm_r.rotation_x = -110.0 + (1.0 - self._attack_timer / 0.22) * 125.0
            else:
                self.arm_r.rotation_x -= 16.0


class EnemyRig(Entity):
    """Distinct 3D animated model for each PvPvE AI enemy archetype."""

    def __init__(self, enemy_id: str, archetype_id: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.enemy_id = enemy_id
        self.archetype_id = archetype_id
        spec = ENEMY_ARCHETYPES[archetype_id]
        c_body = _rgb(spec.body_rgb)
        c_eye = _rgb(spec.eye_rgb)
        c_dark = color.rgb32(28, 30, 38)

        self.visual_root = Entity(parent=self)
        self._phase = 0.0

        if archetype_id == "drone":
            self.core = Entity(
                parent=self.visual_root,
                model="cube",
                color=c_body,
                scale=(0.62, 0.48, 0.72),
                position=(0, 0.95, 0),
            )
            Entity(parent=self.core, model="cube", color=c_eye, scale=(0.55, 0.35, 0.2), position=(0, 0.05, 0.48))
            self.wing_l = Entity(parent=self.core, model="cube", color=c_dark, scale=(0.5, 0.12, 0.8), position=(-0.65, 0.1, 0))
            self.wing_r = Entity(parent=self.core, model="cube", color=c_dark, scale=(0.5, 0.12, 0.8), position=(0.65, 0.1, 0))
        elif archetype_id == "sentinelle":
            self.core = Entity(
                parent=self.visual_root,
                model="cube",
                color=c_body,
                scale=(0.68, 0.95, 0.62),
                position=(0, 1.15, 0),
            )
            Entity(parent=self.core, model="cube", color=c_eye, scale=(0.62, 0.24, 0.2), position=(0, 0.22, 0.48))
            # Twin plasma cannons
            self.cannon_l = Entity(parent=self.core, model="cube", color=c_dark, scale=(0.2, 0.2, 0.85), position=(-0.55, 0.0, 0.35))
            self.cannon_r = Entity(parent=self.core, model="cube", color=c_dark, scale=(0.2, 0.2, 0.85), position=(0.55, 0.0, 0.35))
        else:
            # Colosse Aether boss
            self.core = Entity(
                parent=self.visual_root,
                model="cube",
                color=c_body,
                scale=(1.18, 1.12, 0.82),
                position=(0, 1.55, 0),
            )
            Entity(parent=self.core, model="cube", color=c_eye, scale=(0.48, 0.42, 0.2), position=(0, 0.05, 0.48))
            Entity(parent=self.core, model="cube", color=c_dark, scale=(0.46, 0.46, 0.46), position=(0, 0.72, 0.05))
            Entity(parent=self.core, model="cube", color=c_eye, scale=(0.38, 0.14, 0.15), position=(0, 0.74, 0.27))
            self.arm_l = Entity(parent=self.visual_root, model="cube", color=c_dark, scale=(0.34, 1.0, 0.34), position=(-0.82, 1.3, 0.1))
            self.arm_r = Entity(parent=self.visual_root, model="cube", color=c_dark, scale=(0.34, 1.0, 0.34), position=(0.82, 1.3, 0.1))
            self.leg_l = Entity(parent=self.visual_root, model="cube", color=c_dark, scale=(0.36, 0.95, 0.38), position=(-0.34, 0.48, 0))
            self.leg_r = Entity(parent=self.visual_root, model="cube", color=c_dark, scale=(0.36, 0.95, 0.38), position=(0.34, 0.48, 0))

        self.hp_bg = Entity(
            parent=self,
            model="quad",
            color=color.rgba32(10, 10, 16, 200),
            scale=(1.1 if archetype_id == "colosse" else 0.85, 0.11),
            position=(0, spec.height + 0.35, 0),
            billboard=True,
        )
        self.hp_fill = Entity(
            parent=self.hp_bg,
            model="quad",
            color=c_eye,
            scale=(0.96, 0.76),
            position=(0, 0, -0.01),
        )

    def update_visual(self, hp: float, max_hp: float, state: str, attacking: bool, dt: float) -> None:
        self._phase += dt * (7.5 if state != "patrol" else 3.5)
        ratio = clamp(hp / max(1.0, max_hp), 0.0, 1.0)
        self.hp_fill.scale_x = max(0.001, 0.96 * ratio)
        self.hp_fill.x = -(1.0 - ratio) * 0.48

        if self.archetype_id == "drone":
            self.core.y = 0.95 + math.sin(self._phase) * 0.12
            flap = math.sin(self._phase * 2.2) * 14.0
            self.wing_l.rotation_z = flap
            self.wing_r.rotation_z = -flap
            if attacking:
                self.core.rotation_x = 18.0
            else:
                self.core.rotation_x = lerp(self.core.rotation_x, 0.0, 10.0 * dt)
        elif self.archetype_id == "sentinelle":
            self.core.y = 1.15 + math.sin(self._phase * 0.8) * 0.09
            recoil = -0.15 if attacking else 0.0
            self.cannon_l.z = lerp(self.cannon_l.z, 0.35 + recoil, 12.0 * dt)
            self.cannon_r.z = lerp(self.cannon_r.z, 0.35 + recoil, 12.0 * dt)
        else:
            swing = math.sin(self._phase * 0.9) * 24.0
            self.leg_l.rotation_x = swing
            self.leg_r.rotation_x = -swing
            if attacking:
                self.arm_l.rotation_x = -75.0
                self.arm_r.rotation_x = -75.0
            else:
                self.arm_l.rotation_x = lerp(self.arm_l.rotation_x, -swing * 0.6, 8.0 * dt)
                self.arm_r.rotation_x = lerp(self.arm_r.rotation_x, swing * 0.6, 8.0 * dt)


class WeaponViewModel(Entity):
    """First-person weapon rig attached to the camera with bobbing, recoil, reload & slash."""

    def __init__(self, camera_parent, class_id: str) -> None:
        super().__init__(parent=camera_parent)
        self.class_id = class_id
        self.ranged_holder = Entity(parent=self, position=(0.38, -0.30, 0.62))
        self.melee_holder = Entity(parent=self, position=(0.42, -0.34, 0.58), enabled=False)
        self._bob_phase = 0.0
        self._recoil_z = 0.0
        self._recoil_rot = 0.0
        self._slash_timer = 0.0
        self.rebuild(class_id)

    def rebuild(self, class_id: str) -> None:
        self.class_id = class_id if class_id in PLAYER_CLASSES else "avant_garde"
        for child in list(self.ranged_holder.children):
            child.disable()
            child.parent = None
        for child in list(self.melee_holder.children):
            child.disable()
            child.parent = None

        spec = PLAYER_CLASSES[self.class_id]
        r_spec = WEAPONS[spec.ranged_weapon]
        m_spec = WEAPONS[spec.melee_weapon]
        dark = color.rgb32(34, 40, 50)

        # Ranged gun geometry
        barrel_len = 0.95 if spec.ranged_weapon == "sniper_rail" else (0.68 if spec.ranged_weapon == "assault_rifle" else 0.60)
        barrel_w = 0.14 if spec.ranged_weapon == "scatter_cannon" else 0.09
        Entity(parent=self.ranged_holder, model="cube", color=dark, scale=(barrel_w, 0.13, barrel_len))
        Entity(
            parent=self.ranged_holder,
            model="cube",
            color=_rgb(r_spec.color_rgb),
            scale=(barrel_w * 1.08, 0.045, barrel_len * 0.72),
            position=(0, 0.055, 0.05),
        )
        Entity(
            parent=self.ranged_holder,
            model="cube",
            color=dark,
            scale=(0.07, 0.16, 0.10),
            position=(0, -0.10, -0.12),
            rotation=(16, 0, 0),
        )

        # Melee weapon geometry
        if spec.melee_weapon == "kinetic_hammer":
            Entity(parent=self.melee_holder, model="cube", color=dark, scale=(0.06, 0.65, 0.06), position=(0, 0.1, 0))
            Entity(parent=self.melee_holder, model="cube", color=_rgb(m_spec.color_rgb), scale=(0.24, 0.22, 0.34), position=(0, 0.42, 0))
        else:
            Entity(parent=self.melee_holder, model="cube", color=dark, scale=(0.05, 0.18, 0.05), position=(0, -0.05, 0))
            Entity(parent=self.melee_holder, model="cube", color=_rgb(m_spec.color_rgb), scale=(0.035, 0.62, 0.09), position=(0, 0.32, 0.03))

    def trigger_recoil(self, kick: float = 0.09) -> None:
        self._recoil_z = min(0.18, self._recoil_z + kick)
        self._recoil_rot = min(14.0, self._recoil_rot + kick * 85.0)

    def trigger_slash(self) -> None:
        self._slash_timer = 0.26

    def update_viewmodel(self, active_slot: int, moving_speed: float, reloading: bool, dt: float) -> None:
        self.ranged_holder.enabled = active_slot == 0 and self._slash_timer <= 0.0
        self.melee_holder.enabled = active_slot == 1 or self._slash_timer > 0.0

        if moving_speed > 0.5:
            self._bob_phase += dt * min(14.0, 5.0 + moving_speed * 0.8)
        bob_x = math.cos(self._bob_phase * 0.5) * 0.015 if moving_speed > 0.5 else 0.0
        bob_y = abs(math.sin(self._bob_phase)) * 0.018 if moving_speed > 0.5 else 0.0

        self._recoil_z = lerp(self._recoil_z, 0.0, 14.0 * dt)
        self._recoil_rot = lerp(self._recoil_rot, 0.0, 12.0 * dt)

        reload_drop = -0.18 if reloading else 0.0
        reload_tilt = 32.0 if reloading else 0.0

        self.ranged_holder.position = (0.38 + bob_x, -0.30 - bob_y + reload_drop, 0.62 - self._recoil_z)
        self.ranged_holder.rotation = (self._recoil_rot - reload_tilt, 0, -reload_tilt * 0.5)

        if self._slash_timer > 0.0:
            self._slash_timer = max(0.0, self._slash_timer - dt)
            progress = 1.0 - (self._slash_timer / 0.26)
            self.melee_holder.position = (
                0.42 - progress * 0.52,
                -0.25 - math.sin(progress * math.pi) * 0.12,
                0.68,
            )
            self.melee_holder.rotation = (65.0, -35.0 + progress * 90.0, 40.0)
        else:
            self.melee_holder.position = (0.42 + bob_x, -0.34 - bob_y, 0.58)
            self.melee_holder.rotation = (22.0, -10.0, 12.0)


class RagdollVisual:
    """Renders a core.physics.RagdollBody's 6 simulated rigid parts in Ursina."""

    _PART_SCALES: Dict[str, Tuple[float, float, float]] = {
        "head": (0.34, 0.34, 0.34),
        "torso": (0.48, 0.62, 0.28),
        "arm_l": (0.16, 0.50, 0.16),
        "arm_r": (0.16, 0.50, 0.16),
        "leg_l": (0.18, 0.62, 0.18),
        "leg_r": (0.18, 0.62, 0.18),
    }

    def __init__(self, body: RagdollBody) -> None:
        self.body = body
        self.entities: List[Entity] = []
        c_main = _rgb(body.primary_rgb)
        c_acc = _rgb(body.accent_rgb)
        c_dark = color.rgb32(36, 40, 50)
        for part in body.parts:
            col = c_acc if part.name == "head" else (c_main if "torso" in part.name or "arm" in part.name else c_dark)
            ent = Entity(
                model="cube",
                color=col,
                scale=self._PART_SCALES.get(part.name, (0.25, 0.25, 0.25)),
                position=(part.x, part.y, part.z),
                rotation=(part.rx, part.ry, part.rz),
            )
            self.entities.append(ent)

    def sync(self) -> None:
        alpha = clamp(1.0 - max(0.0, self.body.age - (self.body.lifetime - 0.8)) / 0.8, 0.0, 1.0)
        for ent, part in zip(self.entities, self.body.parts):
            ent.position = Vec3(part.x, part.y, part.z)
            ent.rotation = Vec3(part.rx, part.ry, part.rz)
            if alpha < 0.99:
                ent.alpha = alpha

    def destroy(self) -> None:
        for ent in self.entities:
            ent.disable()
            ent.parent = None
        self.entities.clear()
