"""Preview (owner 2026-12-02, "Go"): three of our last thumbnails remade from their model thumbnails, element for
element, with Goli in the person's place. Writes OUT/remake-N.png and OUT/compare-N.png (model | old ours | new)."""
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

from golide_engine.vector.thumb_remake import render

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "remake-out")
OUT.mkdir(parents=True, exist_ok=True)
CLAUDE = {"logo": "claude", "bg": "linear-gradient(145deg,#ff9e66,#d9572b)", "fg": "#fff8f0", "glow": "rgba(255,130,60,.9)"}

SPECS = [
    ("5Qzx2lgvnn4", "q_xzWupunSY", {
        "bg": "radial-gradient(ellipse at 50% 55%,#1d2f6b 0%,#0b1233 55%,#05081a 100%)",
        "lights": [{"x": 640, "y": 470, "r": 420, "color": "#3d6dff", "a": .55}],
        "items": [
            {"kind": "card", "x": 30, "y": 170, "w": 210, "h": 390, "ry": 22, "rot": -6, "label": "28M",
             "figures": ["#8b2ae8", "#e8322a"], "top": "#b7dcf2", "bottom": "#5f8f36"},
            {"kind": "card", "x": 215, "y": 230, "w": 190, "h": 350, "ry": 16, "rot": -3, "label": "20M",
             "figures": ["#3aa83a", "#7a4a1e"], "top": "#c9e4f5", "bottom": "#6d9a3f"},
            {"kind": "card", "x": 875, "y": 230, "w": 190, "h": 350, "ry": -16, "rot": 3, "label": "10M+",
             "figures": ["#28b8ff", "#ff7a1a"], "top": "#d9ecf8", "bottom": "#c25a1c"},
            {"kind": "card", "x": 1040, "y": 170, "w": 210, "h": 390, "ry": -22, "rot": 6, "label": "10M+",
             "figures": ["#1f7dff", "#e8322a", "#2bb34a"], "top": "#cfe6f6", "bottom": "#7c7c7c"},
        ],
        "goli": {"pose": "explain", "expression": "excited", "x": 640, "bottom": 735, "h": 560, "upper": .82,
                 "front": [dict(CLAUDE, kind="app", x=548, y=470, size=180),
                           {"kind": "crown", "x": 556, "y": 400, "size": 120, "rot": -14}]},
        "words": [{"text": "FACELESS", "x": 250, "y": 14, "size": 190, "color": "#ffffff", "fit": 800}],
    }),
    ("Er6IZWoVGnc", "O_-QoxNBDX0", {
        "bg": "linear-gradient(180deg,#f4f4f6 0%,#e9e9ee 100%)",
        "lights": [{"x": 980, "y": 470, "r": 230, "color": "#ff8a3d", "a": .55}],
        "items": [{"kind": "arrow", "x1": 1150, "y1": 160, "x2": 1060, "y2": 330, "color": "#111"}],
        "goli": {"pose": "explain", "expression": "happy", "x": 560, "bottom": 760, "h": 560, "upper": .8,
                 "front": [{"kind": "laptop", "x": 330, "y": 560, "w": 330, "logo": "apple"},
                           dict(CLAUDE, kind="app", x=880, y=360, size=210, bg="linear-gradient(145deg,#ffffff,#f1ece6)",
                                fg="#e06a2c", glow="rgba(255,140,60,.75)")]},
        "words": [{"text": "Claude apps", "x": 330, "y": 30, "size": 150, "color": "#111", "fit": 900, "spacing": -5}],
        "extra_items_top": [dict(CLAUDE, kind="app", x=150, y=40, size=150, glow="rgba(255,130,60,.35)")],
    }),
    ("h4QY7d-OFe0", "ihElfZhR-eI", {
        "bg": "radial-gradient(ellipse at 30% 60%,#0f2a1e 0%,#06110d 55%,#020504 100%)",
        "lights": [{"x": 230, "y": 330, "r": 330, "color": "#3cff6a", "a": .45},
                   {"x": 420, "y": 600, "r": 220, "color": "#2b8cff", "a": .5},
                   {"x": 1000, "y": 360, "r": 380, "color": "#7dff3a", "a": .18}],
        "items": [{"kind": "jar", "x": 80, "y": 70, "w": 300, "h": 470, "glow": "#4dff6a",
                   "inside": dict(CLAUDE, kind="app", size=170, bg="linear-gradient(145deg,#7dff7a,#2fb84a)",
                                  fg="#ecffec", glow="rgba(120,255,120,.8)")},
                  {"kind": "app", "logo": "deepseek", "x": 300, "y": 380, "size": 240, "rot": -4,
                   "bg": "linear-gradient(145deg,#ffffff,#e9eef8)", "fg": "#4d6bfe", "glow": "rgba(60,140,255,.9)"}],
        "goli": {"pose": "shock", "expression": "astonished", "x": 610, "bottom": 750, "h": 400, "upper": .7},
        "words": [{"text": "CLAUDE CODE", "x": 850, "y": 120, "size": 74, "color": "#f2f2f2", "fit": 400},
                  {"text": "CLONED", "x": 830, "y": 205, "size": 140, "color": "#8dff2e", "glow": "rgba(140,255,40,.7)",
                   "fit": 420},
                  {"text": "FREE", "x": 900, "y": 390, "size": 120, "color": "#0b0b0b", "box": "#8dff2e", "fit": 330}],
    }),
]


def thumb(v: str) -> Image.Image:
    for q in ("maxresdefault", "hqdefault"):
        try:
            im = Image.open(io.BytesIO(urllib.request.urlopen(f"https://i.ytimg.com/vi/{v}/{q}.jpg", timeout=20).read()))
            if im.width > 200:
                return im.convert("RGB").resize((640, 360))
        except Exception:  # noqa: BLE001
            pass
    return Image.new("RGB", (640, 360), (40, 40, 40))


report = []
for i, (ours, model, spec) in enumerate(SPECS, 1):
    spec = dict(spec)
    spec["items"] = spec.get("items", []) + spec.pop("extra_items_top", [])
    img, hits = render(spec)
    img.convert("RGB").save(OUT / f"remake-{i}.png")
    sheet = Image.new("RGB", (1960, 400), (12, 12, 12))
    d = ImageDraw.Draw(sheet)
    for k, (label, im) in enumerate((("MODEL", thumb(model)), ("OURS (old)", thumb(ours)),
                                     ("NEW", img.convert("RGB").resize((640, 360))))):
        sheet.paste(im, (k * 660, 34))
        d.text((k * 660 + 8, 10), label, fill="white")
    sheet.save(OUT / f"compare-{i}.png")
    report.append({"n": i, "collisions": hits})
print(json.dumps(report, indent=1))
