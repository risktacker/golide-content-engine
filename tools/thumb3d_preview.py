"""Preview only (owner 2026-12-02: "show me the new versions, not pushed, we evaluate"): the same three thumbnails
remade as one Blender scene each, Goli big and lit with the real objects. OUT/new-N.png and OUT/compare-N.png."""
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.goli3d.kits import KITS, current  # noqa: E402
from golide_engine.vector import thumb3d as T3  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "thumb3d-out")
OUT.mkdir(parents=True, exist_ok=True)
TMP = T3.workdir()
KIT = current()
GOLI = {"outfit": KIT, "glasses": KITS[KIT]}
ORANGE, WHITE, BLUE, GREEN = (255, 138, 61), (255, 255, 255), (77, 107, 254), (90, 255, 110)

claude_white = T3.logo_png("claude", (255, 248, 240), TMP)
claude_orange = T3.logo_png("claude", (224, 106, 44), TMP)
deepseek_blue = T3.logo_png("deepseek", BLUE, TMP)
apple_grey = T3.logo_png("apple", (40, 42, 46), TMP)

cards = [T3.card_png(TMP, "a", "28M", ["#8b2ae8", "#e8322a"], "#b7dcf2", "#5f8f36"),
         T3.card_png(TMP, "b", "20M", ["#3aa83a", "#7a4a1e"], "#c9e4f5", "#6d9a3f"),
         T3.card_png(TMP, "c", "10M+", ["#28b8ff", "#ff7a1a"], "#d9ecf8", "#c25a1c"),
         T3.card_png(TMP, "d", "10M+", ["#1f7dff", "#e8322a", "#2bb34a"], "#cfe6f6", "#7c7c7c")]

