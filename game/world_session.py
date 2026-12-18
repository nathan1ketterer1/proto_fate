"""Main Ursina application controller coordinating menus, networking, 3D world, and HUD."""

from __future__ import annotations

import atexit
from pathlib import Path
from typing import Dict, List, Optional

from ursina import Vec3, application, camera, destroy, time, window

from audio.audio_manager import AudioManager
from core.config import (
    APP_TITLE,
    ENEMY_ARCHETYPES,
    GameSettings,
    PLAYER_CLASSES,
    WEAPONS,
)
from core.map_data import ARENA
from core.math_utils import clamp, lerp, lerp_angle_deg
from core.physics import RagdollBody
from game.arena_renderer import ArenaRenderer
from game.models import CharacterRig, EnemyRig, RagdollVisual, WeaponViewModel
from game.player_controller import LocalPlayerController
from network.client import GameClient
from network.server import GameServer
from ui.hud import GameHUD
from ui.menus import MenuManager


class GameApp:
    """Top-level orchestrator binding Ursina UI, networking, audio, and 3D gameplay."""

    def __init__(self, settings: GameSettings, audio_paths: Dict[str, Path], tex_paths: Dict[str, Path]) -> None:
        self.settings = settings
        self.tex_paths = tex_paths
        self.audio = AudioManager(audio_paths, settings)

        window.title = APP_TITLE
        window.fullscreen = settings.fullscreen
        window.exit_button.visible = False

        self.server: Optional[GameServer] = None
        self.client = GameClient()
        self.arena_renderer: Optional[ArenaRenderer] = None
        self.controller: Optional[LocalPlayerController] = None
        self.viewmodel: Optional[WeaponViewModel] = None

        self.remote_players: Dict[str, CharacterRig] = {}
        self.enemy_rigs: Dict[str, EnemyRig] = {}
        self.ragdolls: List[RagdollVisual] = []

        self.in_match = False
        self.paused = False
        self.match_ended = False
        self._last_reloading = False

        self.hud = GameHUD()
        self.menus = MenuManager(
            settings=self.settings,
            audio=self.audio,
            on_host_game=self._handle_host_game,
            on_join_game=self._handle_join_game,
            on_resume_game=self._resume_from_pause,
            on_leave_game=self._leave_match,
            on_restart_match=self._restart_match,
            on_quit_app=self._quit_app,
            on_settings_changed=self._apply_settings,
        )

        # Build arena backdrop right away so Main Menu sits over a live 3D Citadel view
        self.arena_renderer = ArenaRenderer(self.tex_paths, ARENA)
        self._set_menu_camera()
        self.audio.play_music("music_menu")
        atexit.register(self.shutdown)

    def _set_menu_camera(self) -> None:
        camera.fov = self.settings.fov
        camera.position = Vec3(0.0, 14.5, -27.5)
        camera.rotation = Vec3(24.0, 0.0, 0.0)

    def _apply_settings(self, settings: GameSettings) -> None:
        self.settings = settings
        self.audio.apply_settings(settings)
        if self.controller is not None:
            self.controller.apply_settings(settings.mouse_sensitivity, settings.fov)
        else:
            camera.fov = settings.fov

    def _handle_host_game(self, room_name: str, port: int, score_limit: int, duration: float) -> Optional[str]:
        self._cleanup_network_and_entities()
        try:
            srv = GameServer(
                room_name=room_name,
                port=port,
                match_duration=duration,
                score_limit=score_limit,
                arena=ARENA,
            )
            srv.start()
            self.server = srv
        except OSError as exc:
            return f"Impossible d'ouvrir le serveur (port {port}) : {exc}"

        ok = self.client.connect("127.0.0.1", srv.bound_port, self.settings.player_name, self.settings.selected_class)
        if not ok:
            self._cleanup_network_and_entities()
            return "Échec de connexion au serveur local."

        self._enter_match()
        return None

    def _handle_join_game(self, ip: str, port: int) -> Optional[str]:
        self._cleanup_network_and_entities()
        ok = self.client.connect(ip, port, self.settings.player_name, self.settings.selected_class)
        if not ok:
            reason = self.client.reject_reason or f"Aucune réponse de {ip}:{port}"
            self.client.disconnect()
            return reason

        self._enter_match()
        return None

    def _enter_match(self) -> None:
        self.in_match = True
        self.paused = False
        self.match_ended = False
        self._last_reloading = False

        self.controller = LocalPlayerController(
            class_id=self.settings.selected_class,
            sensitivity=self.settings.mouse_sensitivity,
            fov=self.settings.fov,
        )
        self.controller.set_controls_enabled(True)
        self.viewmodel = WeaponViewModel(camera, self.settings.selected_class)

        self.menus.show_overlay(False)
        self.hud.show(True)
        self.audio.play_music("music_combat")

    def _resume_from_pause(self) -> None:
        if not self.in_match:
            return
        self.paused = False
        self.menus.show_overlay(False)
        self.hud.show(True)
        if self.controller is not None:
            self.controller.set_controls_enabled(True)

    def _open_pause_menu(self) -> None:
        if not self.in_match or self.match_ended:
            return
        self.paused = True
        if self.controller is not None:
            self.controller.set_controls_enabled(False)
        self.hud.show(False)
        self.menus.show_overlay(True)
        self.menus.set_root("pause")

    def _restart_match(self) -> None:
        self.client.request_restart()
        self.match_ended = False
        self.paused = False
        self.menus.show_overlay(False)
        self.hud.show(True)
        if self.controller is not None:
            self.controller.set_controls_enabled(True)

    def _leave_match(self) -> None:
        self._cleanup_network_and_entities()
        self.in_match = False
        self.paused = False
        self.match_ended = False
        self.hud.show(False)
        self.menus.show_overlay(True)
        self.menus.set_root("main")
        self._set_menu_camera()
        self.audio.play_music("music_menu")

    def _cleanup_network_and_entities(self) -> None:
        if self.controller is not None:
            self.controller.set_controls_enabled(False)
            self.controller = None
        if self.viewmodel is not None:
            destroy(self.viewmodel)
            self.viewmodel = None

        self.client.disconnect()
        if self.server is not None:
            self.server.stop()
            self.server = None

        for rig in self.remote_players.values():
            destroy(rig)
        self.remote_players.clear()

        for erig in self.enemy_rigs.values():
            destroy(erig)
        self.enemy_rigs.clear()

        for rag in self.ragdolls:
            rag.destroy()
        self.ragdolls.clear()

    def _quit_app(self) -> None:
        self.shutdown()
        application.quit()

    def shutdown(self) -> None:
        self._cleanup_network_and_entities()
        self.audio.stop_music()

    def handle_input(self, key: str) -> None:
        if key == "escape":
            if self.in_match and not self.match_ended:
                if not self.paused:
                    self._open_pause_menu()
                elif self.menus.current_screen() == "pause":
                    self._resume_from_pause()
                else:
                    self.menus.pop()
            elif not self.in_match and len(self.menus.stack) > 1:
                self.menus.pop()
            return

        if self.in_match and not self.paused and not self.match_ended and self.controller is not None:
            self.controller.handle_scroll_or_key(key)

    def _process_events(self, events: List[dict]) -> None:
        for evt in events:
            kind = evt.get("k")
            if kind == "fire":
                pid = evt.get("pid")
                wid = evt.get("weapon", "assault_rifle")
                wspec = WEAPONS.get(wid, WEAPONS["assault_rifle"])
                origin = tuple(evt.get("o", [0, 1, 0]))
                for pt in evt.get("pts", []):
                    if self.arena_renderer is not None:
                        self.arena_renderer.spawn_tracer(origin, tuple(pt), wspec.color_rgb)
                        self.arena_renderer.spawn_impact(tuple(pt), wspec.color_rgb, count=3)

                if pid == self.client.player_id:
                    self.audio.play_sfx(wspec.sound_id, volume_scale=0.9)
                    if self.controller is not None:
                        self.controller.add_recoil(wspec.recoil_pitch, wspec.recoil_yaw)
                    if self.viewmodel is not None:
                        self.viewmodel.trigger_recoil(0.08 if wid == "assault_rifle" else 0.14)
                else:
                    self.audio.play_sfx(wspec.sound_id, volume_scale=0.45, min_interval=0.06)

            elif kind == "melee":
                pid = evt.get("pid")
                wid = evt.get("weapon", "energy_blade")
                wspec = WEAPONS.get(wid, WEAPONS["energy_blade"])
                if pid == self.client.player_id:
                    self.audio.play_sfx(wspec.sound_id, volume_scale=0.95)
                    if self.controller is not None:
                        self.controller.add_recoil(wspec.recoil_pitch, wspec.recoil_yaw)
                    if self.viewmodel is not None:
                        self.viewmodel.trigger_slash()
                else:
                    self.audio.play_sfx(wspec.sound_id, volume_scale=0.45)

            elif kind == "hit":
                attacker = evt.get("attacker")
                target = evt.get("target")
                if attacker == self.client.player_id:
                    self.hud.trigger_hitmarker(bool(evt.get("hs", False)))
                    self.audio.play_sfx("hit_marker", volume_scale=0.85, min_interval=0.03)
                if target == self.client.player_id:
                    self.hud.trigger_damage_flash()
                    self.audio.play_sfx("hit_flesh", volume_scale=0.85, min_interval=0.08)

            elif kind == "kill":
                killer_name = evt.get("killer_name", "?")
                victim_name = evt.get("victim_name", "?")
                self.hud.add_killfeed(f"{killer_name}  ->  {victim_name}")
                pos = evt.get("pos", [0, 0, 0])
                imp = evt.get("imp", [0, 0, 1])
                force = float(evt.get("force", 7.0))
                yaw = float(evt.get("yaw", 0.0))
                rgb = tuple(evt.get("rgb", [120, 160, 220]))
                accent = tuple(evt.get("accent", [0, 220, 255]))
                rag = RagdollBody.spawn(
                    x=float(pos[0]),
                    y=float(pos[1]),
                    z=float(pos[2]),
                    yaw=yaw,
                    impulse_dir=(float(imp[0]), float(imp[1]), float(imp[2])),
                    impulse_force=force,
                    primary_rgb=(int(rgb[0]), int(rgb[1]), int(rgb[2])),
                    accent_rgb=(int(accent[0]), int(accent[1]), int(accent[2])),
                    is_enemy=(evt.get("victim_kind") == "enemy"),
                )
                self.ragdolls.append(RagdollVisual(rag))
                if evt.get("victim") == self.client.player_id or evt.get("killer") == self.client.player_id:
                    self.audio.play_sfx("death", volume_scale=0.85)
                if self.arena_renderer is not None:
                    self.arena_renderer.spawn_impact((float(pos[0]), float(pos[1]) + 1.0, float(pos[2])), (255, 110, 70), count=10)

            elif kind == "ai_fire":
                origin = tuple(evt.get("o", [0, 1, 0]))
                pt = tuple(evt.get("pt", [0, 1, 0]))
                if self.arena_renderer is not None:
                    self.arena_renderer.spawn_tracer(origin, pt, (215, 75, 255))
                    self.arena_renderer.spawn_impact(pt, (215, 75, 255), count=4)
                self.audio.play_sfx("shoot_enemy", volume_scale=0.35, min_interval=0.12)

            elif kind == "ai_attack":
                origin = tuple(evt.get("o", [0, 1, 0]))
                radius = float(evt.get("r", 3.5))
                if self.arena_renderer is not None:
                    self.arena_renderer.spawn_shockwave(origin, radius)
                self.audio.play_sfx("melee_heavy", volume_scale=0.55, min_interval=0.15)

            elif kind == "pickup":
                if evt.get("pid") == self.client.player_id:
                    self.audio.play_sfx("pickup", volume_scale=0.85)

            elif kind == "reload":
                if evt.get("pid") == self.client.player_id:
                    self.audio.play_sfx("reload", volume_scale=0.8)

            elif kind == "join":
                self.hud.add_killfeed(f"+ {evt.get('name', 'Joueur')} a rejoint")

            elif kind == "leave":
                self.hud.add_killfeed(f"- {evt.get('name', 'Joueur')} a quitté")

            elif kind == "match_start":
                self.match_ended = False
                self.menus.show_overlay(False)
                self.hud.show(True)
                if self.controller is not None:
                    self.controller.set_controls_enabled(True)
                self.hud.add_killfeed("Nouvelle manche commencée !")

            elif kind == "match_end":
                self.match_ended = True
                if self.controller is not None:
                    self.controller.set_controls_enabled(False)
                self.hud.show(False)
                self.audio.play_sfx("victory", volume_scale=0.9)
                self.menus.show_end_match(
                    winner=str(evt.get("winner", "Égalité")),
                    board=list(evt.get("board", [])),
                )

    def _sync_world_entities(self, prev_snap: Optional[dict], snap: dict, alpha: float, dt: float) -> bool:
        local_alive = True
        local_reloading = False
        prev_players = {p["id"]: p for p in prev_snap.get("pl", [])} if prev_snap else {}
        seen_remote = set()

        for p in snap.get("pl", []):
            pid = p["id"]
            if pid == self.client.player_id:
                local_alive = bool(p.get("al", 1))
                local_reloading = bool(p.get("rel", 0))
                if self.controller is not None:
                    self.controller.reconcile_with_server(
                        p["x"], p["y"], p["z"], p.get("vx", 0.0), p.get("vz", 0.0), local_alive
                    )
                continue

            if not p.get("al", 1):
                if pid in self.remote_players:
                    self.remote_players[pid].enabled = False
                continue

            seen_remote.add(pid)
            rig = self.remote_players.get(pid)
            if rig is None:
                rig = CharacterRig(pid, p["n"], p["c"])
                self.remote_players[pid] = rig
            rig.enabled = True

            pp = prev_players.get(pid)
            if pp is not None:
                x = lerp(pp["x"], p["x"], alpha)
                y = lerp(pp["y"], p["y"], alpha)
                z = lerp(pp["z"], p["z"], alpha)
                yaw = lerp_angle_deg(pp["yaw"], p["yaw"], alpha)
            else:
                x, y, z, yaw = p["x"], p["y"], p["z"], p["yaw"]

            rig.position = Vec3(x, y, z)
            rig.rotation_y = yaw
            rig.update_animation(
                anim_state=p.get("an", "idle"),
                active_slot=int(p.get("slt", 0)),
                pitch=float(p.get("pit", 0.0)),
                hp=float(p.get("hp", 100.0)),
                max_hp=float(p.get("mhp", 100.0)),
                dt=dt,
            )

        for pid in list(self.remote_players.keys()):
            if pid not in seen_remote and not any(p["id"] == pid for p in snap.get("pl", [])):
                destroy(self.remote_players.pop(pid))

        # Sync AI enemies
        prev_enemies = {e["id"]: e for e in prev_snap.get("en", [])} if prev_snap else {}
        seen_enemies = set()
        for e in snap.get("en", []):
            eid = e["id"]
            seen_enemies.add(eid)
            erig = self.enemy_rigs.get(eid)
            if erig is None:
                erig = EnemyRig(eid, e["ar"])
                self.enemy_rigs[eid] = erig

            pe = prev_enemies.get(eid)
            if pe is not None:
                x = lerp(pe["x"], e["x"], alpha)
                y = lerp(pe["y"], e["y"], alpha)
                z = lerp(pe["z"], e["z"], alpha)
                yaw = lerp_angle_deg(pe["yaw"], e["yaw"], alpha)
            else:
                x, y, z, yaw = e["x"], e["y"], e["z"], e["yaw"]

            erig.position = Vec3(x, y, z)
            erig.rotation_y = yaw
            erig.update_visual(
                hp=float(e.get("hp", 50.0)),
                max_hp=float(e.get("mhp", 50.0)),
                state=e.get("st", "patrol"),
                attacking=bool(e.get("atk", 0)),
                dt=dt,
            )

        for eid in list(self.enemy_rigs.keys()):
            if eid not in seen_enemies:
                destroy(self.enemy_rigs.pop(eid))

        if self.arena_renderer is not None:
            self.arena_renderer.sync_pickups(snap.get("pk", []), dt)

        self._last_reloading = local_reloading
        return local_alive

    def update(self) -> None:
        dt = clamp(time.dt, 0.001, 0.05)

        if self.arena_renderer is not None:
            self.arena_renderer.update_vfx(dt)

        # Update active ragdolls
        active_rags: List[RagdollVisual] = []
        for rag in self.ragdolls:
            rag.body.step(dt, ARENA.colliders)
            if rag.body.expired:
                rag.destroy()
            else:
                rag.sync()
                active_rags.append(rag)
        self.ragdolls = active_rags

        if not self.in_match:
            # Gentle cinematic camera orbit behind menu
            camera.rotation_y += 4.0 * dt
            return

        if self.client.is_timed_out():
            self._leave_match()
            self.menus.push("join")
            self.menus.join_error.text = "Connexion au serveur perdue (timeout)."
            return

        self._process_events(self.client.drain_events())
        prev_snap, snap, alpha = self.client.get_snapshots()
        local_alive = True
        if snap is not None:
            local_alive = self._sync_world_entities(prev_snap, snap, alpha, dt)

        if self.controller is not None:
            self.controller.set_controls_enabled(not self.paused and not self.match_ended)
            inp = self.controller.update(local_alive, dt, audio=self.audio)
            if not self.paused and not self.match_ended:
                self.client.send_input(
                    mx=inp.mx,
                    mz=inp.mz,
                    yaw=inp.yaw,
                    pitch=inp.pitch,
                    jump=inp.jump,
                    sprint=inp.sprint,
                    fire=inp.fire,
                    melee=inp.melee,
                    reload_req=inp.reload_req,
                    slot=inp.slot,
                )
            if self.viewmodel is not None:
                self.viewmodel.enabled = local_alive and not self.match_ended
                speed = (self.controller.body.vx ** 2 + self.controller.body.vz ** 2) ** 0.5
                self.viewmodel.update_viewmodel(
                    active_slot=self.controller.active_slot,
                    moving_speed=speed,
                    reloading=self._last_reloading,
                    dt=dt,
                )

            fps_val = 1.0 / max(1e-4, time.dt)
            self.hud.update_hud(
                snapshot=snap,
                local_id=self.client.player_id,
                score_limit=self.client.score_limit,
                spread=self.controller.crosshair_spread,
                show_fps=self.settings.show_fps,
                fps_val=fps_val,
                dt=dt,
            )
