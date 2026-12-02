"""Thumbnails as one Blender scene (owner 2026-12-02): Goli posed and lit with the story's real objects
(`goli3d/thumb_scene.py`), the camera close so he is as big as the person in the model thumbnail; then the light
blooms like a photo and the model's few huge words go on top (`thumb_remake._word`)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import logos
from . import thumb_engine as E
from . import thumb_remake as R

MODEL = Path(__file__).resolve().parents[1] / "goli3d" / "model.py"


def logo_png(name: str, color: tuple[int, int, int], folder: Path, size: int = 512) -> str:
    icon = logos.find(name)
    if not icon:
        raise ValueError(f"no real logo for {name!r}")
    f = folder / f"logo-{icon['slug']}-{'%02x%02x%02x' % color}.png"
    if not f.exists():
        logos._glyph(icon["svg"], size, color).save(f)
    return str(f)


def card_png(folder: Path, name: str, label: str, figures: list[str], top: str, bottom: str) -> str:
    """A phone card of our own: sky, ground, our stick figures in action, a view count."""
    w, h = 600, 1050
    im = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(im)
    d.rectangle((0, int(h * .64), w, h), fill=bottom)
    for i, c in enumerate(figures):
        x, y = int(w * (0.28 + 0.44 * i / max(1, len(figures) - 1))), int(h * .5)
        k = 2.6
        d.ellipse((x - 32 * k / 2.6 * 1.2, y - 120, x + 32 * k / 2.6 * 1.2, y - 44), fill=c)
        lw = 18
        d.line((x, y - 44, x, y + 70), fill=c, width=lw)
        arms = [((-60, 10), (60, -40)), ((-70, -50), (55, 20)), ((-50, 30), (70, -60))][i % 3]
        legs = [((-50, 160), (50, 160)), ((-70, 150), (40, 170)), ((-20, 170), (70, 140))][i % 3]
        d.line((x + arms[0][0], y + arms[0][1], x, y - 10, x + arms[1][0], y + arms[1][1]), fill=c, width=lw, joint="curve")
        d.line((x + legs[0][0], y + legs[0][1], x, y + 70, x + legs[1][0], y + legs[1][1]), fill=c, width=lw, joint="curve")
    font = ImageFont.truetype(str(E.FONTS / E.HEAVY), 120)
    d.text((34, h - 170), "▶" + label, font=font, fill="white", stroke_width=6, stroke_fill=(0, 0, 0))
    f = folder / f"card-{name}.png"
    im.save(f)
    return str(f)


def halo_png(folder: Path, color: tuple[int, int, int], size: int = 512) -> str:
    f = folder / f"halo-{'%02x%02x%02x' % color}.png"
    if not f.exists():
        im = Image.new("RGBA", (size, size))
        px = im.load()
        c = size / 2
        for y in range(size):
            for x in range(size):
                r = ((x - c) ** 2 + (y - c) ** 2) ** .5 / c
                a = max(0.0, 1 - r) ** 2.2
                px[x, y] = (*color, int(255 * a))
        im.save(f)
    return str(f)


def bloom(img: Image.Image, threshold: int = 205, radius: int = 34, strength: float = 0.9) -> Image.Image:
    """Bright light spills around itself like in a photo (the glow on the tiles, the jar, the crown)."""
    rgb = img.convert("RGB")
    bright = rgb.point(lambda v: 255 if v > threshold else v * 0.15)
    glow = bright.filter(ImageFilter.GaussianBlur(radius))
    glow = Image.blend(Image.new("RGB", rgb.size), glow, strength)
    return ImageChops.screen(rgb, glow)


def render_scene(spec: dict[str, Any], out: Path, samples: int = 96) -> Image.Image:
    run = dict(spec, bg="transparent", size=[1280, 720], samples=samples)
    raw = out.with_suffix(".raw.png")
    subprocess.run([sys.executable, str(MODEL), json.dumps(run), str(raw)], check=True)
    return Image.open(raw).convert("RGB")


def make(spec: dict[str, Any], words: list[dict], out: Path, samples: int = 96, overlay: list[dict] | None = None,
         glow: bool = True) -> tuple[Image.Image, list[str]]:
    base = render_scene(spec, out, samples)
    base = bloom(base) if glow else base
    bg = f"url({E._uri(base)}) center/cover"
    html = E._page("".join(R.DRAW[o["kind"]](o) for o in overlay or []) + "".join(R._word(w) for w in words), bg)
    img, hits = E.shoot(html)
    img = img.convert("RGB")
    img.save(out)
    return img, hits


def workdir() -> Path:
    return Path(tempfile.mkdtemp(prefix="thumb3d-"))