JOBS = [
    ("5Qzx2lgvnn4", "q_xzWupunSY", dict(GOLI, pose="offer_left", expr="excited", scene={
        "world": "#0a1230", "world_strength": 1.0,
        "camera": {"loc": [0, -3.9, 1.75], "target": [0, 0, 1.72], "lens": 38},
        "lights": [{"loc": [0, 2.6, 2.8], "energy": 1400, "size": 3, "color": "#3d6dff"},
                   {"loc": [-2.4, -3.4, 3.2], "energy": 520, "size": 3, "color": "#fff3e6"},
                   {"loc": [2.8, -2.8, 1.8], "energy": 160, "size": 3, "color": "#9db4ff"},
                   {"loc": [-0.9, -1.7, 1.25], "energy": 90, "size": 0.6, "color": "#ff8a3d"}],
        "objects": [
            {"kind": "glow", "png": T3.halo_png(TMP, (40, 90, 255)), "at": [0, 2.2, 1.6], "w": 6.5, "h": 4.2, "emit": 1.2},
            {"kind": "card", "png": cards[0], "at": [-1.62, 0.25, 1.45], "w": 0.62, "h": 1.08, "rot": [0, -4, 30], "emit": 0.3},
            {"kind": "card", "png": cards[1], "at": [-1.02, 0.45, 1.35], "w": 0.56, "h": 0.98, "rot": [0, -2, 22], "emit": 0.3},
            {"kind": "card", "png": cards[2], "at": [1.02, 0.45, 1.35], "w": 0.56, "h": 0.98, "rot": [0, 2, -22], "emit": 0.3},
            {"kind": "card", "png": cards[3], "at": [1.62, 0.25, 1.45], "w": 0.62, "h": 1.08, "rot": [0, 4, -30], "emit": 0.3},
            {"kind": "tile", "at": "left_hand", "offset": [0, -0.06, 0.26], "size": 0.46, "color": "#E8622E",
             "emit": 0.22, "logo_png": claude_white, "glyph_emit": 2.2, "halo_png": T3.halo_png(TMP, ORANGE), "halo": 2.4},
            {"kind": "crown", "at": "left_hand", "offset": [-0.1, -0.08, 0.6], "size": 0.2, "rot": [8, 18, 0]}],
    }), [{"text": "FACELESS", "x": 250, "y": 10, "size": 190, "color": "#ffffff", "fit": 800}], [], True),

    ("Er6IZWoVGnc", "O_-QoxNBDX0", dict(GOLI, pose="offer", expr="happy", scene={
        "world": "#ffffff", "world_strength": 2.6,
        "camera": {"loc": [0.2, -3.9, 1.95], "target": [0.45, 0, 1.95], "lens": 36},
        "lights": [{"loc": [-2.4, -3.4, 3.2], "energy": 450, "size": 3, "color": "#ffffff"},
                   {"loc": [2.6, -2.6, 1.8], "energy": 200, "size": 3, "color": "#ffffff"},
                   {"loc": [0.9, -1.6, 1.3], "energy": 70, "size": 0.6, "color": "#ff8a3d"}],
        "objects": [
            {"kind": "tile", "at": "right_hand", "offset": [0.02, -0.06, 0.28], "size": 0.5, "color": "#FFFFFF",
             "emit": 0.15, "logo_png": claude_orange, "glyph_emit": 1.0, "halo_png": T3.halo_png(TMP, ORANGE), "halo": 2.6,
             "halo_emit": 1.6, "rot": [0, -8, 0]},
            {"kind": "laptop", "at": [-0.8, -1.25, 1.05], "w": 1.0, "logo_png": apple_grey, "rot": [-8, 0, 12]}],
    }), [{"text": "Claude apps", "x": 330, "y": 30, "size": 150, "color": "#111", "fit": 900, "spacing": -5}],
        [{"kind": "app", "logo": "claude", "x": 150, "y": 40, "size": 150, "bg": "linear-gradient(145deg,#ff9e66,#d9572b)",
          "fg": "#fff8f0", "glow": "rgba(255,130,60,.35)"},
         {"kind": "arrow", "x1": 1160, "y1": 190, "x2": 1060, "y2": 330, "color": "#111"}], False),

    ("h4QY7d-OFe0", "ihElfZhR-eI", dict(GOLI, pose="point_left", expr="astonished", scene={
        "world": "#020906", "world_strength": 1.0,
        "camera": {"loc": [-0.1, -4.1, 1.7], "target": [-0.2, 0, 1.55], "lens": 28},
        "lights": [{"loc": [-1.6, 1.2, 2.2], "energy": 320, "size": 2, "color": "#3cff6a"},
                   {"loc": [-0.9, -1.8, 1.0], "energy": 140, "size": 0.8, "color": "#2b8cff"},
                   {"loc": [2.2, -3.2, 3.0], "energy": 520, "size": 3, "color": "#ffffff"},
                   {"loc": [0.8, 2.4, 2.6], "energy": 380, "size": 3, "color": "#7dff3a"}],
        "objects": [
            {"kind": "glow", "png": T3.halo_png(TMP, (60, 255, 90)), "at": [-1.2, 2.2, 1.6], "w": 5.0, "h": 4.0, "emit": 0.45},
            {"kind": "jar", "at": [-1.55, 0.7, 1.45], "r": 0.44, "h": 1.4, "glow": "#4DFF6A", "emit": 2.0,
             "inside": {"size": 0.42, "color": "#3FCB55", "emit": 0.6, "logo_png": claude_white, "glyph_emit": 2.0}},
            {"kind": "tile", "at": [-0.95, -0.85, 0.95], "size": 0.5, "color": "#FFFFFF", "emit": 0.12,
             "logo_png": deepseek_blue, "glyph_emit": 1.4, "halo_png": T3.halo_png(TMP, (60, 140, 255)), "halo": 2.2,
             "rot": [0, -4, 10]}],
    }), [{"text": "CLAUDE CODE", "x": 905, "y": 130, "size": 64, "color": "#f2f2f2", "fit": 350},
         {"text": "CLONED", "x": 885, "y": 205, "size": 124, "color": "#8dff2e", "glow": "rgba(140,255,40,.7)", "fit": 370},
         {"text": "FREE", "x": 930, "y": 380, "size": 110, "color": "#0b0b0b", "box": "#8dff2e", "fit": 300}], [], True),
]


def thumb(v):
    for q in ("maxresdefault", "hqdefault"):
        try:
            im = Image.open(io.BytesIO(urllib.request.urlopen(f"https://i.ytimg.com/vi/{v}/{q}.jpg", timeout=20).read()))
            if im.width > 200:
                return im.convert("RGB").resize((640, 360))
        except Exception:  # noqa: BLE001
            pass
    return Image.new("RGB", (640, 360), (40, 40, 40))


only = [int(a) for a in sys.argv[2:]] or [1, 2, 3]
for i, (ours, model, spec, words, overlay, glow) in enumerate(JOBS, 1):
    if i not in only:
        continue
    img, hits = T3.make(spec, words, OUT / f"new-{i}.png", samples=96, overlay=overlay, glow=glow)
    sheet = Image.new("RGB", (1960, 400), (12, 12, 12))
    d = ImageDraw.Draw(sheet)
    for k, (label, im) in enumerate((("MODEL", thumb(model)), ("OURS (old)", thumb(ours)), ("NEW", img.resize((640, 360))))):
        sheet.paste(im, (k * 660, 34))
        d.text((k * 660 + 8, 10), label, fill="white")
    sheet.save(OUT / f"compare-{i}.png")
    for f in OUT.glob("*.raw.png*"):
        f.unlink()
    print(json.dumps({"n": i, "collisions": hits}), flush=True)
