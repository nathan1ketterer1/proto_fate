"""Authoritative LAN UDP game server for Aether Arena PvPvE."""

from __future__ import annotations

import math
import random
import socket
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, List, Optional, Tuple

from ai.enemy_ai import AIActionEvent, AIManager, PlayerSnapshotForAI
from core.config import (
    DEFAULT_PORT,
    DISCOVERY_PORT,
    ENEMY_ARCHETYPES,
    MATCH_DURATION_DEFAULT,
    MAX_PLAYERS,
    PLAYER_CLASSES,
    PLAYER_EYE_HEIGHT,
    PLAYER_HEIGHT,
    PLAYER_RADIUS,
    RESPAWN_DELAY,
    SCORE_CRYSTAL_PICKUP,
    SCORE_LIMIT_DEFAULT,
    SCORE_PVP_KILL,
    SNAPSHOT_INTERVAL,
    WEAPONS,
)
from core.map_data import ARENA, ArenaDefinition
from core.math_utils import clamp, raycast_aabbs, vec_length, vec_normalize, yaw_pitch_to_dir
from core.physics import (
    BodyState,
    CombatTarget,
    apply_knockback,
    melee_arc_hits,
    raycast_combat,
    step_character_physics,
)
from network.protocol import decode_packet, encode_packet, get_local_lan_ip


@dataclass
class ServerPlayer:
    """Authoritative state for a connected player."""

    player_id: str
    addr: Tuple[str, int]
    name: str
    class_id: str
    body: BodyState
    hp: float
    max_hp: float
    alive: bool = True
    respawn_timer: float = 0.0
    active_slot: int = 0  # 0 = ranged, 1 = melee
    ammo: int = 28
    reloading: bool = False
    reload_timer: float = 0.0
    fire_cooldown: float = 0.0
    melee_cooldown: float = 0.0
    score: int = 0
    kills: int = 0
    deaths: int = 0
    ai_kills: int = 0
    anim_state: str = "idle"
    attack_anim_timer: float = 0.0
    last_input_seq: int = 0
    ack_eid: int = 0
    last_seen: float = field(default_factory=time.monotonic)
    latest_input: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PickupState:
    id: str
    kind: str
    pos: Tuple[float, float, float]
    respawn_time: float
    active: bool = True
    timer: float = 0.0


