"""A film's cover (owner 2026-12-25: the plain logo card "sucked... why couldn't you design something that is being shown inside the
video"): its best moments on a stage in the product's own colour, with its name. Made for every film by film-to-site.yml.

    film_cover.py film.mp4 film.json film.jpg [t1,t2,t3]
"""
from __future__ import annotations

import base64
import colorsys
import html
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

FONTS = Path(__file__).resolve().parents[1] / "assets/recipes/fonts"
W, H = 1280, 720


def small(f: np.ndarray) -> np.ndarray:
    return cv2.resize(f, (160, 90), interpolation=cv2.INTER_AREA)


def rich(f: np.ndarray) -> float:
    """How much there is to see: drawn detail, colour, and not one flat field."""
    s = small(f)
    hsv = cv2.cvtColor(s, cv2.COLOR_BGR2HSV)
    detail = float((cv2.Canny(cv2.cvtColor(s, cv2.COLOR_BGR2GRAY), 60, 140) > 0).mean())
    colour = float(((hsv[..., 1] > 70) & (hsv[..., 2] > 60)).mean())
    q = (s // 32).reshape(-1, 3).astype(int)
    flat = np.bincount(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2]).max() / len(q)
    return min(detail, .22) * 2.2 + min(colour, .6) * .8 + (1 - flat) * .7


def apart(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.abs(small(a).astype(int) - small(b).astype(int)).mean())


def choose(frames: list[tuple[float, np.ndarray, float]], seconds: float) -> list[np.ndarray]:
    """3 moments: rich, standing still (a frame in mid-move is a blur), none of them the closing logo, each a different picture."""
    end = frames[-1][1]
    ok = [(rich(f) - min(move, 20) / 25, t, f) for t, f, move in frames if .05 * seconds < t < .86 * seconds and apart(f, end) > 14]
    ok = sorted(ok or [(rich(f), t, f) for t, f, _ in frames], key=lambda x: -x[0])
    for gap, differs in ((.14, 22), (.08, 14), (0, 6), (0, 0)):
        got: list = []
        for s, t, f in ok:
            if len(got) < 3 and all(abs(t - u) >= gap * seconds and apart(f, g) >= differs for u, g in got):
                got.append((t, f))
        if len(got) == 3:
            break
    return [f for _, f in got]


def stage(frames: list[np.ndarray], end: np.ndarray) -> tuple[str, str]:
    """The product's own colour: its closing card's when that has one, else the strongest colour of the film. Never plain white."""
    ground = np.median(small(end).reshape(-1, 3), axis=0)[::-1] / 255
    h, s, v = colorsys.rgb_to_hsv(*ground)
    if .18 < s < .5 and v > .6:      # a soft brand colour (Tonen's pink): the same colour, deep enough for white words
        s, v = .6, .62
    elif s < .3 or v < .25:
        px = np.concatenate([small(f).reshape(-1, 3) for f in [end, *frames]])
        hsv = cv2.cvtColor(px.reshape(1, -1, 3), cv2.COLOR_BGR2HSV)[0]
        weight = np.concatenate([np.full(90 * 160, 40 if i == 0 else 1) for i in range(len(frames) + 1)])
        keep = (hsv[:, 1] > 95) & (hsv[:, 2] > 90)
        if keep.sum() > 60:
            hue = np.bincount(hsv[keep, 0], weights=weight[keep] * (hsv[keep, 1] / 255.), minlength=180)
            hue = np.convolve(np.r_[hue[-6:], hue, hue[:6]], np.ones(13), "same")[6:-6]
            h, s, v = hue.argmax() / 180, .72, .6
        else:
            h, s, v = .62, .25, .2
    s, v = min(s, .82), min(v, .78)
    if .04 < h < .14 and v < .62:      # orange and gold go muddy when dark
        s, v = .85, .72
    rgb = lambda k, q=1.: "#%02x%02x%02x" % tuple(round(255 * c) for c in colorsys.hsv_to_rgb(h, min(1, s * q), min(1, v * k)))
    return rgb(1.0), rgb(.5, 1.1)


