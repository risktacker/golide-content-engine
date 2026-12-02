"""The thumbnail pipeline (owner 2026-12-02): scan -> map -> render each layer -> assemble like Photoshop -> grade to
the model's numbers -> check with numbers. Positions and sizes come from the scan, never from a guessed 3D camera.

Goli is rendered fresh for every thumbnail with the reaction a person would have (`model.py` h_* reactions, a plain
face: no blush, drops or hearts), lit with the model's key, rim and fill colours, holding the object the person holds.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageStat

from ..vector import logos
from ..vector import thumb3d as T3
from ..vector import thumb_engine as E
from ..vector import thumb_remake as R
from . import scan as S

GOLI3D = Path(__file__).resolve().parents[1] / "goli3d"
KEY = {"left": (-3.2, -4.0, 3.6), "right": (3.2, -4.0, 3.6), "front": (0.3, -5.0, 3.0), "top": (0.0, -2.0, 5.2)}
ENERGY = {"soft": (420, 260), "medium": (560, 170), "hard": (720, 80)}
RENDER = {"view": "Standard", "look": "Medium High Contrast", "exposure": -0.2}


# ------------------------------------------------------------------ light from the scan
def lights(light: dict) -> list[dict]:
    k = KEY.get(light.get("key_side"), KEY["left"])
    key, fill = ENERGY.get(light.get("contrast"), ENERGY["medium"])
    return [{"loc": list(k), "energy": key, "size": 3, "color": light.get("key_color") or "#ffffff"},
            {"loc": [-k[0] * 0.9, -3.2, 1.8], "energy": fill, "size": 3, "color": light.get("fill_color") or "#ffffff"},
            {"loc": [0.0, 3.0, 3.2], "energy": 900, "size": 2.5, "color": light.get("rim_color") or "#ffffff"}]


# ------------------------------------------------------------------ objects as Blender specs
def _ink(hexs: str) -> tuple[int, int, int]:
    hexs = (hexs or "#ffffff").lstrip("#")
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def _light_colour(hexs: str) -> bool:
    r, g, b = _ink(hexs)
    return (0.299 * r + 0.587 * g + 0.114 * b) > 170


def object_spec(layer: dict, tmp: Path) -> dict | None:
    ours, kind = layer["ours"], layer["ours"]["render"]
    body = (layer.get("colors") or ["#E8622E"])[0]
    glyph_on = (60, 60, 60) if _light_colour(body) else (255, 255, 255)
    logo = ours.get("logo")
    if logo and logos.find(logo) and _light_colour(body):
        glyph_on = _ink("#" + logos.find(logo)["hex"])
    glow = layer.get("glow_color")
    yaw, roll = (layer.get("tilt") or [0, 0])[:2]
    if kind == "tile":
        spec = {"kind": "tile", "size": 0.5, "color": body, "emit": 0.0, "glyph_emit": 0.8, "rot": [0, roll, yaw]}
        if logo and logos.find(logo):
            spec["logo_png"] = T3.logo_png(logo, glyph_on, tmp)
        if glow:
            spec.update(halo_png=T3.halo_png(tmp, _ink(glow)), halo=2.3, halo_emit=1.4)
        return spec
    if kind == "jar":
        inside = {"kind": "tile", "size": 0.56, "color": body, "emit": 0.0, "glyph_emit": 1.0}
        if logo and logos.find(logo):
            inside["logo_png"] = T3.logo_png(logo, (255, 255, 255), tmp)
        return {"kind": "jar", "r": 0.55, "h": 1.7, "glow": glow or "#3FE85A", "emit": 0.35, "light": 50,
                "inside": inside}
    if kind == "crown":
        return {"kind": "crown", "size": 0.3}
    if kind == "laptop":
        return {"kind": "laptop", "w": 1.0, "logo_png": T3.logo_png(logo or "apple", (52, 54, 58), tmp)}
    if kind == "card":
        cols = ours.get("card_colors") or ["#8b2ae8", "#e8322a"]
        png = T3.card_png(tmp, layer["id"], ours.get("card_label") or "", cols, "#a9d6f2", "#4f8f2a")
        yaw, roll = (layer.get("tilt") or [0, 0])[:2]
        x0, y0, x1, y1 = layer["box"]
        return {"kind": "card", "png": png, "w": 0.6, "h": 0.6 * max(1.0, (y1 - y0) / max(1, x1 - x0) * 0.8),
                "emit": 0.45, "rot": [0, roll, yaw]}
    return None


def render_prop(obj: dict, light: dict, out: Path, samples: int = 64) -> Image.Image:
    spec = dict(RENDER, object=obj, lights=lights(light), samples=samples, size=[900, 900])
    subprocess.run([sys.executable, str(GOLI3D / "prop_render.py"), json.dumps(spec), str(out)], check=True)
    return Image.open(out).convert("RGBA")


def render_goli(plan: dict, held: dict | None, light: dict, kit: dict, out: Path, samples: int = 96
                ) -> tuple[Image.Image, list[int]]:
    g = plan["goli"]
    objects = []
    if held:
        hand = "left_hand" if g["pose"] == "offer_left" else "right_hand"
        objects.append(dict(held, at=hand, offset=[0, -0.06, 0.3]))
    spec = dict(RENDER, **kit, pose=g["pose"], expr=g["reaction"], plain_face=True, bg="transparent",
                size=[1200, 1400], samples=samples,
                gaze=[0.35 if g["pose"] == "offer" else -0.35, -0.25] if g["looks_at"] == "held" else [0, 0],
                scene={"transparent": True, "world": "#808080", "world_strength": 0.5, "lights": lights(light),
                       "camera": {"loc": [0.2, -7.2, 1.45], "target": [0, 0, 1.35], "lens": 70},
                       "objects": objects})
    subprocess.run([sys.executable, str(GOLI3D / "model.py"), json.dumps(spec), str(out)], check=True)
    head = json.loads(Path(str(out) + ".json").read_text())["head"]
    return Image.open(out).convert("RGBA"), [int(v) for v in head]


# ------------------------------------------------------------------ grade a layer to the model's numbers
def _alpha_stats(img: Image.Image) -> dict[str, float]:
    a = img.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    hsv = img.convert("RGB").convert("HSV")
    s = ImageStat.Stat(hsv.getchannel("S"), a).mean[0]
    v = ImageStat.Stat(hsv.getchannel("V"), a).mean[0]
    return {"saturation": s, "brightness": v}


def match(img: Image.Image, target: dict, sat=(0.85, 1.5), bright=(0.85, 1.25)) -> Image.Image:
    ours = _alpha_stats(img)
    fs = min(sat[1], max(sat[0], target["saturation"] / max(1.0, ours["saturation"])))
    fb = min(bright[1], max(bright[0], target["brightness"] / max(1.0, ours["brightness"])))
    a = img.getchannel("A")
    rgb = ImageEnhance.Brightness(ImageEnhance.Color(img.convert("RGB")).enhance(fs)).enhance(fb)
    out = rgb.convert("RGBA")
    out.putalpha(a)
    return out


def trim(img: Image.Image) -> Image.Image:
    box = img.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    return img.crop(box) if box else img


def fit(img: Image.Image, box: list[int]) -> tuple[Image.Image, int, int]:
    """The cut-out scaled to sit inside the measured box (whole, centred)."""
    x0, y0, x1, y1 = box
    k = min((x1 - x0) / img.width, (y1 - y0) / img.height)
    im = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.LANCZOS)
    return im, int(x0 + (x1 - x0 - im.width) / 2), int(y0 + (y1 - y0 - im.height) / 2)


# ------------------------------------------------------------------ assemble
def _bg_css(bg: dict) -> str:
    cols = bg.get("colors") or ["#101010"]
    cx, cy = (bg.get("center") or [640, 360])[:2]
    if bg.get("kind") == "solid" or len(cols) == 1:
        return cols[0]
    stops = ",".join(f"{c} {int(100 * i / (len(cols) - 1))}%" for i, c in enumerate(cols))
    if bg.get("kind") == "linear":
        return f"linear-gradient(180deg,{stops})"
    return f"radial-gradient(ellipse 75% 85% at {cx / 12.8:.0f}% {cy / 7.2:.0f}%,{stops})"


def _img(im: Image.Image, x: int, y: int) -> str:
    return (f'<img src="{E._uri(im)}" style="position:absolute;left:{x}px;top:{y}px;width:{im.width}px;'
            f'height:{im.height}px">')


def reflection(im: Image.Image, strength: float = 0.32, length: float = 0.45) -> Image.Image:
    """The object mirrored in a glossy floor, fading out (the DeepSeek tile on its shiny floor)."""
    flip = im.transpose(Image.FLIP_TOP_BOTTOM).filter(ImageFilter.GaussianBlur(2))
    h = int(flip.height * length)
    flip = flip.crop((0, 0, flip.width, h))
    fade = Image.linear_gradient("L").resize((flip.width, h)).point(lambda v: int((255 - v) * strength))
    a = ImageChops.multiply(flip.getchannel("A"), fade)
    flip.putalpha(a)
    return flip


def contact_shadow(w: int, h: int = 40, a: int = 150) -> Image.Image:
    sh = Image.new("RGBA", (w, h * 2))
    from PIL import ImageDraw
    ImageDraw.Draw(sh).ellipse((w * 0.08, h * 0.6, w * 0.92, h * 1.4), fill=(0, 0, 0, a))
    return sh.filter(ImageFilter.GaussianBlur(h * 0.35))


def _text(layer: dict) -> str:
    ts = layer["text_style"]
    x0, y0, x1, y1 = layer["box"]
    size = int((y1 - y0) / 0.74)            # the box is the letters' cap height; Inter Black caps are 0.74 of the size
    word = {"text": layer["ours"].get("text") or layer.get("text") or "", "x": x0, "y": y0 - int(size * 0.2),
            "size": size, "fit": max(60, x1 - x0), "fill": True, "color": ts.get("color") or "#ffffff",
            "glow": (ts.get("glow") + "b3") if ts.get("glow") else None,
            "stroke": (6, ts["outline"]) if ts.get("outline") else None, "box": ts.get("box_color")}
    return R._word({k: v for k, v in word.items() if v is not None})


def assemble(plan: dict, model: Image.Image, cutouts: dict[str, tuple[Image.Image, int, int]], tmp: Path
             ) -> tuple[Image.Image, dict[str, Any]]:
    parts = [R._light({"x": g["x"], "y": g["y"], "r": g["r"], "color": g["color"], "a": min(0.95, g.get("strength", .6))})
             for g in plan.get("back_glows") or []]
    fl = plan.get("floor") or {}
    if fl.get("present"):
        y = fl.get("line_y", 600)
        parts.append(f'<div style="position:absolute;left:0;right:0;top:{y}px;bottom:0;background:linear-gradient('
                     f'{fl.get("color", "#111111")}cc,{fl.get("color", "#111111")}ff)"></div>')
    for layer in sorted(plan["layers"], key=lambda l: l["z"]):
        kind, ours = layer["kind"], layer["ours"]["render"]
        if layer.get("glow_color") and layer.get("glow_radius", 0) > 0 and ours != "goli":
            x0, y0, x1, y1 = layer["box"]
            r = int(max(x1 - x0, y1 - y0) / 2 + layer["glow_radius"])
            parts.append(R._light({"x": (x0 + x1) // 2, "y": (y0 + y1) // 2, "r": r, "color": layer["glow_color"],
                                   "a": .55}))
        if layer["id"] in cutouts:
            im, x, y = cutouts[layer["id"]]
            if layer.get("shadow") and layer.get("on_floor"):
                sh = contact_shadow(im.width)
                parts.append(_img(sh, x, y + im.height - sh.height // 2))
            if layer.get("reflection") and (plan.get("floor") or {}).get("reflective"):
                parts.append(_img(reflection(im), x, y + im.height))
            parts.append(_img(im, x, y))
        elif ours == "text" or kind == "text":
            parts.append(_text(layer))
        elif ours == "logo_flat" and layer["ours"].get("logo") and logos.find(layer["ours"]["logo"]):
            x0, y0, x1, y1 = layer["box"]
            parts.append(R._app({"logo": layer["ours"]["logo"], "x": x0, "y": y0, "size": min(x1 - x0, y1 - y0),
                                 "bg": f"linear-gradient(145deg,{(layer['colors'] or ['#E8622E'])[0]},"
                                       f"{(layer['colors'] or ['#E8622E', '#C04A1E'])[-1]})",
                                 "fg": "#ffffff", "glow": "rgba(0,0,0,0)"}))
        elif ours == "arrow":
            x0, y0, x1, y1 = layer["box"]
            parts.append(R._arrow({"x1": x1, "y1": y0, "x2": x0 + (x1 - x0) // 3, "y2": y1,
                                   "color": (layer["colors"] or ["#111111"])[0]}))
    img, hits = E.shoot(E._page("".join(parts), _bg_css(plan["background"])))
    return img.convert("RGB"), {"html_collisions": hits}


# ------------------------------------------------------------------ the numbers
def check(plan: dict, model: Image.Image, ours: Image.Image, cutouts: dict) -> list[str]:
    problems = []
    for layer in plan["layers"]:
        box = layer["box"]
        if layer["ours"]["render"] in ("tile", "jar", "logo_flat", "card") and layer["kind"] != "person":
            m, o = S.stats(model, box), S.stats(ours, box)
            if o["saturation"] < 0.85 * m["saturation"]:
                problems.append(f"{layer['id']} washed out: saturation {o['saturation']:.0f} vs model {m['saturation']:.0f}")
            if o["brightness"] < 0.7 * m["brightness"]:
                problems.append(f"{layer['id']} too dark: {o['brightness']:.0f} vs model {m['brightness']:.0f}")
        if layer["kind"] == "text" and not layer.get("behind_person"):
            g = cutouts.get("goli")
            if g:
                im, x, y = g
                a = im.getchannel("A")
                x0, y0, x1, y1 = box
                cov = a.crop((x0 - x, y0 - y, x1 - x, y1 - y)).point(lambda v: 255 if v > 128 else 0)
                share = ImageStat.Stat(cov).mean[0] / 255
                if share > 0.05:
                    problems.append(f"{layer['id']} words covered {share:.0%} by Goli (the model keeps them clear)")
    pm, po = S.palette(model), S.palette(ours)
    dist = sum(min(sum((a - b) ** 2 for a, b in zip(c, d)) ** .5 for d in po) for c in pm) / len(pm)
    if dist > 70:
        problems.append(f"colours far from the model's (palette distance {dist:.0f})")
    return problems


# ------------------------------------------------------------------ one thumbnail
def _inside(a, b) -> bool:
    return a[0] >= b[0] - 4 and a[1] >= b[1] - 4 and a[2] <= b[2] + 4 and a[3] <= b[3] + 4


def tidy(plan: dict, main_logo: str | None) -> dict:
    """Marks and numbers printed on a card belong to the card; the held object always exists as a layer."""
    cards = [l["box"] for l in plan["layers"] if l["ours"]["render"] == "card"]
    plan["layers"] = [l for l in plan["layers"]
                      if not (l["ours"]["render"] in ("text", "logo_flat") and any(_inside(l["box"], c) for c in cards))]
    held = plan["goli"].get("holds_layer")
    if held and not any(l["id"] == held for l in plan["layers"]) and main_logo:
        plan["layers"].append({"id": held, "kind": "logo", "label": main_logo, "box": [0, 0, 1, 1], "z": 9,
                               "colors": ["#E8622E"], "glow_color": "#FF7A2A", "glow_radius": 60, "text": None,
                               "text_style": {}, "behind_person": False, "finish": "glossy", "tilt": [0, 0],
                               "on_floor": False, "reflection": False, "shadow": False, "inside_of": None,
                               "ours": {"render": "tile", "logo": main_logo, "text": None, "card_label": None,
                                        "card_colors": []}})
    return plan


def make(plan: dict, model: Image.Image, kit: dict, out: Path, tmp: Path, samples: int = 96,
         main_logo: str | None = None) -> tuple[Image.Image, list[str]]:
    plan = tidy(plan, main_logo)
    light = plan["light"]
    cutouts: dict[str, tuple[Image.Image, int, int]] = {}
    held_id = plan["goli"].get("holds_layer")
    held = None
    for layer in plan["layers"]:
        if layer["ours"]["render"] in ("goli", "text", "logo_flat", "arrow", "glow", "none"):
            continue
        if layer.get("inside_of"):
            continue                                   # drawn inside its container (the icon in the jar)
        spec = object_spec(layer, tmp)
        if not spec:
            continue
        if spec["kind"] == "jar":
            inner = next((l for l in plan["layers"] if l.get("inside_of") == layer["id"]), None)
            if inner and inner["ours"].get("logo") and logos.find(inner["ours"]["logo"]):
                spec["inside"]["logo_png"] = T3.logo_png(inner["ours"]["logo"], (255, 255, 255), tmp)
                spec["inside"]["color"] = (inner.get("colors") or [spec["inside"]["color"]])[0]
        if layer["id"] == held_id:
            held = spec
            continue
        im = trim(render_prop(spec, light, tmp / f"prop-{layer['id']}.png"))
        im = match(im, S.stats(model, layer["box"]))
        cutouts[layer["id"]] = fit(im, layer["box"])
    goli, head = render_goli(plan, held, light, kit, tmp / "goli.png", samples)
    a_box = goli.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    goli = goli.crop(a_box)
    head = [head[0] - a_box[0], head[1] - a_box[1], head[2] - a_box[0], head[3] - a_box[1]]
    tx0, ty0, tx1, ty1 = plan["goli"]["head_box"]
    k = (tx1 - tx0) / max(1, head[2] - head[0])
    person_box = (plan.get("person") or {}).get("body_box")
    if (plan.get("person") or {}).get("present") and person_box:
        # owner 2026-12-02 ("Goli is too small"): he fills the person's place: his head to his waist spans the
        # person's head top to the frame bottom, the way the person's head and chest do
        waist = json.loads(Path(str(tmp / "goli.png") + ".json").read_text())["waist"] - a_box[1]
        k = max(k, (S.H - ty0) / max(1, waist - head[1]))
    goli = goli.resize((int(goli.width * k), int(goli.height * k)), Image.LANCZOS)
    person = next((l for l in plan["layers"] if l["ours"]["render"] == "goli"), None)
    region = person["box"] if person else plan["goli"]["head_box"]
    goli = match(goli, S.stats(model, region), sat=(0.95, 1.15), bright=(0.9, 1.15))
    gx = int((tx0 + tx1) / 2 - (head[0] + head[2]) / 2 * k)
    gy = int(ty0 - head[1] * k)
    cutouts["goli"] = (goli, gx, gy)
    if person:
        cutouts[person["id"]] = cutouts["goli"]
    else:
        plan["layers"].append({"id": "goli", "kind": "person", "label": "Goli", "box": [gx, gy, gx + goli.width, gy + goli.height],
                               "z": max([l["z"] for l in plan["layers"]] or [0]) + 1, "colors": [], "glow_color": None,
                               "glow_radius": 0, "text": None, "text_style": {}, "behind_person": False,
                               "ours": {"render": "goli"}})
        cutouts["goli-layer"] = cutouts["goli"]
        plan["layers"][-1]["id"] = "goli-layer"
    img, info = assemble(plan, model, cutouts, tmp)
    img.save(out)
    return img, check(plan, model, img, cutouts) + info["html_collisions"]
