"""Preview only (owner 2026-12-02): three thumbnails remade as one Blender scene each, graded, words behind Goli.
OUT/new-N.png and OUT/compare-N.png (model | old | new)."""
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

claude_white = T3.logo_png("claude", (255, 255, 255), TMP)
claude_orange = T3.logo_png("claude", (232, 98, 40), TMP)
deepseek_blue = T3.logo_png("deepseek", (77, 107, 254), TMP)
apple_grey = T3.logo_png("apple", (52, 54, 58), TMP)
cards = [T3.card_png(TMP, "a", "28M", ["#8b2ae8", "#e8322a"], "#9fd2f2", "#4f8f2a"),
         T3.card_png(TMP, "b", "20M", ["#1f9e3a", "#7a4a1e"], "#b6ddf5", "#5d9a32"),
         T3.card_png(TMP, "c", "10M+", ["#1aa7ff", "#ff6a00"], "#c6e6fa", "#b8501a"),
         T3.card_png(TMP, "d", "10M+", ["#1f6dff", "#e8322a", "#1fae44"], "#bfe0f5", "#6c6c6c")]
ORANGE_HALO = T3.halo_png(TMP, (255, 120, 40))
BLUE_HALO = T3.halo_png(TMP, (40, 120, 255))

JOBS = [
    dict(ours="5Qzx2lgvnn4", model="q_xzWupunSY",
         bg="radial-gradient(ellipse 70% 80% at 50% 48%,#2c52e0 0%,#142a8c 38%,#081342 70%,#040820 100%)",
         lights=[{"x": 640, "y": 330, "r": 420, "color": "#4f7dff", "a": .45}],
         words=[{"text": "FACELESS", "x": 250, "y": 12, "size": 190, "color": "#ffffff", "fit": 800}],
         spec=dict(GOLI, pose="offer_left", expr="happy", scene={
             "world": "#1a2a66", "world_strength": 0.8,
             "camera": {"loc": [0, -3.9, 1.72], "target": [0, 0, 1.68], "lens": 38},
             "lights": [{"loc": [0, 2.6, 2.8], "energy": 1500, "size": 3, "color": "#4d7dff"},
                        {"loc": [-2.4, -3.4, 3.2], "energy": 560, "size": 3, "color": "#fff3e6"},
                        {"loc": [2.8, -2.8, 1.8], "energy": 140, "size": 3, "color": "#a9bdff"},
                        {"loc": [-0.8, -1.6, 1.2], "energy": 60, "size": 0.6, "color": "#ff7a2a"}],
             "objects": [
                 {"kind": "card", "png": cards[0], "at": [-1.62, 0.25, 1.42], "w": 0.62, "h": 1.08, "rot": [0, -4, 30], "emit": 0.45},
                 {"kind": "card", "png": cards[1], "at": [-1.02, 0.45, 1.32], "w": 0.56, "h": 0.98, "rot": [0, -2, 22], "emit": 0.45},
                 {"kind": "card", "png": cards[2], "at": [1.02, 0.45, 1.32], "w": 0.56, "h": 0.98, "rot": [0, 2, -22], "emit": 0.45},
                 {"kind": "card", "png": cards[3], "at": [1.62, 0.25, 1.42], "w": 0.62, "h": 1.08, "rot": [0, 4, -30], "emit": 0.45},
                 {"kind": "tile", "at": "left_hand", "offset": [0, -0.06, 0.27], "size": 0.48, "color": "#F0652A",
                  "emit": 0.0, "logo_png": claude_white, "glyph_emit": 1.1, "halo_png": ORANGE_HALO, "halo": 2.3,
                  "halo_emit": 1.4},
                 {"kind": "crown", "at": "left_hand", "offset": [-0.08, -0.08, 0.6], "size": 0.19, "rot": [6, 16, 0]}]})),
    dict(ours="Er6IZWoVGnc", model="O_-QoxNBDX0",
         bg="radial-gradient(ellipse at 45% 55%,#ffffff 0%,#f3f3f5 55%,#e6e6ea 100%)",
         lights=[], words=[{"text": "Claude apps", "x": 330, "y": 28, "size": 150, "color": "#111", "fit": 900, "spacing": -5}],
         overlay=[{"kind": "app", "logo": "claude", "x": 150, "y": 38, "size": 150, "bg": "linear-gradient(145deg,#ff9e66,#d9572b)",
                   "fg": "#ffffff", "glow": "rgba(255,130,60,.3)"},
                  {"kind": "arrow", "x1": 1180, "y1": 200, "x2": 1080, "y2": 340, "color": "#111"}],
         spec=dict(GOLI, pose="offer", expr="happy", scene={
             "world": "#ffffff", "world_strength": 1.4,
             "camera": {"loc": [0.2, -3.9, 2.15], "target": [0.45, 0, 2.15], "lens": 36},
             "lights": [{"loc": [-2.4, -3.4, 3.2], "energy": 500, "size": 3, "color": "#ffffff"},
                        {"loc": [2.6, -2.6, 1.8], "energy": 220, "size": 3, "color": "#ffffff"},
                        {"loc": [0.9, -1.6, 1.5], "energy": 60, "size": 0.6, "color": "#ff7a2a"}],
             "objects": [
                 {"kind": "tile", "at": "right_hand", "offset": [0.05, -0.08, 0.55], "size": 0.52, "color": "#FFFFFF",
                  "emit": 0.0, "logo_png": claude_orange, "glyph_emit": 0.6, "halo_png": ORANGE_HALO, "halo": 2.6,
                  "halo_emit": 1.6, "rot": [0, -8, 0]},
                 {"kind": "laptop", "at": [-0.8, -1.25, 1.05], "w": 1.0, "logo_png": apple_grey, "rot": [-8, 0, 12]}]})),
    dict(ours="h4QY7d-OFe0", model="ihElfZhR-eI",
         bg="radial-gradient(ellipse 60% 75% at 22% 45%,#3f7a12 0%,#1c3a08 35%,#0a1404 65%,#030602 100%)",
         lights=[{"x": 260, "y": 620, "r": 220, "color": "#1d6bff", "a": .45}],
         words=[{"text": "CLAUDE CODE", "x": 905, "y": 130, "size": 64, "color": "#f2f2f2", "fit": 350},
                {"text": "CLONED", "x": 885, "y": 205, "size": 124, "color": "#a6ff3a", "glow": "rgba(150,255,50,.55)", "fit": 370},
                {"text": "FREE", "x": 930, "y": 380, "size": 110, "color": "#0b0b0b", "box": "#a6ff3a", "fit": 300}],
         spec=dict(GOLI, pose="point_left", expr="surprised", scene={
             "world": "#0c1a06", "world_strength": 0.8,
             "camera": {"loc": [-0.1, -4.1, 1.7], "target": [-0.2, 0, 1.55], "lens": 28},
             "lights": [{"loc": [-1.8, 0.6, 2.0], "energy": 260, "size": 2, "color": "#4dff5a"},
                        {"loc": [-1.1, -1.9, 0.7], "energy": 120, "size": 0.8, "color": "#2b7dff"},
                        {"loc": [2.2, -3.2, 3.0], "energy": 560, "size": 3, "color": "#ffffff"},
                        {"loc": [0.8, 2.4, 2.6], "energy": 260, "size": 3, "color": "#8dff3a"}],
             "objects": [
                 {"kind": "jar", "at": [-2.0, 0.3, 1.62], "r": 0.55, "h": 1.7, "glow": "#3FE85A", "emit": 0.6, "light": 80,
                  "inside": {"size": 0.56, "color": "#46C95A", "emit": 0.0, "logo_png": claude_white, "glyph_emit": 1.1}},
                 {"kind": "tile", "at": [-1.22, -0.8, 1.0], "size": 0.5, "color": "#FFFFFF", "emit": 0.0,
                  "logo_png": deepseek_blue, "glyph_emit": 0.7, "halo_png": BLUE_HALO, "halo": 2.2, "halo_emit": 1.6,
                  "rot": [0, -4, 8]}]})),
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
for i, job in enumerate(JOBS, 1):
    if i not in only:
        continue
    img, hits = T3.make(job["spec"], job["words"], OUT / f"new-{i}.png", samples=96, overlay=job.get("overlay"),
                        bg=job["bg"], lights=job["lights"])
    sheet = Image.new("RGB", (1960, 400), (12, 12, 12))
    d = ImageDraw.Draw(sheet)
    for k, (label, im) in enumerate((("MODEL", thumb(job["model"])), ("OURS (old)", thumb(job["ours"])),
                                     ("NEW", img.resize((640, 360))))):
        sheet.paste(im, (k * 660, 34))
        d.text((k * 660 + 8, 10), label, fill="white")
    sheet.save(OUT / f"compare-{i}.png")
    for f in OUT.glob("*.raw.png*"):
        f.unlink()
    print(json.dumps({"n": i, "collisions": hits}), flush=True)
