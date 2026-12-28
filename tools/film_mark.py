"""The small GOLIDE logo on a 20-second sample (owner 2026-12-27: "watch only, a small logo on the video"). A paid video never gets it.

    film_mark.py film.mp4 marked.mp4

It stands in the quieter lower corner for the whole film, in dark or white ink, whichever the picture behind it needs at that moment.
"""
from __future__ import annotations

import math
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = Path(__file__).resolve().parents[1] / "assets/fonts"
GOLD = (214, 164, 50)


def logo(height: int, ink: tuple[int, int, int]) -> Image.Image:
    """The mark and the word, as in the site's app/brand-mark.tsx."""
    k = height * 4 / 64
    dots = [(32 + 22 * math.cos(math.radians(-40 + i * 29)), 32 + 22 * math.sin(math.radians(-40 + i * 29)), 2 + i * .22, ink) for i in range(11)]
    font = ImageFont.truetype(str(FONT / "Poppins-Regular.ttf"), round(30 * k))
    word, gap = "GOLIDE", 5 * k
    wide = round(70 * k + sum(font.getlength(c) + gap for c in word))
    im = Image.new("RGBA", (wide, round(64 * k)), (*ink, 0))
    d = ImageDraw.Draw(im)
    for x, y, r, c in [*dots, (44, 32, 3.8, GOLD)]:
        d.ellipse([(x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k], fill=(*c, 255))
    x = 68 * k
    for c in word:
        d.text((x, 32 * k), c, font=font, fill=(*ink, 255), anchor="lm", stroke_width=round(.5 * k), stroke_fill=(*ink, 255))
        x += font.getlength(c) + gap
    im = im.resize((wide // 4, height), Image.LANCZOS)
    # a soft glow of the other ink: on TixSight the logo stood half on a white card and half on black, and half of it was gone
    pad, other = height // 3, (0, 0, 0) if sum(ink) > 380 else (255, 255, 255)
    whole = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (*ink, 0))
    whole.paste(im, (pad, pad))
    glow = Image.new("RGBA", whole.size, (*other, 0))
    glow.putalpha(whole.getchannel("A").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(height / 14)).point(lambda a: min(165, round(a * 1.1))))
    whole.putalpha(whole.getchannel("A").point(lambda a: round(a * .94)))
    return Image.alpha_composite(glow, whole)


def spans(dark: list[bool], step: float) -> list[tuple[float, float]]:
    """The stretches that need the white logo; a flicker under half a second is not a change."""
    least, runs, out, i = max(1, round(.5 / step)), [], [], 0
    for v in dark:
        if runs and runs[-1][0] == v:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    for n, run in enumerate(runs):
        if n and run[1] < least:
            run[0] = runs[n - 1][0]
    for v, n in runs:
        a, b = i * step, (i + n) * step
        if v:
            if out and abs(out[-1][1] - a) < 1e-6:
                out[-1] = (out[-1][0], b)
            else:
                out.append((a, b))
        i += n
    return out


def mark(film: str, out: str) -> dict:
    v = cv2.VideoCapture(film)
    fps, w, h = v.get(cv2.CAP_PROP_FPS) or 30, int(v.get(cv2.CAP_PROP_FRAME_WIDTH)), int(v.get(cv2.CAP_PROP_FRAME_HEIGHT))
    height, m = round(min(w, h) * .046), round(min(w, h) * .02)
    size = logo(height, (17, 17, 17)).size
    spots = {"right": (w - size[0] - m, h - size[1] - m), "left": (m, h - size[1] - m)}
    busy, light, every, n = {s: 0.0 for s in spots}, {s: [] for s in spots}, max(1, round(fps / 10)), 0
    while v.grab():
        if n % every == 0:
            f = cv2.cvtColor(v.retrieve()[1], cv2.COLOR_BGR2GRAY)
            for s, (x, y) in spots.items():
                p = f[y:y + size[1], x:x + size[0]]
                busy[s] += float((cv2.Canny(p, 60, 140) > 0).mean())
                light[s].append(float(np.median(p)))
        n += 1
    side = "left" if busy["left"] < busy["right"] * .6 else "right"
    white = spans([x < 128 for x in light[side]], every / fps)
    when = "+".join(f"between(t,{a:.3f},{b - .001:.3f})" for a, b in white) or "0"
    x, y = spots[side]
    with tempfile.TemporaryDirectory() as t:
        logo(height, (17, 17, 17)).save(f"{t}/dark.png")
        logo(height, (255, 255, 255)).save(f"{t}/white.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", film, "-i", f"{t}/dark.png", "-i", f"{t}/white.png", "-filter_complex",
                        f"[0:v][1:v]overlay={x}:{y}:enable='not({when})'[a];[a][2:v]overlay={x}:{y}:enable='{when}',format=yuv420p[v]",
                        "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-c:a", "copy", "-movflags", "+faststart", out], check=True)
    return {"side": side, "white": white}


if __name__ == "__main__":
    print(mark(*sys.argv[1:3]))
