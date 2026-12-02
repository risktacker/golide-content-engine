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


def grade(img: Image.Image, saturation: float = 1.1, contrast: float = 1.03) -> Image.Image:
    """Lightroom-style finish on the set (owner 2026-12-02: "normalize colors, saturation, lightings, glowings"):
    AgX's soft roll-off is lifted back to clean contrast and full colour, alpha untouched."""
    from PIL import ImageEnhance
    rgb, a = img.convert("RGB"), img.getchannel("A")
    rgb = ImageEnhance.Contrast(ImageEnhance.Color(rgb).enhance(saturation)).enhance(contrast)
    out = rgb.convert("RGBA")
    out.putalpha(a)
    return out


def glow_layer(img: Image.Image, threshold: int = 230, radius: int = 40, strength: float = 0.8) -> Image.Image:
    """Only the truly lit parts (emissive logos, halos, the jar) spill light onto the background, as their own layer
    under the set, so nothing goes milky."""
    rgb = img.convert("RGB")
    a = img.getchannel("A")
    lum = rgb.convert("L").point(lambda v: 255 if v > threshold else 0)
    lum = ImageChops.multiply(lum, a)
    lit = Image.composite(rgb, Image.new("RGB", rgb.size), lum).filter(ImageFilter.GaussianBlur(radius))
    alpha = lit.convert("L").point(lambda v: min(255, int(v * 2.2 * strength)))
    out = lit.convert("RGBA")
    out.putalpha(alpha)
    return out


def render_scene(spec: dict[str, Any], out: Path, samples: int = 96) -> Image.Image:
    run = dict({"view": "Standard", "look": "Medium High Contrast", "exposure": -0.35}, **spec)
    run.update(bg="transparent", size=[1280, 720], samples=samples, plain_face=True)
    raw = out.with_suffix(".raw.png")
    subprocess.run([sys.executable, str(MODEL), json.dumps(run), str(raw)], check=True)
    return Image.open(raw).convert("RGBA")


def make(spec: dict[str, Any], words: list[dict], out: Path, samples: int = 96, overlay: list[dict] | None = None,
         bg: str = "#0b1233", lights: list[dict] | None = None, front_words: list[dict] | None = None
         ) -> tuple[Image.Image, list[str]]:
    """Background and its lights (CSS, exact colours) -> the set's own glow -> the words -> the set (Goli and the
    objects, graded) -> overlays and any words meant to sit in front."""
    scene = grade(render_scene(spec, out, samples))
    glow = glow_layer(scene)
    img = lambda im, z: (f'<img src="{E._uri(im)}" style="position:absolute;left:0;top:0;width:{E.W}px;'
                         f'height:{E.H}px">')
    body = ("".join(R._light(l) for l in lights or []) + img(glow, 1)
            + "".join(R._word(w) for w in words) + img(scene, 3)
            + "".join(R.DRAW[o["kind"]](o) for o in overlay or []) + "".join(R._word(w) for w in front_words or []))
    page = E._page(body, bg)
    shot, hits = E.shoot(page)
    shot = shot.convert("RGB")
    shot.save(out)
    return shot, hits


def workdir() -> Path:
    return Path(tempfile.mkdtemp(prefix="thumb3d-"))
