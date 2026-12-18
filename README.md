# Aether Arena — Citadelle PvPvE (EPITA)

Jeu vidéo **3D multijoueur PvPvE en LAN** développé en Python avec le moteur **Ursina**.
Les joueurs s'affrontent dans une arène sci-fi (*Citadelle Aether*) peuplée d'ennemis contrôlés par une intelligence artificielle, tout en collectant des cristaux d'énergie, des soins et des munitions.

---

## Fonctionnalités implémentées

- **Système de menus complet avec retours contextuels** :
  - Menu principal, Créer une partie LAN, Rejoindre une partie LAN (scan UDP automatique + IP manuelle), Choix de classe, Paramètres (Musique, Effets, Sensibilité, FOV, Plein écran, FPS persistés dans `settings.json`), Commandes, Pause (`Échap`) et Fin de partie.
- **Multijoueur LAN (UDP 30 Hz + découverte LAN)** :
  - Serveur autoritaire supportant jusqu'à 8 joueurs (`GameServer`), client avec interpolation fluide des joueurs/ennemis et prédiction locale.
  - Mode serveur dédié sans interface graphique disponible via `--server`.
- **Système de combat complet** :
  - Armes à distance et armes au corps à corps propres à chaque classe.
  - Recul caméra + dispersion + recul physique (knockback) + tirs à la tête + killfeed + mort et réapparition.
- **Ragdoll à la mort** :
  - Corps articulé en 6 segments physiques soumis à la gravité, à l'impulsion du coup fatal et aux rebonds sur la carte.
- **3 Classes jouables & modèles 3D animés** :
  - **Avant-Garde** (120 PV) : Fusil Pulse V7 + Lame Plasma.
  - **Éclaireur** (95 PV, haute mobilité) : Railgun Specter + Lame Plasma.
  - **Mastodonte** (170 PV, tank) : Canon Nova-8 + Marteau Titan.
- **Ennemis IA PvPvE** :
  - **Drone Traqueur** (poursuite rapide + attaque mêlée).
  - **Sentinelle Plasma** (combat à distance, strafe, recul tactique, visée prédictive).
  - **Colosse Aether** (mini-boss à onde de choc AoE, fort bonus de points).
  - Évitement d'obstacles par capteurs raycast et gestion dynamique de menace.
- **Audio & textures procéduraux** :
  - Musiques (menu & combat) et bruitages générés en `.wav` au premier lancement dans `assets/audio/` (aucun budget, zéro dépendance externe).

---

## Installation et lancement

```bash
pip install -r requirements.txt
python3 main.py
```

Pour lancer uniquement un **serveur dédié LAN** sur un poste :
```bash
python3 main.py --server --room "Tournoi EPITA" --port 7777
```

---

## Commandes (AZERTY & QWERTY supportés)

| Action | Touche |
|---|---|
| Avancer / Reculer / Gauche / Droite | `Z` / `S` / `Q` / `D` (ou `W` / `S` / `A` / `D`) |
| Sauter / Sprinter | `Espace` / `Shift` |
| Viser / Tirer | `Souris` / `Clic Gauche` |
| Coup rapide au corps à corps | `Clic Droit`, `F` ou `V` |
| Recharger / Changer d'arme | `R` / `1`, `2` ou `Molette` |
| Tableau des scores / Pause | `Tab` / `Échap` |

---

## Architecture du code

- `main.py` : point d'entrée client 3D et serveur dédié (`--server`).
- `core/` : configuration, classes, armes, maths 3D, géométrie de l'arène (`map_data.py`), physique partagée et ragdoll (`physics.py`).
- `ai/` : machine à états finis, évitement d'obstacles et logique d'attaque des ennemis (`enemy_ai.py`).
- `network/` : protocole UDP (`protocol.py`), serveur autoritaire (`server.py`), découverte LAN et client (`client.py`).
- `audio/` : synthétiseur WAV (`sound_gen.py`) et lecteur Ursina (`audio_manager.py`).
- `game/` : textures procédurales, modèles 3D animés, rendu d'arène, contrôleur FPS et boucle de session (`world_session.py`).
- `ui/` : HUD tactique (`hud.py`) et routeur de menus contextuels (`menus.py`).
- `tests/` : suite de tests automatisés (`unittest`).
