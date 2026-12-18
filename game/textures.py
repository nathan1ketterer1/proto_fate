"""Procedural sci-fi arena textures cached to disk via Pillow (or pure PNG fallback)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict


def ensure_textures(tex_dir: Path) -> Dict[str, Path]:
    """Generate crisp procedural textures for the Citadelle Aether arena."""
    tex_dir.mkdir(parents=True, exist_ok=True)
    names = ("floor_grid", "wall_panel", "platform_hex", "ramp_chevron", "cover_armor", "pillar_tech")
    paths = {n: tex_dir / f"{n}.png" for n in names}
    if all(p.exists() for p in paths.values()):
        return paths

    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return {}

    # 1. Floor grid (dark slate with subtle cyan tech grid)
    if not paths["floor_grid"].exists():
        img = Image.new("RGB", (256, 256), (26, 32, 46))
        d = ImageDraw.Draw(img)
        for i in range(0, 256, 32):
            col = (44, 72, 102) if i % 128 == 0 else (33, 44, 64)
            d.line([(i, 0), (i, 255)], fill=col, width=2 if i % 128 == 0 else 1)
            d.line([(0, i), (255, i)], fill=col, width=2 if i % 128 == 0 else 1)
        d.rectangle([4, 4, 251, 251], outline=(52, 95, 130), width=1)
        img.save(paths["floor_grid"])

    # 2. Wall panel
    if not paths["wall_panel"].exists():
        img = Image.new("RGB", (256, 256), (38, 46, 62))
        d = ImageDraw.Draw(img)
        d.rectangle([8, 8, 248, 248], outline=(62, 80, 105), width=4)
        d.rectangle([28, 36, 228, 220], fill=(46, 56, 76), outline=(28, 34, 48), width=3)
        d.line([(28, 128), (228, 128)], fill=(68, 118, 156), width=3)
        img.save(paths["wall_panel"])

    # 3. Platform deck
    if not paths["platform_hex"].exists():
        img = Image.new("RGB", (256, 256), (48, 58, 78))
        d = ImageDraw.Draw(img)
        for y in range(0, 256, 64):
            for x in range(0, 256, 64):
                d.rectangle([x + 3, y + 3, x + 60, y + 60], fill=(56, 68, 92), outline=(85, 135, 175), width=2)
        img.save(paths["platform_hex"])

    # 4. Ramp chevron
    if not paths["ramp_chevron"].exists():
        img = Image.new("RGB", (256, 256), (52, 60, 74))
        d = ImageDraw.Draw(img)
        for y in range(16, 256, 48):
            d.polygon([(32, y + 20), (128, y), (224, y + 20), (224, y + 30), (128, y + 10), (32, y + 30)], fill=(235, 165, 45))
        img.save(paths["ramp_chevron"])

    # 5. Cover armor
    if not paths["cover_armor"].exists():
        img = Image.new("RGB", (256, 256), (62, 74, 96))
        d = ImageDraw.Draw(img)
        d.rectangle([6, 6, 250, 250], outline=(95, 120, 150), width=6)
        d.line([(6, 6), (250, 250)], fill=(50, 60, 80), width=4)
        d.line([(250, 6), (6, 250)], fill=(50, 60, 80), width=4)
        d.rectangle([80, 108, 176, 148], fill=(40, 180, 220))
        img.save(paths["cover_armor"])

    # 6. Pillar tech
    if not paths["pillar_tech"].exists():
        img = Image.new("RGB", (256, 256), (42, 50, 68))
        d = ImageDraw.Draw(img)
        for y in range(16, 256, 40):
            d.rectangle([16, y, 240, y + 14], fill=(64, 84, 112))
        d.rectangle([118, 0, 138, 255], fill=(55, 195, 235))
        img.save(paths["pillar_tech"])

    return paths
