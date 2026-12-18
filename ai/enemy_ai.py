"""PvPvE AI enemy controller with FSM, threat tracking, LOS checks, and obstacle avoidance."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from core.config import ENEMY_ARCHETYPES, EnemyArchetype
from core.map_data import ARENA, ArenaDefinition
from core.math_utils import (
    AABB,
    dir_to_yaw_deg,
    has_line_of_sight,
    lerp_angle_deg,
    raycast_aabbs,
    vec_length,
    vec_normalize,
)
from core.physics import BodyState, apply_knockback, step_character_physics


@dataclass(frozen=True)
class PlayerSnapshotForAI:
    """Minimal player view consumed by the AI manager."""

    player_id: str
    x: float
    y: float
    z: float
    vx: float
    vz: float
    alive: bool


@dataclass(frozen=True)
class AIActionEvent:
    """Action emitted by an AI enemy for server combat resolution & client VFX."""

    kind: str  # "ranged_shot", "melee_strike", "shockwave"
    enemy_id: str
    archetype: str
    origin: Tuple[float, float, float]
    direction: Tuple[float, float, float]
    target_id: Optional[str]
    damage: float
    knockback: float
    aoe_radius: float = 0.0


@dataclass
class EnemyEntity:
    """Runtime state of an AI enemy."""

    enemy_id: str
    archetype_id: str
    body: BodyState
    hp: float
    max_hp: float
    state: str = "patrol"
    target_id: Optional[str] = None
    threat: Dict[str, float] = field(default_factory=dict)
    patrol_index: int = 0
    strafe_sign: float = 1.0
    strafe_timer: float = 2.0
    attack_cooldown: float = 0.5
    attack_anim_timer: float = 0.0
    last_hit_by: Optional[str] = None
    alive: bool = True

    @property
    def spec(self) -> EnemyArchetype:
        return ENEMY_ARCHETYPES[self.archetype_id]


class AIManager:
    """Manages PvPvE waves, respawns, target selection, steering, and attacks."""

    def __init__(self, arena: ArenaDefinition = ARENA, seed: int = 42) -> None:
        self.arena = arena
        self.rng = random.Random(seed)
        self.enemies: Dict[str, EnemyEntity] = {}
        self._next_id = 1
        self._drone_respawn_timers: List[float] = []
        self._sentinel_respawn_timers: List[float] = []
        self._boss_respawn_timer: Optional[float] = None
        self.target_drones = 4
        self.target_sentinels = 2
        self.populate_initial_wave()

    def populate_initial_wave(self) -> None:
        self.enemies.clear()
        self._drone_respawn_timers.clear()
        self._sentinel_respawn_timers.clear()
        self._boss_respawn_timer = None
        for i in range(self.target_drones):
            self._spawn_enemy("drone", slot=i)
        for i in range(self.target_sentinels):
            self._spawn_enemy("sentinelle", slot=i)
        self._spawn_enemy("colosse", slot=0)

    def _spawn_enemy(self, archetype_id: str, slot: int = 0) -> EnemyEntity:
        spec = ENEMY_ARCHETYPES[archetype_id]
        eid = f"ai_{archetype_id}_{self._next_id}"
        self._next_id += 1

        if archetype_id == "drone":
            pts = self.arena.enemy_patrol_points
            sx, sy, sz = pts[slot % len(pts)]
            patrol_idx = (slot + 1) % len(pts)
        elif archetype_id == "sentinelle":
            pts = self.arena.sentinel_spots
            sx, sy, sz = pts[slot % len(pts)]
            patrol_idx = slot % len(self.arena.enemy_patrol_points)
        else:
            sx, sy, sz = self.arena.boss_spawn
            patrol_idx = 0

        body = BodyState(
            x=sx,
            y=sy,
            z=sz,
            yaw=self.rng.uniform(-180.0, 180.0),
            grounded=True,
        )
        enemy = EnemyEntity(
            enemy_id=eid,
            archetype_id=archetype_id,
            body=body,
            hp=spec.max_hp,
            max_hp=spec.max_hp,
            patrol_index=patrol_idx,
            strafe_sign=1.0 if self.rng.random() > 0.5 else -1.0,
        )
        self.enemies[eid] = enemy
        return enemy

    def register_damage(
        self,
        enemy_id: str,
        attacker_id: str,
        damage: float,
        knock_dir: Tuple[float, float, float],
        knock_impulse: float,
    ) -> Tuple[bool, int]:
        """Apply damage and threat to an enemy. Returns (killed, score_reward)."""
        enemy = self.enemies.get(enemy_id)
        if enemy is None or not enemy.alive:
            return (False, 0)

        enemy.hp -= damage
        enemy.last_hit_by = attacker_id
        enemy.threat[attacker_id] = enemy.threat.get(attacker_id, 0.0) + damage * 1.3
        enemy.target_id = attacker_id
        apply_knockback(enemy.body, knock_dir[0], knock_dir[1], knock_dir[2], knock_impulse * 0.75)

        if enemy.hp <= 0.0:
            enemy.hp = 0.0
            enemy.alive = False
            reward = enemy.spec.score_reward
            del self.enemies[enemy_id]
            if enemy.archetype_id == "drone":
                self._drone_respawn_timers.append(8.0)
            elif enemy.archetype_id == "sentinelle":
                self._sentinel_respawn_timers.append(12.0)
            else:
                self._boss_respawn_timer = 24.0
            return (True, reward)
        return (False, 0)

    def _select_target(
        self,
        enemy: EnemyEntity,
        players: Sequence[PlayerSnapshotForAI],
    ) -> Optional[Tuple[PlayerSnapshotForAI, float, bool]]:
        spec = enemy.spec
        eye_y = enemy.body.y + spec.height * 0.78
        best_score = float("inf")
        best_tuple: Optional[Tuple[PlayerSnapshotForAI, float, bool]] = None

        for p in players:
            if not p.alive:
                continue
            dx = p.x - enemy.body.x
            dy = (p.y + 1.2) - eye_y
            dz = p.z - enemy.body.z
            dist = vec_length(dx, dy, dz)
            if dist > spec.detect_range:
                continue
            los = has_line_of_sight(
                (enemy.body.x, eye_y, enemy.body.z),
                (p.x, p.y + 1.2, p.z),
                self.arena.colliders,
            )
            if not los and dist > 9.0 and enemy.threat.get(p.player_id, 0.0) <= 0.0:
                continue
            threat_bonus = min(14.0, enemy.threat.get(p.player_id, 0.0) * 0.12)
            los_penalty = 0.0 if los else 6.0
            score = dist - threat_bonus + los_penalty
            if score < best_score:
                best_score = score
                best_tuple = (p, dist, los)

        return best_tuple

    def _steer_with_avoidance(
        self,
        enemy: EnemyEntity,
        desired_dx: float,
        desired_dz: float,
    ) -> Tuple[float, float, bool]:
        """Use 3-ray whisker feelers to avoid walls and obstacles cleanly."""
        nx, _, nz = vec_normalize(desired_dx, 0.0, desired_dz)
        if nx == 0.0 and nz == 0.0:
            return (0.0, 0.0, False)

        origin = (enemy.body.x, enemy.body.y + 0.75, enemy.body.z)
        probe_dist = enemy.spec.radius + 1.55
        colliders = self.arena.colliders

        def probe(angle_offset_deg: float) -> float:
            rad = math.radians(angle_offset_deg)
            ca, sa = math.cos(rad), math.sin(rad)
            rx = nx * ca - nz * sa
            rz = nx * sa + nz * ca
            hit = raycast_aabbs(origin, (rx, 0.0, rz), colliders, probe_dist)
            return hit[0] if hit is not None else probe_dist

        front = probe(0.0)
        if front >= probe_dist * 0.92:
            return (nx, nz, False)

        left = probe(-38.0)
        right = probe(38.0)
        steer_angle = -48.0 if left > right else 48.0
        if max(left, right) < enemy.spec.radius + 0.7:
            steer_angle = -110.0 if left >= right else 110.0

        rad = math.radians(steer_angle)
        ca, sa = math.cos(rad), math.sin(rad)
        sx = nx * ca - nz * sa
        sz = nx * sa + nz * ca
        need_jump = front < enemy.spec.radius + 0.85 and enemy.body.grounded
        return (sx, sz, need_jump)

    def _update_respawns(self, dt: float) -> None:
        remaining_drones: List[float] = []
        for t in self._drone_respawn_timers:
            t -= dt
            if t <= 0.0:
                self._spawn_enemy("drone", slot=self.rng.randint(0, 7))
            else:
                remaining_drones.append(t)
        self._drone_respawn_timers = remaining_drones

        remaining_sentinels: List[float] = []
        for t in self._sentinel_respawn_timers:
            t -= dt
            if t <= 0.0:
                self._spawn_enemy("sentinelle", slot=self.rng.randint(0, 3))
            else:
                remaining_sentinels.append(t)
        self._sentinel_respawn_timers = remaining_sentinels

        if self._boss_respawn_timer is not None:
            self._boss_respawn_timer -= dt
            if self._boss_respawn_timer <= 0.0:
                self._boss_respawn_timer = None
                self._spawn_enemy("colosse", slot=0)

    def step(self, dt: float, players: Sequence[PlayerSnapshotForAI]) -> List[AIActionEvent]:
        """Advance all AI entities by dt seconds and emit combat events."""
        self._update_respawns(dt)
        events: List[AIActionEvent] = []

        for enemy in list(self.enemies.values()):
            if not enemy.alive:
                continue
            spec = enemy.spec
            enemy.attack_cooldown = max(0.0, enemy.attack_cooldown - dt)
            enemy.attack_anim_timer = max(0.0, enemy.attack_anim_timer - dt)
            enemy.strafe_timer -= dt
            if enemy.strafe_timer <= 0.0:
                enemy.strafe_sign *= -1.0
                enemy.strafe_timer = self.rng.uniform(1.4, 2.8)

            # Decay old threat slowly
            for pid in list(enemy.threat.keys()):
                enemy.threat[pid] *= max(0.0, 1.0 - 0.12 * dt)
                if enemy.threat[pid] < 1.0:
                    del enemy.threat[pid]

            target_info = self._select_target(enemy, players)
            wish_dx, wish_dz = 0.0, 0.0
            speed = spec.move_speed
            want_jump = False

            if target_info is None:
                # Patrol behavior
                enemy.state = "patrol"
                enemy.target_id = None
                pts = self.arena.enemy_patrol_points
                px, _, pz = pts[enemy.patrol_index % len(pts)]
                to_x = px - enemy.body.x
                to_z = pz - enemy.body.z
                if math.hypot(to_x, to_z) < 2.2:
                    enemy.patrol_index = (enemy.patrol_index + 1) % len(pts)
                    px, _, pz = pts[enemy.patrol_index]
                    to_x = px - enemy.body.x
                    to_z = pz - enemy.body.z
                wish_dx, wish_dz, want_jump = self._steer_with_avoidance(enemy, to_x, to_z)
                speed = spec.move_speed * 0.6
                if abs(wish_dx) + abs(wish_dz) > 0.01:
                    desired_yaw = dir_to_yaw_deg(wish_dx, wish_dz)
                    enemy.body.yaw = lerp_angle_deg(enemy.body.yaw, desired_yaw, 8.0 * dt)
            else:
                target, dist, los = target_info
                enemy.target_id = target.player_id
                to_x = target.x - enemy.body.x
                to_z = target.z - enemy.body.z
                desired_yaw = dir_to_yaw_deg(to_x, to_z)
                enemy.body.yaw = lerp_angle_deg(enemy.body.yaw, desired_yaw, 12.0 * dt)

                if spec.attack_type == "ranged":
                    # Sentinelle: kite & strafe at optimal combat distance
                    if not los or dist > spec.attack_range * 0.88:
                        enemy.state = "chase"
                        move_x, move_z = to_x, to_z
                    elif dist < 8.0:
                        enemy.state = "strafe"
                        # Backpedal + strafe
                        move_x = -to_x * 0.7 - to_z * enemy.strafe_sign * 0.8
                        move_z = -to_z * 0.7 + to_x * enemy.strafe_sign * 0.8
                    else:
                        enemy.state = "strafe"
                        move_x = -to_z * enemy.strafe_sign
                        move_z = to_x * enemy.strafe_sign
                        speed = spec.move_speed * 0.82
                    wish_dx, wish_dz, want_jump = self._steer_with_avoidance(enemy, move_x, move_z)

                    if los and dist <= spec.attack_range and enemy.attack_cooldown <= 0.0:
                        enemy.state = "attack"
                        enemy.attack_cooldown = spec.attack_cooldown
                        enemy.attack_anim_timer = 0.25
                        eye_origin = (enemy.body.x, enemy.body.y + spec.height * 0.78, enemy.body.z)
                        lead_t = min(0.35, dist / 45.0)
                        aim_x = target.x + target.vx * lead_t - eye_origin[0]
                        aim_y = (target.y + 1.25) - eye_origin[1]
                        aim_z = target.z + target.vz * lead_t - eye_origin[2]
                        # Slight spread so players can dodge by strafing
                        aim_x += self.rng.uniform(-0.55, 0.55)
                        aim_y += self.rng.uniform(-0.25, 0.25)
                        aim_z += self.rng.uniform(-0.55, 0.55)
                        aim_dir = vec_normalize(aim_x, aim_y, aim_z)
                        events.append(
                            AIActionEvent(
                                kind="ranged_shot",
                                enemy_id=enemy.enemy_id,
                                archetype=enemy.archetype_id,
                                origin=eye_origin,
                                direction=aim_dir,
                                target_id=target.player_id,
                                damage=spec.damage,
                                knockback=spec.knockback,
                            )
                        )

                elif spec.attack_type == "melee":
                    # Drone: aggressive pursuit + dash lunge
                    enemy.state = "chase"
                    wish_dx, wish_dz, want_jump = self._steer_with_avoidance(enemy, to_x, to_z)
                    if dist <= spec.attack_range and los and enemy.attack_cooldown <= 0.0:
                        enemy.state = "attack"
                        enemy.attack_cooldown = spec.attack_cooldown
                        enemy.attack_anim_timer = 0.28
                        origin = (enemy.body.x, enemy.body.y + spec.height * 0.65, enemy.body.z)
                        hit_dir = vec_normalize(to_x, (target.y + 1.0) - origin[1], to_z)
                        events.append(
                            AIActionEvent(
                                kind="melee_strike",
                                enemy_id=enemy.enemy_id,
                                archetype=enemy.archetype_id,
                                origin=origin,
                                direction=hit_dir,
                                target_id=target.player_id,
                                damage=spec.damage,
                                knockback=spec.knockback,
                            )
                        )

                else:
                    # Colosse: heavy pursuit + AoE shockwave slam
                    enemy.state = "chase"
                    wish_dx, wish_dz, want_jump = self._steer_with_avoidance(enemy, to_x, to_z)
                    if dist <= spec.attack_range and enemy.attack_cooldown <= 0.0:
                        enemy.state = "attack"
                        enemy.attack_cooldown = spec.attack_cooldown
                        enemy.attack_anim_timer = 0.45
                        origin = (enemy.body.x, enemy.body.y + 0.8, enemy.body.z)
                        events.append(
                            AIActionEvent(
                                kind="shockwave",
                                enemy_id=enemy.enemy_id,
                                archetype=enemy.archetype_id,
                                origin=origin,
                                direction=(0.0, 0.0, 1.0),
                                target_id=target.player_id,
                                damage=spec.damage,
                                knockback=spec.knockback,
                                aoe_radius=spec.attack_range + 1.2,
                            )
                        )

            step_character_physics(
                body=enemy.body,
                wish_dx=wish_dx,
                wish_dz=wish_dz,
                jump_pressed=want_jump,
                speed=speed,
                jump_speed=7.8,
                radius=spec.radius,
                height=spec.height,
                colliders=self.arena.colliders,
                dt=dt,
            )

        return events
