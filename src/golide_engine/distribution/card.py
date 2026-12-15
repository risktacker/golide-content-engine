"""A post card made in code (owner: "images made in code, like the thumbnails"): the approved sky look, Inter."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SKY = {"bg": (232, 243, 253), "ink": (11, 26, 43), "ink2": (70, 96, 122), "accent": (14, 165, 233), "card": (255, 255, 255)}


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for name in (("Inter-Bold.otf", "InterDisplay-Bold.otf", "DejaVuSans-Bold.ttf") if bold else
                 ("Inter-Regular.otf", "DejaVuSans.ttf")):
        for root in ("/usr/share/fonts/opentype/inter", "/usr/share/fonts/truetype/inter", "/usr/share/fonts/truetype/dejavu"):
            p = Path(root) / name
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _wrap(d: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def make(headline: str, points: list[str], footer: str, out: Path, size=(1080, 1350)) -> Path:
    W, H = size
    im = Image.new("RGB", size, SKY["bg"])
    d = ImageDraw.Draw(im)
    for r in range(0, 900, 6):     # a soft lift at the top centre
        a = max(0, 18 - r // 50)
        d.ellipse((W / 2 - r, -r * 0.6, W / 2 + r, r * 0.6), outline=tuple(min(255, c + a) for c in SKY["bg"]))
    pad = 90
    d.rounded_rectangle((pad - 30, 170, W - pad + 30, H - 190), 36, fill=SKY["card"], outline=(214, 230, 245), width=2)
    hf = _font(76, True)
    y = 240
    for line in _wrap(d, headline, hf, W - 2 * pad - 40)[:4]:
        d.text((pad + 10, y), line, font=hf, fill=SKY["ink"])
        y += 90
    d.rectangle((pad + 10, y + 14, pad + 130, y + 22), fill=SKY["accent"])
    y += 70
    bf = _font(44)
    for pt in points[:5]:
        wrapped = _wrap(d, pt, bf, W - 2 * pad - 90)[:2]
        d.ellipse((pad + 14, y + 16, pad + 34, y + 36), fill=SKY["accent"])
        for i, line in enumerate(wrapped):
            d.text((pad + 60, y + i * 54), line, font=bf, fill=SKY["ink2"])
        y += 54 * len(wrapped) + 30
        if y > H - 300:
            break
    ff = _font(40, True)
    d.text((pad, H - 130), footer, font=ff, fill=SKY["accent"])
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "PNG")
    return out