def page(product: str, about: str, shots: list[np.ndarray], colours: tuple[str, str]) -> str:
    img = ["data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", f, [1, 93])[1]).decode() for f in shots]
    size = 108
    face = "".join(f"@font-face{{font-family:I;font-weight:{w};src:url(data:font/woff2;base64,{base64.b64encode((FONTS / f'inter-latin-{w}-normal.woff2').read_bytes()).decode()})}}"
                   for w in (500, 700))
    return f"""<!doctype html><meta charset=utf-8><style>{face}*{{margin:0;box-sizing:border-box}}body{{width:{W}px;height:{H}px;overflow:hidden;position:relative;
font-family:I;color:#fff;background:linear-gradient(115deg,{colours[1]},{colours[0]})}}
img{{position:absolute;aspect-ratio:16/9;object-fit:cover;border-radius:18px;box-shadow:0 26px 60px rgba(0,0,0,.42),0 0 0 1px rgba(255,255,255,.16)}}
.b{{width:520px;right:-70px;top:-34px;transform:rotate(5deg)}}.c{{width:520px;right:-40px;bottom:-46px;transform:rotate(-4deg)}}.a{{width:760px;right:56px;top:146px;transform:rotate(-1.5deg)}}
div{{position:absolute;left:56px;top:0;bottom:0;width:390px;display:flex;flex-direction:column;justify-content:center;gap:20px}}
h1{{font-size:{size}px;line-height:.98;font-weight:700;letter-spacing:-.045em;width:max-content;max-width:390px}}p{{font-size:31px;line-height:1.28;font-weight:500;opacity:.92;letter-spacing:-.015em}}
</style><img class=b src="{img[1]}"><img class=c src="{img[2]}"><img class=a src="{img[0]}"><div><h1>{html.escape(product)}</h1><p>{html.escape(about)}</p></div>
<script>document.fonts.ready.then(()=>{{const h=document.querySelector("h1");let s={size};while((h.scrollWidth>390||h.offsetHeight>240)&&s>40)h.style.fontSize=(s-=2)+"px"}})</script>"""


def draw(markup: str, out: Path) -> None:
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "c.html").write_text(markup, encoding="utf-8")
        subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--hide-scrollbars", f"--window-size={W},{H}", f"--screenshot={d}/c.png", f"file://{d}/c.html"],
                       check=True, capture_output=True, timeout=90)
        shot = cv2.imread(f"{d}/c.png")[:H, :W]
        if shot.shape[:2] != (H, W) or shot.std() < 8:
            raise RuntimeError("the cover is empty")
        cv2.imwrite(str(out), shot, [1, 90])


def read(film: Path) -> tuple[list[tuple[float, np.ndarray, float]], float]:
    v = cv2.VideoCapture(str(film))
    fps, k, before, frames = v.get(cv2.CAP_PROP_FPS) or 30, 0, None, []
    step = max(1, round(fps / 4))
    while True:
        ok, f = v.read()
        if not ok:
            break
        if k % step == step - 1:
            before = f
        elif k % step == 0 and k:
            frames.append((k / fps, f if f.shape[1] <= 1920 else cv2.resize(f, (1920, 1080)), apart(f, before)))
        k += 1
    return frames, k / fps


def main() -> None:
    film, facts, out = map(Path, sys.argv[1:4])
    d = json.loads(facts.read_text(encoding="utf-8"))
    frames, seconds = read(film)
    at = [float(t) for t in (sys.argv[4].split(",") if len(sys.argv) > 4 else d.get("cover") or [])]
    shots = [min(frames, key=lambda x: abs(x[0] - t))[1] for t in at] if len(at) == 3 else choose(frames, seconds)
    draw(page(d["product"], d.get("about") or "", shots, stage(shots, frames[-1][1])), out)


if __name__ == "__main__":
    main()
