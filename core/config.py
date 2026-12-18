"""Game configuration, player classes, weapon stats, AI archetypes, and user settings."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Tuple

APP_TITLE = "Aether Arena — Citadelle PvPvE"
DEFAULT_PORT = 7777
DISCOVERY_PORT = 7778
SERVER_TICK_RATE = 30
SNAPSHOT_INTERVAL = 1.0 / SERVER_TICK_RATE
MAX_PLAYERS = 8

MATCH_DURATION_DEFAULT = 300.0  # 5 minutes
SCORE_LIMIT_DEFAULT = 1000
RESPAWN_DELAY = 3.5

PLAYER_RADIUS = 0.45
PLAYER_HEIGHT = 1.85
PLAYER_EYE_HEIGHT = 1.62
GRAVITY = 22.0
STEP_HEIGHT = 0.55

SCORE_PVP_KILL = 100
SCORE_CRYSTAL_PICKUP = 50


@dataclass(frozen=True)
class WeaponSpec:
    """Definition of a ranged or melee weapon."""

    id: str
    name: str
    kind: str  # "ranged" or "melee"
    damage: float
    headshot_mult: float
    fire_rate: float  # seconds between attacks
    range: float
    pellets: int
    spread_deg: float
    recoil_pitch: float
    recoil_yaw: float
    knockback: float
    mag_size: int
    reload_time: float
    color_rgb: Tuple[int, int, int]
    sound_id: str


WEAPONS: Dict[str, WeaponSpec] = {
    "assault_rifle": WeaponSpec(
        id="assault_rifle",
        name="Fusil Pulse V7",
        kind="ranged",
        damage=22.0,
        headshot_mult=1.5,
        fire_rate=0.13,
        range=75.0,
        pellets=1,
        spread_deg=1.4,
        recoil_pitch=1.7,
        recoil_yaw=0.55,
        knockback=2.5,
        mag_size=28,
        reload_time=1.45,
        color_rgb=(60, 195, 255),
        sound_id="shoot_assault",
    ),
    "sniper_rail": WeaponSpec(
        id="sniper_rail",
        name="Railgun Specter",
        kind="ranged",
        damage=68.0,
        headshot_mult=1.75,
        fire_rate=0.95,
        range=120.0,
        pellets=1,
        spread_deg=0.15,
        recoil_pitch=4.8,
        recoil_yaw=0.9,
        knockback=7.0,
        mag_size=6,
        reload_time=1.8,
        color_rgb=(170, 95, 255),
        sound_id="shoot_sniper",
    ),
    "scatter_cannon": WeaponSpec(
        id="scatter_cannon",
        name="Canon Nova-8",
        kind="ranged",
        damage=13.0,
        headshot_mult=1.35,
        fire_rate=0.72,
        range=26.0,
        pellets=7,
        spread_deg=6.5,
        recoil_pitch=4.2,
        recoil_yaw=1.4,
        knockback=10.5,
        mag_size=8,
        reload_time=1.7,
        color_rgb=(255, 145, 50),
        sound_id="shoot_shotgun",
    ),
    "energy_blade": WeaponSpec(
        id="energy_blade",
        name="Lame Plasma",
        kind="melee",
        damage=48.0,
        headshot_mult=1.2,
        fire_rate=0.45,
        range=3.0,
        pellets=1,
        spread_deg=0.0,
        recoil_pitch=1.2,
        recoil_yaw=1.8,
        knockback=8.5,
        mag_size=0,
        reload_time=0.0,
        color_rgb=(80, 255, 200),
        sound_id="melee_swing",
    ),
    "kinetic_hammer": WeaponSpec(
        id="kinetic_hammer",
        name="Marteau Titan",
        kind="melee",
        damage=72.0,
        headshot_mult=1.15,
        fire_rate=0.75,
        range=3.4,
        pellets=1,
        spread_deg=0.0,
        recoil_pitch=2.2,
        recoil_yaw=2.4,
        knockback=16.0,
        mag_size=0,
        reload_time=0.0,
        color_rgb=(255, 90, 70),
        sound_id="melee_heavy",
    ),
}


@dataclass(frozen=True)
class PlayerClassSpec:
    """Definition of a playable character class."""

    id: str
    name: str
    role: str
    description: str
    max_hp: float
    move_speed: float
    sprint_mult: float
    jump_speed: float
    ranged_weapon: str
    melee_weapon: str
    primary_rgb: Tuple[int, int, int]
    accent_rgb: Tuple[int, int, int]


PLAYER_CLASSES: Dict[str, PlayerClassSpec] = {
    "avant_garde": PlayerClassSpec(
        id="avant_garde",
        name="Avant-Garde",
        role="Polyvalent / Assaut",
        description="Équilibré à moyenne portée. Fusil Pulse V7 + Lame Plasma.",
        max_hp=120.0,
        move_speed=7.4,
        sprint_mult=1.36,
        jump_speed=8.6,
        ranged_weapon="assault_rifle",
        melee_weapon="energy_blade",
        primary_rgb=(46, 134, 222),
        accent_rgb=(0, 230, 255),
    ),
    "eclaireur": PlayerClassSpec(
        id="eclaireur",
        name="Éclaireur",
        role="Mobilité / Précision",
        description="Très rapide et agile. Railgun Specter + Lame Plasma.",
        max_hp=95.0,
        move_speed=9.0,
        sprint_mult=1.42,
        jump_speed=9.8,
        ranged_weapon="sniper_rail",
        melee_weapon="energy_blade",
        primary_rgb=(136, 84, 208),
        accent_rgb=(220, 140, 255),
    ),
    "mastodonte": PlayerClassSpec(
        id="mastodonte",
        name="Mastodonte",
        role="Tank / Impact",
        description="Haute armure et fort recul. Canon Nova-8 + Marteau Titan.",
        max_hp=170.0,
        move_speed=6.2,
        sprint_mult=1.28,
        jump_speed=7.9,
        ranged_weapon="scatter_cannon",
        melee_weapon="kinetic_hammer",
        primary_rgb=(214, 92, 48),
        accent_rgb=(255, 195, 65),
    ),
}


@dataclass(frozen=True)
class EnemyArchetype:
    """Definition of a PvPvE AI enemy type."""

    id: str
    name: str
    max_hp: float
    move_speed: float
    radius: float
    height: float
    attack_type: str  # "melee", "ranged", "shockwave"
    damage: float
    attack_range: float
    detect_range: float
    attack_cooldown: float
    knockback: float
    score_reward: int
    body_rgb: Tuple[int, int, int]
    eye_rgb: Tuple[int, int, int]


ENEMY_ARCHETYPES: Dict[str, EnemyArchetype] = {
    "drone": EnemyArchetype(
        id="drone",
        name="Drone Traqueur",
        max_hp=70.0,
        move_speed=6.3,
        radius=0.45,
        height=1.5,
        attack_type="melee",
        damage=14.0,
        attack_range=2.2,
        detect_range=26.0,
        attack_cooldown=0.9,
        knockback=6.0,
        score_reward=40,
        body_rgb=(220, 65, 85),
        eye_rgb=(255, 220, 70),
    ),
    "sentinelle": EnemyArchetype(
        id="sentinelle",
        name="Sentinelle Plasma",
        max_hp=110.0,
        move_speed=4.6,
        radius=0.5,
        height=1.85,
        attack_type="ranged",
        damage=16.0,
        attack_range=24.0,
        detect_range=34.0,
        attack_cooldown=1.35,
        knockback=3.5,
        score_reward=65,
        body_rgb=(175, 55, 195),
        eye_rgb=(100, 255, 230),
    ),
    "colosse": EnemyArchetype(
        id="colosse",
        name="Colosse Aether",
        max_hp=320.0,
        move_speed=3.9,
        radius=0.78,
        height=2.55,
        attack_type="shockwave",
        damage=28.0,
        attack_range=4.2,
        detect_range=36.0,
        attack_cooldown=1.7,
        knockback=14.0,
        score_reward=200,
        body_rgb=(235, 120, 35),
        eye_rgb=(255, 60, 40),
    ),
}


@dataclass
class GameSettings:
    """Persistent user preferences stored in settings.json."""

    player_name: str = "Pilote"
    selected_class: str = "avant_garde"
    music_volume: float = 0.45
    sfx_volume: float = 0.75
    mouse_sensitivity: float = 1.0
    fov: float = 85.0
    fullscreen: bool = False
    show_fps: bool = True
    last_host_ip: str = "127.0.0.1"
    last_port: int = DEFAULT_PORT
    room_name: str = "Citadelle EPITA"

    def clamp(self) -> None:
        self.music_volume = max(0.0, min(1.0, float(self.music_volume)))
        self.sfx_volume = max(0.0, min(1.0, float(self.sfx_volume)))
        self.mouse_sensitivity = max(0.2, min(3.0, float(self.mouse_sensitivity)))
        self.fov = max(65.0, min(110.0, float(self.fov)))
        if self.selected_class not in PLAYER_CLASSES:
            self.selected_class = "avant_garde"
        clean_name = "".join(ch for ch in str(self.player_name) if ch.isprintable()).strip()
        self.player_name = (clean_name[:16] or "Pilote")
        clean_room = "".join(ch for ch in str(self.room_name) if ch.isprintable()).strip()
        self.room_name = (clean_room[:24] or "Citadelle EPITA")


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_settings_path() -> Path:
    return get_project_root() / "settings.json"


def load_settings(path: Path | None = None) -> GameSettings:
    target = path or get_settings_path()
    if not target.exists():
        cfg = GameSettings()
        cfg.clamp()
        return cfg
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        valid = {k: v for k, v in raw.items() if k in GameSettings.__dataclass_fields__}
        cfg = GameSettings(**valid)
        cfg.clamp()
        return cfg
    except (OSError, ValueError, TypeError):
        cfg = GameSettings()
        cfg.clamp()
        return cfg


def save_settings(settings: GameSettings, path: Path | None = None) -> None:
    settings.clamp()
    target = path or get_settings_path()
    target.write_text(
        json.dumps(asdict(settings), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
