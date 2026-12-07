"""Thumbnail art director (owner 2026-12-03: "the engine needs creativity in the thumbnail; the API needs to think about
what can be engaging and write a design"; "copying means putting our own theme in, Goli as a major factor").

1. Director (one call, it sees the model video's thumbnail and our real captured pages): thinks about what makes a
   viewer click THIS title, takes the model thumbnail's IDEA (never its pixels), and writes 3 different designs as
   layers on a 1280x720 canvas: background, Goli (pose, reaction, size, place), real logos, real pages and photos,
   words, arrows, circles, badges, glows, marks, and the grade.
2. Each design is drawn as a web page from real things only (Goli's 3D renders, the story's logos, our captures) and
   measured: words never touch words, logos, pictures or Goli's face; nothing leaves the frame.
3. Critic (one call, it sees the 3 at phone size next to the model thumbnail): scores them, picks the best and writes
   the best one again with its problems fixed. The fixed one is used when it passes the measure, else the best.
The old designs (`thumb_engine.DESIGNS`) stay; they are the fallback when this one cannot make a clean thumbnail.
"""

from __future__ import annotations

import base64
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from . import logos
from . import thumb_engine as E
from . import thumb_styles as T
from ..goli3d.library import EXPRESSIONS, POSES

W, H = E.W, E.H

POSE_ABOUT = {
    "talk": "talking to camera, one hand open", "point_left": "points to his left (picture left)",
    "point": "points to his right (picture right)", "point_up": "points up with one hand",
    "thumbs_up": "thumbs up", "shock": "both hands up in shock", "point_both_up": "both hands point up",
    "wave": "waves", "shrug": "shrugs", "think": "hand on chin, thinking", "explain": "explains with both hands",
    "facepalm": "facepalm",
}

# How each face READS on Goli (owner 2026-12-03: "LIMIT HIT" went out with "astonished", which looks like a happy wow)
FACE_LOOKS = {
    "neutral": "calm, plain", "happy": "warm smile (good news)", "laughing": "laughing (good news, a joke)",
    "excited": "thrilled grin (good news)", "angry": "angry frown (unfair, annoying)",
    "determined": "focused, serious (a challenge)", "surprised": "mild surprise, could go either way",
    "astonished": "HAPPY wow, open smile (amazing good news, never bad news)",
    "scared": "fear, worried mouth (bad news, danger, loss)", "disappointed": "let down, sad frown (bad news, failure)",
    "crying": "upset to tears (painful loss)", "shy": "bashful", "trying_hard": "straining, effort",
    "thinking": "pondering a question", "confused": "puzzled (something does not add up)",
    "smug": "knowing half-smile (a secret, an insider trick)", "sleepy": "tired, bored", "hungry": "craving",
    "in_love": "adoring", "savage": "cocky, ruthless grin (a takedown)",
}
HAPPY_FACES = {"happy", "laughing", "excited", "astonished", "in_love", "shy", "savage"}
BAD_NEWS = re.compile(r"\b(hit|hits|broke|broken|break|banned?|lost|lose|loses|dead|dies|died|fail\w*|"
                      r"crash\w*|too easy|unfortunately|worst|stop\w*|kill\w*|ruin\w*|scam\w*|leak\w*|hack\w*|"
                      r"warning|danger\w*|down|drop\w*|fired|layoffs?|problem|mistake\w*|wrong|quit\w*)\b",
                      re.I)
FACE_FOR_FEELING = {"frustrated": "disappointed", "scared": "scared", "angry": "angry", "sad": "disappointed",
                    "worried": "scared", "shocked": "scared"}


GOOD_FEEL = re.compile(r"amaz|astonish|excit|thrill|impress|wow|delight|proud|win|surg|rise|explod|boom", re.I)
FLAT_FACES = {"sleepy", "smug", "neutral", "thinking", "shy"}
WEAK_WORDS = {"how", "why", "what", "wow", "omg", "wait", "huh", "this", "new", "yes", "no", "ok", "stop", "look"}


def weak_words(d: dict) -> list[str]:
    """Owner 2026-12-05 ("0 CODE?", "HOW?"): the picture's words must say something. A lone number with no unit, a
    split phrase or a single filler word is refused, so a design that says something wins."""
    texts = [str(i.get("text") or "").strip() for i in d.get("items") or []
             if i.get("kind") in ("text", "change", "badge") and str(i.get("text") or "").strip()]
    out = []
    for t in texts:
        core = re.sub(r"[^A-Za-z0-9$%]", "", t)
        if re.fullmatch(r"\d{1,2}", core):
            out.append(f"weak words: '{t}' is a bare number with nothing beside it")
        elif core.lower() in WEAK_WORDS:
            out.append(f"weak words: '{t}' says nothing about the story")
    if texts and all(len(re.sub(r"[^A-Za-z0-9]", "", t)) <= 1 for t in texts):
        out.append("weak words: no readable headline")
    return out


def match_face(d: dict, title: str) -> dict:
    """Owner 2026-12-03: Goli's face must match the words. Bad-news words on the picture (or a bad-news title with
    no words) never get a happy face: the design's own feeling picks the face, else disappointed."""
    g = dict(d.get("goli") or {})
    words = " ".join(str(i.get("text") or "") for i in d.get("items") or [] if i.get("kind") in ("text", "badge"))
    if g.get("expression") in HAPPY_FACES and BAD_NEWS.search(words or title):
        feel = str(d.get("feeling") or "").lower()
        g["expression"] = next((f for k, f in FACE_FOR_FEELING.items() if k in feel), "disappointed")
        if g.get("pose") in ("thumbs_up", "wave", "point_both_up"):
            g["pose"] = "facepalm" if g["expression"] == "disappointed" else "shock"
        return dict(d, goli=g)
    # owner 2026-12-05: an amazed story went out with a bored, half-lidded face; good news gets a face that shows it
    if g.get("expression") in FLAT_FACES and GOOD_FEEL.search(str(d.get("feeling") or "") + " " + words):
        g["expression"] = "astonished"
        return dict(d, goli=g)
    return d


