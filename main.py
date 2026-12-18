"""Entry point for Aether Arena (client+host GUI or headless dedicated LAN server)."""

from __future__ import annotations

import argparse
import signal
import sys
import time
from pathlib import Path

from audio.sound_gen import ensure_audio_assets
from core.config import DEFAULT_PORT, MATCH_DURATION_DEFAULT, SCORE_LIMIT_DEFAULT, get_project_root, load_settings
from game.textures import ensure_textures
from network.protocol import get_local_lan_ip
from network.server import GameServer


def run_dedicated_server(room_name: str, port: int, score_limit: int, duration: float) -> int:
    """Launch a standalone headless LAN server without requiring a graphics window."""
    server = GameServer(
        room_name=room_name,
        port=port,
        match_duration=duration,
        score_limit=score_limit,
    )
    server.start()
    lan_ip = get_local_lan_ip()
    print(f"[Aether Arena] Serveur dédié lancé : '{room_name}' sur {lan_ip}:{server.bound_port}")
    print("Appuyez sur Ctrl+C pour arrêter le serveur.")

    stop_flag = False

    def _handle_sig(_sig, _frame):
        nonlocal stop_flag
        stop_flag = True

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)
    try:
        while not stop_flag:
            time.sleep(0.5)
    finally:
        server.stop()
        print("[Aether Arena] Serveur arrêté proprement.")
    return 0


def run_client_app() -> int:
    """Initialize assets and start the Ursina 3D application."""
    root = get_project_root()
    settings = load_settings()
    audio_paths = ensure_audio_assets(root / "assets" / "audio")
    tex_paths = ensure_textures(root / "assets" / "textures")

    try:
        from ursina import Entity, Ursina
    except ImportError as exc:
        print(
            "Erreur : le moteur Ursina n'est pas installé.\n"
            "Installez les dépendances avec : pip install -r requirements.txt\n"
            f"Détail : {exc}",
            file=sys.stderr,
        )
        return 1

    from game.world_session import GameApp

    app = Ursina(vsync=True)
    game = GameApp(settings=settings, audio_paths=audio_paths, tex_paths=tex_paths)

    class _UrsinaBridge(Entity):
        def update(self):
            game.update()

        def input(self, key):
            game.handle_input(key)

    _UrsinaBridge()

    try:
        app.run()
    finally:
        game.shutdown()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aether Arena — Jeu 3D PvPvE LAN sous Ursina")
    parser.add_argument("--server", action="store_true", help="Lancer uniquement le serveur dédié LAN (sans fenêtre 3D)")
    parser.add_argument("--room", default="Citadelle EPITA", help="Nom de la salle LAN")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Port UDP du serveur")
    parser.add_argument("--score-limit", type=int, default=SCORE_LIMIT_DEFAULT, help="Score cible de victoire")
    parser.add_argument("--duration", type=float, default=MATCH_DURATION_DEFAULT, help="Durée d'une manche en secondes")
    args = parser.parse_args(argv)

    if args.server:
        return run_dedicated_server(args.room, args.port, args.score_limit, args.duration)
    return run_client_app()


if __name__ == "__main__":
    raise SystemExit(main())