class GameServer:
    """Authoritative multi-client PvPvE UDP server with LAN discovery responder."""

    def __init__(
        self,
        room_name: str = "Citadelle EPITA",
        host: str = "0.0.0.0",
        port: int = DEFAULT_PORT,
        match_duration: float = MATCH_DURATION_DEFAULT,
        score_limit: int = SCORE_LIMIT_DEFAULT,
        arena: ArenaDefinition = ARENA,
        enable_discovery: bool = True,
    ) -> None:
        self.room_name = room_name
        self.host = host
        self.port = port
        self.match_duration = match_duration
        self.score_limit = score_limit
        self.arena = arena
        self.enable_discovery = enable_discovery

        self._lock = threading.Lock()
        self._running = False
        self._sock: Optional[socket.socket] = None
        self._disc_sock: Optional[socket.socket] = None
        self._threads: List[threading.Thread] = []

        self.players: Dict[str, ServerPlayer] = {}
        self.addr_to_id: Dict[Tuple[str, int], str] = {}
        self._next_player_num = 1
        self._rng = random.Random()

        self.ai_manager = AIManager(arena=self.arena)
        self.pickups: Dict[str, PickupState] = {
            p.id: PickupState(p.id, p.kind, p.pos, p.respawn_time)
            for p in self.arena.pickup_spawns
        }

        self.match_time_left = self.match_duration
        self.match_over = False
        self.match_reset_timer = 0.0
        self.winner_name = ""

        self._next_eid = 1
        self._event_history: Deque[Dict[str, Any]] = deque(maxlen=96)
        self._tick_seq = 0

    @property
    def bound_port(self) -> int:
        if self._sock is None:
            return self.port
        return int(self._sock.getsockname()[1])

    def start(self) -> None:
        if self._running:
            return
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self._sock.settimeout(0.05)

        if self.enable_discovery:
            try:
                dsock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                dsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                if hasattr(socket, "SO_REUSEPORT"):
                    try:
                        dsock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                    except OSError:
                        pass
                dsock.bind(("0.0.0.0", DISCOVERY_PORT))
                dsock.settimeout(0.1)
                self._disc_sock = dsock
            except OSError:
                self._disc_sock = None

        self._running = True
        recv_t = threading.Thread(target=self._recv_loop, name="ServerRecv", daemon=True)
        sim_t = threading.Thread(target=self._sim_loop, name="ServerSim", daemon=True)
        self._threads = [recv_t, sim_t]
        if self._disc_sock is not None:
            disc_t = threading.Thread(target=self._discovery_loop, name="ServerDisc", daemon=True)
            self._threads.append(disc_t)
        for t in self._threads:
            t.start()

    def stop(self) -> None:
        self._running = False
        for s in (self._sock, self._disc_sock):
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
        for t in self._threads:
            t.join(timeout=0.5)
        self._threads.clear()
        self._sock = None
        self._disc_sock = None

    def _emit_event(self, event_kind: str, **data: Any) -> Dict[str, Any]:
        evt = {"eid": self._next_eid, "k": event_kind, **data}
        self._next_eid += 1
        self._event_history.append(evt)
        return evt

    def _spawn_point_for_index(self, idx: int) -> Tuple[float, float, float, float]:
        spawns = self.arena.player_spawns
        return spawns[idx % len(spawns)]

    def _spawn_player(self, player: ServerPlayer) -> None:
        sp = self._spawn_point_for_index(self._rng.randint(0, len(self.arena.player_spawns) - 1))
        cls_spec = PLAYER_CLASSES[player.class_id]
        ranged_spec = WEAPONS[cls_spec.ranged_weapon]
        player.body = BodyState(x=sp[0], y=sp[1], z=sp[2], yaw=sp[3], pitch=0.0, grounded=True)
        player.hp = cls_spec.max_hp
        player.max_hp = cls_spec.max_hp
        player.alive = True
        player.respawn_timer = 0.0
        player.ammo = ranged_spec.mag_size
        player.reloading = False
        player.reload_timer = 0.0
        player.fire_cooldown = 0.15
        player.melee_cooldown = 0.15
        player.anim_state = "idle"

    def _reset_match(self) -> None:
        self.match_time_left = self.match_duration
        self.match_over = False
        self.match_reset_timer = 0.0
        self.winner_name = ""
        self.ai_manager.populate_initial_wave()
        for pk in self.pickups.values():
            pk.active = True
            pk.timer = 0.0
        for idx, p in enumerate(self.players.values()):
            p.score = 0
            p.kills = 0
            p.deaths = 0
            p.ai_kills = 0
            sp = self._spawn_point_for_index(idx)
            self._spawn_player(p)
            p.body.x, p.body.y, p.body.z, p.body.yaw = sp
        self._emit_event("match_start", duration=self.match_duration)

    def _discovery_loop(self) -> None:
        assert self._disc_sock is not None
        lan_ip = get_local_lan_ip()
        while self._running:
            try:
                data, addr = self._disc_sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            pkt = decode_packet(data)
            if pkt and pkt.get("t") == "DISCOVER":
                with self._lock:
                    player_count = len(self.players)
                offer = encode_packet(
                    {
                        "t": "OFFER",
                        "room": self.room_name,
                        "ip": lan_ip,
                        "port": self.bound_port,
                        "players": player_count,
                        "max_players": MAX_PLAYERS,
                        "map": self.arena.name,
                    }
                )
                try:
                    self._disc_sock.sendto(offer, addr)
                except OSError:
                    pass

    def _recv_loop(self) -> None:
        assert self._sock is not None
        while self._running:
            try:
                data, addr = self._sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            pkt = decode_packet(data)
            if not pkt:
                continue
            ptype = pkt.get("t")
            with self._lock:
                if ptype == "HELLO":
                    self._handle_hello(addr, pkt)
                elif ptype == "INPUT":
                    self._handle_input(addr, pkt)
                elif ptype == "BYE":
                    self._handle_bye(addr)
                elif ptype == "PING":
                    self._send_to(addr, {"t": "PONG", "ts": pkt.get("ts", 0.0)})
                elif ptype == "RESTART":
                    if self.match_over:
                        self._reset_match()

    def _send_to(self, addr: Tuple[str, int], payload: Dict[str, Any]) -> None:
        if self._sock is None:
            return
        try:
            self._sock.sendto(encode_packet(payload), addr)
        except OSError:
            pass

    def _handle_hello(self, addr: Tuple[str, int], pkt: Dict[str, Any]) -> None:
        existing_id = self.addr_to_id.get(addr)
        if existing_id and existing_id in self.players:
            player = self.players[existing_id]
            player.last_seen = time.monotonic()
            self._send_to(
                addr,
                {
                    "t": "WELCOME",
                    "pid": player.player_id,
                    "room": self.room_name,
                    "map": self.arena.name,
                    "score_limit": self.score_limit,
                },
            )
            return

        if len(self.players) >= MAX_PLAYERS:
            self._send_to(addr, {"t": "REJECT", "reason": "Serveur complet (8/8 joueurs)"})
            return

        pid = f"p{self._next_player_num}"
        self._next_player_num += 1
        raw_name = str(pkt.get("name", f"Pilote {self._next_player_num}"))
        clean_name = "".join(ch for ch in raw_name if ch.isprintable()).strip()[:16] or "Pilote"
        class_id = str(pkt.get("class_id", "avant_garde"))
        if class_id not in PLAYER_CLASSES:
            class_id = "avant_garde"

        cls_spec = PLAYER_CLASSES[class_id]
        sp = self._spawn_point_for_index(len(self.players))
        player = ServerPlayer(
            player_id=pid,
            addr=addr,
            name=clean_name,
            class_id=class_id,
            body=BodyState(x=sp[0], y=sp[1], z=sp[2], yaw=sp[3], grounded=True),
            hp=cls_spec.max_hp,
            max_hp=cls_spec.max_hp,
            ammo=WEAPONS[cls_spec.ranged_weapon].mag_size,
        )
        self.players[pid] = player
        self.addr_to_id[addr] = pid
        self._emit_event("join", pid=pid, name=clean_name, class_id=class_id)
        self._send_to(
            addr,
            {
                "t": "WELCOME",
                "pid": pid,
                "room": self.room_name,
                "map": self.arena.name,
                "score_limit": self.score_limit,
            },
        )

    def _handle_input(self, addr: Tuple[str, int], pkt: Dict[str, Any]) -> None:
        pid = self.addr_to_id.get(addr)
        if not pid or pid not in self.players:
            return
        p = self.players[pid]
        p.last_seen = time.monotonic()
        seq = int(pkt.get("seq", 0))
        if seq >= p.last_input_seq:
            p.last_input_seq = seq
            p.latest_input = pkt
        ack_eid = int(pkt.get("ack", 0))
        if ack_eid > p.ack_eid:
            p.ack_eid = ack_eid

    def _handle_bye(self, addr: Tuple[str, int]) -> None:
        pid = self.addr_to_id.pop(addr, None)
        if pid and pid in self.players:
            name = self.players[pid].name
            del self.players[pid]
            self._emit_event("leave", pid=pid, name=name)

    def _sim_loop(self) -> None:
        last_t = time.monotonic()
        while self._running:
            now = time.monotonic()
            elapsed = now - last_t
            if elapsed < SNAPSHOT_INTERVAL:
                time.sleep(max(0.001, SNAPSHOT_INTERVAL - elapsed))
                continue
            dt = clamp(elapsed, 0.001, 0.05)
            last_t = now
            with self._lock:
                self._step_simulation(now, dt)
                self._broadcast_snapshots()

    def _collect_combat_targets(self) -> List[CombatTarget]:
        targets: List[CombatTarget] = []
        for p in self.players.values():
            if p.alive:
                targets.append(
                    CombatTarget(
                        entity_id=p.player_id,
                        kind="player",
                        x=p.body.x,
                        y=p.body.y,
                        z=p.body.z,
                        radius=PLAYER_RADIUS,
                        height=PLAYER_HEIGHT,
                    )
                )
        for e in self.ai_manager.enemies.values():
            if e.alive:
                targets.append(
                    CombatTarget(
                        entity_id=e.enemy_id,
                        kind="enemy",
                        x=e.body.x,
                        y=e.body.y,
                        z=e.body.z,
                        radius=e.spec.radius,
                        height=e.spec.height,
                    )
                )
        return targets

    def _damage_player(
        self,
        victim: ServerPlayer,
        damage: float,
        attacker_id: str,
        attacker_name: str,
        weapon_id: str,
        knock_dir: Tuple[float, float, float],
        knock_impulse: float,
        headshot: bool = False,
    ) -> None:
        if not victim.alive:
            return
        victim.hp -= damage
        apply_knockback(victim.body, knock_dir[0], knock_dir[1], knock_dir[2], knock_impulse)
        self._emit_event(
            "hit",
            target=victim.player_id,
            target_kind="player",
            attacker=attacker_id,
            dmg=round(damage, 1),
            hs=headshot,
        )
        if victim.hp <= 0.0:
            victim.hp = 0.0
            victim.alive = False
            victim.respawn_timer = RESPAWN_DELAY
            victim.deaths += 1
            victim.anim_state = "dead"
            killer_player = self.players.get(attacker_id)
            if killer_player is not None and killer_player.player_id != victim.player_id:
                killer_player.kills += 1
                killer_player.score += SCORE_PVP_KILL
            cls_spec = PLAYER_CLASSES[victim.class_id]
            self._emit_event(
                "kill",
                victim=victim.player_id,
                victim_name=victim.name,
                victim_kind="player",
                killer=attacker_id,
                killer_name=attacker_name,
                weapon=weapon_id,
                pos=[round(victim.body.x, 2), round(victim.body.y, 2), round(victim.body.z, 2)],
                yaw=round(victim.body.yaw, 1),
                imp=[round(knock_dir[0], 2), round(knock_dir[1], 2), round(knock_dir[2], 2)],
                force=round(knock_impulse, 1),
                rgb=list(cls_spec.primary_rgb),
                accent=list(cls_spec.accent_rgb),
            )

    def _perform_ranged_attack(self, player: ServerPlayer, weapon_id: str) -> None:
        spec = WEAPONS[weapon_id]
        player.fire_cooldown = spec.fire_rate
        player.ammo -= 1
        player.attack_anim_timer = 0.16

        eye = (player.body.x, player.body.y + PLAYER_EYE_HEIGHT, player.body.z)
        base_dir = yaw_pitch_to_dir(player.body.yaw, player.body.pitch)
        targets = self._collect_combat_targets()

        spread_rad = math.radians(spec.spread_deg)
        end_points: List[List[float]] = []

        for _ in range(spec.pellets):
            dx = base_dir[0] + self._rng.uniform(-spread_rad, spread_rad)
            dy = base_dir[1] + self._rng.uniform(-spread_rad, spread_rad) * 0.7
            dz = base_dir[2] + self._rng.uniform(-spread_rad, spread_rad)
            ray_dir = vec_normalize(dx, dy, dz)

            hit = raycast_combat(
                origin=eye,
                direction=ray_dir,
                max_range=spec.range,
                shooter_id=player.player_id,
                colliders=self.arena.colliders,
                targets=targets,
            )
            end_points.append([round(v, 2) for v in hit.hit_point])

            if hit.target_kind == "player" and hit.target_id in self.players:
                dmg = spec.damage * (spec.headshot_mult if hit.headshot else 1.0)
                self._damage_player(
                    victim=self.players[hit.target_id],
                    damage=dmg,
                    attacker_id=player.player_id,
                    attacker_name=player.name,
                    weapon_id=weapon_id,
                    knock_dir=ray_dir,
                    knock_impulse=spec.knockback,
                    headshot=hit.headshot,
                )
            elif hit.target_kind == "enemy" and hit.target_id is not None:
                dmg = spec.damage * (spec.headshot_mult if hit.headshot else 1.0)
                enemy_before = self.ai_manager.enemies.get(hit.target_id)
                killed, reward = self.ai_manager.register_damage(
                    hit.target_id, player.player_id, dmg, ray_dir, spec.knockback
                )
                self._emit_event(
                    "hit",
                    target=hit.target_id,
                    target_kind="enemy",
                    attacker=player.player_id,
                    dmg=round(dmg, 1),
                    hs=hit.headshot,
                )
                if killed and enemy_before is not None:
                    player.ai_kills += 1
                    player.score += reward
                    espec = ENEMY_ARCHETYPES[enemy_before.archetype_id]
                    self._emit_event(
                        "kill",
                        victim=hit.target_id,
                        victim_name=espec.name,
                        victim_kind="enemy",
                        killer=player.player_id,
                        killer_name=player.name,
                        weapon=weapon_id,
                        pos=[round(enemy_before.body.x, 2), round(enemy_before.body.y, 2), round(enemy_before.body.z, 2)],
                        yaw=round(enemy_before.body.yaw, 1),
                        imp=[round(ray_dir[0], 2), round(ray_dir[1], 2), round(ray_dir[2], 2)],
                        force=round(spec.knockback, 1),
                        rgb=list(espec.body_rgb),
                        accent=list(espec.eye_rgb),
                    )

        self._emit_event(
            "fire",
            pid=player.player_id,
            weapon=weapon_id,
            o=[round(eye[0], 2), round(eye[1], 2), round(eye[2], 2)],
            pts=end_points,
        )

    def _perform_melee_attack(self, player: ServerPlayer, weapon_id: str) -> None:
        spec = WEAPONS[weapon_id]
        player.melee_cooldown = spec.fire_rate
        player.attack_anim_timer = 0.28

        eye = (player.body.x, player.body.y + PLAYER_EYE_HEIGHT * 0.9, player.body.z)
        look_dir = yaw_pitch_to_dir(player.body.yaw, player.body.pitch)
        targets = self._collect_combat_targets()
        hits = melee_arc_hits(
            origin=eye,
            direction=look_dir,
            max_range=spec.range,
            attacker_id=player.player_id,
            colliders=self.arena.colliders,
            targets=targets,
        )
        for hit in hits:
            if hit.target_kind == "player" and hit.target_id in self.players:
                self._damage_player(
                    victim=self.players[hit.target_id],
                    damage=spec.damage,
                    attacker_id=player.player_id,
                    attacker_name=player.name,
                    weapon_id=weapon_id,
                    knock_dir=look_dir,
                    knock_impulse=spec.knockback,
                )
            elif hit.target_kind == "enemy" and hit.target_id is not None:
                enemy_before = self.ai_manager.enemies.get(hit.target_id)
                killed, reward = self.ai_manager.register_damage(
                    hit.target_id, player.player_id, spec.damage, look_dir, spec.knockback
                )
                self._emit_event(
                    "hit",
                    target=hit.target_id,
                    target_kind="enemy",
                    attacker=player.player_id,
                    dmg=round(spec.damage, 1),
                    hs=False,
                )
                if killed and enemy_before is not None:
                    player.ai_kills += 1
                    player.score += reward
                    espec = ENEMY_ARCHETYPES[enemy_before.archetype_id]
                    self._emit_event(
                        "kill",
                        victim=hit.target_id,
                        victim_name=espec.name,
                        victim_kind="enemy",
                        killer=player.player_id,
                        killer_name=player.name,
                        weapon=weapon_id,
                        pos=[round(enemy_before.body.x, 2), round(enemy_before.body.y, 2), round(enemy_before.body.z, 2)],
                        yaw=round(enemy_before.body.yaw, 1),
                        imp=[round(look_dir[0], 2), round(look_dir[1], 2), round(look_dir[2], 2)],
                        force=round(spec.knockback, 1),
                        rgb=list(espec.body_rgb),
                        accent=list(espec.eye_rgb),
                    )

        self._emit_event(
            "melee",
            pid=player.player_id,
            weapon=weapon_id,
            o=[round(eye[0], 2), round(eye[1], 2), round(eye[2], 2)],
            d=[round(look_dir[0], 2), round(look_dir[1], 2), round(look_dir[2], 2)],
        )

    def _resolve_ai_events(self, ai_events: List[AIActionEvent]) -> None:
        for evt in ai_events:
            espec = ENEMY_ARCHETYPES[evt.archetype]
            if evt.kind == "ranged_shot":
                targets = [
                    CombatTarget(
                        entity_id=p.player_id,
                        kind="player",
                        x=p.body.x,
                        y=p.body.y,
                        z=p.body.z,
                        radius=PLAYER_RADIUS,
                        height=PLAYER_HEIGHT,
                    )
                    for p in self.players.values()
                    if p.alive
                ]
                hit = raycast_combat(
                    origin=evt.origin,
                    direction=evt.direction,
                    max_range=espec.attack_range + 4.0,
                    shooter_id=evt.enemy_id,
                    colliders=self.arena.colliders,
                    targets=targets,
                )
                self._emit_event(
                    "ai_fire",
                    eid_src=evt.enemy_id,
                    arch=evt.archetype,
                    o=[round(v, 2) for v in evt.origin],
                    pt=[round(v, 2) for v in hit.hit_point],
                )
                if hit.target_kind == "player" and hit.target_id in self.players:
                    self._damage_player(
                        victim=self.players[hit.target_id],
                        damage=evt.damage,
                        attacker_id=evt.enemy_id,
                        attacker_name=espec.name,
                        weapon_id="ai_plasma",
                        knock_dir=evt.direction,
                        knock_impulse=evt.knockback,
                    )
            elif evt.kind == "melee_strike":
                self._emit_event(
                    "ai_attack",
                    eid_src=evt.enemy_id,
                    arch=evt.archetype,
                    o=[round(v, 2) for v in evt.origin],
                    r=espec.attack_range,
                )
                if evt.target_id and evt.target_id in self.players:
                    victim = self.players[evt.target_id]
                    if victim.alive:
                        dist = vec_length(
                            victim.body.x - evt.origin[0],
                            (victim.body.y + 1.0) - evt.origin[1],
                            victim.body.z - evt.origin[2],
                        )
                        if dist <= espec.attack_range + 0.9:
                            self._damage_player(
                                victim=victim,
                                damage=evt.damage,
                                attacker_id=evt.enemy_id,
                                attacker_name=espec.name,
                                weapon_id="ai_claw",
                                knock_dir=evt.direction,
                                knock_impulse=evt.knockback,
                            )
            elif evt.kind == "shockwave":
                self._emit_event(
                    "ai_attack",
                    eid_src=evt.enemy_id,
                    arch=evt.archetype,
                    o=[round(v, 2) for v in evt.origin],
                    r=evt.aoe_radius,
                )
                for victim in list(self.players.values()):
                    if not victim.alive:
                        continue
                    dx = victim.body.x - evt.origin[0]
                    dy = (victim.body.y + 0.9) - evt.origin[1]
                    dz = victim.body.z - evt.origin[2]
                    dist = vec_length(dx, dy, dz)
                    if dist <= evt.aoe_radius:
                        kdir = vec_normalize(dx, 0.35, dz)
                        self._damage_player(
                            victim=victim,
                            damage=evt.damage,
                            attacker_id=evt.enemy_id,
                            attacker_name=espec.name,
                            weapon_id="ai_shockwave",
                            knock_dir=kdir,
                            knock_impulse=evt.knockback,
                        )

    def _step_simulation(self, now: float, dt: float) -> None:
        self._tick_seq += 1

        # Timeout disconnected clients (10s silence)
        for pid in list(self.players.keys()):
            if now - self.players[pid].last_seen > 10.0:
                p = self.players.pop(pid)
                self.addr_to_id.pop(p.addr, None)
                self._emit_event("leave", pid=pid, name=p.name)

        if self.match_over:
            self.match_reset_timer -= dt
            if self.match_reset_timer <= 0.0:
                self._reset_match()
            return

        self.match_time_left = max(0.0, self.match_time_left - dt)

        # Update players
        for p in list(self.players.values()):
            if not p.alive:
                p.respawn_timer -= dt
                if p.respawn_timer <= 0.0:
                    self._spawn_player(p)
                continue

            cls_spec = PLAYER_CLASSES[p.class_id]
            ranged_spec = WEAPONS[cls_spec.ranged_weapon]
            p.fire_cooldown = max(0.0, p.fire_cooldown - dt)
            p.melee_cooldown = max(0.0, p.melee_cooldown - dt)
            p.attack_anim_timer = max(0.0, p.attack_anim_timer - dt)

            if p.reloading:
                p.reload_timer -= dt
                if p.reload_timer <= 0.0:
                    p.reloading = False
                    p.ammo = ranged_spec.mag_size

            inp = p.latest_input
            move_x = clamp(float(inp.get("mx", 0.0)), -1.0, 1.0)
            move_z = clamp(float(inp.get("mz", 0.0)), -1.0, 1.0)
            p.body.yaw = float(inp.get("yaw", p.body.yaw))
            p.body.pitch = clamp(float(inp.get("pitch", p.body.pitch)), -86.0, 86.0)
            jump = bool(inp.get("jmp", False))
            sprint = bool(inp.get("spr", False)) and move_z > 0.1
            fire = bool(inp.get("fir", False))
            melee = bool(inp.get("mel", False))
            reload_req = bool(inp.get("rel", False))
            req_slot = int(inp.get("slt", -1))

            if req_slot in (0, 1) and req_slot != p.active_slot:
                p.active_slot = req_slot
                p.reloading = False

            # Convert local move (mx=right, mz=forward) to world XZ using yaw
            yaw_rad = math.radians(p.body.yaw)
            fwd_x, fwd_z = math.sin(yaw_rad), math.cos(yaw_rad)
            right_x, right_z = math.cos(yaw_rad), -math.sin(yaw_rad)
            wish_dx = fwd_x * move_z + right_x * move_x
            wish_dz = fwd_z * move_z + right_z * move_x

            speed = cls_spec.move_speed * (cls_spec.sprint_mult if sprint else 1.0)
            step_character_physics(
                body=p.body,
                wish_dx=wish_dx,
                wish_dz=wish_dz,
                jump_pressed=jump,
                speed=speed,
                jump_speed=cls_spec.jump_speed,
                radius=PLAYER_RADIUS,
                height=PLAYER_HEIGHT,
                colliders=self.arena.colliders,
                dt=dt,
            )

            # Reload logic
            if reload_req and not p.reloading and p.ammo < ranged_spec.mag_size:
                p.reloading = True
                p.reload_timer = ranged_spec.reload_time
                self._emit_event("reload", pid=p.player_id)

            # Combat actions
            if melee and p.melee_cooldown <= 0.0:
                self._perform_melee_attack(p, cls_spec.melee_weapon)
            elif fire:
                if p.active_slot == 1:
                    if p.melee_cooldown <= 0.0:
                        self._perform_melee_attack(p, cls_spec.melee_weapon)
                else:
                    if p.ammo <= 0 and not p.reloading:
                        p.reloading = True
                        p.reload_timer = ranged_spec.reload_time
                        self._emit_event("reload", pid=p.player_id)
                    elif not p.reloading and p.fire_cooldown <= 0.0:
                        self._perform_ranged_attack(p, cls_spec.ranged_weapon)

            # Determine animation state
            horiz_speed = math.hypot(p.body.vx, p.body.vz)
            if p.attack_anim_timer > 0.0:
                p.anim_state = "attack"
            elif not p.body.grounded:
                p.anim_state = "jump"
            elif horiz_speed > cls_spec.move_speed * 1.08:
                p.anim_state = "sprint"
            elif horiz_speed > 0.6:
                p.anim_state = "walk"
            else:
                p.anim_state = "idle"

        # Update pickups
        for pk in self.pickups.values():
            if not pk.active:
                pk.timer -= dt
                if pk.timer <= 0.0:
                    pk.active = True
                continue
            for p in self.players.values():
                if not p.alive:
                    continue
                dist = vec_length(
                    p.body.x - pk.pos[0],
                    (p.body.y + 0.9) - pk.pos[1],
                    p.body.z - pk.pos[2],
                )
                if dist <= 1.75:
                    consumed = False
                    if pk.kind == "heal" and p.hp < p.max_hp:
                        p.hp = min(p.max_hp, p.hp + 45.0)
                        consumed = True
                    elif pk.kind == "ammo":
                        max_ammo = WEAPONS[PLAYER_CLASSES[p.class_id].ranged_weapon].mag_size
                        if p.ammo < max_ammo or p.reloading:
                            p.ammo = max_ammo
                            p.reloading = False
                            consumed = True
                    elif pk.kind == "crystal":
                        p.score += SCORE_CRYSTAL_PICKUP
                        consumed = True
                    if consumed:
                        pk.active = False
                        pk.timer = pk.respawn_time
                        self._emit_event("pickup", pid=p.player_id, kind=pk.kind, pk_id=pk.id)
                        break

        # Step AI enemies
        ai_players = [
            PlayerSnapshotForAI(
                player_id=p.player_id,
                x=p.body.x,
                y=p.body.y,
                z=p.body.z,
                vx=p.body.vx,
                vz=p.body.vz,
                alive=p.alive,
            )
            for p in self.players.values()
        ]
        ai_events = self.ai_manager.step(dt, ai_players)
        self._resolve_ai_events(ai_events)

        # Check win condition
        top_player: Optional[ServerPlayer] = None
        for p in self.players.values():
            if top_player is None or p.score > top_player.score:
                top_player = p
        if (top_player and top_player.score >= self.score_limit) or self.match_time_left <= 0.0:
            self.match_over = True
            self.match_reset_timer = 10.0
            self.winner_name = top_player.name if top_player else "Égalité"
            board = sorted(
                [
                    {
                        "pid": p.player_id,
                        "name": p.name,
                        "score": p.score,
                        "kills": p.kills,
                        "ai": p.ai_kills,
                        "deaths": p.deaths,
                    }
                    for p in self.players.values()
                ],
                key=lambda r: r["score"],
                reverse=True,
            )
            self._emit_event("match_end", winner=self.winner_name, board=board)

    def _broadcast_snapshots(self) -> None:
        if not self.players:
            return
        players_payload = [
            {
                "id": p.player_id,
                "n": p.name,
                "c": p.class_id,
                "x": round(p.body.x, 2),
                "y": round(p.body.y, 2),
                "z": round(p.body.z, 2),
                "vx": round(p.body.vx, 2),
                "vz": round(p.body.vz, 2),
                "yaw": round(p.body.yaw, 1),
                "pit": round(p.body.pitch, 1),
                "hp": round(p.hp, 1),
                "mhp": round(p.max_hp, 1),
                "al": 1 if p.alive else 0,
                "rt": round(p.respawn_timer, 1),
                "slt": p.active_slot,
                "am": p.ammo,
                "rel": 1 if p.reloading else 0,
                "sc": p.score,
                "k": p.kills,
                "d": p.deaths,
                "ak": p.ai_kills,
                "an": p.anim_state,
            }
            for p in self.players.values()
        ]
        enemies_payload = [
            {
                "id": e.enemy_id,
                "ar": e.archetype_id,
                "x": round(e.body.x, 2),
                "y": round(e.body.y, 2),
                "z": round(e.body.z, 2),
                "yaw": round(e.body.yaw, 1),
                "hp": round(e.hp, 1),
                "mhp": round(e.max_hp, 1),
                "st": e.state,
                "atk": 1 if e.attack_anim_timer > 0.0 else 0,
            }
            for e in self.ai_manager.enemies.values()
            if e.alive
        ]
        pickups_payload = [
            {"id": pk.id, "k": pk.kind, "a": 1 if pk.active else 0}
            for pk in self.pickups.values()
        ]

        base_snapshot = {
            "t": "SNAPSHOT",
            "tick": self._tick_seq,
            "mt": round(self.match_time_left, 1),
            "mo": 1 if self.match_over else 0,
            "win": self.winner_name,
            "pl": players_payload,
            "en": enemies_payload,
            "pk": pickups_payload,
        }

        for p in self.players.values():
            unacked = [evt for evt in self._event_history if evt["eid"] > p.ack_eid][-16:]
            pkt = dict(base_snapshot)
            pkt["ack_seq"] = p.last_input_seq
            pkt["ev"] = unacked
            self._send_to(p.addr, pkt)
