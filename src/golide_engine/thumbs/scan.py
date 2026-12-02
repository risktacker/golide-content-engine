"""Step 1 of the thumbnail pipeline (owner 2026-12-02: "you scan it and you see everything that is there according to
the way it's placed and the size it has... this is math, and math never lies").

One picture-reading call measures the model thumbnail as LAYERS (what each thing is, its exact box in pixels of a
1280x720 frame, which is in front of which, its colours, glow and light) and, in the same answer, maps every layer
to OURS (our words, our real logos, Goli in the person's place with a human reaction). The pixels are then measured by
code (palette, brightness, saturation, contrast) so the grade can match the model's numbers.
"""
from __future__ import annotations

import io
import urllib.request
from typing import Any

from PIL import Image, ImageStat

W, H = 1280, 720
BOX = {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4}
HEX = {"type": "string"}
NULLABLE_TEXT = {"type": ["string", "null"]}

OBJECT_KINDS = ["tile", "jar", "crown", "laptop", "card", "glow", "arrow", "none"]
POSES = ["talk", "point_left", "point", "point_up", "thumbs_up", "shock", "point_both_up", "wave", "shrug", "think",
         "explain", "facepalm", "offer", "offer_left"]
REACTIONS = ["h_smile", "h_confident", "h_impressed", "h_shocked", "h_skeptical", "h_focused", "h_concerned",
             "h_excited"]

LAYER = {
    "type": "object", "additionalProperties": False,
    "required": ["id", "kind", "label", "box", "z", "colors", "glow_color", "glow_radius", "text", "text_style",
                 "behind_person", "finish", "tilt", "on_floor", "reflection", "shadow", "inside_of", "ours"],
    "properties": {
        "id": {"type": "string"},
        "kind": {"type": "string", "enum": ["person", "logo", "object", "text", "card", "screenshot", "arrow", "shape"]},
        "label": {"type": "string"},
        "box": BOX,
        "z": {"type": "integer"},
        "colors": {"type": "array", "items": HEX, "maxItems": 4},
        "glow_color": {"anyOf": [HEX, {"type": "null"}]},
        "glow_radius": {"type": "integer"},
        "text": NULLABLE_TEXT,
        "text_style": {"type": "object", "additionalProperties": False,
                       "required": ["color", "outline", "glow", "box_color", "weight", "italic"],
                       "properties": {"color": {"anyOf": [HEX, {"type": "null"}]},
                                      "outline": {"anyOf": [HEX, {"type": "null"}]},
                                      "glow": {"anyOf": [HEX, {"type": "null"}]},
                                      "box_color": {"anyOf": [HEX, {"type": "null"}]},
                                      "weight": {"type": "string", "enum": ["black", "bold", "regular"]},
                                      "italic": {"type": "boolean"}}},
        "behind_person": {"type": "boolean"},
        # owner 2026-12-02 ("details, and I repeat, details"): how each thing is made and lit
        "finish": {"type": "string", "enum": ["glossy", "matte", "glass", "metal", "emissive", "photo", "flat"]},
        "tilt": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
        "on_floor": {"type": "boolean"},
        "reflection": {"type": "boolean"},
        "shadow": {"type": "boolean"},
        "inside_of": NULLABLE_TEXT,
        "ours": {"type": "object", "additionalProperties": False,
                 "required": ["render", "logo", "text", "card_label", "card_colors"],
                 "properties": {
                     "render": {"type": "string", "enum": OBJECT_KINDS + ["goli", "text", "logo_flat"]},
                     "logo": NULLABLE_TEXT,
                     "text": NULLABLE_TEXT,
                     "card_label": NULLABLE_TEXT,
                     "card_colors": {"type": "array", "items": HEX, "maxItems": 4}}},
    }}

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["background", "back_glows", "floor", "layers", "person", "light", "why_it_works", "weakness", "goli"],
    "properties": {
        "background": {"type": "object", "additionalProperties": False,
                       "required": ["kind", "colors", "center"],
                       "properties": {"kind": {"type": "string", "enum": ["solid", "radial", "linear", "photo"]},
                                      "colors": {"type": "array", "items": HEX, "minItems": 1, "maxItems": 4},
                                      "center": {"type": "array", "items": {"type": "integer"}, "minItems": 2,
                                                 "maxItems": 2}}},
        "back_glows": {"type": "array", "maxItems": 4, "items": {
            "type": "object", "additionalProperties": False, "required": ["x", "y", "r", "color", "strength"],
            "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}, "r": {"type": "integer"}, "color": HEX,
                           "strength": {"type": "number"}}}},
        "floor": {"type": "object", "additionalProperties": False,
                  "required": ["present", "reflective", "line_y", "color"],
                  "properties": {"present": {"type": "boolean"}, "reflective": {"type": "boolean"},
                                 "line_y": {"type": "integer"}, "color": HEX}},
        "layers": {"type": "array", "items": LAYER, "maxItems": 14},
        "person": {"type": "object", "additionalProperties": False,
                   "required": ["present", "head_box", "body_box", "action", "holds", "looks_at"],
                   "properties": {"present": {"type": "boolean"}, "head_box": BOX, "body_box": BOX,
                                  "action": {"type": "string"}, "holds": NULLABLE_TEXT,
                                  "looks_at": {"type": "string", "enum": ["camera", "object", "away"]}}},
        "light": {"type": "object", "additionalProperties": False,
                  "required": ["key_side", "key_color", "rim_color", "fill_color", "contrast"],
                  "properties": {"key_side": {"type": "string", "enum": ["left", "right", "front", "top"]},
                                 "key_color": HEX, "rim_color": HEX, "fill_color": HEX,
                                 "contrast": {"type": "string", "enum": ["soft", "medium", "hard"]}}},
        "why_it_works": {"type": "string"},
        "weakness": {"type": "string"},
        "goli": {"type": "object", "additionalProperties": False,
                 "required": ["head_box", "pose", "reaction", "looks_at", "holds_layer"],
                 "properties": {"head_box": BOX, "pose": {"type": "string", "enum": POSES},
                                "reaction": {"type": "string", "enum": REACTIONS},
                                "looks_at": {"type": "string", "enum": ["camera", "held"]},
                                "holds_layer": NULLABLE_TEXT}},
    }}