COLOR = {"type": "string", "description": "#rrggbb"}
NUM = {"type": "number"}
ITEM = {
    "type": "object", "additionalProperties": False,
    "required": ["kind", "x", "y", "w", "h", "rotate", "color", "text", "name", "index", "style", "blur", "tilt",
                 "size", "x2", "y2", "sub", "old"],
    "properties": {
        "kind": {"type": "string", "enum": ["text", "logo", "page", "zoom", "photo", "arrow", "circle", "badge", "glow",
                                            "mark", "panel", "slab", "change"]},
        "x": NUM, "y": NUM, "w": NUM, "h": NUM, "rotate": NUM, "color": COLOR,
        "text": {"type": "string"}, "name": {"type": "string"}, "index": {"type": "integer"},
        "style": {"type": "string"}, "blur": NUM, "tilt": NUM, "size": NUM, "x2": NUM, "y2": NUM,
        "sub": {"type": "string"}, "old": {"type": "string"},
    },
}
DESIGN = {
    "type": "object", "additionalProperties": False,
    "required": ["concept", "why_click", "feeling", "layout", "background", "goli", "goli_layer", "items", "grade"],
    "properties": {
        "concept": {"type": "string"}, "why_click": {"type": "string"},
        "feeling": {"type": "string", "description": "what Goli feels about the words, e.g. frustrated, scared, smug, excited"},
        "layout": {"type": "string", "enum": ["goli_left_big", "goli_right_big", "goli_center_close", "split_before_after",
                                              "giant_object", "giant_number", "zoom_proof", "face_and_logo"]},
        "background": {"type": "object", "additionalProperties": False,
                       "required": ["style", "colors", "page", "blur", "darken", "angle"],
                       "properties": {"style": {"type": "string", "enum": ["linear", "radial", "page", "split", "solid"]},
                                      "colors": {"type": "array", "items": COLOR}, "page": {"type": "integer"},
                                      "blur": NUM, "darken": NUM, "angle": NUM}},
        "goli": {"type": "object", "additionalProperties": False,
                 "required": ["pose", "expression", "height", "x", "bottom", "flip", "rim", "upper"],
                 "properties": {"pose": {"type": "string", "enum": list(POSES)},
                                "expression": {"type": "string", "enum": list(EXPRESSIONS)},
                                "height": NUM, "x": NUM, "bottom": NUM, "flip": {"type": "boolean"}, "rim": COLOR,
                                "upper": NUM}},
        "goli_layer": {"type": "integer"},
        "items": {"type": "array", "items": ITEM},
        "grade": {"type": "object", "additionalProperties": False, "required": ["saturation", "contrast", "vignette"],
                  "properties": {"saturation": NUM, "contrast": NUM, "vignette": NUM}},
    },
}
DIRECT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["thinking", "designs"],
                 "properties": {"thinking": {"type": "string"}, "designs": {"type": "array", "items": DESIGN}}}
CRITIC_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["scores", "problems", "best", "fixed"],
    "properties": {"scores": {"type": "array", "items": NUM},
                   "problems": {"type": "array", "items": {"type": "string"}},
                   "best": {"type": "integer"}, "fixed": DESIGN},
}

