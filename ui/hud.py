"""In-game HUD: dynamic crosshair, HP/ammo, radar minimap, killfeed, and scoreboard."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ursina import Entity, Text, camera, color, held_keys

from core.config import PLAYER_CLASSES, WEAPONS
from core.map_data import ARENA_HALF_SIZE
from core.math_utils import clamp


class GameHUD:
    """Renders crisp tactical HUD elements over the active 3D viewport."""

    def __init__(self) -> None:
        self.root = Entity(parent=camera.ui, enabled=False)

        # Crosshair (4 dynamic bars + hitmarker X)
        self.crosshair_bars: List[Entity] = [
            Entity(parent=self.root, model="quad", color=color.rgba32(235, 250, 255, 220), scale=(0.016, 0.0025)),
            Entity(parent=self.root, model="quad", color=color.rgba32(235, 250, 255, 220), scale=(0.016, 0.0025)),
            Entity(parent=self.root, model="quad", color=color.rgba32(235, 250, 255, 220), scale=(0.0025, 0.016)),
            Entity(parent=self.root, model="quad", color=color.rgba32(235, 250, 255, 220), scale=(0.0025, 0.016)),
        ]
        self.hitmarker = Text(
            parent=self.root,
            text="X",
            origin=(0, 0),
            position=(0, 0, -0.02),
            scale=1.35,
            color=color.rgb32(255, 75, 75),
            enabled=False,
        )
        self._hitmarker_timer = 0.0

        # Damage vignette flash
        self.damage_flash = Entity(
            parent=self.root,
            model="quad",
            color=color.rgba32(230, 35, 35, 0),
            scale=(2.2, 1.2),
            z=0.1,
        )
        self._damage_alpha = 0.0

        # Bottom-left: Class & HP bar
        self.hp_panel = Entity(
            parent=self.root,
            model="quad",
            color=color.rgba32(14, 18, 30, 190),
            scale=(0.34, 0.11),
            position=(-0.66, -0.41),
        )
        self.class_label = Text(
            parent=self.root,
            text="AVANT-GARDE",
            position=(-0.81, -0.375),
            scale=0.95,
            color=color.rgb32(80, 220, 255),
        )
        self.hp_bar_bg = Entity(
            parent=self.root,
            model="quad",
            color=color.rgba32(35, 42, 60, 230),
            scale=(0.30, 0.024),
            position=(-0.66, -0.425),
        )
        self.hp_bar_fill = Entity(
            parent=self.root,
            model="quad",
            color=color.rgb32(60, 225, 130),
            scale=(0.296, 0.018),
            position=(-0.66, -0.425, -0.01),
        )
        self.hp_text = Text(
            parent=self.root,
            text="120 / 120 PV",
            position=(-0.81, -0.448),
            scale=0.9,
            color=color.white,
        )

        # Bottom-right: Weapon & Ammo
        self.ammo_panel = Entity(
            parent=self.root,
            model="quad",
            color=color.rgba32(14, 18, 30, 190),
            scale=(0.34, 0.11),
            position=(0.66, -0.41),
        )
        self.weapon_label = Text(
            parent=self.root,
            text="Fusil Pulse V7",
            position=(0.51, -0.375),
            scale=0.95,
            color=color.rgb32(255, 200, 80),
        )
        self.ammo_text = Text(
            parent=self.root,
            text="28 / 28",
            position=(0.51, -0.412),
            scale=1.35,
            color=color.white,
        )
        self.slot_hint = Text(
            parent=self.root,
            text="[1] Distance  [2 / F] Mêlée  [R] Recharger",
            position=(0.51, -0.45),
            scale=0.68,
            color=color.light_gray,
        )

        # Top-center: Timer & Score goal
        self.timer_panel = Entity(
            parent=self.root,
            model="quad",
            color=color.rgba32(14, 18, 30, 185),
            scale=(0.26, 0.085),
            position=(0.0, 0.44),
        )
        self.timer_text = Text(
            parent=self.root,
            text="05:00",
            origin=(0, 0),
            position=(0.0, 0.452),
            scale=1.45,
            color=color.white,
        )
        self.goal_text = Text(
            parent=self.root,
            text="Objectif : 1000 pts",
            origin=(0, 0),
            position=(0.0, 0.416),
            scale=0.75,
            color=color.rgb32(80, 220, 255),
        )

        # Top-right: Mini Leaderboard & FPS
        self.fps_text = Text(
            parent=self.root,
            text="60 FPS",
            position=(0.74, 0.475),
            scale=0.85,
            color=color.lime,
        )
        self.leader_text = Text(
            parent=self.root,
            text="",
            position=(0.52, 0.44),
            scale=0.78,
            color=color.white,
        )

        # Top-left: Radar minimap + Killfeed
        self.radar_bg = Entity(
            parent=self.root,
            model="quad",
            color=color.rgba32(12, 18, 30, 195),
            scale=(0.20, 0.20),
            position=(-0.74, 0.37),
        )
        self._radar_dots: List[Entity] = [
            Entity(parent=self.radar_bg, model="quad", scale=0.045, enabled=False)
            for _ in range(32)
        ]
        self.radar_self = Entity(
            parent=self.radar_bg,
            model="quad",
            color=color.rgb32(0, 240, 255),
            scale=0.06,
            z=-0.02,
        )
        self.killfeed_text = Text(
            parent=self.root,
            text="",
            position=(-0.84, 0.24),
            scale=0.76,
            color=color.white,
        )
        self._killfeed_items: List[tuple[str, float]] = []

        # Respawn overlay
        self.death_overlay = Entity(
            parent=self.root,
            model="quad",
            color=color.rgba32(110, 15, 20, 135),
            scale=(2.4, 1.4),
            z=-0.05,
            enabled=False,
        )
        self.death_text = Text(
            parent=self.root,
            text="VOUS ÊTES MORT",
            origin=(0, 0),
            position=(0, 0.06, -0.10),
            scale=2.2,
            color=color.rgb32(255, 95, 95),
            enabled=False,
        )
        self.respawn_text = Text(
            parent=self.root,
            text="Réapparition dans 3.5s...",
            origin=(0, 0),
            position=(0, -0.04, -0.10),
            scale=1.25,
            color=color.white,
            enabled=False,
        )

        # TAB Full Scoreboard
        self.scoreboard_bg = Entity(
            parent=self.root,
            model="quad",
            color=color.rgba32(10, 14, 24, 230),
            scale=(0.82, 0.54),
            position=(0, 0, -0.15),
            enabled=False,
        )
        self.scoreboard_text = Text(
            parent=self.scoreboard_bg,
            text="",
            origin=(0, 0),
            position=(0, 0.02, -0.01),
            scale=1.15,
            color=color.white,
        )

    def show(self, visible: bool) -> None:
        self.root.enabled = visible

    def trigger_hitmarker(self, headshot: bool = False) -> None:
        self._hitmarker_timer = 0.14
        self.hitmarker.color = color.rgb32(255, 215, 60) if headshot else color.rgb32(255, 80, 80)

    def trigger_damage_flash(self) -> None:
        self._damage_alpha = 0.38

    def add_killfeed(self, line: str) -> None:
        self._killfeed_items.append((line, 5.5))
        self._killfeed_items = self._killfeed_items[-5:]

    def update_hud(
        self,
        snapshot: Optional[Dict[str, Any]],
        local_id: Optional[str],
        score_limit: int,
        spread: float,
        show_fps: bool,
        fps_val: float,
        dt: float,
    ) -> None:
        if not self.root.enabled:
            return

        # Crosshair spacing
        gap = 0.014 + spread * 0.025
        self.crosshair_bars[0].position = (-gap, 0)
        self.crosshair_bars[1].position = (gap, 0)
        self.crosshair_bars[2].position = (0, gap)
        self.crosshair_bars[3].position = (0, -gap)

        if self._hitmarker_timer > 0.0:
            self._hitmarker_timer -= dt
            self.hitmarker.enabled = True
        else:
            self.hitmarker.enabled = False

        if self._damage_alpha > 0.0:
            self._damage_alpha = max(0.0, self._damage_alpha - 1.4 * dt)
            self.damage_flash.color = color.rgba32(230, 35, 35, int(self._damage_alpha * 255))
        else:
            self.damage_flash.color = color.rgba32(230, 35, 35, 0)

        # Update killfeed
        self._killfeed_items = [(txt, ttl - dt) for txt, ttl in self._killfeed_items if ttl - dt > 0.0]
        self.killfeed_text.text = "\n".join(txt for txt, _ in self._killfeed_items)

        self.fps_text.enabled = show_fps
        if show_fps:
            self.fps_text.text = f"{int(fps_val)} FPS"

        if snapshot is None:
            return

        mt = max(0, int(snapshot.get("mt", 0)))
        self.timer_text.text = f"{mt // 60:02d}:{mt % 60:02d}"
        self.goal_text.text = f"Objectif : {score_limit} pts"

        players = snapshot.get("pl", [])
        sorted_pl = sorted(players, key=lambda p: p.get("sc", 0), reverse=True)
        top_lines = [f"{i+1}. {p['n']}  {p['sc']} pts" for i, p in enumerate(sorted_pl[:3])]
        self.leader_text.text = "CLASSEMENT\n" + "\n".join(top_lines)

        local_p = next((p for p in players if p.get("id") == local_id), None)
        if local_p is not None:
            cls_spec = PLAYER_CLASSES.get(local_p["c"], PLAYER_CLASSES["avant_garde"])
            hp = float(local_p.get("hp", 0))
            mhp = max(1.0, float(local_p.get("mhp", 100)))
            ratio = clamp(hp / mhp, 0.0, 1.0)
            self.class_label.text = f"{cls_spec.name.upper()}  •  Score: {local_p.get('sc', 0)}"
            self.hp_bar_fill.scale_x = max(0.001, 0.296 * ratio)
            self.hp_bar_fill.x = -0.66 - (1.0 - ratio) * 0.148
            self.hp_bar_fill.color = (
                color.rgb32(60, 225, 130) if ratio > 0.45 else (color.rgb32(245, 185, 50) if ratio > 0.2 else color.rgb32(240, 65, 65))
            )
            self.hp_text.text = f"{int(hp)} / {int(mhp)} PV"

            slot = int(local_p.get("slt", 0))
            if slot == 0:
                wspec = WEAPONS[cls_spec.ranged_weapon]
                self.weapon_label.text = wspec.name
                if local_p.get("rel"):
                    self.ammo_text.text = "RECHARGEMENT..."
                    self.ammo_text.color = color.rgb32(255, 195, 70)
                else:
                    self.ammo_text.text = f"{local_p.get('am', 0)} / {wspec.mag_size}"
                    self.ammo_text.color = color.white
            else:
                wspec = WEAPONS[cls_spec.melee_weapon]
                self.weapon_label.text = wspec.name
                self.ammo_text.text = "CORPS À CORPS"
                self.ammo_text.color = color.rgb32(100, 255, 200)

            alive = bool(local_p.get("al", 1))
            for bar in self.crosshair_bars:
                bar.enabled = alive
            self.death_overlay.enabled = not alive
            self.death_text.enabled = not alive
            self.respawn_text.enabled = not alive
            if not alive:
                self.hitmarker.enabled = False
                self.respawn_text.text = f"Réapparition dans {local_p.get('rt', 0.0):.1f}s..."

            # Update radar dots relative to arena
            dot_idx = 0
            for p in players:
                if p.get("id") == local_id or not p.get("al", 1):
                    continue
                if dot_idx >= len(self._radar_dots):
                    break
                dot = self._radar_dots[dot_idx]
                dot.enabled = True
                dot.color = color.rgb32(255, 165, 45)
                dot.position = (
                    clamp(p["x"] / ARENA_HALF_SIZE, -0.95, 0.95) * 0.46,
                    clamp(p["z"] / ARENA_HALF_SIZE, -0.95, 0.95) * 0.46,
                    -0.01,
                )
                dot_idx += 1

            for e in snapshot.get("en", []):
                if dot_idx >= len(self._radar_dots):
                    break
                dot = self._radar_dots[dot_idx]
                dot.enabled = True
                dot.color = color.rgb32(255, 65, 85) if e.get("ar") != "colosse" else color.rgb32(255, 220, 60)
                dot.position = (
                    clamp(e["x"] / ARENA_HALF_SIZE, -0.95, 0.95) * 0.46,
                    clamp(e["z"] / ARENA_HALF_SIZE, -0.95, 0.95) * 0.46,
                    -0.01,
                )
                dot_idx += 1

            while dot_idx < len(self._radar_dots):
                self._radar_dots[dot_idx].enabled = False
                dot_idx += 1

            self.radar_self.position = (
                clamp(local_p["x"] / ARENA_HALF_SIZE, -0.95, 0.95) * 0.46,
                clamp(local_p["z"] / ARENA_HALF_SIZE, -0.95, 0.95) * 0.46,
                -0.02,
            )

        # TAB full scoreboard
        show_tab = bool(held_keys["tab"])
        self.scoreboard_bg.enabled = show_tab
        if show_tab:
            lines = ["JOUEUR           CLASSE        SCORE    PvP   IA    MORTS", "-" * 60]
            for p in sorted_pl:
                cname = PLAYER_CLASSES.get(p["c"], PLAYER_CLASSES["avant_garde"]).name
                lines.append(
                    f"{p['n']:<16} {cname:<13} {p['sc']:<8} {p['k']:<5} {p['ak']:<5} {p['d']}"
                )
            self.scoreboard_text.text = "\n".join(lines)
