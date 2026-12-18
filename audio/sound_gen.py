"""Pure-Python procedural WAV synthesizer for Aether Arena music and SFX."""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path
from typing import Callable, List

SAMPLE_RATE = 22050


def _write_wav(path: Path, samples: List[float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = bytearray()
    for s in samples:
        clamped = max(-1.0, min(1.0, s))
        pcm.extend(struct.pack("<h", int(clamped * 32767.0)))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(pcm))


def _synth_samples(duration: float, fn: Callable[[float, float], float]) -> List[float]:
    count = int(duration * SAMPLE_RATE)
    out: List[float] = []
    for i in range(count):
        t = i / SAMPLE_RATE
        out.append(fn(t, duration))
    return out


def _env_exp(t: float, attack: float, decay: float) -> float:
    if t < attack:
        return t / max(1e-5, attack)
    return math.exp(-decay * (t - attack))


def _gen_music_menu() -> List[float]:
    """8-second seamless ambient synthwave chord progression."""
    chords = [
        (110.0, 164.81, 220.0, 261.63),  # Am7
        (87.31, 130.81, 174.61, 220.0),  # Fmaj7
        (98.00, 146.83, 196.00, 246.94), # G6
        (130.81, 196.00, 246.94, 329.63),# Cmaj7
    ]
    dur = 8.0
    count = int(dur * SAMPLE_RATE)
    out = [0.0] * count
    for i in range(count):
        t = i / SAMPLE_RATE
        bar = int(t / 2.0) % len(chords)
        local_t = t % 2.0
        fade = min(1.0, local_t / 0.15) * min(1.0, (2.0 - local_t) / 0.15)
        chord = chords[bar]
        val = 0.0
        for idx, freq in enumerate(chord):
            detune = 1.0 + 0.002 * math.sin(2.0 * math.pi * (0.3 + idx * 0.1) * t)
            val += 0.16 * math.sin(2.0 * math.pi * freq * detune * t)
        # Soft pulse shimmer
        arp_freq = chord[int(t * 4) % len(chord)] * 2.0
        arp_env = math.exp(-8.0 * (t % 0.25))
        val += 0.07 * arp_env * math.sin(2.0 * math.pi * arp_freq * t)
        out[i] = val * (0.65 + 0.35 * fade)
    return out


def _gen_music_combat() -> List[float]:
    """8-second energetic electronic battle loop at 120 BPM."""
    dur = 8.0
    count = int(dur * SAMPLE_RATE)
    bass_notes = [55.0, 55.0, 65.41, 73.42, 55.0, 55.0, 82.41, 73.42]
    arp_notes = [220.0, 261.63, 329.63, 440.0, 392.0, 329.63, 293.66, 329.63]
    rng = random.Random(7)
    out = [0.0] * count
    for i in range(count):
        t = i / SAMPLE_RATE
        beat = t * 2.0  # 120 BPM = 2 beats/sec
        step_idx = int(beat * 2) % len(bass_notes)
        sub_t = (beat * 2) % 1.0

        # Driving saw-like bass
        bf = bass_notes[step_idx]
        bass_env = math.exp(-4.5 * sub_t)
        bass = (
            math.sin(2.0 * math.pi * bf * t)
            + 0.45 * math.sin(4.0 * math.pi * bf * t)
            + 0.2 * math.sin(6.0 * math.pi * bf * t)
        ) * bass_env * 0.22

        # Synth arpeggio
        af = arp_notes[int(beat * 4) % len(arp_notes)]
        arp_env = math.exp(-9.0 * ((beat * 4) % 1.0))
        arp = math.sin(2.0 * math.pi * af * t) * arp_env * 0.11

        # Kick on quarter notes
        kick_t = beat % 1.0
        kick_freq = 45.0 + 110.0 * math.exp(-26.0 * kick_t)
        kick = math.sin(2.0 * math.pi * kick_freq * kick_t) * math.exp(-12.0 * kick_t) * 0.28

        # Crisp off-beat hi-hat
        hat_t = (beat + 0.5) % 1.0
        hat = (rng.random() * 2.0 - 1.0) * math.exp(-45.0 * hat_t) * 0.08

        out[i] = max(-0.85, min(0.85, bass + arp + kick + hat))
    return out


def ensure_audio_assets(audio_dir: Path) -> dict[str, Path]:
    """Generate all missing procedural WAV assets and return name->Path mapping."""
    audio_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(101)

    generators: dict[str, Callable[[], List[float]]] = {
        "music_menu": _gen_music_menu,
        "music_combat": _gen_music_combat,
        "shoot_assault": lambda: _synth_samples(
            0.16,
            lambda t, _: (
                0.55 * math.sin(2 * math.pi * (420 * math.exp(-22 * t) + 95) * t)
                + 0.35 * (rng.random() * 2 - 1) * math.exp(-32 * t)
            ) * _env_exp(t, 0.004, 24),
        ),
        "shoot_sniper": lambda: _synth_samples(
            0.34,
            lambda t, _: (
                0.6 * math.sin(2 * math.pi * (950 * math.exp(-14 * t) + 110) * t)
                + 0.45 * (rng.random() * 2 - 1) * math.exp(-16 * t)
            ) * _env_exp(t, 0.003, 12),
        ),
        "shoot_shotgun": lambda: _synth_samples(
            0.28,
            lambda t, _: (
                0.55 * math.sin(2 * math.pi * (240 * math.exp(-18 * t) + 55) * t)
                + 0.65 * (rng.random() * 2 - 1) * math.exp(-18 * t)
            ) * _env_exp(t, 0.004, 14),
        ),
        "shoot_enemy": lambda: _synth_samples(
            0.2,
            lambda t, _: 0.5 * math.sin(2 * math.pi * (680 - 380 * t * 3) * t) * _env_exp(t, 0.005, 18),
        ),
        "melee_swing": lambda: _synth_samples(
            0.2,
            lambda t, _: (
                0.45 * math.sin(2 * math.pi * (260 + 480 * math.sin(t * 14)) * t)
                + 0.3 * (rng.random() * 2 - 1)
            ) * math.sin(math.pi * min(1.0, t / 0.2)),
        ),
        "melee_heavy": lambda: _synth_samples(
            0.32,
            lambda t, _: (
                0.65 * math.sin(2 * math.pi * (170 * math.exp(-8 * t) + 50) * t)
                + 0.35 * (rng.random() * 2 - 1) * math.exp(-12 * t)
            ) * _env_exp(t, 0.008, 10),
        ),
        "hit_marker": lambda: _synth_samples(
            0.08,
            lambda t, _: 0.6 * math.sin(2 * math.pi * 1320 * t) * _env_exp(t, 0.002, 48),
        ),
        "hit_flesh": lambda: _synth_samples(
            0.12,
            lambda t, _: (
                0.5 * math.sin(2 * math.pi * 140 * t)
                + 0.35 * (rng.random() * 2 - 1)
            ) * _env_exp(t, 0.003, 30),
        ),
        "reload": lambda: _synth_samples(
            0.22,
            lambda t, _: (
                0.45 * math.sin(2 * math.pi * (520 if t < 0.09 else 780) * t)
                * math.exp(-35 * (t % 0.11))
            ),
        ),
        "jump": lambda: _synth_samples(
            0.15,
            lambda t, _: 0.4 * math.sin(2 * math.pi * (180 + 900 * t) * t) * _env_exp(t, 0.01, 18),
        ),
        "step": lambda: _synth_samples(
            0.07,
            lambda t, _: (0.3 * math.sin(2 * math.pi * 95 * t) + 0.35 * (rng.random() * 2 - 1)) * _env_exp(t, 0.003, 55),
        ),
        "death": lambda: _synth_samples(
            0.52,
            lambda t, _: (
                0.55 * math.sin(2 * math.pi * (240 * math.exp(-4 * t) + 42) * t)
                + 0.45 * (rng.random() * 2 - 1) * math.exp(-6 * t)
            ) * _env_exp(t, 0.005, 5.5),
        ),
        "pickup": lambda: _synth_samples(
            0.24,
            lambda t, _: (
                0.45 * math.sin(2 * math.pi * (587.33 if t < 0.11 else 880.0) * t)
                * _env_exp(t, 0.005, 14)
            ),
        ),
        "ui_click": lambda: _synth_samples(
            0.05,
            lambda t, _: 0.45 * math.sin(2 * math.pi * 960 * t) * _env_exp(t, 0.002, 65),
        ),
        "ui_hover": lambda: _synth_samples(
            0.035,
            lambda t, _: 0.28 * math.sin(2 * math.pi * 660 * t) * _env_exp(t, 0.002, 80),
        ),
        "victory": lambda: _synth_samples(
            0.65,
            lambda t, _: (
                0.35 * math.sin(2 * math.pi * 523.25 * t)
                + 0.30 * math.sin(2 * math.pi * 659.25 * t)
                + 0.30 * math.sin(2 * math.pi * 783.99 * t)
            ) * _env_exp(t, 0.015, 3.8),
        ),
    }

    paths: dict[str, Path] = {}
    for name, fn in generators.items():
        wav_path = audio_dir / f"{name}.wav"
        if not wav_path.exists():
            _write_wav(wav_path, fn())
        paths[name] = wav_path
    return paths