RULES = """CANVAS: 1280x720 px, x to the right, y down. Every number is in pixels.
WHAT MAKES A CLICK (the rules of the thumbnails that work on YouTube today):
- ONE idea a viewer gets in half a second on a phone (it is seen at 360x200). One focal point, everything else serves it.
- An emotion: Goli REACTS like a human host would to this story (not a cartoon): smug when he knows a secret, scared at
  a disaster, astonished at a record, thinking at a question, excited at a free win. His face is big: Goli's height
  480-900 px, often cropped at the waist or chest by the bottom edge (bottom 720-1000) so the face reads.
- A curiosity gap the title does NOT close: the picture shows the tension (a number, a before/after, a red X on the
  thing everyone does, a hand pointing at the hidden thing), the title tells the rest. Words on the picture are 1-4,
  never the title again; each word big (text size 90-230 px), heavy, high contrast with an outline, a pill or a shadow.
- Real things only: the story's real logos, our captured real pages and photos. Never invent a logo name: use only
  names from LOGOS WE HAVE. A page is an index from REAL PAGES (they are shown to you in order after the model).
- Contrast and colour: bright subject on a calmer background, one strong accent colour (often red, yellow or the brand
  colour), dark or saturated backgrounds read better than pale ones on a phone.
- Depth: something behind Goli (a page, a glow, a big logo), Goli in front, words on top; small rotations (-8..8) feel
  alive; blur a background page (blur 3-8) so the subject pops.
COPY THE MODEL'S IDEA, NOT ITS PIXELS: look at the model thumbnail, name the trick that makes it work (a shocked face
next to a big number, a giant logo, an arrow to a circled thing, a split before/after...) and rebuild that trick as OURS
with Goli as the person, our real logos and pages, our words. Design 1 is the closest rebuild of the model's trick;
designs 2 and 3 are two DIFFERENT ideas you believe would get more clicks.
NO REPETITION: each design has its own layout (the "layout" field, never the same twice) and its own words; never two
designs with Goli in the middle between pages. NO NONSENSE: no blurred pages used as filler (a page is there to be read,
or it is not there); a circle or arrow only marks a readable zoom; nothing on the picture that does not serve the idea.
LIGHT: the light comes from BEHIND: glows sit behind Goli, the logos and the words (a glow item behind them, Goli's rim =
his back glow); never a light from the top. Logos are real rendered 3D tiles (style 3d or glass).
LAYERS: background, then items in order; Goli is drawn just before items[goli_layer] (0 = behind every item; a big
number = in front of everything). Words must not touch each other, a logo, a page/photo or Goli's face; keep words
and logos 8 px inside the frame. Goli may cover pages and glows, never words.
ITEMS (fill every field; fields a kind does not use: 0, "" or "#000000"):
- text: text (1-3 words, CAPITALS ok), x,y top-left, size (font px), color, style one of solid|outline|pill|gradient
  (pill: color is the pill, text white; gradient: color fades darker), rotate, name "heavy" or "condensed" (the font),
  w = the most width it may take (it shrinks to fit).
- logo: name (from LOGOS WE HAVE), x,y top-left, size (px, 160-360), rotate, style 3d|glass (rendered 3D tiles) or bare,
  color = the glow behind it ("#000000" = its own brand colour).
- page / photo: index (REAL PAGES index; photo uses the story photo), x,y,w, rotate, tilt (3D turn -35..35),
  blur (0-10), style card|laptop|phone|browser.
- zoom: a READABLE close-up of one part of a real page: index, the part of the page to show as x2,y2 (its top-left on
  the page, the page is 1280x800) and w2 = size of that part's width in page px (put it in "h": 200-600), then where
  it goes on the thumbnail: x,y and w (its width there, 420-900). A circle or arrow should point at a zoom (sharp and
  readable), never at a blurred page.
- arrow: x,y start, x2,y2 tip, color, size = line width (10-30), style straight|curved.
- circle: x,y,w,h (an ellipse drawn like a marker around a thing), color, size = line width.
- badge: text (short: "FREE", "-99%", "NEW"), x,y, color, size (font px), rotate.
- glow: x,y centre, size = radius, color (a soft light behind the subject).
- mark: text one of x|check|warning|question|up|down|money, x,y, size, color.
- slab: an info slab, a thick glossy 3D tile that CARRIES information (owner 2026-12-04, from the "$600 -> $0"
  thumbnail): name = the logo (from LOGOS WE HAVE, or "" for none), text = the thing's name (1-2 words), sub = a short
  line under it ("Replaces Higgsfield"), old = the old value to cross out ("$19/mo", or ""), style = the badge on the
  right ("FREE", "NEW", "-90%", or ""), color = the badge and edge-light colour, x,y,w (420-760),h (110-170), tilt.
  Stack 2-4 slabs for a list; Goli can rest a hand on the top one (put the slabs in front of Goli's body, under his
  hand, never over his face).
- change: a before -> after pill that tells the whole story: old = before ("$600"), text = after ("$0"), color = the
  pill colour, x,y, size (font px 90-180), rotate.
- panel: x,y,w,h, color, blur (a soft light block BEHIND a picture for depth; never a dark box behind words: words
  carry their own outline or shadow).
TASTE: no dark boxes behind words; logos 160-320 px and part of the composition (near his raised hand, beside a number,
on the page; never over his head or face), never a small icon in a corner; a page behind Goli may be blurred, a page the viewer must read is a zoom.
GOLI: first name his "feeling" about the words, then pick the face that LOOKS like it (bad news = scared, disappointed,
angry; never a happy face on bad news). How each face reads on Goli: {faces}.
pose (what his hands do: {poses}), expression, height, x = his centre, bottom = where his feet/cut edge sits,
flip (true mirrors him so a point goes the other way), rim = a light outline colour around him ("#000000" none),
upper 0.6-1.0 = how much of his body from the head down is kept (0.75 = to the belly).
GRADE: saturation 1.0-1.35, contrast 1.0-1.2, vignette 0-0.6."""


@dataclass
class Art:
    title: str
    hook: str = ""                       # the script's first lines
    words: str = ""                      # the big words the engine picked before (a hint, not a must)
    names: list[str] = field(default_factory=list)
    icons: dict[str, dict] = field(default_factory=dict)
    pages: list[Path] = field(default_factory=list)
    page_about: list[str] = field(default_factory=list)
    photo: Path | None = None
    person: str = ""
    outfit: str = "royal"


def _jpeg_uri(img: Image.Image | Path, size=(640, 360), q=80) -> str:
    im = Image.open(img) if isinstance(img, Path) else img
    im = im.convert("RGB")
    im.thumbnail(size)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _story(a: Art) -> str:
    pages = "\n".join(f"  {i}: {t}" for i, t in enumerate(a.page_about)) or "  none"
    return (f"OUR TITLE: {a.title}\nHOOK (the first lines of the video): {a.hook[:600]}\n"
            f"WORDS THE ENGINE SUGGESTS (a hint): {a.words or '-'}\nLOGOS WE HAVE: {', '.join(a.names) or 'none'}\n"
            f"REAL PAGES:\n{pages}\nSTORY PHOTO: {('yes, of ' + a.person) if a.photo and a.person else 'yes' if a.photo else 'no'}")


