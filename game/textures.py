"""In-memory procedural sci-fi arena textures generated directly via Panda3D PNMImage."""

from __future__ import annotations

from typing import Dict, Tuple

from panda3d.core import PNMImage, Texture as PandaTexture


def _c(r: int, g: int, b: int) -> Tuple[float, float, float]:
    return (r / 255.0, g / 255.0, b / 255.0)


def _fill_rect(img: PNMImage, x0: int, y0: int, x1: int, y1: int, rgb: Tuple[float, float, float]) -> None:
    w, h = img.getXSize(), img.getYSize()
    xa, xb = max(0, min(x0, x1)), min(w - 1, max(x0, x1))
    ya, yb = max(0, min(y0, y1)), min(h - 1, max(y0, y1))
    r, g, b = rgb
    for y in range(ya, yb + 1):
        for x in range(xa, xb + 1):
            img.setXel(x, y, r, g, b)


def _stroke_rect(
    img: PNMImage,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    rgb: Tuple[float, float, float],
    width: int = 1,
) -> None:
    for t in range(width):
        _fill_rect(img, x0 + t, y0 + t, x1 - t, y0 + t, rgb)
        _fill_rect(img, x0 + t, y1 - t, x1 - t, y1 - t, rgb)
        _fill_rect(img, x0 + t, y0 + t, x0 + t, y1 - t, rgb)
        _fill_rect(img, x1 - t, y0 + t, x1 - t, y1 - t, rgb)


def _draw_line(
    img: PNMImage,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    rgb: Tuple[float, float, float],
    thickness: int = 1,
) -> None:
    w, h = img.getXSize(), img.getYSize()
    steps = max(abs(x1 - x0), abs(y1 - y0), 1)
    r, g, b = rgb
    half = thickness // 2
    for s in range(steps + 1):
        t = s / steps
        cx = int(round(x0 + (x1 - x0) * t))
        cy = int(round(y0 + (y1 - y0) * t))
        for dy in range(-half, half + 1):
            for dx in range(-half, half + 1):
                px, py = cx + dx, cy + dy
                if 0 <= px < w and 0 <= py < h:
                    img.setXel(px, py, r, g, b)


def build_arena_images(size: int = 128) -> Dict[str, PNMImage]:
    """Generate crisp in-memory PNMImage textures without any external files or Pillow."""
    images: Dict[str, PNMImage] = {}

    # 1. Floor grid (dark slate with cyan tech grid)
    floor = PNMImage(size, size)
    floor.fill(*_c(26, 32, 46))
    sub_step = max(8, size // 8)
    maj_step = max(16, size // 2)
    for i in range(0, size, sub_step):
        col = _c(44, 72, 102) if i % maj_step == 0 else _c(33, 44, 64)
        w = 2 if i % maj_step == 0 else 1
        _fill_rect(floor, i, 0, min(size - 1, i + w - 1), size - 1, col)
        _fill_rect(floor, 0, i, size - 1, min(size - 1, i + w - 1), col)
    _stroke_rect(floor, 2, 2, size - 3, size - 3, _c(52, 95, 130), width=1)
    images["floor_grid"] = floor

    # 2. Wall panel
    wall = PNMImage(size, size)
    wall.fill(*_c(38, 46, 62))
    _stroke_rect(wall, 4, 4, size - 5, size - 5, _c(62, 80, 105), width=2)
    _fill_rect(wall, 14, 18, size - 15, size - 19, _c(46, 56, 76))
    _stroke_rect(wall, 14, 18, size - 15, size - 19, _c(28, 34, 48), width=2)
    _fill_rect(wall, 14, size // 2 - 1, size - 15, size // 2 + 1, _c(68, 118, 156))
    images["wall_panel"] = wall

    # 3. Platform deck
    plat = PNMImage(size, size)
    plat.fill(*_c(48, 58, 78))
    tile = size // 4
    for y in range(0, size, tile):
        for x in range(0, size, tile):
            _fill_rect(plat, x + 2, y + 2, x + tile - 3, y + tile - 3, _c(56, 68, 92))
            _stroke_rect(plat, x + 2, y + 2, x + tile - 3, y + tile - 3, _c(85, 135, 175), width=1)
    images["platform_hex"] = plat

    # 4. Ramp chevron
    ramp = PNMImage(size, size)
    ramp.fill(*_c(52, 60, 74))
    amber = _c(235, 165, 45)
    step = max(20, size // 5)
    for y in range(8, size - 12, step):
        _draw_line(ramp, 16, y + 10, size // 2, y, amber, thickness=3)
        _draw_line(ramp, size // 2, y, size - 16, y + 10, amber, thickness=3)
    images["ramp_chevron"] = ramp

    # 5. Cover armor
    cover = PNMImage(size, size)
    cover.fill(*_c(62, 74, 96))
    _stroke_rect(cover, 3, 3, size - 4, size - 4, _c(95, 120, 150), width=3)
    _draw_line(cover, 4, 4, size - 5, size - 5, _c(50, 60, 80), thickness=2)
    _draw_line(cover, size - 5, 4, 4, size - 5, _c(50, 60, 80), thickness=2)
    _fill_rect(cover, size // 3, size // 2 - 10, (size * 2) // 3, size // 2 + 10, _c(40, 180, 220))
    images["cover_armor"] = cover

    # 6. Pillar tech
    pillar = PNMImage(size, size)
    pillar.fill(*_c(42, 50, 68))
    for y in range(8, size - 8, max(16, size // 6)):
        _fill_rect(pillar, 8, y, size - 9, y + 7, _c(64, 84, 112))
    _fill_rect(pillar, size // 2 - 5, 0, size // 2 + 5, size - 1, _c(55, 195, 235))
    images["pillar_tech"] = pillar

    return images


def build_arena_textures(size: int = 128) -> Dict[str, object]:
    """Build ready-to-use in-memory Ursina Texture objects (safe fallback to empty dict)."""
    try:
        from ursina import Texture  # type: ignore

        textures: Dict[str, object] = {}
        for name, img in build_arena_images(size=size).items():
            ptex = PandaTexture(name)
            ptex.load(img)
            ptex.setOrigFileXSize(img.getXSize())
            ptex.setOrigFileYSize(img.getYSize())
            tex = Texture(ptex, filtering="mipmap")
            tex._cached_image = None
            tex.path = None
            tex.repeat = True
            textures[name] = tex
        return textures
    except Exception:
        return {}
