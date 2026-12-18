"""Complete contextual menu system: Main, Host LAN, Join LAN, Classes, Settings, Controls, Pause, EndMatch."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from ursina import Button, Entity, InputField, Slider, Text, camera, color, window

from core.config import DEFAULT_PORT, GameSettings, PLAYER_CLASSES, save_settings
from network.client import DiscoveredServer, LanDiscoveryClient
from network.protocol import get_local_lan_ip

BG_DARK = color.rgba(10, 14, 24, 238)
PANEL_BG = color.rgba(20, 27, 44, 242)
BTN_NORMAL = color.rgb32(36, 52, 82)
BTN_ACCENT = color.rgb32(28, 128, 185)
BTN_DANGER = color.rgb32(165, 48, 58)
CYAN_TXT = color.rgb32(80, 225, 255)
AMBER_TXT = color.rgb32(255, 195, 70)


class MenuManager:
    """Stack-based menu router guaranteeing contextual Back navigation across all screens."""

    def __init__(
        self,
        settings: GameSettings,
        audio,
        on_host_game: Callable[[str, int, int, float], Optional[str]],
        on_join_game: Callable[[str, int], Optional[str]],
        on_resume_game: Callable[[], None],
        on_leave_game: Callable[[], None],
        on_restart_match: Callable[[], None],
        on_quit_app: Callable[[], None],
        on_settings_changed: Callable[[GameSettings], None],
    ) -> None:
        self.settings = settings
        self.audio = audio
        self.on_host_game = on_host_game
        self.on_join_game = on_join_game
        self.on_resume_game = on_resume_game
        self.on_leave_game = on_leave_game
        self.on_restart_match = on_restart_match
        self.on_quit_app = on_quit_app
        self.on_settings_changed = on_settings_changed

        self.root = Entity(parent=camera.ui, enabled=True)
        self.backdrop = Entity(parent=self.root, model="quad", color=BG_DARK, scale=(2.4, 1.4), z=0.2)
        self.stack: List[str] = []
        self.screens: Dict[str, Entity] = {}
        self.discovery = LanDiscoveryClient()
        self._discovered_buttons: List[Button] = []

        self._build_main_menu()
        self._build_host_menu()
        self._build_join_menu()
        self._build_class_menu()
        self._build_settings_menu()
        self._build_controls_menu()
        self._build_pause_menu()
        self._build_end_menu()

        self.set_root("main")

    def _btn(
        self,
        parent: Entity,
        text: str,
        y: float,
        on_click: Callable[[], None],
        x: float = 0.0,
        scale=(0.38, 0.058),
        col=BTN_NORMAL,
    ) -> Button:
        def wrapped():
            if self.audio is not None:
                self.audio.play_sfx("ui_click")
            on_click()

        b = Button(parent=parent, text=text, position=(x, y), scale=scale, color=col, highlight_color=BTN_ACCENT)
        b.on_click = wrapped
        return b

    def show_overlay(self, visible: bool) -> None:
        self.root.enabled = visible

    def current_screen(self) -> Optional[str]:
        return self.stack[-1] if self.stack else None

    def set_root(self, name: str) -> None:
        self.stack = [name]
        self._refresh_visibility()

    def push(self, name: str) -> None:
        if not self.stack or self.stack[-1] != name:
            self.stack.append(name)
        self._refresh_visibility()

    def pop(self) -> None:
        if len(self.stack) > 1:
            self.stack.pop()
            self._refresh_visibility()

    def _refresh_visibility(self) -> None:
        active = self.current_screen()
        for key, panel in self.screens.items():
            panel.enabled = key == active

        if active == "main":
            cls_name = PLAYER_CLASSES[self.settings.selected_class].name
            self.main_sub.text = f"Pilote : {self.settings.player_name}   •   Classe : {cls_name}"
        elif active == "host":
            self.host_ip_info.text = f"Votre IP LAN à partager : {get_local_lan_ip()}"
            self.host_name_input.text = self.settings.player_name
            self.host_room_input.text = self.settings.room_name
            self.host_error.text = ""
        elif active == "join":
            self.join_name_input.text = self.settings.player_name
            self.join_ip_input.text = self.settings.last_host_ip
            self.join_port_input.text = str(self.settings.last_port)
            self.join_error.text = ""
            self.refresh_lan_servers()
        elif active == "class":
            self._refresh_class_labels()
        elif active == "settings":
            self._sync_settings_widgets()

    # ------------------------------------------------------------------ MAIN
    def _build_main_menu(self) -> None:
        scr = Entity(parent=self.root, enabled=False)
        self.screens["main"] = scr

        Entity(parent=scr, model="quad", color=PANEL_BG, scale=(0.56, 0.78), z=0.05)
        Text(parent=scr, text="AETHER ARENA", origin=(0, 0), position=(0, 0.31), scale=2.4, color=CYAN_TXT)
        Text(parent=scr, text="Citadelle PvPvE — Multijoueur LAN", origin=(0, 0), position=(0, 0.245), scale=1.0, color=AMBER_TXT)
        self.main_sub = Text(parent=scr, text="", origin=(0, 0), position=(0, 0.195), scale=0.82, color=color.light_gray)

        self._btn(scr, "Créer une partie (LAN)", 0.11, lambda: self.push("host"), col=BTN_ACCENT)
        self._btn(scr, "Rejoindre une partie (LAN)", 0.035, lambda: self.push("join"))
        self._btn(scr, "Choisir une classe", -0.04, lambda: self.push("class"))
        self._btn(scr, "Paramètres", -0.115, lambda: self.push("settings"))
        self._btn(scr, "Commandes", -0.19, lambda: self.push("controls"))
        self._btn(scr, "Quitter le jeu", -0.285, self.on_quit_app, col=BTN_DANGER)

    # ------------------------------------------------------------------ HOST
    def _build_host_menu(self) -> None:
        scr = Entity(parent=self.root, enabled=False)
        self.screens["host"] = scr
        Entity(parent=scr, model="quad", color=PANEL_BG, scale=(0.66, 0.78), z=0.05)
        Text(parent=scr, text="CRÉER UNE PARTIE LAN", origin=(0, 0), position=(0, 0.32), scale=1.6, color=CYAN_TXT)
        self.host_ip_info = Text(parent=scr, text="", origin=(0, 0), position=(0, 0.255), scale=0.95, color=AMBER_TXT)

        Text(parent=scr, text="Pseudo :", position=(-0.27, 0.185), scale=0.88)
        self.host_name_input = InputField(parent=scr, position=(0.08, 0.175), scale=(0.34, 0.048), default_value=self.settings.player_name)

        Text(parent=scr, text="Nom de salle :", position=(-0.27, 0.115), scale=0.88)
        self.host_room_input = InputField(parent=scr, position=(0.08, 0.105), scale=(0.34, 0.048), default_value=self.settings.room_name)

        Text(parent=scr, text="Port UDP :", position=(-0.27, 0.045), scale=0.88)
        self.host_port_input = InputField(parent=scr, position=(0.08, 0.035), scale=(0.34, 0.048), default_value=str(DEFAULT_PORT))

        Text(parent=scr, text="Score cible :", position=(-0.27, -0.025), scale=0.88)
        self.host_score_input = InputField(parent=scr, position=(0.08, -0.035), scale=(0.34, 0.048), default_value="1000")

        Text(parent=scr, text="Durée (sec) :", position=(-0.27, -0.095), scale=0.88)
        self.host_dur_input = InputField(parent=scr, position=(0.08, -0.105), scale=(0.34, 0.048), default_value="300")

        self.host_error = Text(parent=scr, text="", origin=(0, 0), position=(0, -0.175), scale=0.85, color=color.rgb32(255, 95, 95))

        self._btn(scr, "Lancer la partie", -0.24, self._submit_host, col=BTN_ACCENT)
        self._btn(scr, "Retour", -0.315, self.pop)

    def _submit_host(self) -> None:
        self.settings.player_name = self.host_name_input.text or "Pilote"
        self.settings.room_name = self.host_room_input.text or "Citadelle EPITA"
        self.settings.clamp()
        save_settings(self.settings)

        try:
            port = int(self.host_port_input.text or DEFAULT_PORT)
            score_limit = max(200, int(self.host_score_input.text or 1000))
            duration = max(60.0, float(self.host_dur_input.text or 300))
        except ValueError:
            self.host_error.text = "Valeurs numériques invalides (port / score / durée)."
            return

        err = self.on_host_game(self.settings.room_name, port, score_limit, duration)
        if err:
            self.host_error.text = err

    # ------------------------------------------------------------------ JOIN
    def _build_join_menu(self) -> None:
        scr = Entity(parent=self.root, enabled=False)
        self.screens["join"] = scr
        Entity(parent=scr, model="quad", color=PANEL_BG, scale=(0.76, 0.82), z=0.05)
        Text(parent=scr, text="REJOINDRE UNE PARTIE LAN", origin=(0, 0), position=(0, 0.35), scale=1.55, color=CYAN_TXT)

        Text(parent=scr, text="Pseudo :", position=(-0.33, 0.275), scale=0.85)
        self.join_name_input = InputField(parent=scr, position=(-0.08, 0.265), scale=(0.30, 0.045), default_value=self.settings.player_name)

        Text(parent=scr, text="IP : Port", position=(-0.33, 0.21), scale=0.85)
        self.join_ip_input = InputField(parent=scr, position=(-0.12, 0.20), scale=(0.24, 0.045), default_value=self.settings.last_host_ip)
        self.join_port_input = InputField(parent=scr, position=(0.08, 0.20), scale=(0.12, 0.045), default_value=str(self.settings.last_port))
        self._btn(scr, "Connecter", 0.20, self._submit_join_manual, x=0.25, scale=(0.18, 0.048), col=BTN_ACCENT)

        Text(parent=scr, text="Parties détectées sur le réseau local :", position=(-0.33, 0.13), scale=0.85, color=AMBER_TXT)
        self._btn(scr, "Actualiser", 0.125, self.refresh_lan_servers, x=0.25, scale=(0.18, 0.045))

        self.join_empty_txt = Text(parent=scr, text="Recherche de serveurs LAN...", origin=(0, 0), position=(0, -0.02), scale=0.88, color=color.light_gray)
        self.join_error = Text(parent=scr, text="", origin=(0, 0), position=(0, -0.255), scale=0.85, color=color.rgb32(255, 95, 95))
        self._btn(scr, "Retour", -0.335, self.pop)

    def refresh_lan_servers(self) -> None:
        for b in self._discovered_buttons:
            b.disable()
            b.parent = None
        self._discovered_buttons.clear()

        servers: List[DiscoveredServer] = self.discovery.scan(timeout=0.35)
        if not servers:
            self.join_empty_txt.enabled = True
            self.join_empty_txt.text = "Aucun serveur LAN détecté automatiquement.\nUtilisez l'IP et le port manuels ci-dessus."
            return

        self.join_empty_txt.enabled = False
        scr = self.screens["join"]
        for i, srv in enumerate(servers[:4]):
            y = 0.055 - i * 0.07
            label = f"{srv.room}  ({srv.ip}:{srv.port}) — {srv.players}/{srv.max_players} joueurs"

            def make_cb(ip: str = srv.ip, port: int = srv.port) -> Callable[[], None]:
                return lambda: self._join_target(ip, port)

            b = self._btn(scr, label, y, make_cb(), scale=(0.66, 0.055), col=BTN_NORMAL)
            self._discovered_buttons.append(b)

    def _submit_join_manual(self) -> None:
        ip = (self.join_ip_input.text or "127.0.0.1").strip()
        try:
            port = int(self.join_port_input.text or DEFAULT_PORT)
        except ValueError:
            self.join_error.text = "Numéro de port invalide."
            return
        self._join_target(ip, port)

    def _join_target(self, ip: str, port: int) -> None:
        self.settings.player_name = self.join_name_input.text or "Pilote"
        self.settings.last_host_ip = ip
        self.settings.last_port = port
        self.settings.clamp()
        save_settings(self.settings)

        err = self.on_join_game(ip, port)
        if err:
            self.join_error.text = err

    # ------------------------------------------------------------------ CLASS SELECT
    def _build_class_menu(self) -> None:
        scr = Entity(parent=self.root, enabled=False)
        self.screens["class"] = scr
        Entity(parent=scr, model="quad", color=PANEL_BG, scale=(0.94, 0.78), z=0.05)
        Text(parent=scr, text="CHOIX DE CLASSE", origin=(0, 0), position=(0, 0.32), scale=1.65, color=CYAN_TXT)

        self._class_cards: Dict[str, Button] = {}
        self._class_status = Text(parent=scr, text="", origin=(0, 0), position=(0, -0.22), scale=0.95, color=AMBER_TXT)

        xs = (-0.29, 0.0, 0.29)
        for idx, cid in enumerate(("avant_garde", "eclaireur", "mastodonte")):
            spec = PLAYER_CLASSES[cid]
            x = xs[idx]
            Entity(parent=scr, model="quad", color=color.rgba(30, 40, 65, 230), scale=(0.26, 0.42), position=(x, 0.04), z=0.02)
            Text(parent=scr, text=spec.name.upper(), origin=(0, 0), position=(x, 0.20), scale=1.1, color=color.rgb32(*spec.accent_rgb))
            Text(parent=scr, text=spec.role, origin=(0, 0), position=(x, 0.155), scale=0.72, color=color.light_gray)
            stats = (
                f"PV : {int(spec.max_hp)}\n"
                f"Vitesse : {spec.move_speed:.1f}\n\n"
                f"{spec.description}"
            )
            Text(parent=scr, text=stats, origin=(0, 0), position=(x, 0.03), scale=0.72, wordwrap=24)

            def make_sel(chosen: str = cid) -> Callable[[], None]:
                return lambda: self._select_class(chosen)

            btn = self._btn(scr, "Sélectionner", -0.125, make_sel(), x=x, scale=(0.22, 0.05))
            self._class_cards[cid] = btn

        self._btn(scr, "Retour", -0.31, self.pop)

    def _select_class(self, class_id: str) -> None:
        self.settings.selected_class = class_id
        save_settings(self.settings)
        self._refresh_class_labels()

    def _refresh_class_labels(self) -> None:
        for cid, btn in self._class_cards.items():
            selected = cid == self.settings.selected_class
            btn.text = "Sélectionnée" if selected else "Sélectionner"
            btn.color = BTN_ACCENT if selected else BTN_NORMAL
        self._class_status.text = f"Classe active : {PLAYER_CLASSES[self.settings.selected_class].name}"

    # ------------------------------------------------------------------ SETTINGS
    def _build_settings_menu(self) -> None:
        scr = Entity(parent=self.root, enabled=False)
        self.screens["settings"] = scr
        Entity(parent=scr, model="quad", color=PANEL_BG, scale=(0.68, 0.78), z=0.05)
        Text(parent=scr, text="PARAMÈTRES", origin=(0, 0), position=(0, 0.32), scale=1.65, color=CYAN_TXT)

        self.music_slider = Slider(
            parent=scr, min=0.0, max=1.0, default=self.settings.music_volume, step=0.05,
            position=(-0.02, 0.19), scale=0.75, dynamic=True, on_value_changed=self._on_slider_change,
        )
        self.music_label = Text(parent=scr, text="", position=(-0.29, 0.225), scale=0.88)

        self.sfx_slider = Slider(
            parent=scr, min=0.0, max=1.0, default=self.settings.sfx_volume, step=0.05,
            position=(-0.02, 0.09), scale=0.75, dynamic=True, on_value_changed=self._on_slider_change,
        )
        self.sfx_label = Text(parent=scr, text="", position=(-0.29, 0.125), scale=0.88)

        self.sens_slider = Slider(
            parent=scr, min=0.2, max=2.8, default=self.settings.mouse_sensitivity, step=0.1,
            position=(-0.02, -0.01), scale=0.75, dynamic=True, on_value_changed=self._on_slider_change,
        )
        self.sens_label = Text(parent=scr, text="", position=(-0.29, 0.025), scale=0.88)

        self.fov_slider = Slider(
            parent=scr, min=65.0, max=110.0, default=self.settings.fov, step=1.0,
            position=(-0.02, -0.11), scale=0.75, dynamic=True, on_value_changed=self._on_slider_change,
        )
        self.fov_label = Text(parent=scr, text="", position=(-0.29, -0.075), scale=0.88)

        self.fs_btn = self._btn(scr, "", -0.19, self._toggle_fullscreen, x=-0.15, scale=(0.28, 0.05))
        self.fps_btn = self._btn(scr, "", -0.19, self._toggle_fps, x=0.15, scale=(0.28, 0.05))

        self._btn(scr, "Retour", -0.30, self._save_and_back, col=BTN_ACCENT)

    def _sync_settings_widgets(self) -> None:
        self.music_slider.value = self.settings.music_volume
        self.sfx_slider.value = self.settings.sfx_volume
        self.sens_slider.value = self.settings.mouse_sensitivity
        self.fov_slider.value = self.settings.fov
        self._update_settings_labels()

    def _update_settings_labels(self) -> None:
        self.music_label.text = f"Volume Musique : {int(self.settings.music_volume * 100)}%"
        self.sfx_label.text = f"Volume Effets : {int(self.settings.sfx_volume * 100)}%"
        self.sens_label.text = f"Sensibilité Souris : {self.settings.mouse_sensitivity:.1f}"
        self.fov_label.text = f"Champ de vision (FOV) : {int(self.settings.fov)}°"
        self.fs_btn.text = f"Plein écran : {'OUI' if self.settings.fullscreen else 'NON'}"
        self.fps_btn.text = f"Afficher FPS : {'OUI' if self.settings.show_fps else 'NON'}"

    def _on_slider_change(self) -> None:
        self.settings.music_volume = float(self.music_slider.value)
        self.settings.sfx_volume = float(self.sfx_slider.value)
        self.settings.mouse_sensitivity = float(self.sens_slider.value)
        self.settings.fov = float(self.fov_slider.value)
        self._update_settings_labels()
        self.on_settings_changed(self.settings)

    def _toggle_fullscreen(self) -> None:
        self.settings.fullscreen = not self.settings.fullscreen
        window.fullscreen = self.settings.fullscreen
        self._update_settings_labels()
        self.on_settings_changed(self.settings)

    def _toggle_fps(self) -> None:
        self.settings.show_fps = not self.settings.show_fps
        self._update_settings_labels()
        self.on_settings_changed(self.settings)

    def _save_and_back(self) -> None:
        save_settings(self.settings)
        self.pop()

    # ------------------------------------------------------------------ CONTROLS
    def _build_controls_menu(self) -> None:
        scr = Entity(parent=self.root, enabled=False)
        self.screens["controls"] = scr
        Entity(parent=scr, model="quad", color=PANEL_BG, scale=(0.70, 0.78), z=0.05)
        Text(parent=scr, text="COMMANDES", origin=(0, 0), position=(0, 0.32), scale=1.65, color=CYAN_TXT)

        guide = (
            "Déplacements (AZERTY & QWERTY supportés) :\n"
            "  • Z / W : Avancer          • S : Reculer\n"
            "  • Q / A : Gauche           • D : Droite\n"
            "  • Espace : Sauter          • Shift : Sprinter\n\n"
            "Combat :\n"
            "  • Souris : Viser           • Clic Gauche : Tirer / Attaquer\n"
            "  • Clic Droit ou F / V : Coup rapide au corps à corps\n"
            "  • R : Recharger            • 1 / 2 ou Molette : Changer d'arme\n\n"
            "Interface :\n"
            "  • Tab : Tableau des scores • Échap : Menu Pause"
        )
        Text(parent=scr, text=guide, origin=(0, 0), position=(0, 0.02), scale=0.92, color=color.white)
        self._btn(scr, "Retour", -0.30, self.pop, col=BTN_ACCENT)

    # ------------------------------------------------------------------ PAUSE
    def _build_pause_menu(self) -> None:
        scr = Entity(parent=self.root, enabled=False)
        self.screens["pause"] = scr
        Entity(parent=scr, model="quad", color=PANEL_BG, scale=(0.50, 0.60), z=0.05)
        Text(parent=scr, text="PAUSE", origin=(0, 0), position=(0, 0.22), scale=1.8, color=AMBER_TXT)

        self._btn(scr, "Reprendre la partie", 0.10, self.on_resume_game, col=BTN_ACCENT)
        self._btn(scr, "Paramètres", 0.015, lambda: self.push("settings"))
        self._btn(scr, "Commandes", -0.07, lambda: self.push("controls"))
        self._btn(scr, "Quitter la partie", -0.175, self.on_leave_game, col=BTN_DANGER)

    # ------------------------------------------------------------------ END MATCH
    def _build_end_menu(self) -> None:
        scr = Entity(parent=self.root, enabled=False)
        self.screens["end"] = scr
        Entity(parent=scr, model="quad", color=PANEL_BG, scale=(0.76, 0.72), z=0.05)
        self.end_title = Text(parent=scr, text="FIN DE PARTIE", origin=(0, 0), position=(0, 0.28), scale=1.8, color=AMBER_TXT)
        self.end_winner = Text(parent=scr, text="", origin=(0, 0), position=(0, 0.21), scale=1.25, color=CYAN_TXT)
        self.end_board = Text(parent=scr, text="", origin=(0, 0), position=(0, 0.02), scale=0.98, color=color.white)

        self._btn(scr, "Rejouer une manche", -0.20, self.on_restart_match, col=BTN_ACCENT)
        self._btn(scr, "Retour au menu principal", -0.28, self.on_leave_game, col=BTN_DANGER)

    def show_end_match(self, winner: str, board: List[dict]) -> None:
        self.end_winner.text = f"Vainqueur : {winner}"
        lines = ["JOUEUR             SCORE     PvP    IA    MORTS", "-" * 52]
        for row in board[:6]:
            lines.append(
                f"{row['name']:<18} {row['score']:<9} {row['kills']:<6} {row['ai']:<5} {row['deaths']}"
            )
        self.end_board.text = "\n".join(lines)
        self.show_overlay(True)
        self.set_root("end")