def direct(text, a: Art, model_url: str = "", model_title: str = "", n: int = 3) -> tuple[list[dict], str]:
    vid = E.video_id(model_url)
    images = ([f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"] if vid else []) + [_jpeg_uri(p) for p in a.pages[:5]]
    out = text.generate_json(
        "You are the art director of a tech YouTube channel whose host is Goli, a 3D pangolin in a hoodie and glasses. "
        "You design thumbnails that make people click, for adults (no kid stuff). Think first: who is this video for, "
        "what do they feel when they see the title, what single picture makes them need to know more. Then write "
        f"{n} designs.\n\n" + RULES.replace("{poses}", "; ".join(f"{k}: {v}" for k, v in POSE_ABOUT.items()))
        .replace("{faces}", "; ".join(f"{k}: {v}" for k, v in FACE_LOOKS.items())),
        _story(a) + f"\nMODEL VIDEO (ours is modelled on it): {model_title or 'unknown'}"
        + ("\nThe first image is the model's thumbnail; the next images are our REAL PAGES in order." if vid else
           "\nThe images are our REAL PAGES in order."),
        DIRECT_SCHEMA, max_output_tokens=9000, images=images or None, reasoning_effort="high")
    seen, designs = set(), []
    for d in out.value.get("designs") or []:          # never the same layout twice (owner 2026-12-03)
        if d.get("layout") not in seen:
            seen.add(d.get("layout"))
            designs.append(d)
    return designs[:n], str(out.value.get("thinking") or "")


def critic(text, a: Art, shots: list[Image.Image], designs: list[dict], model_url: str = "",
           hits: list[list[str]] | None = None) -> dict:
    vid = E.video_id(model_url)
    images = ([f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"] if vid else []) + [_jpeg_uri(s, (480, 270)) for s in shots]
    out = text.generate_json(
        "You judge YouTube thumbnails the way a viewer scrolling on a phone sees them (small). Score each candidate "
        "0-10 for: would I click, is the one idea clear in half a second, is Goli's face big with a human reaction, are "
        "the words big and readable, nothing touching or cut, colours strong. Then take the best one and write it "
        "again with its problems fixed (same schema, keep what works, change only what is wrong).\n\n"
        + "Check that Goli's face matches the feeling of the words (a happy face on bad news is wrong).\n\n"
        + RULES.replace("{poses}", ", ".join(POSES)).replace("{faces}", "; ".join(f"{k}: {v}" for k, v in FACE_LOOKS.items())),
        _story(a) + ("\nThe first image is the model thumbnail; then candidates 0.." if vid else "\nCandidates 0..")
        + f"{len(shots) - 1} in order.\nTHEIR DESIGNS:\n" + json.dumps(designs)[:20000]
        + "\nMEASURED COLLISIONS (# counts the measured elements; your fix must remove them: move or shrink words, "
          "keep words off Goli's face and off logos and pages):\n"
        + "\n".join(f"  {i}: {'; '.join(h) or 'none'}" for i, h in enumerate(hits or [])),
        CRITIC_SCHEMA, max_output_tokens=7000, images=images, reasoning_effort="high")
    return out.value


# ---------------------------------------------------------------- drawing

def _f(v: Any, d: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _hex(c: str, d: str = "#ffffff") -> str:
    c = str(c or "")
    return c if len(c) == 7 and c.startswith("#") else d


MARKS = {"x": "✕", "check": "✓", "warning": "⚠", "question": "?", "up": "▲", "down": "▼", "money": "$"}


def _goli(g: dict, outfit: str) -> tuple[Image.Image, float, float]:
    pose = g.get("pose") if g.get("pose") in POSES else "talk"
    expr = g.get("expression") if g.get("expression") in EXPRESSIONS else "neutral"
    height = max(300, min(1000, _f(g.get("height"), 640)))
    cut = T.goli(pose, outfit, "A", expr, int(height), upper=max(.55, min(1.0, _f(g.get("upper"), .8))))
    if g.get("flip"):
        head = cut.info.get("head")
        cut = ImageOps.mirror(cut)
        if head:
            cut.info["head"] = (cut.width - head[2], head[1], cut.width - head[0], head[3])
    return cut, _f(g.get("x"), 900), _f(g.get("bottom"), 760)


def _back_glow(cut: Image.Image, rim: str, cx: float, bottom: float) -> str:
    """Owner 2026-12-03: the light comes from BEHIND him: a soft glow of his shape drawn behind him (its own layer,
    so his measured face box stays his face)."""
    pad = 60
    a = cut.getchannel("A").resize((max(1, cut.width // 2), max(1, cut.height // 2)))
    big = Image.new("L", (a.width + pad, a.height + pad), 0)
    big.paste(a, (pad // 2, pad // 2))
    big = big.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * .85))
    glow = Image.new("RGBA", big.size, rim)
    glow.putalpha(big)
    x, y = cx - cut.width / 2 - pad, bottom - cut.height - pad
    return (f'<img style="position:absolute;left:{int(x)}px;top:{int(y)}px;width:{cut.width + 2 * pad}px;'
            f'height:{cut.height + 2 * pad}px" src="{E._uri(glow)}">')


_TILES: dict[tuple, Image.Image] = {}


def _tile3d(icon: dict, size: int, rot: float, glass: bool = False) -> Image.Image:
    """One logo as the glossy 3D tile (three.js, `assets/three/tiles.html`), cropped to the tile, cached."""
    key = (icon.get("hex"), icon.get("svg", "")[:80], int(size), round(rot), glass)
    if key not in _TILES:
        c = int(size * 2.3)
        t = T.render_tiles({"w": c, "h": c, "fov": 30, "dist": 13, "items": [T._tile(
            icon, pos=[0, 0, 0], rot=[8, -18 if rot >= 0 else 18, -rot], size=3.3, **({"style": "glass"} if glass else {}))]})
        box = t.getchannel("A").getbbox() or (0, 0, c, c)
        t = t.crop(box)
        k = size / max(t.size)
        _TILES[key] = t.resize((max(1, int(t.width * k)), max(1, int(t.height * k))), Image.LANCZOS)
    return _TILES[key]


def _item(it: dict, a: Art) -> str:
    k = it.get("kind")
    x, y, w, h = (int(_f(it.get(n))) for n in ("x", "y", "w", "h"))
    rot, col, size = _f(it.get("rotate")), _hex(it.get("color")), _f(it.get("size"), 120)
    text = str(it.get("text") or "").replace("<", "&lt;")
    if k == "text" and text:
        face = "AN" if str(it.get("name")) == "condensed" else "P9"
        st = str(it.get("style") or "solid")
        css = f"color:{col};-webkit-text-stroke:{max(3, int(size / 28))}px #000;paint-order:stroke fill;"
        if st == "pill":
            css = f"color:#fff;background:{col};padding:4px 26px 10px;border-radius:22px;"
        elif st == "gradient":
            css = E._grad_text(tuple(int(col[i:i + 2], 16) for i in (1, 3, 5)))
        elif st == "solid":
            css = f"color:{col};"
        fit = f' data-fit="{max(120, w)}"' if w > 0 else ""
        return (f'<div class="title" data-qa="title"{fit} style="left:{x}px;top:{y}px;font-family:{face};'
                f'font-size:{int(size)}px;transform:rotate({rot}deg);transform-origin:left top;{css}">{text}</div>')
    if k == "logo":
        icon = a.icons.get(str(it.get("name") or "").lower())
        if not icon:
            return ""
        s = int(max(60, min(380, size)))
        st = str(it.get("style") or "3d")
        halo = col if col != "#000000" else "#" + str(icon.get("hex") or "ffffff")
        if st in ("3d", "glass", "tile"):
            # owner 2026-12-03: real rendered 3D tiles (the glossy ones), lit from behind: the glow sits BEHIND
            try:
                png = _tile3d(icon, s, rot, glass=st == "glass")
            except Exception:  # noqa: BLE001 - without a browser for WebGL the glass card stands in
                png = None
            if png is not None:
                g = int(s * .9)
                return (f'<div style="position:absolute;left:{x + s // 2 - g}px;top:{y + s // 2 - g}px;width:{2 * g}px;'
                        f'height:{2 * g}px;border-radius:50%;background:radial-gradient(circle,{halo}cc 0%,{halo}55 38%,'
                        f'transparent 70%)"></div><img data-qa="tile" style="position:absolute;left:{x}px;top:{y}px;'
                        f'width:{s}px;height:{s}px" src="{E._uri(png)}">')
        glow = f"filter:drop-shadow(0 0 26px {halo});"
        if st == "bare":
            hx = str(icon["hex"])
            lum = sum(int(hx[i:i + 2], 16) * k for i, k in ((0, .3), (2, .59), (4, .11))) if len(hx) == 6 else 255
            fill = "ffffff" if lum < 70 else hx            # a black logo on a dark picture disappears
            svg = icon["svg"].replace("<svg ", f'<svg fill="#{fill}" width="{s}" height="{s}" ', 1)
            return (f'<div data-qa="tile" style="position:absolute;left:{x}px;top:{y}px;width:{s}px;height:{s}px;'
                    f'transform:rotate({rot}deg);{glow}">{svg}</div>')
        if st == "tile":
            svg = icon["svg"].replace("<svg ", f'<svg fill="#ffffff" width="{s * .56}" height="{s * .56}" ', 1)
            return (f'<div data-qa="tile" style="position:absolute;left:{x}px;top:{y}px;width:{s}px;height:{s}px;'
                    f'border-radius:24%;display:flex;align-items:center;justify-content:center;background:'
                    f'linear-gradient(145deg,#{icon["hex"]},#000a);box-shadow:0 20px 40px rgba(0,0,0,.35),'
                    f'inset 0 2px 0 rgba(255,255,255,.5);transform:rotate({rot}deg);{glow}">{svg}</div>')
        return E._glass(icon, s, x, y, rot).replace('style="', f'style="{glow}', 1)
    if k in ("page", "photo"):
        src = a.photo if k == "photo" else (a.pages[int(_f(it.get("index")))] if a.pages and
                                            0 <= int(_f(it.get("index"))) < len(a.pages) else None)
        if not src:
            return ""
        w = max(160, w or 600)
        st = str(it.get("style") or "card")
        frame = {"laptop": "border:14px solid #15161b;border-bottom-width:22px;border-radius:16px;",
                 "phone": "border:12px solid #0f1014;border-radius:38px;",
                 "browser": "border-top:30px solid #e9eaf0;border-radius:14px;"}.get(st, "")
        return (f'<div class="shot" data-qa="shot" style="left:{x}px;top:{y}px;width:{w}px;{frame}'
                f'transform:perspective(1200px) rotateY({_f(it.get("tilt"))}deg) rotate({rot}deg);'
                f'filter:blur({max(0, min(12, _f(it.get("blur"))))}px)"><img src="{E._uri(src)}"></div>')
    if k == "zoom":
        if not a.pages or not 0 <= int(_f(it.get("index"))) < len(a.pages):
            return ""
        src = Image.open(a.pages[int(_f(it.get("index")))]).convert("RGB")
        kx = src.width / 1280
        cw = max(160, min(1280, _f(it.get("h"), 400))) * kx
        cx0, cy0 = _f(it.get("x2")) * kx, _f(it.get("y2")) * kx
        cx0, cy0 = max(0, min(src.width - cw, cx0)), max(0, min(src.height - cw * .5, cy0))
        crop = src.crop((int(cx0), int(cy0), int(cx0 + cw), int(cy0 + cw * .5)))
        w = int(max(300, min(1000, w or 600)))
        return (f'<div class="shot" data-qa="shot" style="left:{x}px;top:{y}px;width:{w}px;transform:rotate({rot}deg);'
                f'border:5px solid #fff;box-shadow:0 26px 60px rgba(0,0,0,.45)"><img src="{E._uri(crop)}"></div>')
    if k == "arrow":
        x2, y2 = _f(it.get("x2")), _f(it.get("y2"))
        lw = max(8, min(34, size if size < 60 else 18))
        mx, my = (x + x2) / 2, (y + y2) / 2
        if str(it.get("style")) == "curved":
            mx, my = mx + (y2 - y) * .25, my - (x2 - x) * .25
        return (f'<svg style="position:absolute;left:0;top:0" width="{W}" height="{H}"><defs><marker id="h{x}{y}" '
                f'markerWidth="4" markerHeight="4" refX="2" refY="2" orient="auto"><path d="M0,0 L4,2 L0,4 z" '
                f'fill="{col}"/></marker></defs><path d="M{x},{y} Q{mx},{my} {x2},{y2}" stroke="{col}" '
                f'stroke-width="{lw}" fill="none" stroke-linecap="round" marker-end="url(#h{x}{y})" '
                f'style="filter:drop-shadow(0 4px 6px rgba(0,0,0,.4))"/></svg>')
    if k == "circle":
        lw = max(6, min(26, size if size < 60 else 12))
        return (f'<div style="position:absolute;left:{x}px;top:{y}px;width:{max(40, w)}px;height:{max(40, h)}px;'
                f'border:{lw}px solid {col};border-radius:50%;transform:rotate({rot or -4}deg);'
                f'box-shadow:0 0 18px {col}88"></div>')
    if k == "badge" and text:
        return (f'<div class="title" data-qa="title" style="left:{x}px;top:{y}px;font-size:{int(max(40, size))}px;'
                f'color:#fff;background:{col};padding:6px 22px 12px;border-radius:16px;transform:rotate({rot}deg);'
                f'box-shadow:0 12px 26px rgba(0,0,0,.35)">{text}</div>')
    if k == "glow":
        r = int(max(80, size))
        return (f'<div style="position:absolute;left:{x - r}px;top:{y - r}px;width:{2 * r}px;height:{2 * r}px;'
                f'border-radius:50%;background:radial-gradient(circle,{col}dd 0%,{col}55 40%,transparent 70%)"></div>')
    if k == "mark":
        sym = MARKS.get(str(it.get("text") or "").lower(), "!")
        return (f'<div data-qa="tile" style="position:absolute;left:{x}px;top:{y}px;font-family:P9;'
                f'font-size:{int(max(60, size))}px;line-height:1;color:{col};-webkit-text-stroke:6px #000;'
                f'paint-order:stroke fill;transform:rotate({rot}deg);text-shadow:0 8px 18px rgba(0,0,0,.4)">{sym}</div>')
    if k == "slab":
        icon = a.icons.get(str(it.get("name") or "").lower())
        h = int(max(90, min(200, h or 140)))
        w = int(max(320, min(900, w or 620)))
        logo = ""
        if icon:
            svg = icon["svg"].replace("<svg ", f'<svg fill="#ffffff" width="{int(h * .5)}" height="{int(h * .5)}" ', 1)
            logo = (f'<div style="width:{int(h * .72)}px;height:{int(h * .72)}px;border-radius:50%;display:flex;'
                    f'align-items:center;justify-content:center;background:#{icon["hex"]};flex:none;'
                    f'box-shadow:inset 0 2px 0 rgba(255,255,255,.35)">{svg}</div>'
                    f'<div style="width:3px;height:{int(h * .6)}px;background:rgba(255,255,255,.25);flex:none"></div>')
        sub = str(it.get("sub") or "").replace("<", "&lt;")
        old_v = str(it.get("old") or "").replace("<", "&lt;")
        badge = str(it.get("style") or "").replace("<", "&lt;")
        right = ""
        if old_v or badge:
            right = (f'<div style="margin-left:auto;display:flex;flex-direction:column;align-items:flex-end;gap:6px;flex:none">'
                     + (f'<div style="font:800 {int(h * .24)}px P9;color:#ff5a5a;text-decoration:line-through;'
                        f'text-decoration-thickness:4px">{old_v}</div>' if old_v else "")
                     + (f'<div style="font:900 {int(h * .3)}px P9;color:#0b0b0b;background:{col};padding:2px 16px 6px;'
                        f'border-radius:10px;box-shadow:0 0 22px {col}aa">{badge}</div>' if badge else "") + '</div>')
        return (f'<div data-qa="tile" style="position:absolute;left:{x}px;top:{y}px;width:{w}px;height:{h}px;'
                f'display:flex;align-items:center;gap:{int(h * .16)}px;padding:0 {int(h * .22)}px;box-sizing:border-box;'
                f'border-radius:{int(h * .2)}px;background:linear-gradient(180deg,#3a3d44 0%,#16171b 55%,#0c0d10 100%);'
                f'border:2px solid {col}88;box-shadow:0 {int(h * .14)}px 0 #050507,0 {int(h * .2)}px 40px rgba(0,0,0,.55),'
                f'0 0 30px {col}55,inset 0 2px 0 rgba(255,255,255,.22);'
                f'transform:perspective(1400px) rotateX(8deg) rotateY({_f(it.get("tilt"))}deg) rotate({rot}deg)">'
                f'{logo}<div style="display:flex;flex-direction:column;gap:6px;min-width:0">'
                f'<div style="font:900 {int(h * .36)}px P9;color:#fff;white-space:nowrap">{text}</div>'
                + (f'<div style="font:700 {int(h * .15)}px P9;color:#d6d6d6;background:rgba(255,255,255,.12);'
                   f'padding:3px 12px 5px;border-radius:999px;align-self:flex-start;white-space:nowrap">{sub}</div>' if sub else "")
                + f'</div>{right}</div>')
    if k == "change":
        old_v = str(it.get("old") or "").replace("<", "&lt;")
        fs = int(max(70, min(200, size or 130)))
        return (f'<div class="title" data-qa="title" style="left:{x}px;top:{y}px;font-size:{fs}px;color:#0b0b0b;'
                f'background:linear-gradient(180deg,{col},{col}cc);padding:4px 34px 14px;border-radius:24px;'
                f'transform:rotate({rot}deg);box-shadow:0 0 40px {col}88,0 18px 30px rgba(0,0,0,.35)">'
                f'{old_v} <span style="font-size:.8em">&#8594;</span> {text}</div>')
    if k == "panel":
        return (f'<div style="position:absolute;left:{x}px;top:{y}px;width:{max(20, w)}px;height:{max(20, h)}px;'
                f'border-radius:26px;background:{col};opacity:.9;filter:blur({max(0, min(10, _f(it.get("blur"))))}px);'
                f'transform:rotate({rot}deg)"></div>')
    return ""


def _clear_face(items: list[dict], cut: Image.Image, cx: float, bottom: float) -> list[dict]:
    """Free repair (2026-12-03, the first runs put a logo on Goli's face): a logo or mark that would sit on his head
    moves to the side of it that has room, else under it. Words are left to the measure and the critic."""
    al = cut.getchannel("A").point(lambda v: 255 if v > 60 else 0)
    hb = cut.info.get("head") or al.crop((0, 0, al.width, int(al.height * .46))).getbbox()
    if not hb:
        return items
    x0, y0 = cx - cut.width / 2, bottom - cut.height
    fl, ft, fr, fb = x0 + hb[0] - 14, y0 + hb[1] - 14, x0 + hb[2] + 14, y0 + hb[3] + 14
    out = []
    for it in items:
        if it.get("kind") in ("logo", "mark"):
            it = dict(it)
            sz = max(60, min(380, _f(it.get("size"), 120)))
            x, y = _f(it.get("x")), _f(it.get("y"))
            if x < fr and x + sz > fl and y < fb and y + sz > ft:
                if fl - sz - 8 >= 8:
                    it["x"] = fl - sz - 8
                elif fr + 8 + sz <= W - 8:
                    it["x"] = fr + 8
                else:
                    it["y"] = min(H - sz - 8, fb + 8)
        out.append(it)
    return out


def _sense(items: list[dict]) -> list[dict]:
    """Owner 2026-12-03 ("remove the nonsense"): a circle or arrow must land on a readable zoom; one that marks
    nothing (a blurred page, empty space) is dropped. A page in the picture keeps blur 0-3 so it can be read."""
    zooms = [(_f(i.get("x")), _f(i.get("y")), _f(i.get("x")) + max(300, _f(i.get("w"), 600)),
              _f(i.get("y")) + max(300, _f(i.get("w"), 600)) * .5) for i in items if i.get("kind") == "zoom"]

    def on_zoom(px: float, py: float) -> bool:
        return any(l - 40 <= px <= r + 40 and t - 40 <= py <= b + 40 for l, t, r, b in zooms)

    out = []
    for it in items:
        k = it.get("kind")
        if k == "circle" and not on_zoom(_f(it.get("x")) + _f(it.get("w")) / 2, _f(it.get("y")) + _f(it.get("h")) / 2):
            continue
        if k == "arrow" and not on_zoom(_f(it.get("x2")), _f(it.get("y2"))):
            continue
        if k == "page":
            it = dict(it, blur=min(3.0, _f(it.get("blur"))))
        out.append(it)
    return out


def page(d: dict, a: Art) -> str:
    bg = d.get("background") or {}
    cols = [_hex(c) for c in (bg.get("colors") or [])] or ["#101018", "#26263a"]
    if len(cols) < 2:
        cols.append(cols[0])
    st = bg.get("style")
    body = ""
    if st == "radial":
        css = f"radial-gradient(ellipse at 50% 45%,{cols[0]} 0%,{cols[1]} 100%)"
    elif st == "split":
        css = f"linear-gradient({_f(bg.get('angle'), 100)}deg,{cols[0]} 0 50%,{cols[1]} 50% 100%)"
    elif st == "solid":
        css = cols[0]
    else:
        css = f"linear-gradient({_f(bg.get('angle'), 160)}deg,{cols[0]},{cols[1]})"
    if st == "page" and a.pages:
        i = int(_f(bg.get("page")))
        src = a.pages[i if 0 <= i < len(a.pages) else 0]
        body += (f'<img style="position:absolute;left:-40px;top:-40px;width:{W + 80}px;height:{H + 80}px;object-fit:cover;'
                 f'filter:blur({max(0, min(14, _f(bg.get("blur"), 6)))}px)" src="{E._uri(src)}">'
                 f'<div style="position:absolute;inset:0;background:{css};opacity:{max(0, min(.9, _f(bg.get("darken"), .45)))}"></div>')
    cut, cx, bottom = _goli(d.get("goli") or {}, a.outfit)
    items = [_item(it, a) for it in _clear_face(_sense(d.get("items") or []), cut, cx, bottom)]
    at = max(0, min(len(items), int(_f(d.get("goli_layer"), 1))))
    rim = _hex((d.get("goli") or {}).get("rim"), "#000000")
    items.insert(at, (_back_glow(cut, rim, cx, bottom) if rim != "#000000" else "") + E._goli_html(cut, cx, bottom))
    return E._page(body + "".join(items), css)


def grade(img: Image.Image, g: dict) -> Image.Image:
    rgb = img.convert("RGB")
    rgb = ImageEnhance.Color(rgb).enhance(max(.9, min(1.4, _f(g.get("saturation"), 1.12))))
    rgb = ImageEnhance.Contrast(rgb).enhance(max(.95, min(1.25, _f(g.get("contrast"), 1.06))))
    rgb = rgb.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=3))
    v = max(0.0, min(.7, _f(g.get("vignette"), .3)))
    if v:
        from PIL import ImageDraw
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).ellipse([-200, -160, W + 200, H + 160], fill=255)
        m = m.filter(ImageFilter.GaussianBlur(140))
        dark = Image.new("RGB", (W, H), (0, 0, 0))
        rgb = Image.composite(rgb, dark, m.point(lambda p: int(255 * (1 - v) + p * v)))
    return rgb


def draw(d: dict, a: Art) -> tuple[Image.Image, list[str]]:
    d = match_face(d, a.title)
    image, hits = E.shoot(page(d, a))
    return grade(image, d.get("grade") or {}), hits + weak_words(d)


def make(text, a: Art, out: Path, *, model_url: str = "", model_title: str = "", keep: Path | None = None,
         log: Callable[[dict], None] = print) -> str:
    """Three designs, the critic's fix of the best, the first clean one saved to `out`; returns its concept.
    `keep` saves every candidate (for the owner's review). Raises when none is clean (the old engine takes over)."""
    designs, thinking = direct(text, a, model_url, model_title)
    log({"status": "thumb_art_director", "thinking": thinking[:600], "concepts": [d.get("concept") for d in designs]})
    drawn: list[tuple[dict, Image.Image, list[str]]] = []
    for i, d in enumerate(designs):
        try:
            img, hits = draw(d, a)
        except Exception as exc:  # noqa: BLE001 - one design failing never stops the others
            log({"status": "thumb_art_draw_failed", "design": i, "error": str(exc)[:200]})
            continue
        drawn.append((d, img, hits))
        log({"status": "thumb_art_drawn", "design": i, "concept": d.get("concept"), "collisions": hits[:6]})
    if not drawn:
        raise RuntimeError("the art director's designs could not be drawn")
    pick = None
    try:
        c = critic(text, a, [img for _, img, _ in drawn], [d for d, _, _ in drawn], model_url,
                   [h for _, _, h in drawn])
        log({"status": "thumb_art_critic", "scores": c.get("scores"), "best": c.get("best"),
             "problems": (c.get("problems") or [])[:6]})
        fixed, fimg, fhits = c.get("fixed"), None, ["not drawn"]
        if fixed:
            fimg, fhits = draw(fixed, a)
            drawn.append((fixed, fimg, fhits))
            log({"status": "thumb_art_fixed", "concept": fixed.get("concept"), "collisions": fhits[:6]})
        scores = list(c.get("scores") or [])
        order = sorted(range(len(drawn) - (1 if fixed else 0)), key=lambda i: -_f(scores[i] if i < len(scores) else 0))
        # 2026-12-03 (today's run: the critic's rewrite came out worse than its own top pick): the best-scored clean
        # design is used; the rewrite only stands in when every scored one collides
        order = order + ([len(drawn) - 1] if fixed else [])
        pick = next((i for i in order if not drawn[i][2]), None)
    except Exception as exc:  # noqa: BLE001 - without the critic the first clean design is used
        log({"status": "thumb_art_critic_failed", "error": str(exc)[:200]})
    if pick is None:
        pick = next((i for i, (_, _, h) in enumerate(drawn) if not h), None)
    if keep is not None:
        keep.mkdir(parents=True, exist_ok=True)
        for i, (d, img, hits) in enumerate(drawn):
            img.save(keep / f"art-{i + 1}.jpg", quality=90)
        (keep / "art.json").write_text(json.dumps([{"concept": d.get("concept"), "why_click": d.get("why_click"),
                                                    "collisions": h, "design": d} for d, _, h in drawn], indent=1),
                                       encoding="utf-8")
    if pick is None:
        raise RuntimeError("every art design collides: " + "; ".join(drawn[0][2][:3]))
    d, img, _ = drawn[pick]
    img.save(out, quality=92)
    return "art:" + str(d.get("concept") or "")[:60]


def art_story(title: str, hook: str, words: str, brands: list[str], shots: list[Path], *, photo: Path | None = None,
              person: str = "", outfit: str = "royal", about: list[str] | None = None) -> Art:
    icons = {}
    for b in brands:
        i = logos.find(b)
        if i:
            icons[b.lower()] = i
    shots = [Path(p) for p in shots if Path(p).exists()][:6]
    return Art(title, hook, words, [b for b in brands if b.lower() in icons], icons, shots,
               (about or [p.stem for p in shots])[:len(shots)], photo if photo and Path(photo).exists() else None,
               person, outfit)
