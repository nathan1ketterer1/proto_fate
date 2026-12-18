"""Ursina audio playback manager with music switching, SFX pooling, and volume controls."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, Optional

from core.config import GameSettings


class AudioManager:
    """Manages music loops and sound effects in Ursina safely."""

    def __init__(self, asset_paths: Dict[str, Path], settings: GameSettings) -> None:
        self.asset_paths = asset_paths
        self.settings = settings
        self._music_player = None
        self._current_music_name: Optional[str] = None
        self._last_play_time: Dict[str, float] = {}
        self._sfx_cache: Dict[str, object] = {}

    def apply_settings(self, settings: GameSettings) -> None:
        self.settings = settings
        if self._music_player is not None:
            try:
                self._music_player.volume = self.settings.music_volume
            except Exception:
                pass

    def play_music(self, track_name: str) -> None:
        if self._current_music_name == track_name and self._music_player is not None:
            return
        path = self.asset_paths.get(track_name)
        if path is None:
            return
        self.stop_music()
        try:
            from ursina import Audio  # type: ignore

            rel = self._ursina_audio_arg(path)
            self._music_player = Audio(
                rel,
                loop=True,
                autoplay=True,
                volume=self.settings.music_volume,
            )
            self._current_music_name = track_name
        except Exception:
            self._music_player = None
            self._current_music_name = None

    def stop_music(self) -> None:
        if self._music_player is not None:
            try:
                self._music_player.stop()
            except Exception:
                pass
            self._music_player = None
            self._current_music_name = None

    def play_sfx(self, sound_name: str, volume_scale: float = 1.0, min_interval: float = 0.04) -> None:
        if self.settings.sfx_volume <= 0.01:
            return
        now = time.monotonic()
        if now - self._last_play_time.get(sound_name, 0.0) < min_interval:
            return
        self._last_play_time[sound_name] = now
        path = self.asset_paths.get(sound_name)
        if path is None:
            return
        try:
            from ursina import Audio  # type: ignore

            vol = max(0.0, min(1.0, self.settings.sfx_volume * volume_scale))
            Audio(self._ursina_audio_arg(path), loop=False, autoplay=True, volume=vol)
        except Exception:
            pass

    @staticmethod
    def _ursina_audio_arg(path: Path) -> str:
        # Use path relative to project root or absolute posix string
        return path.as_posix()