INSTRUCTIONS = (
    "You are the art director of a tech YouTube channel whose host is Goli, a 3D pangolin character. You are given the "
    "thumbnail of a video that works (the MODEL) and the facts of OUR video. Measure the model thumbnail exactly as it "
    "is, as layers, in pixels of a 1280x720 frame (x0, y0, x1, y1), z = 0 for the back-most layer. Measure every "
    "visible element: the person, every logo, object, card, screenshot, arrow and every block of words (one layer per "
    "line of words, with its exact words, colour, outline, glow, box colour). Say which layers sit behind the person "
    "(words his head covers). Measure the light: which side the key comes from and its colour, the rim/back light "
    "colour, the fill colour.\n"
    "Then map each layer to OURS: the same place, the same size, the same colours and light, our content:\n"
    "- the person becomes Goli: give the box his HEAD must fill (as big as the person's head, never smaller), the pose "
    "from the list closest to what the person does with his arms (holding something out on a palm = offer if on the "
    "right of the frame, offer_left if on the left), and the reaction a real human host would have for OUR title "
    "(subtle, believable, never a cartoon: a calm confident smile, impressed, skeptical, focused, shocked only for a "
    "real shock). If the model has no person, pick a free area for Goli that covers no words and no key object, his "
    "head box at least 30% of the frame height.\n"
    "- logos become OUR real logos (exact product names from OUR LOGOS; a logo that is the same product stays). An app "
    "icon on a rounded square is render=tile; a flat logo next to words is render=logo_flat.\n"
    "- objects keep their kind when we can render it (tile, jar, crown, laptop, card), else the closest; phone or "
    "video cards are render=card with a short label and 2-3 figure colours.\n"
    "- words become OUR words: as few and as big as the model's (same number of lines and the same role: the big word "
    "stays the big word), taken from OUR TITLE and OUR BIG WORDS, never a full sentence.\n"
    "DETAILS decide the result, so measure them: every soft glow in the background (a coloured light behind the "
    "person's head, a haze in a corner) as back_glows with centre, radius and strength 0-1; the floor if things stand "
    "on one (its line in pixels, whether it is glossy and mirrors what stands on it); for every object its finish "
    "(glossy plastic, glass, metal, a lit screen), its tilt [turn, lean] in degrees, whether it stands on the floor, "
    "casts a shadow and shows a reflection, and which layer it sits inside (an icon inside a jar: inside_of = the jar's "
    "id). The thing the person holds is its own layer and goli.holds_layer is that layer's id. A video card carries "
    "its label inside ours.card_label; small marks and numbers printed on a card are part of the card, not layers.\n"
    "Never invent numbers; card labels use OUR FACTS or none. Say in one line why the model works and its weakness, "
    "and fix the weakness in our version."
)


def scan(text_provider, model_image_url: str, story: str) -> dict[str, Any]:
    out = text_provider.generate_json(INSTRUCTIONS, story, SCHEMA, max_output_tokens=6000, images=[model_image_url])
    return out.value


def fetch(url: str) -> Image.Image:
    with urllib.request.urlopen(url, timeout=30) as r:
        return Image.open(io.BytesIO(r.read())).convert("RGB").resize((W, H))


def stats(img: Image.Image, box=None) -> dict[str, float]:
    """Brightness, saturation and contrast of the whole frame or one box (0-255 scale)."""
    region = img.crop(tuple(box)) if box else img
    hsv = region.convert("HSV")
    h, s, v = (ImageStat.Stat(c) for c in hsv.split())
    return {"brightness": v.mean[0], "saturation": s.mean[0], "contrast": v.stddev[0]}


def palette(img: Image.Image, n: int = 6) -> list[tuple[int, int, int]]:
    q = img.resize((256, 144)).quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: n * 3]
    counts = sorted(q.getcolors(), reverse=True)
    return [tuple(pal[i * 3: i * 3 + 3]) for _, i in counts]
